"""
WSGI entry point for production servers (Gunicorn, uWSGI).

Gunicorn start command:
    gunicorn wsgi:app

Local dev (use app.py directly instead):
    python app.py
"""
from app import create_app, init_db

app = create_app()
init_db(app)
