"""Entry point for a production server:  gunicorn wsgi:app"""

from app import app  # noqa: F401
