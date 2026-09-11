-- ============================================================
-- Syndicate Inbox OS  –  PostgreSQL 15 Schema
-- ============================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";   -- for gen_random_uuid()

CREATE TABLE IF NOT EXISTS emails (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id      TEXT        NOT NULL UNIQUE,
    sender          TEXT        NOT NULL,
    subject         TEXT        NOT NULL DEFAULT '',
    body_preview    TEXT        NOT NULL DEFAULT '',
    received_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    primary_category TEXT       NOT NULL DEFAULT 'Uncategorized',
    metadata        JSONB       NOT NULL DEFAULT '{}'::jsonb,
    status          TEXT        NOT NULL DEFAULT 'unread',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── Indexes for dashboard queries ────────────────────────────
CREATE INDEX IF NOT EXISTS idx_emails_category
    ON emails (primary_category);

CREATE INDEX IF NOT EXISTS idx_emails_status
    ON emails (status);

CREATE INDEX IF NOT EXISTS idx_emails_received
    ON emails (received_at DESC);

-- GIN index on the JSONB column so we can efficiently filter
-- on metadata->>urgency, metadata->>action_required, etc.
CREATE INDEX IF NOT EXISTS idx_emails_metadata
    ON emails USING GIN (metadata);
