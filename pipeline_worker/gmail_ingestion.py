"""
gmail_ingestion.py
──────────────────
Handles Gmail API authentication, message fetching, label management,
and PDF attachment downloading.
"""

from __future__ import annotations

import base64
import logging
import os
import tempfile
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build, Resource

logger = logging.getLogger(__name__)

# If modifying these scopes, delete the token file and re-authenticate.
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]

CREDENTIALS_PATH = os.getenv("GMAIL_CREDENTIALS_PATH", "credentials/credentials.json")
TOKEN_PATH = os.getenv("GMAIL_TOKEN_PATH", "credentials/token.json")

PROCESSING_LABEL = "Processed-AI"


# ── Authentication ────────────────────────────────────────────────────────────

def _load_token_from_env() -> None:
    """Check for GMAIL_TOKEN_JSON in env and write to TOKEN_PATH if present."""
    token_json = os.getenv("GMAIL_TOKEN_JSON")
    if token_json:
        os.makedirs(os.path.dirname(TOKEN_PATH) or ".", exist_ok=True)
        with open(TOKEN_PATH, "w") as f:
            f.write(token_json)


def _load_credentials_from_env() -> None:
    """Check for GMAIL_CREDENTIALS_JSON in env and write to CREDENTIALS_PATH if present."""
    creds_json = os.getenv("GMAIL_CREDENTIALS_JSON")
    if creds_json:
        os.makedirs(os.path.dirname(CREDENTIALS_PATH) or ".", exist_ok=True)
        with open(CREDENTIALS_PATH, "w") as f:
            f.write(creds_json)


def _authenticate() -> Credentials:
    """Return valid Gmail API credentials, refreshing or prompting as needed."""
    _load_token_from_env()
    _load_credentials_from_env()

    creds: Credentials | None = None

    if os.path.exists(TOKEN_PATH):
        creds = Credentials.from_authorized_user_file(TOKEN_PATH, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_PATH, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_PATH, "w") as token_file:
            token_file.write(creds.to_json())

    return creds


def get_gmail_service() -> Resource:
    """Build and return an authenticated Gmail API service."""
    creds = _authenticate()
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


# ── Label helpers ─────────────────────────────────────────────────────────────

def _get_or_create_label(service: Resource, label_name: str) -> str:
    """Return the label ID for *label_name*, creating it if it doesn't exist."""
    results = service.users().labels().list(userId="me").execute()
    for label in results.get("labels", []):
        if label["name"] == label_name:
            return label["id"]

    body = {
        "name": label_name,
        "labelListVisibility": "labelShow",
        "messageListVisibility": "show",
    }
    created = service.users().labels().create(userId="me", body=body).execute()
    logger.info("Created Gmail label: %s (id=%s)", label_name, created["id"])
    return created["id"]


def apply_label(service: Resource, message_id: str, label_name: str) -> None:
    """Apply *label_name* to a message."""
    label_id = _get_or_create_label(service, label_name)
    service.users().messages().modify(
        userId="me",
        id=message_id,
        body={"addLabelIds": [label_id]},
    ).execute()


def remove_label(service: Resource, message_id: str, label_name: str) -> None:
    """Remove *label_name* from a message (no-op if missing)."""
    label_id = _get_or_create_label(service, label_name)
    service.users().messages().modify(
        userId="me",
        id=message_id,
        body={"removeLabelIds": [label_id]},
    ).execute()


def mark_as_read(service: Resource, message_id: str) -> None:
    """Remove the UNREAD label from a message."""
    service.users().messages().modify(
        userId="me",
        id=message_id,
        body={"removeLabelIds": ["UNREAD"]},
    ).execute()


# ── Message fetching ──────────────────────────────────────────────────────────

def _decode_base64(data: str) -> str:
    """Decode a URL-safe base64-encoded string from the Gmail API."""
    return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")


def _extract_plain_text(payload: dict[str, Any]) -> str:
    """
    Walk the message payload tree and return the first text/plain part.
    If no text/plain is found, fall back to text/html and strip HTML tags
    using Python's built-in html.parser (no BeautifulSoup).
    """
    plain = _find_part_by_mime(payload, "text/plain")
    if plain:
        return plain

    # Fallback: extract HTML body and strip tags
    html_text = _find_part_by_mime(payload, "text/html")
    if html_text:
        return _strip_html_tags(html_text)

    return ""


def _find_part_by_mime(payload: dict[str, Any], target_mime: str) -> str:
    """Recursively find and decode the first part matching *target_mime*."""
    mime_type = payload.get("mimeType", "")

    if mime_type == target_mime:
        data = payload.get("body", {}).get("data", "")
        return _decode_base64(data) if data else ""

    for part in payload.get("parts", []):
        text = _find_part_by_mime(part, target_mime)
        if text:
            return text

    return ""


def _strip_html_tags(html: str) -> str:
    """
    Remove HTML tags and decode entities using Python's built-in parser.
    Returns clean readable text. No external dependencies.
    """
    import html as html_module
    from html.parser import HTMLParser

    class _TagStripper(HTMLParser):
        def __init__(self):
            super().__init__()
            self._pieces: list[str] = []
            self._skip = False

        def handle_starttag(self, tag, attrs):
            # Skip content inside style/script blocks
            if tag in ("style", "script"):
                self._skip = True

        def handle_endtag(self, tag):
            if tag in ("style", "script"):
                self._skip = False
            # Add line breaks for block-level elements
            if tag in ("p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6"):
                self._pieces.append("\n")

        def handle_data(self, data):
            if not self._skip:
                self._pieces.append(data)

    stripper = _TagStripper()
    try:
        stripper.feed(html)
    except Exception:
        # If parsing fails, do a crude regex strip
        import re
        return html_module.unescape(re.sub(r"<[^>]+>", " ", html))

    text = "".join(stripper._pieces)
    text = html_module.unescape(text)

    # Clean up excessive whitespace while preserving paragraph breaks
    import re
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_headers(headers: list[dict[str, str]]) -> dict[str, str]:
    """Pull common headers into a dict for convenience."""
    out: dict[str, str] = {}
    for h in headers:
        name = h.get("name", "").lower()
        if name in ("from", "subject", "date", "message-id"):
            out[name] = h.get("value", "")
    return out


def _is_pdf_part(part: dict[str, Any]) -> bool:
    """Return True if a MIME part represents a PDF attachment."""
    mime = part.get("mimeType", "").lower()
    filename = part.get("filename", "").lower()
    return mime == "application/pdf" or (
        mime == "application/octet-stream" and filename.endswith(".pdf")
    )


def _download_pdf_attachments(
    service: Resource, message_id: str, payload: dict[str, Any]
) -> list[str]:
    """
    Recursively walk MIME parts and download PDF attachments to temp files.
    """
    paths: list[str] = []

    def _walk(node: dict[str, Any]) -> None:
        filename = os.path.basename(node.get("filename", "") or "attachment.pdf")
        body = node.get("body", {})
        att_id = body.get("attachmentId")

        if att_id and _is_pdf_part(node):
            att = (
                service.users()
                .messages()
                .attachments()
                .get(userId="me", messageId=message_id, id=att_id)
                .execute()
            )
            data = base64.urlsafe_b64decode(att["data"])

            safe_prefix = "".join(
                c if c.isalnum() or c in ("-", "_", ".") else "_"
                for c in filename
            )[:40]
            tmp = tempfile.NamedTemporaryFile(
                delete=False, suffix=".pdf", prefix=f"{safe_prefix}_"
            )
            tmp.write(data)
            tmp.close()
            paths.append(tmp.name)
            logger.info("Downloaded attachment: %s → %s", filename, tmp.name)

        for child in node.get("parts", []):
            _walk(child)

    _walk(payload)
    return paths


# ── Public API ────────────────────────────────────────────────────────────────

def fetch_unread_emails(service: Resource) -> list[dict[str, Any]]:
    """
    Return a list of dicts for every unread inbox message not yet tagged
    with ``Processed-AI``:
        {
            "gmail_id":    str,
            "message_id":  str,   # RFC-822 Message-ID header
            "sender":      str,
            "subject":     str,
            "date":        str,
            "body":        str,   # plain-text body
            "attachments": [str], # temp file paths for PDFs
        }
    """
    messages_meta: list[dict[str, Any]] = []
    page_token: str | None = None

    while True:
        results = (
            service.users()
            .messages()
            .list(
                userId="me",
                q="is:unread label:inbox -label:Processed-AI",
                pageToken=page_token,
            )
            .execute()
        )
        messages_meta.extend(results.get("messages", []))
        page_token = results.get("nextPageToken")
        if not page_token:
            break

    if not messages_meta:
        logger.info("No unread messages found.")
        return []

    emails: list[dict[str, Any]] = []

    for meta in messages_meta:
        gmail_id = meta["id"]
        msg = (
            service.users()
            .messages()
            .get(userId="me", id=gmail_id, format="full")
            .execute()
        )

        payload = msg.get("payload", {})
        headers = _extract_headers(payload.get("headers", []))

        body = _extract_plain_text(payload)
        pdf_paths = _download_pdf_attachments(service, gmail_id, payload)

        emails.append(
            {
                "gmail_id": gmail_id,
                "message_id": headers.get("message-id", gmail_id),
                "sender": headers.get("from", "unknown"),
                "subject": headers.get("subject", "(no subject)"),
                "date": headers.get("date", ""),
                "body": body,
                "attachments": pdf_paths,
            }
        )

    logger.info("Fetched %d unread email(s).", len(emails))
    return emails
