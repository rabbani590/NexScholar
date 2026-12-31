# One image for the API, the Celery worker, the scheduler and migrations.
# Build from the repository root: docker build -f infra/docker/backend.Dockerfile .
FROM ubuntu:24.04 AS base
ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      python3 python3-venv ca-certificates curl \
      tesseract-ocr tesseract-ocr-eng libmagic1 \
      fontconfig fonts-dejavu-core fonts-noto-core fonts-noto-cjk \
      libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 \
 && rm -rf /var/lib/apt/lists/*

FROM base AS deps
RUN python3 -m venv /opt/uv && /opt/uv/bin/pip install --no-cache-dir uv==0.11.32 \
 && python3 -m venv /opt/venv
COPY engine/requirements.txt /tmp/engine-requirements.txt
COPY backend/pyproject.toml backend/requirements.lock /tmp/backend/
# Only dependencies are installed here, so code changes do not rebuild this layer.
RUN /opt/uv/bin/uv pip install --no-cache --python /opt/venv/bin/python \
      -r /tmp/engine-requirements.txt -r /tmp/backend/pyproject.toml -c /tmp/backend/requirements.lock

FROM base AS runtime
RUN useradd --system --uid 10001 --create-home nexscholar \
 && mkdir -p /data/storage && chown -R nexscholar /data
COPY --from=deps /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH PYTHONPATH=/srv/backend HOME=/home/nexscholar MPLCONFIGDIR=/tmp/mpl XDG_CACHE_HOME=/tmp/cache
# The repository layout is kept, because the backend finds the engine next to it.
COPY engine /srv/engine
COPY backend /srv/backend
WORKDIR /srv/backend
USER nexscholar
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD curl -fsS http://127.0.0.1:8000/readyz || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--proxy-headers", "--forwarded-allow-ips", "*"]
