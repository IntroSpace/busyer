# syntax=docker/dockerfile:1
# Общая сборка зависимостей. Две финальные цели используют одну установленную программу.
FROM python:3.15-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.12.14 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --extra screenshots --no-dev --no-install-project
COPY src ./src
COPY README.md LICENSE NOTICE ./
RUN uv sync --locked --extra screenshots --no-dev --no-editable

FROM python:3.15-slim AS runtime
LABEL org.opencontainers.image.title="Busyer" \
      org.opencontainers.image.version="2026.2.0" \
      org.opencontainers.image.source="https://github.com/IntroSpace/busyer" \
      org.opencontainers.image.licenses="Apache-2.0"
RUN useradd --uid 10001 --create-home busyer && mkdir /data && chown busyer:busyer /data
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/busyer-browsers XDG_CACHE_HOME=/tmp/busyer-cache
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && /app/.venv/bin/python -m playwright install --with-deps chromium --only-shell \
    && rm -rf /var/lib/apt/lists/*
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    BUSYER_HOST=0.0.0.0 BUSYER_PORT=8040
USER busyer
EXPOSE 8040
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8040/health', timeout=3)" || exit 1
CMD ["busyer", "run"]

FROM runtime AS personal
ENV BUSYER_EDITION=personal BUSYER_DATABASE_URL=sqlite:////data/busyer.db

FROM runtime AS enterprise
ENV BUSYER_EDITION=enterprise
