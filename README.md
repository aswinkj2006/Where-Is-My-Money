<p align="center">
  <img src="assets/readme/hero.svg" alt="Where's My Money? — Private Bank Statement &amp; AI Spending Analyzer" width="100%" />
</p>

<p align="center">
  <strong>Turn CSV and PDF bank statements into categorized spending, Groq AI financial reports, and savings-goal forecasts.</strong>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT" /></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Streamlit-App-FF4B4B?logo=streamlit&logoColor=white" alt="Streamlit" />
  <img src="https://img.shields.io/github/last-commit/aswinkj2006/Where-Is-My-Money" alt="Last Commit" />
</p>

---

## Overview

**Where's My Money?** (*Where Did It Go?*) is a privacy-conscious Streamlit dashboard that converts messy bank CSVs and text-based PDF statements (`UPI/...`, `POS PURCHASE...`) into categorized transactions, interactive Plotly charts, an AI-generated monthly report via **Groq**, and a savings-goal forecast. Local merchant rules and AI memory caches keep repeated runs fast and offline-capable.

## Screenshots / Preview

<!-- TODO: add screenshots of the Spending Explorer and AI Money Report tabs -->

```mermaid
flowchart LR
    In[CSV / PDF Statement] --> Parse[HDFC & Generic PDF Parser]
    Parse --> Local[Local Keyword Rules]
    Local --> Groq[Groq Batch Classification]
    Groq --> Cache[ai_merchant_rules.json + merchant_rules.json]
    Cache --> UI[Streamlit Explorer, AI Report & Goal Forecast]
```

## Features

- **Format-Aware Statement Import**: Parses bank CSVs and text-based PDFs with a dedicated HDFC layout reader plus a generic position-aware column detector (`pdfplumber`).
- **Batch Groq Classification + Local Fallback**: Classifies newly seen merchants in batches (`groq_categorizer.py`), caches results in `ai_merchant_rules.json`, and falls back to local keyword rules when offline.
- **User Override Memory**: Manual category edits persist in `merchant_rules.json` and always override AI predictions.
- **Interactive Spending Explorer**: Dark-themed Streamlit + Plotly dashboard with category drill-downs and bulk transaction review.
- **AI Money Report & Savings Forecast**: Generates a Markdown spending report (`groq_coach.py` / `financial_analysis.py`) and projects savings-goal timelines (`goals.py`).

## Tech Stack

| Layer | Technology |
|---|---|
| UI & Charts | Streamlit, Plotly, Matplotlib |
| Data & PDF | `pandas`, `pdfplumber`, `reportlab` |
| AI & Config | `groq` Python SDK (Llama 3.3 70B Versatile), `python-dotenv` |
| Testing | `pytest` |

## Getting Started

```bash
git clone https://github.com/aswinkj2006/Where-Is-My-Money.git
cd Where-Is-My-Money

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Optional: enable Groq AI classification & reports
echo "GROQ_API_KEY=your_groq_api_key" > .env

streamlit run app.py
```

### Run Tests

```bash
python3 -m pytest tests/test_core.py -v
```

## Project Structure

```text
├── assets/readme/          # README hero SVG
├── sample_data/            # Sample bank statement CSV
├── tests/                  # Core unit tests (test_core.py)
├── app.py                  # Streamlit UI & orchestration
├── pdf_importer.py         # CSV & PDF statement parsers
├── statement_categories.py # Category definitions & custom rules
├── groq_categorizer.py     # Groq batch merchant classification & cache
├── groq_coach.py           # AI spending report generator
├── financial_analysis.py   # Offline deterministic analysis fallback
├── goals.py                # Savings-goal projection
└── requirements.txt        # Python dependencies
```

## Contributing

Issues and pull requests are welcome. Please run `pytest` before submitting changes.

## License

This project is licensed under the [MIT License](LICENSE).

## Author

**Aswin K J** — [@aswinkj2006](https://github.com/aswinkj2006)
