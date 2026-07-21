# Where's My Money? 💸

> Turn a bank statement into an understandable spending story — privately, in seconds.

## Overview

**Where Did It Go?** is an AI-assisted personal-finance dashboard that converts bank CSV files and text-based PDF statements into categorised transactions, interactive spending views, an AI-generated financial report, and a savings-goal forecast.

The project is designed for people who receive unreadable bank narrations such as `UPI/...`, `POS PURCHASE ...`, or long payment references and do not want to spend an hour manually sorting food, transport, bills, shopping, and personal transfers.

## Problem

Bank statements are useful records but poor budgeting tools:

- Bank transaction descriptions are inconsistent and difficult to understand.
- PDF formats differ significantly between banks.
- Manual categorisation is repetitive and error-prone.
- Generic charts often do not explain *why* spending happened or what to improve.
- Sending a complete financial history to an AI service can be a privacy concern.

## Solution

The app follows a resilient, AI-first pipeline:

```text
CSV or PDF statement
        ↓
Format-aware + generic PDF extraction
        ↓
Local fallback categorisation
        ↓
Groq AI merchant classification
        ↓
Persistent local learning memory
        ↓
Interactive explorer, AI money report, and goal forecast
```

Groq is the primary intelligence layer when a key is configured. The local merchant rules remain available as a no-network fallback.

## Key Features

### Statement import

- Upload common bank CSV exports.
- Upload text-based PDF statements.
- Dedicated reader for HDFC's visual statement layout.
- Generic position-aware PDF reader that detects the printed Date, Description, Credit, Debit, and Balance columns for other bank layouts, including the included Standard Chartered-style example.
- Clear error messages for password-protected or image-only/scanned PDFs that need OCR.
- Date-format toggle for day/month/year statements.

### Smart categorisation

- Groq classifies newly seen merchants and payees in one batch rather than one request per transaction.
- Categories include Food & drinks, Groceries, Transport, Fuel & vehicle, Entertainment, Shopping, Bills & utilities, Health, Education, Cash & transfers, UPI transaction, Personal UPI transaction, Income, Needs review, and Other.
- The classifier distinguishes likely people from business UPI payments where the narration provides enough evidence.
- Merchant decisions are cached locally in `ai_merchant_rules.json` so future statements do not spend API credits for the same merchants.
- Explicit user changes are saved in `merchant_rules.json` and always override AI decisions.
- Local keyword rules cover common merchants and are used if AI is unavailable.

### Spending explorer

- Clear dark, responsive dashboard UI.
- One readable interactive spending chart instead of duplicate pie, bar, and table views.
- Hover for exact category amounts.
- Category selector to drill into the related transactions.
- Editable category table for correcting a merchant and teaching the app.
- Full-statement transaction review tab for bulk review.

### AI money report

Groq creates a detailed Markdown report from the categorised statement with:

- Spending snapshot.
- Main spending drivers.
- Repeated or potentially recurring payment patterns.
- Unclear-payment caveats.
- A practical next-month action plan.

The report is cached for the current uploaded statement and can be rebuilt from the AI memory tab.

### Savings goals

- Set a target amount and current savings.
- Enter monthly earnings and expected monthly spending.
- View estimated monthly savings and time needed to reach the goal.
- Use the forecast as a planning estimate, not financial advice.

## Privacy and security

- Files are parsed locally in the Streamlit app.
- No bank login, account integration, or banking API is required.
- Local correction and AI-memory files are excluded from Git.
- When Groq is enabled, new merchant descriptions and amount examples are sent for classification; the categorised transaction statement is sent to create the requested AI report.
- Manual corrections stay local and take precedence over AI output.
- The API key belongs in a local `.env` file as `GROQ_API_KEY=...`; never commit it or paste it into public project materials.

## Technology

| Area | Technology |
| --- | --- |
| App UI | Streamlit |
| Data handling | pandas |
| PDF extraction | pdfplumber |
| Charts | Plotly |
| AI classification and reports | Groq Python SDK / Llama 3.3 70B Versatile |
| Configuration | python-dotenv |
| Testing | pytest |

## Architecture

| Module | Responsibility |
| --- | --- |
| `app.py` | Streamlit UI, upload flow, dashboard, goals, and AI orchestration |
| `statement_parser.py` | CSV normalisation, HDFC PDF parser, and generic position-aware PDF parser |
| `categorizer.py` | Local merchant rules, category definitions, and user-rule persistence |
| `ai_categorizer.py` | Groq batch merchant classification and local AI-memory cache |
| `spending_coach.py` | Groq financial-report generation and offline suggestions |
| `financial_analysis.py` | Deterministic offline report fallback |
| `goals.py` | Savings-goal projection |

The small importer/wrapper modules allow the development Streamlit server to reload parser and AI changes safely while the app is running.

## Running locally

### Prerequisites

- Python 3.11 or newer.
- A Groq API key for the AI-first experience. The app still has a local fallback without one.

### Setup

```bash
cd statement_analyzer
python -m venv .venv
```

Activate the environment, then install dependencies:

```bash
uv pip install --python .venv/Scripts/python.exe -r requirements.txt
```

Create a local `.env` file:

```env
GROQ_API_KEY=your_groq_key_here
```

Run the app:

```bash
.venv/Scripts/python.exe -m streamlit run app.py
```

Open `http://localhost:8501`.

## How to demo the project

1. Launch the app and choose **Explore sample data**, or upload a CSV/PDF statement.
2. Show the automatic extraction result and the number of transactions found.
3. Open the **Overview** tab to show category totals and the spending explorer.
4. Select a category, correct a merchant, and save the change to demonstrate local learning.
5. Show the **Your AI money report** section to explain spending drivers and next steps.
6. Open **Goals** and enter a target, monthly earnings, and expected spending.
7. Open **AI categoriser** to explain that Groq decisions are remembered locally and user corrections override them.

## 🤖 Built with AI (Codex & GPT-5.6)

This entire project was designed and built from the ground up using **Codex** and **GPT-5.6**. The development process relied exclusively on natural language prompting—instructing the AI on the required features, architecture, and logic. The AI successfully generated this complete, functional, and testable product with very minimal errors, highlighting the incredible speed and capability of modern LLMs in software engineering.

## Known limitations

- No PDF parser can guarantee perfect extraction from every possible bank format.
- Password-protected PDFs need to be unlocked before upload.
- Image-only/scanned PDFs need OCR; this version detects and reports that case rather than inventing transactions.
- Wrapped transaction descriptions may be shortened when banks store routing/reference data over several visual lines.
- Financial insights are educational estimates, not investment, tax, legal, or financial advice.

## Future improvements

- Add local OCR for scanned statements.
- Add a transaction-confidence review queue.
- Let users define custom categories and budgets.
- Support multi-month trend comparisons.
- Add exportable monthly reports and budget snapshots.
- Add encrypted local storage for persisted rules in a deployed version.

## Project tagline

**Your bank statement, finally explained.**
