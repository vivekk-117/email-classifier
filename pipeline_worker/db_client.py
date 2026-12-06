"""
db_client.py
────────────
PostgreSQL client for inserting classified email records using psycopg2.
"""

from __future__ import annotations

import json
import logging
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Generator

import psycopg2
import psycopg2.extras

logger = logging.getLogger(__name__)

# Register the UUID adapter so psycopg2 handles UUIDs transparently
psycopg2.extras.register_uuid()


def _dsn() -> str:
    """Build a PostgreSQL connection string from environment variables."""
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return database_url

    host = os.getenv("DB_HOST", "db")
    port = os.getenv("DB_PORT", "5432")
    dbname = os.getenv("DB_NAME", "inbox_os")
    user = os.getenv("DB_USER", "")
    password = os.getenv("DB_PASS", "")
    if not user or not password:
        raise RuntimeError(
            "Database credentials not configured. Set DATABASE_URL or DB_USER/DB_PASS."
        )

    return f"host={host} port={port} dbname={dbname} user={user} password={password}"


def _parse_received_at(value: str | datetime) -> datetime:
    """Parse an RFC-2822 email date string into a timezone-aware UTC datetime."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)

    if isinstance(value, str) and value.strip():
        try:
            dt = parsedate_to_datetime(value)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            pass

    return datetime.now(timezone.utc)


@contextmanager
def get_connection() -> Generator[psycopg2.extensions.connection, None, None]:
    """Yield a psycopg2 connection, committing on clean exit."""
    conn = psycopg2.connect(_dsn())
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def insert_email(
    message_id: str,
    sender: str,
    subject: str,
    body_preview: str,
    received_at: str | datetime,
    primary_category: str,
    metadata: dict[str, Any],
) -> bool:
    """
    Insert a single classified email into the `emails` table.

    Uses ON CONFLICT to silently skip duplicates (same message_id).
    Returns True if the row was inserted, False if it was a duplicate.
    """
    sql = """
        INSERT INTO emails (
            message_id, sender, subject, body_preview,
            received_at, primary_category, metadata, status
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, 'processed')
        ON CONFLICT (message_id) DO NOTHING
    """

    # Truncate the body preview to a sensible length
    preview = (body_preview or "")[:2000]
    parsed_received_at = _parse_received_at(received_at)

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    sql,
                    (
                        message_id,
                        sender,
                        subject,
                        preview,
                        parsed_received_at,
                        primary_category,
                        json.dumps(metadata),
                    ),
                )
                inserted = cur.rowcount > 0
                if inserted:
                    logger.info("Inserted email: %s — %s", sender, subject)
                else:
                    logger.info("Duplicate skipped: %s", message_id)
                return inserted
    except Exception:
        logger.exception("DB insert failed for message_id=%s", message_id)
        return False


def message_exists(message_id: str) -> bool:
    """Check whether a message_id already exists in the database."""
    sql = "SELECT 1 FROM emails WHERE message_id = %s LIMIT 1"
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (message_id,))
                return cur.fetchone() is not None
    except Exception:
        logger.exception("DB lookup failed for message_id=%s", message_id)
        return False
