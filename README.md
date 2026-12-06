# Syndicate Inbox OS

An automated, LLM-powered Gmail triage, PDF extraction, and analytics pipeline built for **syndicate fund managers and venture operators**.

Syndicate Inbox OS polls unread inbox messages, extracts text from email bodies and PDF attachments (pitch decks, memos, LP documents), classifies each email into one of 8 domain-specific categories using **Groq (`llama-3.1-8b-instant`)**, stores structured JSONB metadata in **PostgreSQL / Supabase**, labels emails directly in Gmail, and surfaces urgent deal flow and LP action items in a 5-view **Streamlit** dashboard.

---

## Architecture Overview

```mermaid
flowchart LR
    G["Gmail Inbox<br/>(is:unread -label:Processed-AI)"] -->|OAuth2 Gmail API| W["Pipeline Worker<br/>(GitHub Actions / Docker)"]
    W -->|pdfplumber| P["PDF Attachment<br/>Text Extractor"]
    W -->|Subject + Body + PDF Text| LLM["Groq Cloud API<br/>(llama-3.1-8b-instant)"]
    LLM -->|Strict JSON Metadata| W
    W -->|Idempotent INSERT + JSONB| DB[("PostgreSQL / Supabase<br/>(emails + GIN index)")]
    W -->|Apply Processed-AI + Category Label| G
    DB -->|SQL + 60s Cache| UI["Streamlit + Plotly<br/>Dashboard (5 Views)"]
```

---

## Key Features

- **Serverless Scheduled Ingestion:** Runs every 10 minutes via [GitHub Actions](.github/workflows/email_pipeline.yml) (or continuously via Docker Compose `RUN_MODE=daemon`), with concurrency locking to prevent overlapping runs.
- **Multimodal Text + PDF Extraction:** Prefers `text/plain` parts, strips HTML cleanly using Python's built-in `html.parser`, and recursively downloads and extracts page-by-page text from nested PDF attachments via `pdfplumber`.
- **Structured LLM Classification:** Uses Groq's `llama-3.1-8b-instant` (`temperature=0.1`, JSON mode + regex fallback) to output validated category, 1-sentence intent, urgency, action flag, dollar amounts, and entities.
- **Idempotent Storage & Indexing:** Persists records in PostgreSQL 15 / Supabase using `ON CONFLICT (message_id) DO NOTHING` and a `GIN` index on `metadata` JSONB for fast filtering.
- **Non-Destructive Gmail Labeling:** Automatically creates and applies `Processed-AI` plus the predicted category label in Gmail without deleting messages.
- **5-View Interactive Dashboard:** Built with Streamlit and Plotly (`Overview`, `Deal Sourcing`, `LP Tracker`, `Urgent Queue`, and `Others`).

---

## Classification Taxonomy & Extracted Metadata

Every email is assigned one primary category and structured metadata:

| Category | Description |
| :--- | :--- |
| **Deal Sourcing** | Inbound startup pitches, founder intros, pitch decks, and investment memos |
| **LP & Syndication** | Limited partner communications, allocation requests, wire statuses, and SPV updates |
| **Due Diligence** | Data room links, financial models, reference checks, and legal review |
| **Portfolio Support** | Portfolio company updates, hiring asks, warm intros, and follow-on rounds |
| **Fund Operations** | Admin, tax/K-1, audit, banking, compliance, and entity filings |
| **Scheduling** | Meeting invites, calendar coordination, and call follow-ups |
| **Low Priority** | Cold outreach, automated notifications, and non-urgent FYI threads |
| **Others** | Personal messages, newsletters, spam, and social notifications |

**Extracted JSONB `metadata` payload:**
```json
{
  "intent": "Founder sharing Series A deck and seeking $500K syndicate allocation.",
  "urgency": "High",
  "action_required": true,
  "dollar_amounts": ["$500K"],
  "entities": ["Acme AI", "Jane Doe"]
}
```

---

## Repository Structure

```text
.
├── .github/workflows/
│   ├── email_pipeline.yml          # Scheduled 10-min Groq + Supabase ingestion workflow
│   └── ci.yml                      # Automated pytest suite on push / pull request
├── dashboard/
│   ├── app.py                      # 5-view Streamlit + Plotly UI
│   ├── queries.py                  # Cached PostgreSQL/Supabase queries
│   ├── Dockerfile                  # Dashboard container image
│   └── requirements.txt            # Dashboard Python dependencies
├── database/
│   └── init_schema.sql             # PostgreSQL 15 schema + B-tree & GIN indexes
├── docs/
│   ├── ARCHITECTURE.md             # Deep-dive design, state machine, & schema notes
│   ├── DEPLOYMENT.md               # Groq, Supabase, GitHub Actions, Streamlit & Docker guide
│   ├── GMAIL_SETUP.md              # Step-by-step Google Cloud & Gmail OAuth setup
│   └── TROUBLESHOOTING.md          # Common error fixes & operational runbook
├── pipeline_worker/
│   ├── attachment_parser.py        # Page-by-page PDF text extractor (pdfplumber)
│   ├── db_client.py                # Idempotent psycopg2 PostgreSQL client
│   ├── gmail_ingestion.py          # OAuth2 Gmail fetcher, MIME/HTML parser, labeler
│   ├── llm_processor.py            # Groq API client & strict JSON schema validator
│   ├── main_worker.py              # Pipeline orchestrator (one-shot & daemon modes)
│   ├── Dockerfile                  # Worker container image
│   └── requirements.txt            # Worker Python dependencies
├── scripts/
│   └── setup_gmail_auth.py         # Interactive OAuth2 helper to generate token.json
├── tests/                          # Unit tests (mocked Gmail, Groq, DB, PDF)
├── .env.example                    # Environment configuration template
├── .gitignore                      # Excludes .env, credentials/, venv/, caches
├── CONTRIBUTING.md                 # Development & contribution workflow
├── LICENSE                         # MIT License
├── docker-compose.yml              # Optional local Docker stack (Postgres + Worker + UI)
└── pyproject.toml                  # Project metadata & pytest configuration
```

---

## Quickstart (Recommended Cloud Setup)

For full step-by-step instructions with screenshots/UI paths, follow **[docs/GMAIL_SETUP.md](docs/GMAIL_SETUP.md)** and **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**.

### 1. Clone & Install Local Auth Dependencies
```bash
git clone https://github.com/vivekk-117/Email_Classifier.git
cd Email_Classifier
python3 -m venv .venv
source .venv/bin/activate
pip install -r pipeline_worker/requirements.txt
```

### 2. Connect Your Gmail Account
1. Follow **[docs/GMAIL_SETUP.md](docs/GMAIL_SETUP.md)** to enable the Gmail API in Google Cloud Console and download your OAuth Desktop App file to `credentials/credentials.json`.
2. Generate `credentials/token.json`:
   ```bash
   python scripts/setup_gmail_auth.py --open-browser
   ```

### 3. Provision Database & Groq API
1. Create a free API key at [Groq Console](https://console.groq.com/keys).
2. Create a PostgreSQL database (e.g., [Supabase](https://supabase.com)) and execute [`database/init_schema.sql`](database/init_schema.sql) in the SQL Editor.

### 4. Configure GitHub Actions (Automated 10-Minute Polling)
In your forked/cloned GitHub repository, open **Settings → Secrets and variables → Actions** and add:

| Secret Name | Value |
| :--- | :--- |
| `GROQ_API_KEY` | Your Groq API key (`gsk_...`) |
| `DATABASE_URL` | PostgreSQL / Supabase connection URI |
| `GMAIL_CREDENTIALS_JSON` | Full raw contents of `credentials/credentials.json` |
| `GMAIL_TOKEN_JSON` | Full raw contents of `credentials/token.json` |

Trigger **Actions → Email Classification Pipeline → Run workflow** to verify your first run.

### 5. Launch the Dashboard Locally
```bash
cp .env.example .env
# Edit .env with your DATABASE_URL (and GROQ_API_KEY if running worker locally)
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```
Open **http://localhost:8501**.

---

## Optional: Local Docker Compose Stack

Run PostgreSQL 15, the continuous pipeline worker (`RUN_MODE=daemon`), and the Streamlit dashboard locally:

```bash
cp .env.example .env
# Set GROQ_API_KEY and optional POSTGRES_* values in .env, and ensure credentials/ exists
docker compose up --build -d
```

- Dashboard: **http://localhost:8501**
- Worker logs: `docker compose logs -f pipeline_worker`

---

## Configuration Reference

| Variable | Default | Required | Description |
| :--- | :--- | :--- | :--- |
| `GROQ_API_KEY` | — | Yes | Groq API bearer token |
| `GROQ_MODEL` | `llama-3.1-8b-instant` | No | Groq chat completion model |
| `DATABASE_URL` | — | Yes (Cloud) | Full PostgreSQL URI (overrides `DB_*` vars) |
| `DB_HOST` / `DB_PORT` / `DB_NAME` | `db` / `5432` / `inbox_os` | Local only | Individual Postgres settings when `DATABASE_URL` is unset |
| `DB_USER` / `DB_PASS` | — | Local only | Individual Postgres credentials when `DATABASE_URL` is unset |
| `GMAIL_CREDENTIALS_PATH` | `credentials/credentials.json` | Local | Path to OAuth client secrets file |
| `GMAIL_TOKEN_PATH` | `credentials/token.json` | Local | Path to OAuth user token file |
| `GMAIL_CREDENTIALS_JSON` | — | Cloud | Raw JSON string of `credentials.json` |
| `GMAIL_TOKEN_JSON` | — | Cloud | Raw JSON string of `token.json` |
| `RUN_MODE` | `once` | No | `once` (single cycle) or `daemon` (continuous polling) |
| `POLL_INTERVAL_MINUTES` | `10` | No | Sleep interval in minutes when `RUN_MODE=daemon` |

---

## Documentation Index

- **[Gmail OAuth Setup Guide](docs/GMAIL_SETUP.md)** — Complete walkthrough to authorize your own Gmail account
- **[Cloud & Docker Deployment Guide](docs/DEPLOYMENT.md)** — Groq, Supabase, GitHub Actions, Streamlit Cloud, and Docker
- **[System Architecture](docs/ARCHITECTURE.md)** — Pipeline internals, MIME/PDF parsing, JSONB indexing, and label state machine
- **[Troubleshooting Runbook](docs/TROUBLESHOOTING.md)** — Resolving token expiry, rate limits, and database connectivity issues
- **[Contributing Guide](CONTRIBUTING.md)** — Testing, code conventions, and security practices

---

## License

Released under the [MIT License](LICENSE).
