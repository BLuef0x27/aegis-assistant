FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AEGIS_LLM_BACKEND=mock

WORKDIR /app
COPY . .

# Install the package. Use ".[all]" to include the anthropic/chroma/mcp backends.
RUN pip install --no-cache-dir -e .

# Default: run the offline test suite so `docker run` proves the controls pass.
# Override the CMD to run the assistant, e.g.:
#   docker run --rm aegis-assistant aegis ask --user alice --roles employee "PTO policy?"
RUN pip install --no-cache-dir pytest
CMD ["pytest", "-q"]
