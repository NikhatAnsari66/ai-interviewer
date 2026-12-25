"""Small database layer supporting SQLite locally and PostgreSQL in production."""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DATABASE_URL = os.getenv("DATABASE_URL", "")
USE_POSTGRES = DATABASE_URL.startswith("postgres://") or DATABASE_URL.startswith("postgresql://")
SQLITE_PATH = Path(__file__).with_name("users.db")


@contextmanager
def connect():
    """Open the configured database and close it cleanly."""
    if USE_POSTGRES:
        import psycopg

        connection = psycopg.connect(DATABASE_URL)
        try:
            yield connection
        finally:
            connection.close()
    else:
        connection = sqlite3.connect(SQLITE_PATH)
        try:
            yield connection
        finally:
            connection.close()


def placeholder(sql):
    """Translate SQLite-style question-mark placeholders for PostgreSQL."""
    if not USE_POSTGRES:
        return sql
    return sql.replace("?", "%s")


def execute(connection, sql, parameters=(), commit=False):
    """Execute a portable SQL statement."""
    cursor = connection.cursor()
    cursor.execute(placeholder(sql), parameters)
    if commit:
        connection.commit()
    return cursor


def fetchone(connection, sql, parameters=()):
    """Fetch one row from a portable SQL query."""
    return execute(connection, sql, parameters).fetchone()


def fetchall(connection, sql, parameters=()):
    """Fetch all rows from a portable SQL query."""
    return execute(connection, sql, parameters).fetchall()
