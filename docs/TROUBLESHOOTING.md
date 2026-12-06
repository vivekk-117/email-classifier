# Troubleshooting Runbook

## 1. Gmail OAuth Errors

### `invalid_grant: Token has been expired or revoked`
- **Cause:** While a Google Cloud OAuth app is in **Testing** status, refresh tokens expire automatically after **7 days** (or if you revoke app access in your Google Account security settings).
- **Fix:**
  1. Re-run `python scripts/setup_gmail_auth.py --open-browser` locally to generate a fresh `credentials/token.json`.
  2. Update the `GMAIL_TOKEN_JSON` secret in GitHub (**Settings → Secrets and variables → Actions**).
  3. *(Optional)* Publish the OAuth consent screen to **In Production** in Google Cloud Console if you want long-lived refresh tokens without weekly re-authentication.

### `Access blocked: Syndicate Inbox OS has not completed the Google verification process`
- **Cause:** Your Gmail address was not added under **Test users** in the Google Cloud OAuth Consent Screen.
- **Fix:** Open Google Cloud Console → **APIs & Services → OAuth consent screen → Test users**, add your Gmail address, and retry `scripts/setup_gmail_auth.py`.

### `Redirect URI mismatch` or browser hangs on `localhost:8080`
- **Cause:** Port `8080` is already in use, or you created a **Web application** client instead of a **Desktop app** client.
- **Fix:**
  - Verify your OAuth Client ID type in Google Cloud Console is **Desktop app**.
  - Or specify a free port: `python scripts/setup_gmail_auth.py --port 8090 --open-browser`.

---

## 2. Database & Supabase Errors

### `could not translate host name "db.xxxx.supabase.co"` or `Network is unreachable` (IPv6)
- **Cause:** GitHub Actions runners (and some local networks) use IPv4, whereas Supabase's direct DB host (`db.<ref>.supabase.co:5432`) resolves to IPv6 by default.
- **Fix:** Use the **Session pooler** or **Transaction pooler** URI from Supabase (**Connect → Connection String → URI**), which uses an IPv4-compatible `*.pooler.supabase.com` host.

### `relation "emails" does not exist`
- **Cause:** The schema has not been initialized yet.
- **Fix:** Run [`database/init_schema.sql`](../database/init_schema.sql) in the Supabase SQL Editor (or recreate the local Docker volume via `docker compose down -v && docker compose up -d`).

### `RuntimeError: Database credentials not configured`
- **Cause:** Neither `DATABASE_URL` nor `DB_USER` + `DB_PASS` are set.
- **Fix:** Copy `.env.example` to `.env`, populate `DATABASE_URL` (or `DB_*` variables), and export `.env` before running Python commands.

---

## 3. Groq LLM Classification Issues

### `GROQ_API_KEY is not set; returning default classification.`
- **Cause:** `GROQ_API_KEY` is missing from `.env` or GitHub Actions Secrets.
- **Fix:** Add `GROQ_API_KEY` from [console.groq.com/keys](https://console.groq.com/keys) to `.env` or GitHub Secrets.

### HTTP `429 Too Many Requests` from Groq
- **Cause:** Bursting through free-tier token/request-per-minute limits when a large backlog of unread emails exists.
- **Fix:** The pipeline safely defaults failed calls or skips DB insert if needed; for large initial backlogs, process unread inbox mail in batches or mark old newsletters as read before the first run.

---

## 4. Pipeline Behavior Questions

### An email was not classified by the worker
Check the Gmail query condition in `pipeline_worker/gmail_ingestion.py`:
```text
is:unread label:inbox -label:Processed-AI
```
An email is skipped if:
1. It is already **read** (`UNREAD` label removed).
2. It was **archived** (removed from `INBOX`).
3. It already has the **`Processed-AI`** label.

To re-process a specific email, remove the `Processed-AI` label and mark it unread in Gmail (and delete its row from the `emails` table if you want it re-inserted).
