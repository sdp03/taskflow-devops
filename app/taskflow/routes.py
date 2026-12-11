"""HTTP routes: a small UI, a REST API for tasks, and health endpoints for Kubernetes."""

import os
import socket

from flask import Blueprint, current_app, jsonify, render_template, request
from sqlalchemy import select

from .db import Task, db_is_healthy
from .metrics import TASKS_CREATED

bp = Blueprint("taskflow", __name__)


def _session():
    return current_app.extensions["db_session"]()


@bp.get("/")
def index():
    return render_template(
        "index.html",
        version=current_app.config["VERSION"],
        hostname=socket.gethostname(),
        environment=current_app.config["TASKFLOW"].environment,
    )


# ---- Health endpoints -------------------------------------------------------
# /healthz  = liveness:  "is the process alive?"   (restart the pod if not)
# /readyz   = readiness: "can it serve traffic?"   (remove from load balancer if not)


@bp.get("/healthz")
def healthz():
    return jsonify(status="ok")


@bp.get("/readyz")
def readyz():
    if db_is_healthy(current_app):
        return jsonify(status="ready")
    return jsonify(status="database unavailable"), 503


@bp.get("/version")
def version():
    return jsonify(
        version=current_app.config["VERSION"],
        git_sha=os.getenv("GIT_SHA", "unknown"),
        environment=current_app.config["TASKFLOW"].environment,
        hostname=socket.gethostname(),
    )


# ---- Task API ----------------------------------------------------------------


@bp.get("/api/tasks")
def list_tasks():
    with _session() as s:
        tasks = s.scalars(select(Task).order_by(Task.id)).all()
        return jsonify([t.to_dict() for t in tasks])


@bp.post("/api/tasks")
def create_task():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()
    if not title:
        return jsonify(error="title is required"), 400
    if len(title) > 200:
        return jsonify(error="title must be 200 characters or fewer"), 400
    with _session() as s:
        task = Task(title=title)
        s.add(task)
        s.commit()
        TASKS_CREATED.inc()
        return jsonify(task.to_dict()), 201


@bp.get("/api/tasks/<int:task_id>")
def get_task(task_id: int):
    with _session() as s:
        task = s.get(Task, task_id)
        if task is None:
            return jsonify(error="task not found"), 404
        return jsonify(task.to_dict())


@bp.patch("/api/tasks/<int:task_id>")
def update_task(task_id: int):
    data = request.get_json(silent=True) or {}
    with _session() as s:
        task = s.get(Task, task_id)
        if task is None:
            return jsonify(error="task not found"), 404
        if "title" in data:
            title = str(data["title"]).strip()
            if not title:
                return jsonify(error="title cannot be empty"), 400
            task.title = title[:200]
        if "done" in data:
            task.done = bool(data["done"])
        s.commit()
        return jsonify(task.to_dict())


@bp.delete("/api/tasks/<int:task_id>")
def delete_task(task_id: int):
    with _session() as s:
        task = s.get(Task, task_id)
        if task is None:
            return jsonify(error="task not found"), 404
        s.delete(task)
        s.commit()
        return "", 204
