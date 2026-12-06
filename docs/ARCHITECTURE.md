# System Architecture

Syndicate Inbox OS is designed as a decoupled, idempotent **ETL + LLM classification** pipeline paired with a read-only analytics dashboard.

---

## 1. End-to-End Pipeline Flow

```text
Gmail Inbox (is:unread label:inbox -label:Processed-AI)
   │
   ▼  [pipeline_worker/gmail_ingestion.py]
1. Fetch message metadata & full MIME payload (paginated)
2. Extract plain-text body (fallback: HTML -> built-in html.parser strip)
3. Recursively download PDF attachments -> temporary files
   │
   ▼  [pipeline_worker/db_client.py]
4. Idempotency check: SELECT 1 FROM emails WHERE message_id = %s
   ├── Exists -> Apply "Processed-AI" label in Gmail & skip
   └── New ──►
          │
          ▼  [pipeline_worker/attachment_parser.py]
       5. Extract page-by-page text from PDFs via pdfplumber; delete temp files
          │
          ▼  [pipeline_worker/llm_processor.py]
       6. Call Groq API (llama-3.1-8b-instant, temp=0.1, json_object mode)
          Truncate attachment context to 6,000 chars; validate schema
          │
          ▼  [pipeline_worker/db_client.py]
       7. INSERT INTO emails (...) ON CONFLICT (message_id) DO NOTHING
          │
          ▼  [pipeline_worker/gmail_ingestion.py]
       8. Apply "Processed-AI" + predicted category label in Gmail
```

---

## 2. Component Breakdown

### `pipeline_worker/gmail_ingestion.py`
- **Authentication:** Supports both local file paths (`GMAIL_CREDENTIALS_PATH`, `GMAIL_TOKEN_PATH`) and serverless JSON secrets (`GMAIL_CREDENTIALS_JSON`, `GMAIL_TOKEN_JSON`). Refreshes expired access tokens automatically when a valid `refresh_token` is present.
- **Query Filter:** `is:unread label:inbox -label:Processed-AI` ensures only unprocessed inbox mail is fetched, using `nextPageToken` pagination.
- **MIME & HTML Extraction:** Recursively searches for `text/plain`; if absent, falls back to `text/html` and strips `<style>`/`<script>` blocks and HTML tags using Python's standard-library `html.parser` (zero external HTML parser dependency).
- **Attachment Handling:** Recursively walks nested MIME `parts` for `application/pdf` (and `.pdf` files sent as `application/octet-stream`), writing sanitized temporary files for `pdfplumber`.

### `pipeline_worker/attachment_parser.py`
- Opens each temporary PDF with `pdfplumber`, extracts text page-by-page, concatenates pages, and guarantees temp file cleanup in a `finally` block.

### `pipeline_worker/llm_processor.py`
- Sends `SYSTEM_PROMPT` + subject, body, and up to `6,000` characters of PDF text to Groq's OpenAI-compatible Chat Completions endpoint (`https://api.groq.com/openai/v1/chat/completions`).
- Uses `temperature=0.1`, `max_tokens=512`, and `response_format={"type": "json_object"}`.
- Applies defense-in-depth parsing (`_parse_llm_json` strips markdown fences or extracts the first `{...}` block) and strict validation (`_validate_result` enforces one of the 8 `VALID_CATEGORIES`, `High|Medium|Low` urgency, boolean `action_required`, and normalized `list[str]` arrays for `dollar_amounts` and `entities`).

### `pipeline_worker/db_client.py` & `database/init_schema.sql`
- **Schema (`emails`):**
  - `id` (`UUID` PK via `gen_random_uuid()`)
  - `message_id` (`TEXT UNIQUE NOT NULL` — RFC-822 `Message-ID` header)
  - `sender`, `subject`, `body_preview` (truncated to 2,000 chars), `received_at` (`TIMESTAMPTZ` parsed via `email.utils.parsedate_to_datetime`)
  - `primary_category` (`TEXT`)
  - `metadata` (`JSONB` storing `intent`, `urgency`, `action_required`, `dollar_amounts`, `entities`)
  - `status` (`TEXT`, inserted as `'processed'`)
- **Indexes:**
  - B-tree indexes on `primary_category`, `status`, and `received_at DESC`
  - `GIN` index (`idx_emails_metadata`) on `metadata` for fast JSONB key/value filtering (`metadata->>'urgency'`, `metadata->>'action_required'`).
- **Idempotency:** Checked both before LLM inference (`message_exists`) and at insert time (`ON CONFLICT (message_id) DO NOTHING`).

### `pipeline_worker/main_worker.py`
- Supports both **one-shot execution** (`RUN_MODE=once`, default for GitHub Actions) and **continuous polling** (`--loop` or `RUN_MODE=daemon`, default for Docker Compose).
- Applies Gmail labels (`Processed-AI` + category) **only after** successful PostgreSQL persistence so transient API/DB errors are safely retried on the next cycle.

### `dashboard/app.py` & `dashboard/queries.py`
- Connects via `DATABASE_URL` (supporting both environment variables and Streamlit `st.secrets`) or `DB_*` variables.
- Caches SQL queries via `@st.cache_data(ttl=60)` with a sidebar `Refresh Data` button to clear cache on demand.
- Provides 5 operational views:
  1. **Overview:** KPI cards (`Total Processed`, `Action Required`, `Categories Active`, `Action Rate`), category donut chart, urgency bar chart, and 30-day daily volume area chart.
  2. **Deal Sourcing:** Inbound founder/deal emails with extracted entities, dollar amounts, urgency, and body preview.
  3. **LP Tracker:** Highlights `action_required` LP/wire items at the top plus a tabular overview.
  4. **Urgent Queue:** Cross-category queue where `action_required = true` OR `urgency = 'High'`.
  5. **Others:** Table + expandable cards for non-fund emails.
