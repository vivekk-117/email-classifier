"""
app.py
──────
Streamlit dashboard for Syndicate Inbox OS.

Sidebar navigation with five views:
  1. Overview Pipeline   — aggregate KPIs and charts
  2. Deal Sourcing       — sourcing emails with startup names / dollar amounts
  3. LP Tracker          — LP & Syndication emails with action items
  4. Urgent Action Queue — action_required=true OR urgency=High
  5. Others              — emails that don't fit the primary categories
"""

from __future__ import annotations

import streamlit as st
import plotly.express as px

from queries import (
    get_total_email_count,
    get_category_counts,
    get_urgency_distribution,
    get_daily_volume,
    get_action_required_count,
    get_emails_by_category,
    get_urgent_actions,
)


# ── Page config ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Syndicate Inbox OS",
    page_icon="📬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS for a cleaner, modern look ─────────────────────────────────────

st.markdown("""
<style>
    /* ── Global ─────────────────────────────────────────── */
    .block-container {
        padding-top: 2rem;
        padding-bottom: 2rem;
    }

    /* ── Sidebar ────────────────────────────────────────── */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0f1724 0%, #1a2332 100%);
    }
    [data-testid="stSidebar"] .stRadio label {
        font-size: 0.95rem;
        padding: 0.3rem 0;
    }

    /* ── Metric cards ───────────────────────────────────── */
    [data-testid="stMetric"] {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 1rem 1.2rem;
        box-shadow: 0 4px 12px rgba(0,0,0,0.15);
    }
    [data-testid="stMetric"] label {
        color: #94a3b8 !important;
        font-size: 0.85rem !important;
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }
    [data-testid="stMetric"] [data-testid="stMetricValue"] {
        color: #f1f5f9 !important;
        font-size: 2rem !important;
        font-weight: 700;
    }

    /* ── Expanders ──────────────────────────────────────── */
    .streamlit-expanderHeader {
        font-size: 0.95rem;
        font-weight: 600;
        border-radius: 8px;
    }

    /* ── DataFrames ─────────────────────────────────────── */
    .stDataFrame {
        border-radius: 8px;
        overflow: hidden;
    }

    /* ── Section dividers ───────────────────────────────── */
    hr {
        border-color: #334155;
        margin: 1.5rem 0;
    }

    /* ── Badge styles ───────────────────────────────────── */
    .badge-high {
        background: #dc2626; color: white;
        padding: 2px 10px; border-radius: 12px;
        font-size: 0.75rem; font-weight: 600;
    }
    .badge-medium {
        background: #f59e0b; color: #1a1a1a;
        padding: 2px 10px; border-radius: 12px;
        font-size: 0.75rem; font-weight: 600;
    }
    .badge-low {
        background: #22c55e; color: white;
        padding: 2px 10px; border-radius: 12px;
        font-size: 0.75rem; font-weight: 600;
    }
    .badge-action {
        background: #7c3aed; color: white;
        padding: 2px 10px; border-radius: 12px;
        font-size: 0.75rem; font-weight: 600;
    }

    /* ── Page titles ────────────────────────────────────── */
    .page-title {
        font-size: 1.8rem;
        font-weight: 700;
        margin-bottom: 0.2rem;
    }
    .page-subtitle {
        color: #94a3b8;
        font-size: 0.95rem;
        margin-bottom: 1.5rem;
    }
</style>
""", unsafe_allow_html=True)


# ── Helper functions ──────────────────────────────────────────────────────────

def urgency_badge(urgency: str) -> str:
    cls = {"High": "badge-high", "Medium": "badge-medium", "Low": "badge-low"}
    return f'<span class="{cls.get(urgency, "badge-low")}">{urgency}</span>'


def render_email_card(row, show_category: bool = False) -> None:
    """Render a single email as a styled expander card."""
    urgency = row.get("urgency", "Low")
    icon = {"High": "🔴", "Medium": "🟡", "Low": "🟢"}.get(urgency, "⚪")
    action_icon = " ⚡" if row.get("action_required") else ""
    cat_tag = f" · {row['category']}" if show_category and "category" in row else ""

    with st.expander(f"{icon}{action_icon} **{row['subject']}**{cat_tag}", expanded=False):
        cols = st.columns([2, 1, 1])
        cols[0].markdown(f"**From:** {row['sender']}")
        cols[1].markdown(f"**Urgency:** {urgency_badge(urgency)}", unsafe_allow_html=True)
        cols[2].markdown(f"**Received:** {row['received_at']}")

        if row.get("intent"):
            st.markdown(f"💡 **Intent:** {row['intent']}")

        col_a, col_b = st.columns(2)
        entities = row.get("entities", [])
        if entities:
            col_a.markdown("🏢 **Entities:** " + ", ".join(f"`{e}`" for e in entities))

        amounts = row.get("dollar_amounts", [])
        if amounts:
            col_b.markdown("💰 **Amounts:** " + ", ".join(f"**{a}**" for a in amounts))

        if row.get("action_required"):
            st.markdown('<span class="badge-action">⚡ Action Required</span>', unsafe_allow_html=True)

        preview = (row.get("body_preview") or "").strip()
        if preview:
            snippet = preview[:400] + ("…" if len(preview) > 400 else "")
            st.caption(snippet)


# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("## 📬 Syndicate Inbox OS")
    st.markdown("---")

    VIEWS = {
        "📊 Overview": "overview",
        "🚀 Deal Sourcing": "sourcing",
        "🤝 LP Tracker": "lp",
        "🔴 Urgent Queue": "urgent",
        "📁 Others": "others",
    }

    selected = st.radio(
        "Navigate",
        list(VIEWS.keys()),
        label_visibility="collapsed",
    )

    st.markdown("---")

    if st.button("🔄 Refresh Data", use_container_width=True):
        st.cache_data.clear()

    st.markdown("---")
    st.caption("v2.0 · Groq + PostgreSQL/Supabase")


# ── 1. Overview Pipeline ─────────────────────────────────────────────────────

def render_overview() -> None:
    st.markdown('<div class="page-title">📊 Pipeline Overview</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">Real-time metrics from your AI-powered email classification engine</div>', unsafe_allow_html=True)

    # KPI row
    total = get_total_email_count()
    action_count = get_action_required_count()
    cat_df = get_category_counts()
    num_categories = len(cat_df) if not cat_df.empty else 0

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("📧 Total Processed", total)
    col2.metric("⚡ Action Required", action_count)
    col3.metric("📊 Categories Active", num_categories)
    col4.metric(
        "📈 Action Rate",
        f"{(action_count / total * 100):.1f}%" if total else "0%",
    )

    st.markdown("---")

    # Charts row
    left, right = st.columns(2)

    with left:
        st.markdown("#### Emails by Category")
        if not cat_df.empty:
            colors = [
                "#3b82f6", "#10b981", "#f59e0b", "#ef4444",
                "#8b5cf6", "#ec4899", "#6366f1", "#14b8a6",
            ]
            fig = px.pie(
                cat_df,
                names="category",
                values="count",
                hole=0.45,
                color_discrete_sequence=colors,
            )
            fig.update_traces(textposition="inside", textinfo="label+percent")
            fig.update_layout(
                margin=dict(t=20, b=20, l=20, r=20),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#e2e8f0"),
                showlegend=False,
                height=350,
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No data yet. Waiting for emails to be processed…")

    with right:
        st.markdown("#### Urgency Distribution")
        urg_df = get_urgency_distribution()
        if not urg_df.empty:
            color_map = {"High": "#ef4444", "Medium": "#f59e0b", "Low": "#22c55e"}
            fig = px.bar(
                urg_df,
                x="urgency",
                y="count",
                color="urgency",
                color_discrete_map=color_map,
            )
            fig.update_layout(
                showlegend=False,
                margin=dict(t=20, b=20, l=20, r=20),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#e2e8f0"),
                xaxis=dict(showgrid=False),
                yaxis=dict(showgrid=True, gridcolor="#334155"),
                height=350,
            )
            fig.update_traces(marker_line_width=0, marker_cornerradius=8)
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No data yet.")

    st.markdown("---")
    st.markdown("#### 📈 Daily Email Volume (30 Days)")
    vol_df = get_daily_volume()
    if not vol_df.empty:
        fig = px.area(
            vol_df, x="day", y="count",
            labels={"day": "Date", "count": "Emails"},
            color_discrete_sequence=["#3b82f6"],
        )
        fig.update_layout(
            margin=dict(t=20, b=20, l=20, r=20),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#e2e8f0"),
            xaxis=dict(showgrid=False),
            yaxis=dict(showgrid=True, gridcolor="#334155"),
            height=300,
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No data yet.")


# ── 2. Deal Sourcing ─────────────────────────────────────────────────────────

def render_deal_sourcing() -> None:
    st.markdown('<div class="page-title">🚀 Deal Sourcing</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">Inbound deal flow with extracted startup names and dollar amounts</div>', unsafe_allow_html=True)

    df = get_emails_by_category("Deal Sourcing")

    if df.empty:
        st.info("No Deal Sourcing emails found. They will appear here once the AI classifies inbound deal flow.")
        return

    col1, col2, col3 = st.columns(3)
    col1.metric("📧 Sourcing Emails", len(df))
    col2.metric("🔴 High Urgency", int((df["urgency"] == "High").sum()))
    col3.metric("⚡ Action Required", int(df["action_required"].fillna(False).astype(bool).sum()))

    st.markdown("---")

    for _, row in df.iterrows():
        render_email_card(row)


# ── 3. LP Tracker ────────────────────────────────────────────────────────────

def render_lp_tracker() -> None:
    st.markdown('<div class="page-title">🤝 LP & Syndication Tracker</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">Track LP communications, wire statuses, and follow-up actions</div>', unsafe_allow_html=True)

    df = get_emails_by_category("LP & Syndication")

    if df.empty:
        st.info("No LP & Syndication emails found. They will appear here once classified.")
        return

    col1, col2 = st.columns(2)
    col1.metric("📧 Total LP Emails", len(df))
    col2.metric("⚡ Pending Actions", int(df["action_required"].fillna(False).astype(bool).sum()))

    st.markdown("---")

    # Highlight action items at the top
    action_df = df[df["action_required"].fillna(False).astype(bool)]
    if not action_df.empty:
        st.markdown("#### 🔔 Action Items")
        for _, row in action_df.iterrows():
            intent = row.get("intent", "")
            label = "💸 Wire Pending" if "wire" in intent.lower() else "📋 Follow-up"
            st.error(
                f"**{label}** — {row['subject']}  \n"
                f"From: {row['sender']} · {row['received_at']}  \n"
                f"Intent: _{intent}_"
            )
        st.markdown("---")

    st.markdown("#### All LP & Syndication Emails")
    display_df = df[["sender", "subject", "received_at", "urgency", "intent", "action_required"]].copy()
    display_df.columns = ["Sender", "Subject", "Received", "Urgency", "Intent", "Action?"]
    st.dataframe(display_df, use_container_width=True, hide_index=True)


# ── 4. Urgent Action Queue ──────────────────────────────────────────────────

def render_urgent_queue() -> None:
    st.markdown('<div class="page-title">🔴 Urgent Action Queue</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">Emails where action is required or urgency is High — across all categories</div>', unsafe_allow_html=True)

    df = get_urgent_actions()

    if df.empty:
        st.success("✅ All clear — no urgent actions pending!")
        return

    st.metric("🚨 Items Requiring Attention", len(df))
    st.markdown("---")

    for _, row in df.iterrows():
        render_email_card(row, show_category=True)


# ── 5. Others ────────────────────────────────────────────────────────────────

def render_others() -> None:
    st.markdown('<div class="page-title">📁 Others</div>', unsafe_allow_html=True)
    st.markdown('<div class="page-subtitle">Emails that didn\'t fit into the primary fund management categories</div>', unsafe_allow_html=True)

    df = get_emails_by_category("Others")

    if df.empty:
        st.info("No uncategorized emails found. Emails that don't match the 7 primary categories will appear here.")
        return

    col1, col2, col3 = st.columns(3)
    col1.metric("📧 Total", len(df))
    col2.metric("🔴 High Urgency", int((df["urgency"] == "High").sum()))
    col3.metric("⚡ Action Required", int(df["action_required"].fillna(False).astype(bool).sum()))

    st.markdown("---")

    # Table view for quick scanning
    st.markdown("#### All Uncategorized Emails")
    display_df = df[["sender", "subject", "received_at", "urgency", "intent", "action_required"]].copy()
    display_df.columns = ["Sender", "Subject", "Received", "Urgency", "Intent", "Action?"]
    st.dataframe(display_df, use_container_width=True, hide_index=True)

    st.markdown("---")

    # Detailed cards
    st.markdown("#### Detailed View")
    for _, row in df.iterrows():
        render_email_card(row)


# ── Router ────────────────────────────────────────────────────────────────────

VIEW_FUNCS = {
    "📊 Overview": render_overview,
    "🚀 Deal Sourcing": render_deal_sourcing,
    "🤝 LP Tracker": render_lp_tracker,
    "🔴 Urgent Queue": render_urgent_queue,
    "📁 Others": render_others,
}

VIEW_FUNCS[selected]()
