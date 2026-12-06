"""
llm_processor.py
────────────────
Sends email content to the Groq API and
enforces a strict JSON classification response.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

import requests

logger = logging.getLogger(__name__)

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
GENERATE_URL = "https://api.groq.com/openai/v1/chat/completions"
MAX_ATTACHMENT_CHARS = 6000

VALID_CATEGORIES = [
    "Deal Sourcing",
    "LP & Syndication",
    "Due Diligence",
    "Portfolio Support",
    "Fund Operations",
    "Scheduling",
    "Low Priority",
    "Others",
]

SYSTEM_PROMPT = """\
You are an expert email classifier for a syndicate fund manager.

TASK
────
Given the email subject, body, and any attached document text, you MUST
return a **single valid JSON object** (no markdown fences, no extra text)
with exactly these keys:

{
  "primary_category": "<one of the 8 categories below>",
  "intent": "<1-sentence summary of what the sender wants>",
  "urgency": "<High | Medium | Low>",
  "action_required": <true | false>,
  "dollar_amounts": ["<any dollar figures mentioned, e.g. '$500K'>"],
  "entities": ["<company names, fund names, or person names mentioned>"]
}

CATEGORIES (pick exactly one)
─────────────────────────────
1. Deal Sourcing
2. LP & Syndication
3. Due Diligence
4. Portfolio Support
5. Fund Operations
6. Scheduling
7. Low Priority
8. Others — use ONLY when the email clearly does not fit any of the above 7 categories (e.g. personal emails, newsletters, spam, social media notifications)

RULES
─────
• Respond ONLY with the JSON object—no preamble, no explanation.
• If no dollar amounts are found, return an empty list [].
• If no entities are found, return an empty list [].
• "urgency" must be exactly one of: High, Medium, Low.
"""


def _build_user_prompt(subject: str, body: str, attachment_text: str) -> str:
    """Compose the user-side prompt from email parts."""
    parts = [f"Subject: {subject}", "", "Body:", body]
    if attachment_text.strip():
        # Truncate very long attachments to keep within context window
        truncated = attachment_text[:MAX_ATTACHMENT_CHARS]
        parts.extend(["", "--- Attached Document Text ---", truncated])
    return "\n".join(parts)


def _parse_llm_json(raw: str) -> dict[str, Any]:
    """
    Attempt to extract a JSON object from the raw LLM response.
    Handles common issues: markdown fences, leading text, trailing junk.
    """
    # Strip markdown code fences if present
    cleaned = re.sub(r"```json\s*", "", raw)
    cleaned = re.sub(r"```\s*", "", cleaned)

    # Try direct parse first
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Attempt to find the first { ... } block
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    logger.error("Could not parse JSON from LLM response:\n%s", raw[:500])
    return {}


def _normalize_str_list(value: Any) -> list[str]:
    """Coerce an LLM list field into a clean list of strings."""
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _validate_result(data: dict[str, Any]) -> dict[str, Any]:
    """Ensure the parsed dict conforms to expected shape and values."""
    category = data.get("primary_category", "Others")
    if category not in VALID_CATEGORIES:
        logger.warning(
            "LLM returned invalid category '%s'; defaulting to 'Others'.",
            category,
        )
        category = "Others"

    urgency = data.get("urgency", "Low")
    if urgency not in ("High", "Medium", "Low"):
        urgency = "Low"

    intent = data.get("intent", "")
    if not isinstance(intent, str):
        intent = str(intent) if intent is not None else ""

    return {
        "primary_category": category,
        "metadata": {
            "intent": intent.strip(),
            "urgency": urgency,
            "action_required": bool(data.get("action_required", False)),
            "dollar_amounts": _normalize_str_list(data.get("dollar_amounts")),
            "entities": _normalize_str_list(data.get("entities")),
        },
    }


def classify_email(
    subject: str, body: str, attachment_text: str = ""
) -> dict[str, Any]:
    """
    Send the email content to Groq and return a validated dict:
        {
            "primary_category": str,
            "metadata": { ... }
        }

    On failure, returns a sensible default so the pipeline never crashes.
    """
    if not GROQ_API_KEY:
        logger.error("GROQ_API_KEY is not set; returning default classification.")
        return _validate_result({})

    user_prompt = _build_user_prompt(subject, body, attachment_text)

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.1,
        "max_tokens": 512,
        "response_format": {"type": "json_object"},
    }

    try:
        logger.info("Sending classification request to Groq (%s)…", GROQ_MODEL)
        resp = requests.post(GENERATE_URL, headers=headers, json=payload, timeout=120)
        resp.raise_for_status()
        raw_text = resp.json()['choices'][0]['message']['content']
        logger.debug("Raw LLM response:\n%s", raw_text[:800])
    except Exception:
        logger.exception("Groq API request failed.")
        return _validate_result({})

    parsed = _parse_llm_json(raw_text)
    if not parsed:
        return _validate_result({})

    return _validate_result(parsed)
