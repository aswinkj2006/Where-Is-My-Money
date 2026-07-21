"""Groq-powered transaction classification with a persistent local memory."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd


DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"


def load_ai_cache(path: Path) -> dict[str, dict[str, object]]:
    if not path.exists():
        return {}
    try:
        cached = json.loads(path.read_text(encoding="utf-8"))
        return cached if isinstance(cached, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_ai_cache(path: Path, cache: dict[str, dict[str, object]]) -> None:
    path.write_text(json.dumps(cache, indent=2, sort_keys=True), encoding="utf-8")


def apply_ai_cache(frame: pd.DataFrame, cache: dict[str, dict[str, object]]) -> pd.DataFrame:
    """Apply AI memory without ever overwriting an explicit user correction."""
    result = frame.copy()
    if "classification_source" not in result:
        result["classification_source"] = "Local fallback"
    for index, row in result.iterrows():
        cached = cache.get(str(row["merchant_key"]))
        if cached and row["classification_source"] != "User correction":
            result.at[index, "category"] = str(cached["category"])
            result.at[index, "confidence"] = float(cached.get("confidence", 0.8))
            result.at[index, "classification_source"] = "Groq AI memory"
    return result


def _json_from_text(value: str) -> dict[str, dict[str, object]]:
    cleaned = re.sub(r"^```(?:json)?|```$", "", value.strip(), flags=re.MULTILINE).strip()
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("The model did not return a JSON object.")
    return {str(key): item for key, item in data.items() if isinstance(item, dict)}


def classify_statement_with_groq(
    api_key: str,
    frame: pd.DataFrame,
    allowed_categories: list[str],
    *,
    model: str = DEFAULT_GROQ_MODEL,
) -> dict[str, dict[str, object]]:
    """Classify each unique outgoing merchant in one Groq request.

    User corrections are deliberately excluded: their local choices are authoritative.
    """
    candidates = frame[(~frame["is_income"]) & frame["merchant_key"].ne("")].copy()
    if "classification_source" in candidates:
        candidates = candidates[candidates["classification_source"] != "User correction"]
    if candidates.empty:
        return {}

    records: list[dict[str, object]] = []
    for key, group in candidates.groupby("merchant_key", sort=False):
        records.append(
            {
                "merchant_key": key,
                "statement_descriptions": group["description"].astype(str).head(3).tolist(),
                "amount_examples": [round(float(value), 2) for value in group["amount"].head(3)],
                "occurrences": len(group),
            }
        )

    try:
        from groq import Groq
    except ImportError as error:  # pragma: no cover
        raise RuntimeError("Groq support is not installed. Run pip install -r requirements.txt.") from error

    instructions = """You are an expert Indian bank-statement transaction classifier.
Classify the real merchant or payee represented by every entry. Never default a payment to
Personal UPI transaction simply because it uses UPI: that category is only for a likely human
being. Recognise businesses such as petrol pumps, pharmacies, restaurants, grocers, bills,
transport, shopping and education from the description. Use UPI transaction only when the
payee is genuinely impossible to identify. Return strict JSON only: an object keyed by the
provided merchant_key, each value exactly {\"category\": one allowed category, \"confidence\": number 0-1}.
Do not add keys, commentary, or markdown."""
    prompt = json.dumps({"allowed_categories": allowed_categories, "transactions": records}, ensure_ascii=False)
    completion = Groq(api_key=api_key).chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": instructions}, {"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        temperature=0.1,
    )
    content = completion.choices[0].message.content or ""
    parsed = _json_from_text(content)
    allowed = set(allowed_categories)
    return {
        key: {"category": str(item["category"]), "confidence": float(item.get("confidence", 0.7))}
        for key, item in parsed.items()
        if key in {record["merchant_key"] for record in records} and item.get("category") in allowed
    }
