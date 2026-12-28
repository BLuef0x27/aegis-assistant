"""Optional OpenTelemetry tracing.

No-op unless ``AEGIS_OTEL`` is enabled *and* the opentelemetry packages are
installed, so the dependency-free security core and the offline tests are
unaffected. Enable it with::

    pip install -e ".[otel]"
    AEGIS_OTEL=1 aegis ask --user alice --roles employee "What is the PTO policy?"
    # spans print to the console; for a collector:
    AEGIS_OTEL=1 AEGIS_OTEL_EXPORTER=otlp \\
      OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318 aegis ask ...

Spans: ``aegis.ask`` (root) -> ``aegis.retrieve``, ``aegis.llm``,
``aegis.tool.execute``. The tool span carries the authorization decision, so a
trace reads as a security narrative: who asked, what was retrieved, what the model
proposed, and whether the broker allowed each action.
"""
from __future__ import annotations

import contextlib

from .config import settings

_tracer = None
_init_done = False


class _NoopSpan:
    """Stands in for a real span when tracing is off; every method is a no-op."""

    def set_attribute(self, *_args, **_kwargs) -> None: ...
    def add_event(self, *_args, **_kwargs) -> None: ...
    def set_status(self, *_args, **_kwargs) -> None: ...
    def record_exception(self, *_args, **_kwargs) -> None: ...


def _configure():
    if not settings.otel_enabled:
        return None
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
    except ImportError:
        # Flag on but the extra isn't installed: degrade to no-op rather than crash.
        return None

    provider = TracerProvider(resource=Resource.create({"service.name": settings.otel_service_name}))
    if settings.otel_exporter == "otlp":
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            from opentelemetry.sdk.trace.export import BatchSpanProcessor

            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        except ImportError:
            provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    else:
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)
    return trace.get_tracer("aegis-assistant")


def _tracer_or_none():
    global _tracer, _init_done
    if not _init_done:
        _init_done = True
        _tracer = _configure()
    return _tracer


@contextlib.contextmanager
def span(name: str, **attrs):
    """Start a span (or yield a no-op if tracing is disabled). Attributes with a
    value of None are skipped so call sites can pass optionals freely."""
    tracer = _tracer_or_none()
    if tracer is None:
        yield _NoopSpan()
        return
    with tracer.start_as_current_span(name) as current:
        set_attrs(current, **attrs)
        yield current


def set_attrs(current, **attrs) -> None:
    for key, value in attrs.items():
        if value is not None:
            current.set_attribute(key, value)
