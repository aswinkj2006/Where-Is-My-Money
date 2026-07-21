"""Where Did It Go? - private, offline-first bank statement analysis."""
# Parser modules are loaded fresh on Streamlit reload so newly supported banks work immediately.

from __future__ import annotations

import os
import hashlib
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv

from groq_categorizer import apply_ai_cache, classify_statement_with_groq, load_ai_cache, save_ai_cache
from statement_categories import categorise_transactions, categories, load_custom_rules, save_custom_rules
from goals import forecast_goal
from financial_analysis import monthly_analysis
from groq_coach import groq_report, local_suggestions
from pdf_importer import StatementParseError, parse_csv, parse_pdf


APP_DIR = Path(__file__).parent
SAMPLE_FILE = APP_DIR / "sample_data" / "sample_statement.csv"
RULES_FILE = APP_DIR / "merchant_rules.json"
AI_RULES_FILE = APP_DIR / "ai_merchant_rules.json"
load_dotenv(APP_DIR / ".env")

st.set_page_config(page_title="Where Did It Go?", page_icon="💸", layout="wide", initial_sidebar_state="collapsed")
st.markdown(
    """<style>
    :root { --ink:#f6f8ff; --muted:#a7b2ce; --panel:#10172a; --panel-2:#151f38; --line:rgba(184,198,236,.13); --violet:#9b7bff; --cyan:#35d3e5; --mint:#4ee1aa; }
    .stApp, [data-testid="stAppViewContainer"] { background: radial-gradient(circle at 80% -8%,#263a72 0,transparent 30%), radial-gradient(circle at -12% 18%,#32215a 0,transparent 28%), #070b16 !important; color:var(--ink); }
    [data-testid="stHeader"] { background:rgba(7,11,22,.4) !important; backdrop-filter:blur(18px); }
    .block-container { padding-top:2.2rem; padding-bottom:3rem; max-width:1380px; }
    h1,h2,h3 { color:var(--ink) !important; letter-spacing:-.025em; }
    p, label, .stCaption, [data-testid="stMarkdownContainer"] { color:var(--muted); }
    .hero { position:relative; overflow:hidden; background:linear-gradient(115deg,rgba(50,29,103,.96),rgba(18,51,100,.96)); color:white; padding:3rem; border:1px solid rgba(178,164,255,.28); border-radius:28px; margin:.2rem 0 1.6rem; box-shadow:0 28px 90px rgba(0,0,0,.35); }
    .hero:after { content:""; position:absolute; width:360px; height:360px; border-radius:50%; background:radial-gradient(circle,rgba(81,217,234,.34),transparent 66%); right:-85px; top:-185px; }
    .hero h1 { position:relative; z-index:1; margin:0; font-size:3.1rem; letter-spacing:-.08rem; color:#fff !important; }
    .hero p { position:relative; z-index:1; max-width:620px; margin:.7rem 0 0; color:#d9e5ff; font-size:1.1rem; }
    .eyebrow { position:relative; z-index:1; color:#9feefa; font-size:.74rem; font-weight:800; text-transform:uppercase; letter-spacing:.16rem; margin-bottom:.7rem; }
    .insight { background:linear-gradient(135deg,rgba(22,32,58,.94),rgba(15,22,41,.94)); border:1px solid var(--line); border-left:4px solid var(--cyan); color:#dce7ff; padding:1rem 1.1rem; border-radius:14px; margin:.7rem 0; box-shadow:0 12px 30px rgba(0,0,0,.16); }
    div[data-testid="stMetric"] { background:linear-gradient(145deg,rgba(20,30,54,.96),rgba(13,20,37,.96)); padding:1.05rem 1.15rem; border-radius:16px; border:1px solid var(--line); box-shadow:0 12px 32px rgba(0,0,0,.16); }
    [data-testid="stMetricLabel"] p { color:#98a7c8 !important; font-size:.82rem !important; text-transform:uppercase; letter-spacing:.07rem; }
    [data-testid="stMetricValue"] { color:#f8fbff !important; font-weight:700; }
    [data-baseweb="tab-list"] { gap:.5rem; border-bottom:1px solid var(--line); }
    button[data-baseweb="tab"] { background:transparent !important; border-radius:10px 10px 0 0 !important; color:#9eacc9 !important; padding:.7rem 1rem !important; }
    button[data-baseweb="tab"][aria-selected="true"] { color:#fff !important; background:rgba(113,89,232,.18) !important; }
    .stButton > button { border:1px solid rgba(137,112,255,.5); border-radius:11px; color:#fff; background:linear-gradient(135deg,#7258df,#4e78dd); font-weight:650; box-shadow:0 8px 22px rgba(76,79,190,.24); }
    .stButton > button:hover { border-color:#b9a9ff; color:#fff; transform:translateY(-1px); }
    [data-testid="stDataFrame"], [data-testid="stDataEditor"] { border:1px solid var(--line); border-radius:14px; overflow:hidden; }
    [data-testid="stExpander"] { background:rgba(16,23,42,.75); border:1px solid var(--line); border-radius:13px; }
    [data-testid="stAlert"] { border-radius:12px; }
    .stTextInput input, .stNumberInput input { background:#0e1628 !important; color:#fff !important; border:1px solid #2a3859 !important; border-radius:10px !important; }
    [data-testid="stFileUploaderDropzone"] { background:rgba(19,29,52,.75) !important; border:1px dashed #596da5 !important; border-radius:14px; }
    .setup { background:rgba(16,23,42,.72); border:1px solid var(--line); border-radius:18px; padding:1.15rem 1.25rem .4rem; margin-bottom:1.2rem; }
    .setup h3 { margin:0 0 .2rem; }
    </style>""",
    unsafe_allow_html=True,
)


def rupee(value: float) -> str:
    return f"₹{value:,.0f}"


def get_input() -> tuple[bytes | None, str | None, bool]:
    st.markdown('<div class="setup"><h3>Start with a statement</h3><p>Upload a CSV or PDF. It stays in this browser session; no bank login is needed.</p></div>', unsafe_allow_html=True)
    upload_column, options_column = st.columns([2, 1])
    with upload_column:
        uploaded = st.file_uploader("Bank statement", type=["csv", "pdf"], label_visibility="collapsed")
    with options_column:
        use_sample = st.button("Explore sample data", use_container_width=True)
        dayfirst = st.toggle("Day / month dates", value=True)
    if uploaded:
        return uploaded.getvalue(), uploaded.name, dayfirst
    if use_sample:
        return SAMPLE_FILE.read_bytes(), SAMPLE_FILE.name, dayfirst
    return None, None, dayfirst


def show_dashboard(data: pd.DataFrame, custom_rules: dict[str, str], ai_report: str | None) -> None:
    expenses = data[~data["is_income"]].copy()
    income = data[data["is_income"]].copy()
    total = float(expenses["amount"].sum())
    reviewed = int((expenses["category"] != "Needs review").sum())
    row = st.columns(4)
    row[0].metric("Total spent", rupee(total))
    row[1].metric("Transactions", len(expenses))
    row[2].metric("Categorised", f"{reviewed}/{len(expenses)}")
    row[3].metric("Income detected", rupee(float(income["amount"].sum())))

    grouped = expenses.groupby("category", as_index=False)["amount"].sum().sort_values("amount", ascending=False)
    st.subheader("Spend explorer")
    st.caption("Hover a bar for the exact total. Choose a category below to inspect its transactions and teach Spendwise a correction.")
    figure = px.bar(grouped, x="amount", y="category", orientation="h", text="amount", custom_data=["category"], color_discrete_sequence=["#8b72f6"])
    figure.update_traces(texttemplate="₹%{x:,.0f}", textposition="outside", hovertemplate="<b>%{y}</b><br>₹%{x:,.0f}<extra>Tap to inspect</extra>")
    figure.update_layout(height=410, margin=dict(l=0, r=40, t=10, b=10), paper_bgcolor="#10172a", plot_bgcolor="#10172a", font=dict(color="#e7edff"), xaxis=dict(showgrid=True, gridcolor="#263451", title=None), yaxis=dict(title=None, categoryorder="total ascending"), showlegend=False)
    st.plotly_chart(figure, use_container_width=True, key="spend_explorer")
    selected_category = st.selectbox(
        "Inspect a category",
        grouped["category"].tolist(),
        key="selected_spend_category",
    )
    selected = data[(~data["is_income"]) & data["category"].eq(selected_category)].copy()
    st.markdown(f"### {selected_category} transactions")
    st.caption(f"{len(selected)} transactions • {rupee(float(selected['amount'].sum()))}")
    editor = st.data_editor(selected[["date", "description", "amount", "category", "merchant_key"]], hide_index=True, use_container_width=True, key=f"category_editor_{selected_category}", column_config={"date": st.column_config.DateColumn("Date", format="DD MMM YYYY"), "amount": st.column_config.NumberColumn("Amount", format="₹%.2f"), "category": st.column_config.SelectboxColumn("Category", options=list(categories()), required=True), "merchant_key": None}, disabled=["date", "description", "amount", "merchant_key"])
    if st.button("Save corrections and teach Spendwise", type="primary", key="save_explorer_changes"):
        changes = editor[editor["category"].ne(selected["category"])]
        if changes.empty:
            st.info("No category changes to save.")
        else:
            custom_rules.update(dict(zip(changes["merchant_key"], changes["category"])))
            save_custom_rules(RULES_FILE, custom_rules)
            st.session_state["learned_message"] = f"Learned {len(changes)} correction{'s' if len(changes) != 1 else ''}. The updated category now applies to this merchant everywhere."
            st.rerun()

    st.subheader("Your AI money report")
    if ai_report:
        st.markdown(ai_report)
    else:
        st.caption("Groq is unavailable, so this is the offline fallback report.")
        columns = st.columns(3)
        for column, (heading, points) in zip(columns, monthly_analysis(data).items()):
            with column:
                st.markdown(f"#### {heading}")
                for point in points:
                    st.markdown(f'<div class="insight">{point}</div>', unsafe_allow_html=True)


def show_coach(data: pd.DataFrame, ai_report: str | None) -> None:
    expenses = data[~data["is_income"]].copy()
    st.subheader("Spending coach")
    if ai_report:
        st.caption("Groq generated this report from the statement after categorising its merchants.")
        st.markdown(ai_report)
    else:
        st.warning("Groq did not return a report, so these are the offline fallback suggestions.")
        for suggestion in local_suggestions(expenses):
            st.markdown(f'<div class="insight">{suggestion}</div>', unsafe_allow_html=True)


st.markdown("""<section class="hero"><h1>Where Did It Go? 💸</h1><p>Turn a bank CSV or statement PDF into a private spending story in seconds.</p></section>""", unsafe_allow_html=True)
contents, filename, dayfirst = get_input()

if not contents:
    st.info("Upload a statement, or use the safe sample data to explore the app.")
    st.stop()

try:
    parsed = parse_pdf(contents, dayfirst=dayfirst) if filename and filename.lower().endswith(".pdf") else parse_csv(contents, dayfirst=dayfirst)
except StatementParseError as error:
    st.error(str(error))
    st.stop()

for note in parsed.notes:
    st.warning(note)

custom_rules = load_custom_rules(RULES_FILE)
transactions = categorise_transactions(parsed.transactions, custom_rules)
ai_cache = load_ai_cache(AI_RULES_FILE)
groq_key = os.getenv("GROQ_API_KEY", "")
try:
    if not groq_key and "GROQ_API_KEY" in st.secrets:
        groq_key = st.secrets["GROQ_API_KEY"]
except Exception:
    pass
statement_id = hashlib.sha256(contents).hexdigest()
ai_report: str | None = st.session_state.get(f"groq_report_{statement_id}")

if groq_key:
    try:
        unseen = transactions[
            (~transactions["is_income"])
            & ~transactions["merchant_key"].isin(ai_cache)
            & transactions["classification_source"].ne("User correction")
        ]
        if not unseen.empty:
            with st.spinner("Groq is identifying merchants and payment types..."):
                ai_cache.update(classify_statement_with_groq(groq_key, unseen, list(categories())))
                save_ai_cache(AI_RULES_FILE, ai_cache)
        transactions = apply_ai_cache(transactions, ai_cache)
        if ai_report is None:
            with st.spinner("Groq is writing your personal spending report..."):
                ai_report = groq_report(groq_key, transactions)
                st.session_state[f"groq_report_{statement_id}"] = ai_report
    except Exception as error:
        transactions = apply_ai_cache(transactions, ai_cache)
        st.warning(f"Groq could not be reached, so local categorisation is being used for now: {error}")
else:
    transactions = apply_ai_cache(transactions, ai_cache)
    st.warning("No Groq API key is configured. The offline categoriser is active.")
st.success(f"Found {len(transactions)} transactions in **{filename}** using {parsed.source}.")
if learned_message := st.session_state.pop("learned_message", None):
    st.toast(learned_message, icon="✅")

dashboard_tab, review_tab, coach_tab, goals_tab, ai_tab = st.tabs(["Overview", "All transactions", "Spending coach", "Goals", "AI categoriser"])
with review_tab:
    st.subheader("All transactions")
    st.caption("Use this when you want to review the full statement. Any category you change becomes a local rule for that merchant on future uploads.")
    editable = transactions[["date", "description", "amount", "is_income", "category", "merchant_key"]].copy()
    edited = st.data_editor(
        editable,
        hide_index=True,
        use_container_width=True,
        column_config={
            "date": st.column_config.DateColumn("Date", format="DD/MM/YYYY"),
            "amount": st.column_config.NumberColumn("Amount", format="₹%.2f"),
            "category": st.column_config.SelectboxColumn("Category", options=list(categories()), required=True),
            "merchant_key": None,
            "is_income": st.column_config.CheckboxColumn("Income"),
        },
        disabled=["date", "description", "amount", "merchant_key", "is_income"],
    )
    if st.button("Save changes and teach Spendwise", type="primary"):
        changed = edited[edited["category"].ne(transactions["category"])]
        custom_rules.update(dict(zip(changed["merchant_key"], changed["category"])))
        save_custom_rules(RULES_FILE, custom_rules)
        if changed.empty:
            st.info("No category changes to save.")
        else:
            st.session_state["learned_message"] = f"Learned {len(changed)} correction{'s' if len(changed) != 1 else ''}."
            st.rerun()

transactions["category"] = edited["category"].values
with dashboard_tab:
    show_dashboard(transactions, custom_rules, ai_report)
with coach_tab:
    show_coach(transactions, ai_report)
with goals_tab:
    st.subheader("Plan a savings goal")
    st.caption("This is an estimate based on your monthly income and spending, not financial advice.")
    expenses = transactions[~transactions["is_income"]]
    detected_income = float(transactions.loc[transactions["is_income"], "amount"].sum())
    left, right = st.columns(2)
    with left:
        goal_amount = st.number_input("Goal amount", min_value=1.0, value=100000.0, step=5000.0, format="%.0f")
        current_saved = st.number_input("Already saved", min_value=0.0, value=0.0, step=1000.0, format="%.0f")
    with right:
        monthly_income = st.number_input("Monthly earnings", min_value=0.0, value=detected_income, step=1000.0, format="%.0f")
        monthly_spending = st.number_input("Expected monthly spending", min_value=0.0, value=float(expenses["amount"].sum()), step=1000.0, format="%.0f")
    forecast = forecast_goal(goal_amount, current_saved, monthly_income, monthly_spending)
    a, b, c = st.columns(3)
    a.metric("Goal", rupee(goal_amount))
    b.metric("Monthly savings", rupee(float(forecast["monthly_saving"])))
    c.metric("Time needed", "Already there" if forecast["months"] == 0 else (f"{forecast['months']} months" if forecast["months"] else "Needs a plan"))
    st.markdown(f'<div class="insight">{forecast["message"]}</div>', unsafe_allow_html=True)
with ai_tab:
    st.subheader("Groq AI memory")
    ai_count = int((transactions["classification_source"] == "Groq AI memory").sum())
    st.caption(f"Groq classified {ai_count} transactions. Its merchant decisions are saved locally and reused on future statements without another API call.")
    st.info("On the first analysis of a new merchant, the app sends its statement description and amount examples to Groq. Your manual corrections always override the AI memory.")
    if st.button("Rebuild this statement's AI report", type="primary", use_container_width=True):
        if not groq_key:
            st.warning("Add GROQ_API_KEY to your Streamlit secrets or local .env file first.")
        else:
            try:
                with st.spinner("Groq is rebuilding the report..."):
                    st.session_state[f"groq_report_{statement_id}"] = groq_report(groq_key, transactions)
                st.rerun()
            except Exception as error:
                st.error(f"Groq report could not be generated: {error}")

with st.expander("How this protects your data"):
    st.write("Categorisation, insights, charts, and the spending coach run locally using transparent merchant rules. No API key is needed. The GPT summary is opt-in and sends aggregate totals only after you press its button.")
