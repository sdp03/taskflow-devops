"""TaskFlow - a small task-tracking API used to demonstrate a full DevOps workflow."""

import logging
import sys

from flask import Flask

from .config import Config
from .db import init_db
from .metrics import register_metrics
from .routes import bp

__version__ = "1.0.0"


def configure_logging(level: str) -> None:
    """Log in a single-line, key=value format that log collectors can parse easily."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            'time="%(asctime)s" level=%(levelname)s logger=%(name)s msg="%(message)s"'
        )
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())


def create_app(config: Config | None = None) -> Flask:
    """Application factory: builds a configured Flask app."""
    config = config or Config.from_env()
    configure_logging(config.log_level)

    app = Flask(__name__)
    app.config["TASKFLOW"] = config
    app.config["VERSION"] = __version__

    init_db(app, config.database_url)
    register_metrics(app)
    app.register_blueprint(bp)

    logging.getLogger(__name__).info(
        "TaskFlow %s started (env=%s)", __version__, config.environment
    )
    return app
