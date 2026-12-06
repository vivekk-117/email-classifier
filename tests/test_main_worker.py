from __future__ import annotations

import unittest
from unittest.mock import MagicMock, call, patch

import _test_helpers  # noqa: F401
import main_worker


class TestMainWorker(unittest.TestCase):
    def test_run_pipeline_processes_new_email_and_skips_duplicate(self) -> None:
        service = MagicMock()
        emails = [
            {
                "gmail_id": "g1",
                "message_id": "<dup@test>",
                "sender": "dup@test.com",
                "subject": "Duplicate",
                "date": "",
                "body": "Already seen",
                "attachments": [],
            },
            {
                "gmail_id": "g2",
                "message_id": "<new@test>",
                "sender": "founder@startup.ai",
                "subject": "Seed Deck",
                "date": "Fri, 11 Sep 2026 10:00:00 +0000",
                "body": "Raising $1M",
                "attachments": ["/tmp/deck.pdf"],
            },
        ]

        with (
            patch("main_worker.get_gmail_service", return_value=service),
            patch("main_worker.fetch_unread_emails", return_value=emails),
            patch("main_worker.message_exists", side_effect=[True, False]),
            patch("main_worker.extract_text_from_pdfs", return_value="Deck text"),
            patch(
                "main_worker.classify_email",
                return_value={
                    "primary_category": "Deal Sourcing",
                    "metadata": {"urgency": "High", "action_required": True},
                },
            ),
            patch("main_worker.insert_email", return_value=True) as insert_mock,
            patch("main_worker.apply_label") as label_mock,
        ):
            main_worker.run_pipeline()

        insert_mock.assert_called_once()
        self.assertEqual(
            label_mock.call_args_list,
            [
                call(service, "g1", "Processed-AI"),
                call(service, "g2", "Processed-AI"),
                call(service, "g2", "Deal Sourcing"),
            ],
        )

    def test_run_pipeline_skips_labeling_if_db_insert_fails(self) -> None:
        service = MagicMock()
        emails = [
            {
                "gmail_id": "g3",
                "message_id": "<fail@test>",
                "sender": "lp@fund.com",
                "subject": "Wire check",
                "date": "",
                "body": "Body",
                "attachments": [],
            }
        ]

        with (
            patch("main_worker.get_gmail_service", return_value=service),
            patch("main_worker.fetch_unread_emails", return_value=emails),
            patch("main_worker.message_exists", return_value=False),
            patch(
                "main_worker.classify_email",
                return_value={"primary_category": "LP & Syndication", "metadata": {}},
            ),
            patch("main_worker.insert_email", return_value=False),
            patch("main_worker.apply_label") as label_mock,
        ):
            main_worker.run_pipeline()

        label_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
