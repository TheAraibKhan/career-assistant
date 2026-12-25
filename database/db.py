"""Database connection and initialization."""
import os
import sqlite3
from flask import g
from config import DATABASE_PATH

DATABASE = DATABASE_PATH


def get_db():
    """Get per-request SQLite database connection."""
    db = getattr(g, '_database', None)
    if db is None:
        db_path = os.environ.get('DATABASE_PATH', DATABASE)
        db = g._database = sqlite3.connect(db_path)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('PRAGMA busy_timeout=10000')
        db.execute('PRAGMA foreign_keys=ON')
    return db


def init_db():
    """Ensure database directory exists and SQLite file is reachable."""
    db_path = os.environ.get('DATABASE_PATH', DATABASE)
    db_dir = os.path.dirname(os.path.abspath(db_path))
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir, exist_ok=True)

    with sqlite3.connect(db_path) as db:
        db.row_factory = sqlite3.Row


def close_db(e=None):
    """Close database connection on request teardown."""
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()
        g._database = None
