"""Offline merchant categorisation and lightweight spending insights."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from pathlib import Path

import pandas as pd


CATEGORY_RULES: dict[str, tuple[str, ...]] = {
    "Food & drinks": (
        "STARBUCKS", "CAFE", "COFFEE", "RESTAURANT", "SWIGGY", "ZOMATO",
        "UBER EATS", "DOORDASH", "MCDONALD", "MCDONALDS", "KFC", "PIZZA",
        "DOMINOS", "PIZZA HUT", "TACO BELL", "TACOBELL", "BURGER KING", "SUBWAY",
        "BASKIN", "CHAAYOS", "CHAI", "BAKERY", "FOODWORKS",
    ),
    "Groceries": ("GROCERY", "SUPERMARKET", "DMART", "BIGBASKET", "BLINKIT", "INSTAMART"),
    "Transport": ("UBER", "OLA", "RAPIDO", "METRO", "PARKING", "TOLL"),
    "Fuel & vehicle": ("FUEL", "PETROL", "PETROLEUM", "DIESEL", "HPCL", "IOCL", "INDIAN OIL"),
    "Entertainment": ("NETFLIX", "SPOTIFY", "PRIME VIDEO", "HOTSTAR", "PVR", "MOVIE", "STEAM"),
    "Shopping": ("AMAZON", "FLIPKART", "MYNTRA", "SHOPPING", "IKEA", "DECATHLON"),
    "Bills & utilities": ("ELECTRICITY", "WATER BILL", "MOBILE", "AIRTEL", "JIO", "VODAFONE", "BROADBAND", "RENT"),
    "Health": ("PHARMACY", "HOSPITAL", "CLINIC", "MEDICAL", "APOLLO", "DRUG HOUSE", "DOSAGE DRUG"),
    "Education": ("UDEMY", "COURSERA", "BOOK", "TUITION", "SCHOOL", "COLLEGE"),
    "Cash & transfers": ("ATM", "CASH WITHDRAWAL", "NEFT", "IMPS"),
}

INCOME_KEYWORDS = ("SALARY", "PAYROLL", "REFUND", "CASHBACK", "INTEREST CREDIT")
UPI_OR_PERSONAL_TRANSFER = ("UPI", "PAYTM", "PHONEPE", "GPAY", "GOOGLE PAY")
BUSINESS_SIGNALS = ("LTD", "LIMITED", "PVT", "LLP", "STORE", "MART", "SERVICES", "TRADERS", "ENTERPRISE", "AGENCY", "STEELS", "MOTORS", "ELECTRONICS", "HARDWARE", "TRAVELS")


def load_custom_rules(path: Path) -> dict[str, str]:
    """Return previously confirmed merchant-to-category mappings."""
    if not path.exists():
        return {}
    try:
        contents = json.loads(path.read_text(encoding="utf-8"))
        return contents if isinstance(contents, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def save_custom_rules(path: Path, rules: dict[str, str]) -> None:
    path.write_text(json.dumps(rules, indent=2, sort_keys=True), encoding="utf-8")


def merchant_key(description: object) -> str:
    """Make a stable, privacy-preserving key from a statement narration."""
    # HDFC and several other banks place supplementary reference text on later
    # lines. The first narration line holds the useful merchant/person name.
    value = str(description).splitlines()[0].upper()
    value = re.sub(r"\b(?:UPI|POS|PURCHASE|PAYMENT|CARD|TXN|REF|NO)\b", " ", value)
    value = re.sub(r"\d+", " ", value)
    value = re.sub(r"[^A-Z ]", " ", value)
    return re.sub(r"\s+", " ", value).strip()[:70]


def _looks_like_personal_upi(description: str, key: str) -> bool:
    """Identify likely personal UPI handles without claiming certainty."""
    if not any(marker in description.upper() for marker in UPI_OR_PERSONAL_TRANSFER):
        return False
    if any(signal in description.upper() for signal in BUSINESS_SIGNALS):
        return False
    label = re.split(r"UPI[-/]?", description.upper(), maxsplit=1)[-1]
    label = label.split("-", 1)[0]
    words = re.findall(r"[A-Z]{2,}", label)
    # Personal UPI narrations usually reduce to one to three name-like words.
    return 1 <= len(words) <= 3


def categorise_transactions(frame: pd.DataFrame, custom_rules: dict[str, str] | None = None) -> pd.DataFrame:
    """Categorise expenses locally. No model call or network access is used."""
    custom_rules = custom_rules or {}
    result = frame.copy()
    categories: list[str] = []
    confidences: list[float] = []
    keys: list[str] = []
    sources: list[str] = []

    for _, row in result.iterrows():
        description = str(row["description"])
        description_upper = description.upper()
        key = merchant_key(description)
        keys.append(key)
        if key and key in custom_rules:
            categories.append(custom_rules[key])
            confidences.append(1.0)
            sources.append("User correction")
            continue
        if any(keyword in description_upper for keyword in INCOME_KEYWORDS):
            categories.append("Income")
            confidences.append(0.95)
            sources.append("Local fallback")
            continue
        matched = next(
            (
                category
                for category, keywords in CATEGORY_RULES.items()
                if any(keyword in description_upper for keyword in keywords)
            ),
            None,
        )
        if matched:
            categories.append(matched)
            confidences.append(0.86)
            sources.append("Local fallback")
        elif _looks_like_personal_upi(description, key):
            categories.append("Personal UPI transaction")
            confidences.append(0.62)
            sources.append("Local fallback")
        elif any(marker in description_upper for marker in UPI_OR_PERSONAL_TRANSFER):
            categories.append("UPI transaction")
            confidences.append(0.35)
            sources.append("Local fallback")
        else:
            categories.append("Needs review")
            confidences.append(0.0)
            sources.append("Local fallback")

    result["merchant_key"] = keys
    result["category"] = categories
    result["confidence"] = confidences
    result["classification_source"] = sources
    return result


def build_insights(expenses: pd.DataFrame) -> list[str]:
    """Create transparent, deterministic insights from already-calculated data."""
    if expenses.empty:
        return ["No outgoing transactions were found in this statement."]

    total = expenses["amount"].sum()
    by_category = expenses.groupby("category", as_index=False)["amount"].sum().sort_values("amount", ascending=False)
    largest = by_category.iloc[0]
    insights = [
        f"{largest['category']} is your largest category: {largest['amount']:,.0f} ({largest['amount'] / total:.0%} of spending)."
    ]
    review_count = int((expenses["category"] == "Needs review").sum())
    if review_count:
        insights.append(f"{review_count} transaction{'s' if review_count != 1 else ''} need a category confirmation. Confirm them once and the app remembers.")
    merchant_totals = expenses.groupby("merchant_key", as_index=False).agg(
        total=("amount", "sum"), count=("amount", "size")
    )
    repeated = merchant_totals[(merchant_totals["count"] >= 2) & merchant_totals["merchant_key"].ne("")]
    if not repeated.empty:
        top = repeated.sort_values("total", ascending=False).iloc[0]
        insights.append(f"{top['merchant_key'].title()} appeared {int(top['count'])} times, totalling {top['total']:,.0f}. It may be a recurring habit or subscription.")
    return insights


def categories() -> Iterable[str]:
    return [*CATEGORY_RULES.keys(), "UPI transaction", "Personal UPI transaction", "Income", "Needs review", "Other"]
