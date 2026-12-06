"""
main_worker.py
──────────────
Orchestrator for the email classification pipeline.

Flow per cycle:
  1. Fetch unread inbox messages not yet tagged with "Processed-AI".
  2. Skip any already-processed message_ids (idempotency via PostgreSQL).
  3. Extract text from PDF attachments.
  4. Send subject + body + attachment text to Groq LLM for classification.
  5. Write the classified record and JSONB metadata to PostgreSQL.
  6. Apply both "Processed-AI" and the predicted category label in Gmail.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time

from gmail_ingestion import (
    PROCESSING_LABEL,
    apply_label,
    fetch_unread_emails,
    get_gmail_service,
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
    """Execute one full cycle of fetch → classify → store → label."""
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
            _mark_processed(service, gmail_id)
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
            _finalize_gmail(service, gmail_id, category)
        else:
            logger.warning(
                "Skipping Gmail labeling for %s because DB insert did not persist.",
                msg_id,
            )

    logger.info("═══ Cycle complete: %d/%d processed ═══", processed, len(emails))


def _mark_processed(service, gmail_id: str) -> None:
    """Apply only the Processed-AI marker for already-stored emails."""
    try:
        apply_label(service, gmail_id, PROCESSING_LABEL)
    except Exception:
        logger.exception("Failed to apply %s label for %s", PROCESSING_LABEL, gmail_id)


def _finalize_gmail(service, gmail_id: str, category: str) -> None:
    """Apply both Processed-AI and the predicted category label."""
    try:
        apply_label(service, gmail_id, PROCESSING_LABEL)
        apply_label(service, gmail_id, category)
    except Exception:
        logger.exception("Gmail label update failed for %s", gmail_id)


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Syndicate Inbox OS pipeline worker")
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Run continuously on POLL_INTERVAL_MINUTES instead of exiting after one cycle.",
    )
    args = parser.parse_args()

    daemon_mode = args.loop or os.getenv("RUN_MODE", "once").lower() == "daemon"
    poll_minutes = max(1, int(os.getenv("POLL_INTERVAL_MINUTES", "5")))

    logger.info("Syndicate Inbox OS — Pipeline Worker started (daemon=%s)", daemon_mode)
    if not daemon_mode:
        run_pipeline()
        return

    while True:
        run_pipeline()
        logger.info("Sleeping %d minute(s) before next cycle…", poll_minutes)
        time.sleep(poll_minutes * 60)


if __name__ == "__main__":
    main()
