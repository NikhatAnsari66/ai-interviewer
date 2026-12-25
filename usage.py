"""Simple usage-limit helpers for interview abuse prevention."""

import os
from datetime import date

import streamlit as st

from database import connect, execute, fetchone
from billing import get_plan_limit


def initialize_usage_table():
    """Create the usage table if it does not exist."""
    if os.getenv("DATABASE_URL", "").startswith(("postgres://", "postgresql://")):
        ddl = """
            CREATE TABLE IF NOT EXISTS usage_counts (
                identity TEXT PRIMARY KEY,
                usage_date TEXT NOT NULL,
                interview_count INTEGER NOT NULL DEFAULT 0
            )
        """
    else:
        ddl = """
            CREATE TABLE IF NOT EXISTS usage_counts (
                identity TEXT PRIMARY KEY,
                usage_date TEXT NOT NULL,
                interview_count INTEGER NOT NULL DEFAULT 0
            )
        """
    with connect() as connection:
        execute(connection, ddl, commit=True)


def client_identity(email=None):
    """Use the account email when available, otherwise a stable browser-session key."""
    if email:
        return f"account:{email.strip().lower()}"
    if "usage_identity" not in st.session_state:
        import secrets

        st.session_state.usage_identity = secrets.token_hex(16)
    return f"guest:{st.session_state.usage_identity}"


def get_daily_limit(email=None):
    """Return the configured daily interview limit for the user's plan."""
    return get_plan_limit(email)


def can_start_interview(email=None):
    """Check whether the current identity may start another interview today."""
    initialize_usage_table()
    identity = client_identity(email)
    today = date.today().isoformat()
    with connect() as connection:
        row = fetchone(connection, "SELECT usage_date, interview_count FROM usage_counts WHERE identity = ?", (identity,))
        if row is None or row[0] != today:
            if os.getenv("DATABASE_URL", "").startswith(("postgres://", "postgresql://")):
                execute(
                    connection,
                    "INSERT INTO usage_counts (identity, usage_date, interview_count) VALUES (?, ?, 0) ON CONFLICT (identity) DO UPDATE SET usage_date = EXCLUDED.usage_date, interview_count = 0",
                    (identity, today),
                    commit=True,
                )
            else:
                execute(
                    connection,
                    "INSERT INTO usage_counts (identity, usage_date, interview_count) VALUES (?, ?, 0) ON CONFLICT(identity) DO UPDATE SET usage_date = excluded.usage_date, interview_count = 0",
                    (identity, today),
                    commit=True,
                )
            count = 0
        else:
            count = int(row[1])
    limit = get_daily_limit(email)
    return count < limit, count, limit


def record_interview(email=None):
    """Increment the daily interview count for the current identity."""
    initialize_usage_table()
    identity = client_identity(email)
    today = date.today().isoformat()
    with connect() as connection:
        row = fetchone(connection, "SELECT usage_date, interview_count FROM usage_counts WHERE identity = ?", (identity,))
        if row is None or row[0] != today:
            if os.getenv("DATABASE_URL", "").startswith(("postgres://", "postgresql://")):
                execute(
                    connection,
                    "INSERT INTO usage_counts (identity, usage_date, interview_count) VALUES (?, ?, 1) ON CONFLICT (identity) DO UPDATE SET usage_date = EXCLUDED.usage_date, interview_count = 1",
                    (identity, today),
                    commit=True,
                )
            else:
                execute(
                    connection,
                    "INSERT INTO usage_counts (identity, usage_date, interview_count) VALUES (?, ?, 1) ON CONFLICT(identity) DO UPDATE SET usage_date = excluded.usage_date, interview_count = 1",
                    (identity, today),
                    commit=True,
                )
        else:
            execute(
                connection,
                "UPDATE usage_counts SET usage_date = ?, interview_count = ? WHERE identity = ?",
                (today, int(row[1]) + 1, identity),
                commit=True,
            )
