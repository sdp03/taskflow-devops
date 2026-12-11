"""Gunicorn settings. Gunicorn runs several worker processes, so Prometheus metrics are
collected in multiprocess mode: each worker writes to PROMETHEUS_MULTIPROC_DIR and
/metrics adds them up."""

import os
import shutil

bind = "0.0.0.0:8000"  # noqa: S104 - the container must listen on all interfaces
workers = int(os.getenv("GUNICORN_WORKERS", "2"))
threads = int(os.getenv("GUNICORN_THREADS", "4"))
preload_app = True
graceful_timeout = 20
accesslog = "-"
worker_tmp_dir = "/tmp"  # noqa: S108 - an emptyDir in Kubernetes (root fs is read-only)

# Start every run with an empty metrics directory. This runs when the config is loaded,
# before --preload imports the app (which already records a metric).
_metrics_dir = os.getenv("PROMETHEUS_MULTIPROC_DIR")
if _metrics_dir:
    shutil.rmtree(_metrics_dir, ignore_errors=True)
    os.makedirs(_metrics_dir, exist_ok=True)


def child_exit(server, worker):
    if os.getenv("PROMETHEUS_MULTIPROC_DIR"):
        from prometheus_client import multiprocess

        multiprocess.mark_process_dead(worker.pid)
