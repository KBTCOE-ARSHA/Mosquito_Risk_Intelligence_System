# ARSHA FastAPI chatbot/backend. Build context: repository root.
# Multi-arch base: builds natively on aarch64 (Oracle A1) and x86_64.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/app/hf-cache

WORKDIR /app

COPY Chatbot/requirements.txt .
# CPU-only torch first so sentence-transformers does not pull CUDA wheels on x86_64.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt

COPY Chatbot/src src
COPY Chatbot/scripts scripts
COPY Chatbot/static static
COPY Chatbot/raw raw
COPY Chatbot/dataset dataset
COPY Chatbot/eval/*.py eval/

# data/ and hf-cache/ are volume mount points; empty named volumes inherit this ownership.
RUN useradd --uid 10001 --create-home arsha \
 && mkdir -p data hf-cache \
 && chown arsha:arsha data hf-cache
USER arsha

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=4)"

# One worker: conversation hints and rate limits are process-local by design.
# --proxy-headers: the app port is never published; only Caddy (which overwrites
# client-supplied X-Forwarded-For) can reach it, so per-client rate limiting works.
CMD ["uvicorn", "src.api:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
