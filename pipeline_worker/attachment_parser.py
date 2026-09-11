"""
attachment_parser.py
────────────────────
Extracts raw text from PDF attachments using pdfplumber.
"""

from __future__ import annotations

import logging
import os

import pdfplumber

logger = logging.getLogger(__name__)


def extract_text_from_pdfs(pdf_paths: list[str]) -> str:
    """
    Open every PDF in *pdf_paths*, extract text page-by-page, and return
    a single concatenated string.  Temp files are deleted after reading.

    Returns an empty string if no paths are provided or all fail.
    """
    all_text: list[str] = []

    for path in pdf_paths:
        try:
            with pdfplumber.open(path) as pdf:
                for page_num, page in enumerate(pdf.pages, start=1):
                    page_text = page.extract_text()
                    if page_text:
                        all_text.append(page_text)
                    else:
                        logger.debug(
                            "No text on page %d of %s", page_num, path
                        )
            logger.info(
                "Extracted text from %s (%d pages).",
                os.path.basename(path),
                len(pdf.pages),
            )
        except Exception:
            logger.exception("Failed to parse PDF: %s", path)
        finally:
            # Clean up the temp file regardless of success/failure
            try:
                os.unlink(path)
            except OSError:
                pass

    return "\n\n".join(all_text)
