from __future__ import annotations

import base64
import os
import unittest
from unittest.mock import MagicMock

import _test_helpers  # noqa: F401
import gmail_ingestion


def _b64(text: str | bytes) -> str:
    raw = text.encode("utf-8") if isinstance(text, str) else text
    return base64.urlsafe_b64encode(raw).decode("ascii")


class TestGmailIngestion(unittest.TestCase):
    def test_extract_plain_text_prefers_plain_over_html(self) -> None:
        payload = {
            "mimeType": "multipart/alternative",
            "parts": [
                {"mimeType": "text/plain", "body": {"data": _b64("Plain body")}},
                {"mimeType": "text/html", "body": {"data": _b64("<p>HTML body</p>")}},
            ],
        }
        self.assertEqual(gmail_ingestion._extract_plain_text(payload), "Plain body")

    def test_extract_plain_text_strips_html_fallback(self) -> None:
        html = (
            "<html><head><style>.x{color:red;}</style></head>"
            "<body><script>alert(1)</script><p>Hello &amp; welcome</p>"
            "<div>Line 2</div></body></html>"
        )
        payload = {"mimeType": "text/html", "body": {"data": _b64(html)}}
        text = gmail_ingestion._extract_plain_text(payload)
        self.assertIn("Hello & welcome", text)
        self.assertIn("Line 2", text)
        self.assertNotIn("alert(1)", text)
        self.assertNotIn("color:red", text)

    def test_download_pdf_attachments_nested_and_sanitized(self) -> None:
        service = MagicMock()
        service.users().messages().attachments().get().execute.return_value = {
            "data": _b64(b"%PDF-1.4 fake")
        }
        payload = {
            "mimeType": "multipart/mixed",
            "parts": [
                {
                    "mimeType": "multipart/alternative",
                    "parts": [
                        {
                            "filename": "../nested/deck.pdf",
                            "mimeType": "application/octet-stream",
                            "body": {"attachmentId": "att-1"},
                        }
                    ],
                }
            ],
        }
        paths = gmail_ingestion._download_pdf_attachments(service, "gid-1", payload)
        try:
            self.assertEqual(len(paths), 1)
            self.assertTrue(os.path.exists(paths[0]))
            self.assertTrue(paths[0].endswith(".pdf"))
        finally:
            for path in paths:
                if os.path.exists(path):
                    os.unlink(path)

    def test_fetch_unread_emails_paginates_without_premature_labeling(self) -> None:
        service = MagicMock()
        list_call = service.users().messages().list
        list_call.return_value.execute.side_effect = [
            {"messages": [{"id": "g1"}], "nextPageToken": "tok2"},
            {"messages": [{"id": "g2"}]},
        ]
        service.users().messages().get.return_value.execute.side_effect = [
            {
                "payload": {
                    "mimeType": "text/plain",
                    "headers": [
                        {"name": "Message-ID", "value": "<m1@test>"},
                        {"name": "From", "value": "a@test.com"},
                        {"name": "Subject", "value": "S1"},
                        {"name": "Date", "value": "Fri, 11 Sep 2026 10:00:00 +0000"},
                    ],
                    "body": {"data": _b64("Body 1")},
                }
            },
            {
                "payload": {
                    "mimeType": "text/plain",
                    "headers": [
                        {"name": "Message-ID", "value": "<m2@test>"},
                        {"name": "From", "value": "b@test.com"},
                        {"name": "Subject", "value": "S2"},
                    ],
                    "body": {"data": _b64("Body 2")},
                }
            },
        ]

        emails = gmail_ingestion.fetch_unread_emails(service)
        self.assertEqual(len(emails), 2)
        self.assertEqual(emails[0]["message_id"], "<m1@test>")
        self.assertEqual(emails[1]["body"], "Body 2")
        service.users().messages().modify.assert_not_called()


if __name__ == "__main__":
    unittest.main()
