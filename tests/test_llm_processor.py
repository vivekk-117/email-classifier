from __future__ import annotations

import json
import unittest
from unittest.mock import MagicMock, patch

import _test_helpers  # noqa: F401
import llm_processor


class TestLLMProcessor(unittest.TestCase):
    def test_parse_llm_json_strips_markdown_fences(self) -> None:
        raw = '```json\n{"primary_category": "Deal Sourcing", "urgency": "High"}\n```'
        parsed = llm_processor._parse_llm_json(raw)
        self.assertEqual(parsed["primary_category"], "Deal Sourcing")
        self.assertEqual(parsed["urgency"], "High")

    def test_parse_llm_json_extracts_embedded_object(self) -> None:
        raw = 'Here is the classification:\n{"primary_category": "Scheduling"}\nThanks!'
        parsed = llm_processor._parse_llm_json(raw)
        self.assertEqual(parsed["primary_category"], "Scheduling")

    def test_validate_result_enforces_defaults_and_lists(self) -> None:
        validated = llm_processor._validate_result(
            {
                "primary_category": "InvalidCategory",
                "intent": 123,
                "urgency": "Critical",
                "action_required": 1,
                "dollar_amounts": "$250K",
                "entities": None,
            }
        )
        self.assertEqual(validated["primary_category"], "Others")
        self.assertEqual(validated["metadata"]["urgency"], "Low")
        self.assertTrue(validated["metadata"]["action_required"])
        self.assertEqual(validated["metadata"]["intent"], "123")
        self.assertEqual(validated["metadata"]["dollar_amounts"], ["$250K"])
        self.assertEqual(validated["metadata"]["entities"], [])

    def test_build_user_prompt_truncates_long_attachment(self) -> None:
        long_pdf = "x" * (llm_processor.MAX_ATTACHMENT_CHARS + 500)
        prompt = llm_processor._build_user_prompt("Subj", "Body", long_pdf)
        self.assertIn("--- Attached Document Text ---", prompt)
        extracted = prompt.split("--- Attached Document Text ---\n", 1)[1]
        self.assertEqual(len(extracted), llm_processor.MAX_ATTACHMENT_CHARS)

    def test_classify_email_missing_api_key_returns_default(self) -> None:
        with patch.object(llm_processor, "GROQ_API_KEY", ""):
            res = llm_processor.classify_email("Hello", "Body")
        self.assertEqual(res["primary_category"], "Others")
        self.assertFalse(res["metadata"]["action_required"])

    def test_classify_email_success(self) -> None:
        fake_resp = MagicMock()
        fake_resp.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "primary_category": "LP & Syndication",
                                "intent": "LP requesting wire instructions.",
                                "urgency": "High",
                                "action_required": True,
                                "dollar_amounts": ["$100K"],
                                "entities": ["Apex Capital"],
                            }
                        )
                    }
                }
            ]
        }
        with (
            patch.object(llm_processor, "GROQ_API_KEY", "gsk_test_key"),
            patch("llm_processor.requests.post", return_value=fake_resp) as post_mock,
        ):
            res = llm_processor.classify_email("Wire info", "Please send wire details")

        post_mock.assert_called_once()
        self.assertEqual(res["primary_category"], "LP & Syndication")
        self.assertEqual(res["metadata"]["urgency"], "High")
        self.assertEqual(res["metadata"]["dollar_amounts"], ["$100K"])
        self.assertEqual(res["metadata"]["entities"], ["Apex Capital"])


if __name__ == "__main__":
    unittest.main()
