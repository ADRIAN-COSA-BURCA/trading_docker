# syntax=docker/dockerfile:1
# Multi-stage hardened build (no build-essential in final image, non-root user)
FROM python:3.13-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m venv /opt/venv \
    && /opt/venv/bin/pip install --retries 10 --timeout 120 --upgrade pip \
    && ( \
        /opt/venv/bin/pip install --retries 10 --timeout 120 --prefer-binary -r requirements.txt \
        || (sleep 5 && /opt/venv/bin/pip install --retries 10 --timeout 120 --prefer-binary -r requirements.txt) \
        || (sleep 10 && /opt/venv/bin/pip install --retries 10 --timeout 120 --prefer-binary -r requirements.txt) \
    )

FROM python:3.13-slim AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NUMBA_CACHE_DIR=/tmp/numba_cache

RUN groupadd --system appuser && useradd --system --gid appuser --create-home appuser

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY --chown=appuser:appuser . .

RUN mkdir -p /app/data /app/logs /app/news_cache /tmp/numba_cache \
    && chown -R appuser:appuser /app /tmp/numba_cache

USER appuser

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=10s --start-period=25s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/', timeout=5)" || exit 1

CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "1", "--threads", "4", "--timeout", "120", "main_code:server"]
