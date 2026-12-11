"""Database setup. SQLite locally and in tests, PostgreSQL in Docker Compose and Kubernetes."""

import logging
import time
from datetime import UTC, datetime

from flask import Flask
from sqlalchemy import Boolean, DateTime, Integer, String, create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    done: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "done": self.done,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


log = logging.getLogger(__name__)


def init_db(app: Flask, database_url: str, attempts: int = 30, delay: float = 2.0) -> None:
    engine = create_engine(database_url, pool_pre_ping=True)
    # The database may start after the app (Compose, Kubernetes), so retry for a while.
    for attempt in range(1, attempts + 1):
        try:
            Base.metadata.create_all(engine)
            break
        except OperationalError:
            if attempt == attempts:
                raise
            log.warning("Database not ready (attempt %d/%d), retrying", attempt, attempts)
            time.sleep(delay)
    # Gunicorn forks workers after this (--preload): drop pooled connections so each
    # worker opens its own instead of sharing a socket with its parent.
    engine.dispose()
    app.extensions["db_engine"] = engine
    app.extensions["db_session"] = sessionmaker(bind=engine, expire_on_commit=False)


def db_is_healthy(app: Flask) -> bool:
    """Used by the readiness probe: can we actually talk to the database?"""
    try:
        with app.extensions["db_engine"].connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001 - any DB error means "not ready"
        return False
