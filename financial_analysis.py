"""Explain statement results with concrete, transparent observations."""

from __future__ import annotations

import pandas as pd


def monthly_analysis(data: pd.DataFrame) -> dict[str, list[str]]:
    expenses = data[~data["is_income"]].copy()
    income = data[data["is_income"]].copy()
    if expenses.empty:
        return {"Cash flow": ["No outgoing transactions were found."], "Spending drivers": [], "Next month": []}

    total = float(expenses["amount"].sum())
    categories = expenses.groupby("category", as_index=False)["amount"].sum().sort_values("amount", ascending=False)
    largest = categories.iloc[0]
    cash_flow = []
    if not income.empty:
        received = float(income["amount"].sum())
        net = received - total
        cash_flow.append(f"You received ₹{received:,.0f} and spent ₹{total:,.0f}, leaving ₹{net:,.0f} from the income visible in this statement.")
    else:
        cash_flow.append(f"This statement shows ₹{total:,.0f} of outgoing transactions, but no clearly labelled income payment.")
    cash_flow.append(f"Your average outgoing transaction was ₹{expenses['amount'].mean():,.0f} across {len(expenses)} payments.")

    drivers = [f"{largest['category']} is the main driver at ₹{largest['amount']:,.0f} ({largest['amount'] / total:.0%} of all outgoing money)."]
    upi_count = int(expenses["category"].isin(["UPI transaction", "Personal UPI transaction"]).sum())
    if upi_count:
        drivers.append(f"{upi_count} payments are UPI-based. Categorising the unclear ones will make the report more precise next month.")
    repeated = expenses.groupby("merchant_key", as_index=False).agg(total=("amount", "sum"), count=("amount", "size"))
    repeated = repeated[(repeated["count"] >= 2) & repeated["merchant_key"].ne("")].sort_values("total", ascending=False)
    if not repeated.empty:
        item = repeated.iloc[0]
        drivers.append(f"Your most repeated payee appears {int(item['count'])} times and totals ₹{item['total']:,.0f}; review it for a recurring expense or repeated transfer.")

    next_month = [f"A 10% reduction in {largest['category']} would free about ₹{largest['amount'] * .1:,.0f} next month."]
    unclear = int(expenses["category"].isin(["UPI transaction", "Needs review"]).sum())
    if unclear:
        next_month.append(f"Teach the app the {unclear} unclear merchant{'s' if unclear != 1 else ''} in the explorer below; those corrections are remembered locally.")
    next_month.append("Use the Goals tab to compare this spending level with a target and choose a realistic monthly saving amount.")
    return {"Cash flow": cash_flow, "Spending drivers": drivers, "Next month": next_month}
