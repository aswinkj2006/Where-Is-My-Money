from pathlib import Path

import pandas as pd

from categorizer import build_insights, categorise_transactions
from goals import forecast_goal
from spending_coach import coach_payload, local_suggestions
from statement_parser import parse_csv, parse_pdf


def test_csv_is_normalised_and_categorised():
    contents = (Path(__file__).parents[1] / "sample_data" / "sample_statement.csv").read_bytes()
    parsed = parse_csv(contents)
    assert len(parsed.transactions) == 15
    labelled = categorise_transactions(parsed.transactions)
    assert labelled.loc[labelled.description.str.contains("STARBUCKS"), "category"].eq("Food & drinks").all()
    assert labelled.loc[labelled.description.str.contains("SALARY"), "category"].eq("Income").all()
    assert build_insights(labelled[~labelled.is_income])


def test_text_pdf_table_is_parsed(tmp_path):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle

    pdf_path = tmp_path / "statement.pdf"
    rows = [
        ["Transaction Date", "Narration", "Debit", "Credit"],
        ["01/06/2026", "UPI-STARBUCKS", "285.00", ""],
        ["02/06/2026", "SALARY ACME", "", "68000.00"],
    ]
    table = Table(rows)
    table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey)]))
    SimpleDocTemplate(str(pdf_path), pagesize=letter).build([table])

    parsed = parse_pdf(pdf_path.read_bytes())
    assert len(parsed.transactions) == 2
    assert parsed.transactions.loc[0, "description"] == "UPI-STARBUCKS"


def test_hdfc_vertical_only_pdf_is_parsed(tmp_path):
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen.canvas import Canvas

    pdf_path = tmp_path / "hdfc_statement.pdf"
    canvas = Canvas(str(pdf_path), pagesize=letter)
    canvas.drawString(400, 740, "WithdrawalAmt.")
    canvas.drawString(520, 740, "DepositAmt.")
    canvas.drawString(144, 740, "Narration")
    canvas.drawString(10, 715, "01/06/26")
    canvas.drawString(100, 715, "UPI-AMAZON INDIA")
    canvas.drawString(442, 715, "4,131.00")
    canvas.drawString(10, 690, "02/06/26")
    canvas.drawString(100, 690, "SALARY ACME")
    canvas.drawString(520, 690, "68,000.00")
    canvas.save()

    parsed = parse_pdf(pdf_path.read_bytes())
    assert parsed.source == "HDFC PDF statement layout"
    assert len(parsed.transactions) == 2
    assert parsed.transactions.loc[0, "amount"] == 4131.0
    assert bool(parsed.transactions.loc[1, "is_income"])


def test_food_and_person_transfer_rules_are_helpful():
    source = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-01", "2026-06-02"]),
            "description": ["UPI-TACO BELL INDIA", "UPI-ANJALI KUMAR-ANJALI@OKHDFC"],
            "amount": [450.0, 700.0],
            "is_income": [False, False],
        }
    )
    labelled = categorise_transactions(source)
    assert labelled.category.tolist() == ["Food & drinks", "Personal UPI transaction"]
    assert local_suggestions(labelled)
    payload = coach_payload(labelled)
    assert payload["total_spending"] == 1150.0


def test_goal_forecast():
    projection = forecast_goal(100000, 10000, 50000, 30000)
    assert projection["months"] == 5
    assert projection["monthly_saving"] == 20000
