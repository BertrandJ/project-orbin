import os
from datetime import timedelta
from dotenv import load_dotenv

# Load .env file (ignored by git) — values already in the environment take priority
load_dotenv()

basedir = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'cpq-dev-secret-key-change-in-production-2024')

    # Use DATABASE_URL in production (Render provides PostgreSQL URL automatically).
    # Fall back to local SQLite for development.
    _db_url = os.environ.get('DATABASE_URL', f'sqlite:///{os.path.join(basedir, "cpq.db")}')
    # SQLAlchemy requires "postgresql://" but some providers supply "postgres://"
    if _db_url.startswith('postgres://'):
        _db_url = _db_url.replace('postgres://', 'postgresql://', 1)
    SQLALCHEMY_DATABASE_URI = _db_url

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
