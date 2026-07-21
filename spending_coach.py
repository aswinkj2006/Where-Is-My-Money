"""Groq-powered financial narrative with a deterministic offline fallback."""

from __future__ import annotations

import json
from collections.abc import Iterable

import pandas as pd


def coach_payload(expenses: pd.DataFrame) -> dict[str, object]:
    """Return only aggregated, de-identified facts suitable for an optional AI call."""
    total = float(expenses["amount"].sum())
    categories = (
        expenses.groupby("category", as_index=False)["amount"].sum().sort_values("amount", ascending=False).head(8)
    )
    repeated_merchant_count = int((expenses.groupby("merchant_key")["amount"].size() >= 2).sum())
    date_range = {
        "from": str(expenses["date"].min().date()) if not expenses.empty else None,
        "to": str(expenses["date"].max().date()) if not expenses.empty else None,
    }
    return {
        "period": date_range,
        "total_spending": round(total, 2),
        "category_totals": categories.to_dict(orient="records"),
        "repeated_merchant_count": repeated_merchant_count,
        "needs_review_count": int((expenses["category"] == "Needs review").sum()),
    }


def local_suggestions(expenses: pd.DataFrame) -> list[str]:
    """Give useful suggestions even when a user has no API key or credits."""
    if expenses.empty:
        return ["Upload a statement with outgoing transactions to get personalised suggestions."]
    total = float(expenses["amount"].sum())
    grouped = expenses.groupby("category", as_index=False)["amount"].sum().sort_values("amount", ascending=False)
    top = grouped.iloc[0]
    suggestions = [
        f"Start with {top['category']}: it accounts for {top['amount'] / total:.0%} of your spending. A small cap here will have the biggest impact."
    ]
    food = grouped[grouped["category"] == "Food & drinks"]
    if not food.empty and food.iloc[0]["amount"] / total >= 0.1:
        suggestions.append("Try a one-week food-and-delivery limit, then compare the next statement against this baseline.")
    review_count = int((expenses["category"] == "Needs review").sum())
    if review_count:
        suggestions.append(f"Teach the app the {review_count} remaining unknown merchant{'s' if review_count != 1 else ''}; future statements will need less review.")
    repeated = expenses.groupby("merchant_key")["amount"].size()
    if (repeated >= 2).any():
        suggestions.append("Review repeated merchant charges and mark subscriptions you no longer use.")
    return suggestions[:3]


def groq_report(api_key: str, transactions: pd.DataFrame, *, model: str = "llama-3.3-70b-versatile") -> str:
    """Create the primary report from the categorised statement using Groq."""
    try:
        from groq import Groq
    except ImportError as error:  # pragma: no cover - dependency is declared
        raise RuntimeError("Groq support is not installed. Run pip install -r requirements.txt.") from error

    instructions = (
        "You are a careful personal-finance coach. Analyse the supplied bank-statement transactions, "
        "which have already been categorized. Write a specific, useful Markdown report with these sections: "
        "## Spending snapshot, ## What is driving it, ## Patterns worth checking, and ## A practical plan for next month. "
        "Use exact amounts and categories when supported by the data. Call out recurring or unusually large payments "
        "only as observations, never accusations. Explain uncertainty where UPI transactions are still generic. "
        "Give 3-5 concrete actions. Do not infer identity, lifestyle, or financial health; do not give investment, legal, or tax advice."
    )
    safe_columns = transactions[["date", "description", "amount", "is_income", "category"]].copy()
    safe_columns["date"] = safe_columns["date"].astype(str)
    response = Groq(api_key=api_key).chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": instructions},
            {"role": "user", "content": json.dumps({"transactions": safe_columns.to_dict(orient="records")}, ensure_ascii=False)},
        ],
        temperature=0.25,
    )
    report = response.choices[0].message.content
    if not report:
        raise RuntimeError("The model returned an empty summary. Please try again.")
    return report
