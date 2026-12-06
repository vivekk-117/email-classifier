# Deployment & Configuration Guide

This guide covers full end-to-end setup for the **cloud-native production stack** (Groq + Supabase + GitHub Actions + Streamlit) as well as **local Docker Compose** deployment.

---

## 1. Groq LLM API Setup

Syndicate Inbox OS uses **Groq** (`llama-3.1-8b-instant`) for fast, structured JSON email classification.

1. Sign in at [console.groq.com](https://console.groq.com).
2. Navigate to **API Keys → Create API Key**.
3. Copy the key (`gsk_...`) and save it for `.env` / GitHub Secrets as `GROQ_API_KEY`.
4. *(Optional)* To use a different Groq-hosted model, set `GROQ_MODEL` (default: `llama-3.1-8b-instant`).

---

## 2. Supabase (PostgreSQL 15) Database Setup

1. Create a free project at [supabase.com](https://supabase.com).
2. In your Supabase project dashboard, open **SQL Editor → New query**.
3. Copy the entire contents of [`database/init_schema.sql`](../database/init_schema.sql) and click **Run**.
   - This enables `pgcrypto`, creates the `emails` table, and builds B-tree + JSONB `GIN` indexes.
4. Retrieve your connection string:
   - Click **Connect** (top bar) → **Connection String → URI**.
   - **Important for GitHub Actions & Streamlit Cloud:** Choose the **Session pooler** or **Transaction pooler** URI (e.g., `aws-0-<region>.pooler.supabase.com:6543` or `:5432`) because GitHub Actions runners use IPv4 and Supabase's direct connection host is IPv6-only unless an IPv4 add-on is enabled.
   - Replace `[YOUR-PASSWORD]` with your database password.
   - Save this URI as `DATABASE_URL`.

---

## 3. GitHub Actions Automated Pipeline

The workflow in [`.github/workflows/email_pipeline.yml`](../.github/workflows/email_pipeline.yml) executes `pipeline_worker/main_worker.py` every 10 minutes (`*/10 * * * *`) and supports manual runs via `workflow_dispatch`.

### Configure Repository Secrets
Go to your GitHub repository → **Settings → Secrets and variables → Actions → New repository secret**, and add:

| Secret Name | Required | Description |
| :--- | :--- | :--- |
| `GROQ_API_KEY` | Yes | Groq API key (`gsk_...`) |
| `DATABASE_URL` | Yes | Supabase PostgreSQL Pooler URI |
| `GMAIL_CREDENTIALS_JSON` | Yes | Raw JSON from `credentials/credentials.json` |
| `GMAIL_TOKEN_JSON` | Yes | Raw JSON from `credentials/token.json` |

### Test the Workflow
1. Open the **Actions** tab in your GitHub repository.
2. Select **Email Classification Pipeline**.
3. Click **Run workflow → Run workflow**.
4. Inspect the `Run email classification pipeline` step logs to verify Gmail authentication, Groq classification, and PostgreSQL inserts.

> **Note:** GitHub Actions scheduled (`cron`) workflows run on UTC and may experience slight queue delays during peak GitHub load. Also, GitHub automatically pauses scheduled workflows on public/private repos after 60 days of repository inactivity unless manually re-enabled.

---

## 4. Streamlit Dashboard Deployment

### Option A: Run Locally (Against Supabase)
```bash
cp .env.example .env
# Populate DATABASE_URL in .env
python3 -m venv .venv
source .venv/bin/activate
pip install -r dashboard/requirements.txt

set -a && source .env && set +a
streamlit run dashboard/app.py
```
Access the UI at **http://localhost:8501**.

### Option B: Deploy to Streamlit Community Cloud (Free Hosting)
1. Push this repository to your GitHub account.
2. Sign in to [share.streamlit.io](https://share.streamlit.io) and click **New app**.
3. Select your repository and branch (`main`), and set:
   - **Main file path:** `dashboard/app.py`
4. Open **Advanced settings → Secrets** and add:
   ```toml
   DATABASE_URL = "postgresql://postgres.xxxx:password@aws-0-region.pooler.supabase.com:6543/postgres"
   ```
   *(Streamlit injects top-level secrets or you can expose `DATABASE_URL` as an environment variable in your hosting provider.)*
5. Click **Deploy**.

---

## 5. Docker Compose Deployment (All-in-One Local Stack)

Use [`docker-compose.yml`](../docker-compose.yml) to run a local **PostgreSQL 15** database, a **continuous pipeline worker** (`RUN_MODE=daemon`), and the **Streamlit dashboard** together.

1. Ensure `credentials/credentials.json` and `credentials/token.json` exist locally (see [GMAIL_SETUP.md](GMAIL_SETUP.md)).
2. Create `.env` from `.env.example`:
   ```bash
   cp .env.example .env
   ```
   Set at minimum:
   - `GROQ_API_KEY=...`
   - Leave `DATABASE_URL=` blank if you want to use the bundled local `db` container, **or** set `DATABASE_URL=...` to point both containers to Supabase.
   - Optionally customize `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, and `POLL_INTERVAL_MINUTES` (defaults to `10`).
3. Start the stack:
   ```bash
   docker compose up --build -d
   ```
4. View logs and open the dashboard:
   ```bash
   docker compose logs -f pipeline_worker
   ```
   Open **http://localhost:8501**.
