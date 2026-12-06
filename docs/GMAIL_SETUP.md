# Gmail API & OAuth 2.0 Setup Guide

This guide walks you through connecting **your own Gmail account** to Syndicate Inbox OS from scratch. You will create a Google Cloud OAuth 2.0 client, authorize read/label access (`gmail.modify`), and generate the credentials needed for both local runs and GitHub Actions.

> **Security Note:** Never commit `credentials/credentials.json`, `credentials/token.json`, or `.env` to Git. They are excluded by `.gitignore`.

---

## Step 1: Create a Google Cloud Project & Enable Gmail API

1. Open the [Google Cloud Console](https://console.cloud.google.com/).
2. Click the **Project Selector** dropdown (top left) → **New Project**.
   - Name it e.g. `syndicate-inbox-os` and click **Create**.
3. Make sure your new project is selected, then open **APIs & Services → Library** (or search `"Gmail API"` in the top search bar).
4. Select **Gmail API** and click **Enable**.

---

## Step 2: Configure the OAuth Consent Screen

1. Go to **APIs & Services → OAuth consent screen** (or **Google Auth Platform → Overview / Branding / Audience** in the updated Cloud Console UI).
2. Choose **External** (unless you have a Google Workspace organization and want it restricted to Internal users) and click **Create**.
3. Fill in the required app details:
   - **App name:** `Syndicate Inbox OS`
   - **User support email:** Your Gmail address
   - **Developer contact information:** Your Gmail address
   - Click **Save and Continue**.
4. **Scopes:**
   - Click **Add or Remove Scopes**.
   - Search for and select: `https://www.googleapis.com/auth/gmail.modify`
     *(Needed so the worker can read unread emails and apply `Processed-AI` and category labels. It never deletes emails.)*
   - Click **Update** → **Save and Continue**.
5. **Test Users (Critical Step):**
   - Under **Test users**, click **+ Add Users**.
   - Enter the exact **Gmail address** you want the classifier to monitor.
   - Click **Save and Continue**, then **Back to Dashboard**.

> **Important (7-Day Token Expiry in Testing Mode):** While your Google Cloud OAuth app's publishing status is **Testing**, Google expires refresh tokens after **7 days** (causing `invalid_grant` errors). Either re-run `scripts/setup_gmail_auth.py` weekly and update `GMAIL_TOKEN_JSON`, or switch the app status to **In Production** (for personal use, you can bypass the unverified app warning once during login via *Advanced → Go to Syndicate Inbox OS (unsafe)*).

---

## Step 3: Create Desktop App OAuth Credentials

1. Navigate to **APIs & Services → Credentials** (or **Google Auth Platform → Clients**).
2. Click **+ Create Credentials → OAuth client ID**.
3. For **Application type**, select **Desktop app**.
4. Give it a name (e.g., `Inbox OS Desktop Client`) and click **Create**.
5. Click **Download JSON** on the confirmation modal.
6. Create the `credentials/` directory at the repository root and move the downloaded file there as `credentials.json`:
   ```bash
   mkdir -p credentials
   mv ~/Downloads/client_secret_*.json credentials/credentials.json
   ```

---

## Step 4: Authorize Your Gmail Account (`token.json`)

Install the lightweight worker dependencies (if not already installed) and run the interactive auth helper:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r pipeline_worker/requirements.txt

python scripts/setup_gmail_auth.py --open-browser
```

**If running on a remote/headless machine (no local GUI browser):**
```bash
python scripts/setup_gmail_auth.py --port 8080
```
Copy the printed `https://accounts.google.com/o/oauth2/auth?...` URL into your local browser. If redirecting to `localhost:8080` over SSH, forward the port first (`ssh -L 8080:localhost:8080 user@host`).

During consent:
1. Sign in with the Gmail account you added as a **Test User** in Step 2.
2. If you see *"Google hasn't verified this app"*, click **Continue** (or **Advanced → Go to Syndicate Inbox OS**).
3. Grant the requested Gmail permission.
4. Confirm the terminal outputs:
   `Success! Saved OAuth token to 'credentials/token.json'.`

---

## Step 5: Export Credentials for GitHub Actions (Serverless Mode)

If you are running the pipeline via **GitHub Actions** (`.github/workflows/email_pipeline.yml`), the runner does not have your local `credentials/` folder. Instead, `gmail_ingestion.py` reads `GMAIL_CREDENTIALS_JSON` and `GMAIL_TOKEN_JSON` from environment variables.

1. Print the contents of both files locally (do **not** share them publicly):
   ```bash
   cat credentials/credentials.json
   cat credentials/token.json
   ```
2. In your GitHub repository, go to **Settings → Secrets and variables → Actions → New repository secret**:
   - Create **`GMAIL_CREDENTIALS_JSON`** and paste the entire JSON content of `credentials/credentials.json`.
   - Create **`GMAIL_TOKEN_JSON`** and paste the entire JSON content of `credentials/token.json`.

---

## Step 6: Verify Gmail Access Locally

Run a single pipeline cycle locally (with `GROQ_API_KEY` and `DATABASE_URL` set in `.env`) or test via GitHub Actions:

```bash
export $(grep -v '^#' .env | xargs)
cd pipeline_worker && python main_worker.py
```

Check your Gmail sidebar after a run: you should see the **`Processed-AI`** label and any matching category labels (e.g., `Deal Sourcing`, `LP & Syndication`) created automatically on processed unread inbox messages.
