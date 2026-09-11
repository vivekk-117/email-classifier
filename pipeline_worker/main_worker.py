"""
main_worker.py
──────────────
Orchestrator for the email classification pipeline.

Flow per cycle:
  1. Fetch unread Gmail messages (apply "Processing-AI" label).
  2. Skip any already-processed message_ids (idempotency).
  3. Extract text from PDF attachments.
  4. Send body + attachment text to the LLM for classification.
  5. Write the result to PostgreSQL.
  6. Remove "Processing-AI" label, apply the category label, mark as read.
"""

from __future__ import annotations

import logging
import sys

from gmail_ingestion import (
    apply_label,
    fetch_unread_emails,
    get_gmail_service,
    mark_as_read,
    remove_label,
    PROCESSING_LABEL,
)
from attachment_parser import extract_text_from_pdfs
from llm_processor import classify_email
from db_client import insert_email, message_exists

# ── Logging ───────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    stream=sys.stdout,
)
logger = logging.getLogger("worker")


# ── Pipeline ──────────────────────────────────────────────────────────────────

def run_pipeline() -> None:
    """Execute one full cycle of fetch → classify → store → relabel."""
    logger.info("═══ Pipeline cycle starting ═══")

    try:
        service = get_gmail_service()
    except Exception:
        logger.exception("Gmail authentication failed. Skipping cycle.")
        return

    try:
        emails = fetch_unread_emails(service)
    except Exception:
        logger.exception("Failed to fetch emails. Skipping cycle.")
        return

    if not emails:
        logger.info("No new emails to process.")
        return

    processed = 0
    for email in emails:
        gmail_id = email["gmail_id"]
        msg_id = email["message_id"]
        subject = email["subject"]
        sender = email["sender"]
        body = email["body"]
        date = email["date"]
        pdf_paths = email["attachments"]

        logger.info("Processing: [%s] %s", sender, subject)

        # ── Idempotency check ─────────────────────────────────
        if message_exists(msg_id):
            logger.info("Already in DB, skipping: %s", msg_id)
            _finalize_gmail(service, gmail_id, "Low Priority")
            continue

        # ── Attachment text ───────────────────────────────────
        attachment_text = ""
        if pdf_paths:
            attachment_text = extract_text_from_pdfs(pdf_paths)

        # ── LLM classification ────────────────────────────────
        try:
            result = classify_email(subject, body, attachment_text)
        except Exception:
            logger.exception("LLM classification failed for %s", msg_id)
            result = {
                "primary_category": "Others",
                "metadata": {
                    "intent": "",
                    "urgency": "Low",
                    "action_required": False,
                    "dollar_amounts": [],
                    "entities": [],
                },
            }

        category = result["primary_category"]
        metadata = result["metadata"]

        # ── Write to database ─────────────────────────────────
        inserted = insert_email(
            message_id=msg_id,
            sender=sender,
            subject=subject,
            body_preview=body,
            received_at=date,
            primary_category=category,
            metadata=metadata,
        )

        if inserted:
            processed += 1

        # ── Gmail housekeeping ────────────────────────────────
        _finalize_gmail(service, gmail_id, category)

    logger.info("═══ Cycle complete: %d/%d processed ═══", processed, len(emails))


def _finalize_gmail(service, gmail_id: str, category: str) -> None:
    """Apply the category label. Keep Processing-AI as a 'processed' marker."""
    try:
        apply_label(service, gmail_id, category)
    except Exception:
        logger.exception("Gmail label update failed for %s", gmail_id)


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    logger.info("Syndicate Inbox OS — Pipeline Worker started")
    run_pipeline()


if __name__ == "__main__":
    main()
