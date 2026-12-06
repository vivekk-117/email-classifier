from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import _test_helpers  # noqa: F401
import attachment_parser


class TestAttachmentParser(unittest.TestCase):
    def test_extract_text_from_pdfs_reads_pages_and_cleans_up(self) -> None:
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
        tmp.close()

        page1 = MagicMock()
        page1.extract_text.return_value = "Page 1 Pitch"
        page2 = MagicMock()
        page2.extract_text.return_value = None
        pdf_ctx = MagicMock()
        pdf_ctx.__enter__.return_value = MagicMock(pages=[page1, page2])

        with patch("attachment_parser.pdfplumber.open", return_value=pdf_ctx):
            text = attachment_parser.extract_text_from_pdfs([tmp.name])

        self.assertEqual(text, "Page 1 Pitch")
        self.assertFalse(os.path.exists(tmp.name))


if __name__ == "__main__":
    unittest.main()
