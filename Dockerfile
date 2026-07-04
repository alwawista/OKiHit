FROM python:3.12-slim-bookworm

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
COPY docker/wheels /tmp/wheels

ARG PIP_INDEX_URL=https://pypi.org/simple
ARG PIP_TRUSTED_HOST=

RUN set -eux; \
    if find /tmp/wheels -maxdepth 1 -name '*.whl' | grep -q .; then \
        echo "Installing Python deps from docker/wheels (offline)..."; \
        pip install --no-index --find-links=/tmp/wheels -r requirements.txt; \
    else \
        echo "No wheels in docker/wheels — run scripts/prepare-docker-wheels.ps1 first"; \
        echo "Falling back to PyPI (may fail on Docker Desktop SSL)..."; \
        if [ -n "${PIP_TRUSTED_HOST}" ]; then \
            pip install --no-cache-dir --default-timeout=120 --retries=10 \
                -i "${PIP_INDEX_URL}" --trusted-host "${PIP_TRUSTED_HOST}" -r requirements.txt; \
        else \
            pip install --no-cache-dir --default-timeout=120 --retries=10 \
                -i "${PIP_INDEX_URL}" -r requirements.txt; \
        fi; \
    fi

COPY alembic.ini .
COPY run.py .
COPY scripts/register_webhooks.py scripts/register_webhooks.py
COPY app ./app

RUN mkdir -p storage/songs

EXPOSE 8000

CMD ["uvicorn", "app.web.app:app", "--host", "0.0.0.0", "--port", "8000"]
