"""
config.py
---------
Centralized configuration for the TechLab Performance Evaluator & Attendance
System. Reads settings from environment variables (via a .env file in
development) so the same codebase can run against SQLite locally and
PostgreSQL in production without code changes.
"""

import os
from datetime import timedelta
from dotenv import load_dotenv

# Load variables from a .env file if present (no-op in production where
# real environment variables are injected by the host/container).
load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    """Base configuration shared by every environment."""

    # --- Core Flask ---
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")
    JSON_SORT_KEYS = False

    # --- Database ---
    # Falls back to a local SQLite file if DATABASE_URL isn't set, so the
    # project runs out-of-the-box for demos/grading without Postgres.
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{os.path.join(BASE_DIR, 'techlab.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Connection pooling. SQLite ignores pool args gracefully; these take
    # effect when DATABASE_URL points at PostgreSQL.
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_size": int(os.environ.get("DB_POOL_SIZE", 10)),
        "max_overflow": int(os.environ.get("DB_MAX_OVERFLOW", 20)),
        "pool_timeout": int(os.environ.get("DB_POOL_TIMEOUT", 30)),
        "pool_recycle": int(os.environ.get("DB_POOL_RECYCLE", 1800)),
        "pool_pre_ping": True,  # verifies connections before use (avoids stale-connection errors)
    }

    # --- Business rules ---
    MIN_RATING = 1
    MAX_RATING = 5
    EXCELLENT_THRESHOLD = 4.5   # >= this -> green conditional formatting
    NEEDS_IMPROVEMENT_THRESHOLD = 3.0  # < this -> red conditional formatting

    # --- Reports ---
    REPORT_BRAND_COLOR = "1F4E79"  # Deep Navy (no leading '#', openpyxl hex format)
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)


class DevelopmentConfig(Config):
    DEBUG = True
    SQLALCHEMY_ECHO = False


class ProductionConfig(Config):
    DEBUG = False
    # In production, refuse to silently fall back to the default secret key.
    SECRET_KEY = os.environ.get("SECRET_KEY")


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}


def get_config():
    """Return the config class matching FLASK_ENV (defaults to development)."""
    env = os.environ.get("FLASK_ENV", "development")
    return config_by_name.get(env, DevelopmentConfig)
