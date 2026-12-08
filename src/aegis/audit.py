"""Structured, append-only audit logging.

Every security-relevant decision — retrieval, guardrail hit, tool authorization,
approval, and tool execution — is recorded as a JSON line. This is the "logging
and monitoring" control and the evidence trail you walk an interviewer through.
"""
from __future__ import annotations

import json
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class AuditEvent:
    event: str
    user: str
    detail: dict[str, Any] = field(default_factory=dict)
    ts: float = field(default_factory=time.time)


class AuditLog:
    def __init__(self, stream=None):
        self._stream = stream if stream is not None else sys.stderr
        self.events: list[AuditEvent] = []

    def record(self, event: str, user: str, **detail: Any) -> AuditEvent:
        ev = AuditEvent(event=event, user=user, detail=detail)
        self.events.append(ev)
        line = json.dumps({"ts": round(ev.ts, 3), "event": ev.event, "user": ev.user, **ev.detail})
        print(line, file=self._stream, flush=True)
        return ev

    def as_dicts(self) -> list[dict]:
        return [asdict(e) for e in self.events]
