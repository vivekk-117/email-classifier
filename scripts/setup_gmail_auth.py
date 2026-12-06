"""
setup_gmail_auth.py
───────────────────
One-time interactive helper to authenticate your Gmail account via OAuth 2.0
and generate ``credentials/token.json``.

Usage:
    python scripts/setup_gmail_auth.py
    python scripts/setup_gmail_auth.py --open-browser --port 8080
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]


def authenticate(
    credentials_path: Path,
    token_path: Path,
    port: int = 8080,
    open_browser: bool = False,
) -> Credentials:
    """Run OAuth2 flow (or refresh existing token) and persist token JSON."""
    if not credentials_path.exists():
        print(
            f"ERROR: Client secrets file not found at '{credentials_path}'.\n"
            "Download your OAuth 2.0 Desktop App credentials from Google Cloud "
            "Console and save them to credentials/credentials.json.\n"
            "See docs/GMAIL_SETUP.md for step-by-step instructions.",
            file=sys.stderr,
        )
        raise SystemExit(1)

    creds: Credentials | None = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if creds and creds.valid:
        print(f"Existing token at '{token_path}' is already valid.")
        return creds

    if creds and creds.expired and creds.refresh_token:
        print("Refreshing expired Gmail OAuth token...")
        creds.refresh(Request())
    else:
        print("\n=======================================================")
        if open_browser:
            print("Opening your browser for Gmail OAuth consent...")
        else:
            print("Open the authorization URL printed below in your browser:")
        print("=======================================================\n")

        flow = InstalledAppFlow.from_client_secrets_file(
            str(credentials_path), scopes=SCOPES
        )
        creds = flow.run_local_server(port=port, open_browser=open_browser)

    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json(), encoding="utf-8")
    print(f"\nSuccess! Saved OAuth token to '{token_path}'.")
    return creds


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate Gmail OAuth2 token.json for Syndicate Inbox OS."
    )
    parser.add_argument(
        "--credentials",
        default=os.getenv("GMAIL_CREDENTIALS_PATH", "credentials/credentials.json"),
        help="Path to Google OAuth client secrets JSON (default: credentials/credentials.json)",
    )
    parser.add_argument(
        "--token",
        default=os.getenv("GMAIL_TOKEN_PATH", "credentials/token.json"),
        help="Output path for generated token JSON (default: credentials/token.json)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Local redirect server port (default: 8080, use 0 for random port)",
    )
    parser.add_argument(
        "--open-browser",
        action="store_true",
        help="Automatically launch the default web browser for OAuth consent",
    )
    args = parser.parse_args()

    authenticate(
        credentials_path=Path(args.credentials),
        token_path=Path(args.token),
        port=args.port,
        open_browser=args.open_browser,
    )


if __name__ == "__main__":
    main()
