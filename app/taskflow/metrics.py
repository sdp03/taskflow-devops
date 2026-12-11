"""Prometheus metrics: request count and latency per endpoint, exposed at /metrics."""

import os
import time

from flask import Flask, Response, g, request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    multiprocess,
)

REQUEST_COUNT = Counter(
    "taskflow_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)
REQUEST_LATENCY = Histogram(
    "taskflow_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
)
TASKS_CREATED = Counter("taskflow_tasks_created_total", "Tasks created")
APP_INFO = Gauge("taskflow_app_info", "Application info", ["version"], multiprocess_mode="max")


def register_metrics(app: Flask) -> None:
    APP_INFO.labels(version=app.config["VERSION"]).set(1)

    @app.before_request
    def _start_timer():
        g.start_time = time.perf_counter()

    @app.after_request
    def _record(response):
        if request.path == "/metrics":
            return response
        endpoint = request.url_rule.rule if request.url_rule else "unknown"
        elapsed = time.perf_counter() - g.get("start_time", time.perf_counter())
        REQUEST_LATENCY.labels(request.method, endpoint).observe(elapsed)
        REQUEST_COUNT.labels(request.method, endpoint, response.status_code).inc()
        return response

    @app.get("/metrics")
    def metrics():
        registry = REGISTRY
        if os.getenv("PROMETHEUS_MULTIPROC_DIR"):
            # Under Gunicorn: combine the metrics written by every worker process.
            registry = CollectorRegistry()
            multiprocess.MultiProcessCollector(registry)
        return Response(generate_latest(registry), mimetype=CONTENT_TYPE_LATEST)
