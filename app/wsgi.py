"""Entry point used by Gunicorn: `gunicorn wsgi:app`."""

from taskflow import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False)  # noqa: S104 - container needs 0.0.0.0
