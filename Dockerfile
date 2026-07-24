# Intelligent National Traffic Enforcement Platform — production-oriented
# image.
#
# This is a multi-stage build: the `builder` stage installs dependencies,
# and the final stage carries ONLY what the runtime needs (application
# code + installed packages), running as a NON-root user.
#
# Two distinct processes run from the SAME image (see docker-compose.yml):
#   - `app`    (HTTP API, see app/api/app.py)   -> CMD (default)
#   - `worker` (background workers)             -> command override in docker-compose

FROM python:3.12-slim AS builder

WORKDIR /build

COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

FROM python:3.12-slim AS runtime

# Running as root (the default Docker behavior) would widen the blast
# radius on the host if the container were ever compromised.
RUN groupadd --gid 10001 radar && \
    useradd --uid 10001 --gid radar --shell /bin/bash --create-home radar

WORKDIR /app

COPY --from=builder /root/.local /home/radar/.local
ENV PATH=/home/radar/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY radar_sistemi/ ./radar_sistemi/
COPY migrations/ ./migrations/
COPY schema.sql ./schema.sql
# The `RADAR_DB_BACKEND=postgres` bootstrap path
# (`core/migrator_postgres.py: bootstrap_if_empty()`, called from
# `composition_root.py`) reads THIS file, so it must be present in the
# image for the PostgreSQL backend to start correctly in a container.
COPY schema_postgres.sql ./schema_postgres.sql
COPY main.py ./main.py
COPY scripts/ ./scripts/

# `docker-compose.yml` mounts a named volume at `/data`
# (`RADAR_DB_PATH`/`RADAR_LOG_DIR`/`RADAR_ARCHIVE_STORAGE_DIR` all point
# under it — see that file's own comments). Docker normally copies the
# image's existing ownership at that path onto a fresh (empty) named
# volume on first use, so creating these directories HERE, before `USER
# radar`, with `radar` ownership, is what makes every write (log file /
# SQLite file / archive record) succeed once the container runs as the
# non-root `radar` user.
RUN mkdir -p /app/logs /app/archive_storage /data/logs /data/archive_storage && \
    chown -R radar:radar /app /data

USER radar

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3).status == 200 else 1)"

CMD ["uvicorn", "radar_sistemi.app.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
