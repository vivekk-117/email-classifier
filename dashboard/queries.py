"""
queries.py
──────────
SQL queries and data-fetching functions for the Streamlit dashboard.
All functions return pandas DataFrames ready for display.

Connects via DATABASE_URL (Supabase) or falls back to individual
DB_HOST/DB_USER/DB_PASS/DB_NAME env vars for local development.
"""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from typing import Generator

import pandas as pd
import psycopg2
import psycopg2.extras
import streamlit as st

psycopg2.extras.register_uuid()


def _get_setting(key: str, default: str = "") -> str:
    """Read configuration from environment variables or Streamlit secrets."""
    val = os.getenv(key)
    if val:
        return val
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return default


def _dsn() -> str:
    """Return a connection string, preferring DATABASE_URL if set."""
    url = _get_setting("DATABASE_URL")
    if url:
        return url

    host = _get_setting("DB_HOST", "db")
    port = _get_setting("DB_PORT", "5432")
    dbname = _get_setting("DB_NAME", "inbox_os")
    user = _get_setting("DB_USER")
    password = _get_setting("DB_PASS")
    if not user or not password:
        raise RuntimeError(
            "Database credentials not configured. Set DATABASE_URL or DB_USER/DB_PASS."
        )

    return f"host={host} port={port} dbname={dbname} user={user} password={password}"


@contextmanager
def _conn() -> Generator[psycopg2.extensions.connection, None, None]:
    conn = psycopg2.connect(_dsn())
    try:
        yield conn
    finally:
        conn.close()


def _query_df(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Execute *sql* and return a DataFrame."""
    with _conn() as conn:
        return pd.read_sql_query(sql, conn, params=params)


# ── Overview / aggregate metrics ──────────────────────────────────────────────

@st.cache_data(ttl=60)
def get_total_email_count() -> int:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM emails")
            return cur.fetchone()[0]


@st.cache_data(ttl=60)
def get_category_counts() -> pd.DataFrame:
    """Number of emails per primary_category."""
    sql = """
        SELECT primary_category AS category,
               COUNT(*)         AS count
          FROM emails
         GROUP BY primary_category
         ORDER BY count DESC
    """
    return _query_df(sql)


@st.cache_data(ttl=60)
def get_urgency_distribution() -> pd.DataFrame:
    """Urgency breakdown (High / Medium / Low)."""
    sql = """
        SELECT metadata->>'urgency' AS urgency,
               COUNT(*)             AS count
          FROM emails
         WHERE metadata->>'urgency' IS NOT NULL
         GROUP BY urgency
         ORDER BY CASE metadata->>'urgency'
             WHEN 'High' THEN 1
             WHEN 'Medium' THEN 2
             WHEN 'Low' THEN 3
             ELSE 4
         END
    """
    return _query_df(sql)


@st.cache_data(ttl=60)
def get_daily_volume() -> pd.DataFrame:
    """Emails received per day (last 30 days)."""
    sql = """
        SELECT DATE(received_at) AS day,
               COUNT(*)          AS count
          FROM emails
         WHERE received_at >= NOW() - INTERVAL '30 days'
         GROUP BY day
         ORDER BY day
    """
    return _query_df(sql)


@st.cache_data(ttl=60)
def get_action_required_count() -> int:
    with _conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM emails "
                "WHERE (metadata->>'action_required')::boolean = true"
            )
            return cur.fetchone()[0]


# ── Category-specific queries ────────────────────────────────────────────────

@st.cache_data(ttl=60)
def get_emails_by_category(category: str) -> pd.DataFrame:
    """Return all emails for a given category with JSONB fields unpacked."""
    sql = """
        SELECT id,
               sender,
               subject,
               body_preview,
               received_at,
               metadata->>'intent'          AS intent,
               metadata->>'urgency'         AS urgency,
               (metadata->>'action_required')::boolean AS action_required,
               metadata->'dollar_amounts'   AS dollar_amounts,
               metadata->'entities'         AS entities,
               status
          FROM emails
         WHERE primary_category = %s
         ORDER BY received_at DESC
    """
    df = _query_df(sql, (category,))
    # Parse JSONB list columns from strings to Python lists
    for col in ("dollar_amounts", "entities"):
        if col in df.columns:
            df[col] = df[col].apply(
                lambda v: json.loads(v) if isinstance(v, str) else (v or [])
            )
    return df


# ── Urgent action queue ──────────────────────────────────────────────────────

@st.cache_data(ttl=60)
def get_urgent_actions() -> pd.DataFrame:
    """
    Emails where action_required is true OR urgency is 'High'.
    """
    sql = """
        SELECT id,
               sender,
               subject,
               body_preview,
               primary_category            AS category,
               received_at,
               metadata->>'intent'          AS intent,
               metadata->>'urgency'         AS urgency,
               (metadata->>'action_required')::boolean AS action_required,
               metadata->'dollar_amounts'   AS dollar_amounts,
               metadata->'entities'         AS entities,
               status
          FROM emails
         WHERE (metadata->>'action_required')::boolean = true
            OR metadata->>'urgency' = 'High'
         ORDER BY received_at DESC
    """
    df = _query_df(sql)
    for col in ("dollar_amounts", "entities"):
        if col in df.columns:
            df[col] = df[col].apply(
                lambda v: json.loads(v) if isinstance(v, str) else (v or [])
            )
    return df
