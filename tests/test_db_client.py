from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import _test_helpers  # noqa: F401
import db_client


class TestDBClient(unittest.TestCase):
    def test_parse_received_at_rfc2822_with_comment(self) -> None:
        dt = db_client._parse_received_at("Fri, 11 Sep 2026 10:00:00 +0000 (UTC)")
        self.assertEqual(dt.year, 2026)
        self.assertEqual(dt.month, 9)
        self.assertIsNotNone(dt.tzinfo)

    def test_parse_received_at_invalid_falls_back_to_utc_now(self) -> None:
        dt = db_client._parse_received_at("not-a-date")
        self.assertEqual(dt.tzinfo, timezone.utc)
        self.assertIsInstance(dt, datetime)

    def test_dsn_prefers_database_url(self) -> None:
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@host:5432/db"}, clear=True):
            self.assertEqual(db_client._dsn(), "postgresql://u:p@host:5432/db")

    def test_dsn_raises_when_unconfigured(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                db_client._dsn()

    def test_insert_email_reports_inserted_vs_duplicate(self) -> None:
        conn = MagicMock()
        cur = MagicMock()
        conn.cursor.return_value.__enter__.return_value = cur

        with patch("db_client.get_connection") as get_conn:
            get_conn.return_value.__enter__.return_value = conn

            cur.rowcount = 1
            self.assertTrue(
                db_client.insert_email("id1", "a@b.com", "Sub", "Body", "", "Deal Sourcing", {})
            )

            cur.rowcount = 0
            self.assertFalse(
                db_client.insert_email("id1", "a@b.com", "Sub", "Body", "", "Deal Sourcing", {})
            )


if __name__ == "__main__":
    unittest.main()
