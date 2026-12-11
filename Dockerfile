# syntax=docker/dockerfile:1
# ---------------------------------------------------------------------------
# Stage 1: builder - install Python dependencies into a virtual environment.
# Keeping build tools out of the final image makes it smaller and safer.
# ---------------------------------------------------------------------------
FROM python:3.13-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --upgrade pip

COPY app/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt \
 # pip is only needed to install packages, not to run the app. Removing it also
 # removes the libraries it bundles, which security scanners often flag.
 && pip uninstall -y pip setuptools

# ---------------------------------------------------------------------------
# Stage 2: runtime - only the venv and the app code, running as a non-root user.
# ---------------------------------------------------------------------------
FROM python:3.13-slim AS runtime

ARG GIT_SHA=unknown
LABEL org.opencontainers.image.title="taskflow" \
      org.opencontainers.image.description="TaskFlow API - end-to-end DevOps demo" \
      org.opencontainers.image.revision="${GIT_SHA}"

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GIT_SHA=${GIT_SHA} \
    DATABASE_URL=sqlite:////data/taskflow.db \
    PROMETHEUS_MULTIPROC_DIR=/tmp/prometheus

# Pick up OS security fixes released after the base image was built
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/* \
 && python -m pip uninstall -y pip setuptools

RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --no-create-home app \
 && mkdir -p /data && chown app:app /data

COPY --from=builder /opt/venv /opt/venv
WORKDIR /srv
COPY --chown=app:app app/ /srv/

USER 10001
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2).status == 200 else 1)"

CMD ["gunicorn", "--config", "gunicorn.conf.py", "wsgi:app"]
