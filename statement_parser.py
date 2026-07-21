"""Import bank statements from CSVs and text-based PDFs without an AI dependency."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

import pandas as pd


DATE_ALIASES = ("date", "transaction date", "value date", "posted date", "txn date")
DESCRIPTION_ALIASES = ("description", "narration", "merchant", "particulars", "details", "transaction details", "remarks")
AMOUNT_ALIASES = ("amount", "transaction amount", "withdrawal amount", "debit amount")
DEBIT_ALIASES = ("debit", "withdrawal", "withdrawals", "dr")
CREDIT_ALIASES = ("credit", "deposit", "deposits", "cr")
HDFC_DATE = re.compile(r"^\d{2}/\d{2}/\d{2,4}$")
PDF_DATE = re.compile(r"^\d{1,2}(?:[/-]\d{1,2}[/-]\d{2,4}|\s+[A-Za-z]{3,9}\s+\d{2,4})$")


class StatementParseError(ValueError):
    """Raised when a statement cannot be turned into transactions safely."""


@dataclass
class ParseResult:
    transactions: pd.DataFrame
    source: str
    notes: list[str]


def _clean_header(value: object) -> str:
    return re.sub(r"\s+", " ", str(value).strip().lower())


def _find_column(columns: list[object], aliases: tuple[str, ...]) -> object | None:
    cleaned = {_clean_header(column): column for column in columns}
    for alias in aliases:
        if alias in cleaned:
            return cleaned[alias]
    for clean, original in cleaned.items():
        if any(alias in clean for alias in aliases):
            return original
    return None


def _to_number(series: pd.Series) -> pd.Series:
    raw = series.fillna("").astype(str).str.strip()
    raw = raw.str.replace(r"[^0-9,().-]", "", regex=True)
    raw = raw.str.replace(",", "", regex=False)
    raw = raw.str.replace(r"^\((.*)\)$", r"-\1", regex=True)
    return pd.to_numeric(raw, errors="coerce").fillna(0.0)


def normalise_frame(frame: pd.DataFrame, *, dayfirst: bool = True) -> ParseResult:
    """Map a bank-specific table into date, description and amount columns."""
    frame = frame.dropna(how="all").copy()
    if frame.empty:
        raise StatementParseError("The uploaded statement has no rows.")
    columns = list(frame.columns)
    date_column = _find_column(columns, DATE_ALIASES)
    description_column = _find_column(columns, DESCRIPTION_ALIASES)
    amount_column = _find_column(columns, AMOUNT_ALIASES)
    debit_column = _find_column(columns, DEBIT_ALIASES)
    credit_column = _find_column(columns, CREDIT_ALIASES)
    if not date_column or not description_column or not (amount_column or debit_column):
        raise StatementParseError(
            "We could not identify date, description, and amount/debit columns. "
            "Use a CSV with clear headers, or choose a text-based PDF with a transaction table."
        )

    result = pd.DataFrame({
        "date": pd.to_datetime(frame[date_column], errors="coerce", dayfirst=dayfirst),
        "description": frame[description_column].fillna("").astype(str).str.strip(),
    })
    notes: list[str] = []
    if debit_column:
        result["amount"] = _to_number(frame[debit_column]).abs()
        if credit_column:
            credits = _to_number(frame[credit_column]).abs()
            result["is_income"] = (result["amount"] == 0) & (credits > 0)
            result.loc[result["is_income"], "amount"] = credits[result["is_income"]]
        else:
            result["is_income"] = False
    else:
        values = _to_number(frame[amount_column])
        negative_count = int((values < 0).sum())
        positive_count = int((values > 0).sum())
        if negative_count and positive_count:
            result["is_income"] = values > 0
            result["amount"] = values.abs()
            notes.append("Positive amounts were treated as income and negative amounts as spending.")
        else:
            result["is_income"] = False
            result["amount"] = values.abs()
            notes.append("All amounts were treated as outgoing spending. Check the preview before analysing.")

    result = result.dropna(subset=["date"])
    result = result[result["description"].ne("") & result["amount"].gt(0)].copy()
    if result.empty:
        raise StatementParseError("No transaction rows were found after cleaning the statement.")
    return ParseResult(result.reset_index(drop=True), "table", notes)


def parse_csv(contents: bytes, *, dayfirst: bool = True) -> ParseResult:
    """Read common CSV encodings and delimiters."""
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            frame = pd.read_csv(io.BytesIO(contents), encoding=encoding, sep=None, engine="python")
            return normalise_frame(frame, dayfirst=dayfirst)
        except UnicodeDecodeError:
            continue
    raise StatementParseError("The CSV encoding could not be read.")


def _pdf_table_to_frame(table: list[list[object]]) -> pd.DataFrame | None:
    cleaned = [["" if cell is None else str(cell).replace("\n", " ").strip() for cell in row] for row in table if row]
    for index, row in enumerate(cleaned[:5]):
        headers = [_clean_header(value) for value in row]
        if _find_column(headers, DATE_ALIASES) and _find_column(headers, DESCRIPTION_ALIASES):
            body = cleaned[index + 1 :]
            if body:
                return pd.DataFrame(body, columns=row)
    return None


def _hdfc_page_transactions(page: object, *, dayfirst: bool, default_body_top: float | None = None) -> pd.DataFrame:
    """Read HDFC's visually tabular statement layout using word positions.

    HDFC's downloadable PDFs often contain vertical column lines but no row lines.
    ``extract_tables`` therefore returns one giant multi-line cell per column instead
    of transaction rows. The printed column positions are stable enough to recover
    each transaction safely from its first line.
    """
    words = page.extract_words()  # type: ignore[attr-defined]
    header_rows = [word["top"] for word in words if str(word["text"]).lower().startswith("withdrawalamt")]
    if not header_rows and default_body_top is None:
        return pd.DataFrame()
    body_top = max(header_rows) + 8 if header_rows else default_body_top
    assert body_top is not None
    starts = sorted(
        [
            word
            for word in words
            if word["top"] > body_top
            and word["x0"] < 60
            and HDFC_DATE.fullmatch(str(word["text"]))
        ],
        key=lambda word: word["top"],
    )
    rows: list[dict[str, object]] = []
    for position, start in enumerate(starts):
        row_top = start["top"]
        next_top = starts[position + 1]["top"] if position + 1 < len(starts) else float("inf")
        row_words = sorted(
            [word for word in words if row_top - 1 <= word["top"] < next_top - 1],
            key=lambda word: (word["top"], word["x0"]),
        )
        first_line = [word for word in row_words if abs(word["top"] - row_top) <= 2]
        # The first line contains the payee/merchant. Later wrapped lines are
        # reference and routing metadata, which makes merchant matching noisy.
        narration_words = [word for word in first_line if 60 <= word["x0"] < 280]
        narration = re.sub(r"\s+", " ", " ".join(str(word["text"]) for word in narration_words)).strip()

        withdrawal = next(
            (
                _to_number(pd.Series([word["text"]])).iloc[0]
                for word in first_line
                if 405 <= word["x0"] < 491 and re.search(r"\d", str(word["text"]))
            ),
            0.0,
        )
        deposit = next(
            (
                _to_number(pd.Series([word["text"]])).iloc[0]
                for word in first_line
                if 491 <= word["x0"] < 564 and re.search(r"\d", str(word["text"]))
            ),
            0.0,
        )
        if not narration or not withdrawal and not deposit:
            continue
        rows.append(
            {
                "date": pd.to_datetime(start["text"], errors="coerce", dayfirst=dayfirst),
                "description": narration,
                "amount": float(withdrawal or deposit),
                "is_income": bool(deposit and not withdrawal),
            }
        )
    return pd.DataFrame(rows)


def _parse_hdfc_pdf(pdf: object, *, dayfirst: bool) -> ParseResult | None:
    first_page_words = pdf.pages[0].extract_words()  # type: ignore[attr-defined]
    first_headers = [word["top"] for word in first_page_words if str(word["text"]).lower().startswith("withdrawalamt")]
    if not first_headers:
        return None
    # HDFC prints column names on page one only; later pages retain the same
    # coordinates but start directly with the continuation rows.
    default_body_top = max(first_headers) + 8
    frames = [
        _hdfc_page_transactions(page, dayfirst=dayfirst, default_body_top=default_body_top)
        for page in pdf.pages  # type: ignore[attr-defined]
    ]
    frames = [frame for frame in frames if not frame.empty]
    if not frames:
        return None
    transactions = pd.concat(frames, ignore_index=True).dropna(subset=["date"])
    transactions = transactions[transactions["amount"].gt(0) & transactions["description"].ne("")]
    if transactions.empty:
        return None
    return ParseResult(
        transactions.reset_index(drop=True),
        "HDFC PDF statement layout",
        ["Read using HDFC's printed column positions. Please check the transaction preview before analysing."],
    )


def _line_groups(words: list[dict[str, object]], tolerance: float = 2.5) -> list[list[dict[str, object]]]:
    """Group extracted PDF words into visual lines without relying on drawn table rows."""
    groups: list[list[dict[str, object]]] = []
    for word in sorted(words, key=lambda item: (float(item["top"]), float(item["x0"]))):
        if not groups or abs(float(word["top"]) - float(groups[-1][0]["top"])) > tolerance:
            groups.append([word])
        else:
            groups[-1].append(word)
    return groups


def _generic_positioned_pdf(pdf: object, *, dayfirst: bool) -> ParseResult | None:
    """Recover common bank tables from their printed column positions.

    This covers statements whose rows are not represented as PDF table objects: the
    header gives us the date, narration, credit, debit and balance x-coordinates.
    Wrapped narration lines are ignored unless they carry a debit/credit amount.
    """
    rows: list[dict[str, object]] = []
    last_date: pd.Timestamp | None = None
    saw_header = False
    for page in pdf.pages:  # type: ignore[attr-defined]
        words = page.extract_words()  # type: ignore[attr-defined]
        lines = _line_groups(words)
        header_line: list[dict[str, object]] | None = None
        for line in lines:
            line_text = " ".join(str(word["text"]).lower() for word in line)
            if "date" in line_text and any(token in line_text for token in ("description", "narration", "particulars", "details")) and any(
                token in line_text for token in ("debit", "withdrawal", "deposit", "credit")
            ):
                header_line = line
                break
        if header_line is None:
            continue
        saw_header = True
        header_top = float(header_line[0]["top"])
        description_words = [word for word in header_line if str(word["text"]).lower() in {"description", "narration", "particulars", "details"}]
        debit_words = [word for word in header_line if str(word["text"]).lower() in {"debit", "withdrawal", "withdrawals", "dr"}]
        credit_words = [word for word in header_line if str(word["text"]).lower() in {"deposit", "deposits", "credit", "cr"}]
        balance_words = [word for word in header_line if str(word["text"]).lower() in {"balance", "closing balance", "available balance"}]
        if not description_words or not debit_words:
            continue
        description_x = float(description_words[0]["x0"])
        debit_x = float(debit_words[0]["x0"])
        credit_x = float(credit_words[0]["x0"]) if credit_words else debit_x
        balance_x = float(balance_words[0]["x0"]) if balance_words else float("inf")
        description_right = min(debit_x, credit_x)
        debit_left, debit_right = debit_x, balance_x
        credit_left, credit_right = (credit_x, debit_x) if credit_x < debit_x else (float("inf"), float("inf"))

        for line in lines:
            top = float(line[0]["top"])
            # Banks place insurance/legal notices and page furniture beneath the
            # transaction body. They can contain currency-looking numbers.
            if top <= header_top + 4 or top > float(page.height) - 80:  # type: ignore[attr-defined]
                continue
            date_words = [word for word in line if float(word["x0"]) < description_x]
            date_text = " ".join(str(word["text"]) for word in date_words[:3])
            if PDF_DATE.fullmatch(date_text):
                parsed_date = pd.to_datetime(date_text, errors="coerce", dayfirst=dayfirst)
                if not pd.isna(parsed_date):
                    last_date = parsed_date
            narration = " ".join(
                str(word["text"]) for word in line if description_x <= float(word["x0"]) < description_right
            ).strip()
            if narration.upper() in {"TOTAL", "BALANCE FORWARD"} or re.fullmatch(r"[\d,\s]+", narration):
                continue
            debit_words_on_line = [word for word in line if debit_left <= float(word["x0"]) < debit_right]
            credit_words_on_line = [word for word in line if credit_left <= float(word["x0"]) < credit_right]
            debit = float(_to_number(pd.Series([" ".join(str(word["text"]) for word in debit_words_on_line)])).iloc[0])
            credit = float(_to_number(pd.Series([" ".join(str(word["text"]) for word in credit_words_on_line)])).iloc[0])
            if last_date is None or not narration or not (debit or credit):
                continue
            rows.append({"date": last_date, "description": narration, "amount": abs(debit or credit), "is_income": bool(credit and not debit)})
    if not saw_header or not rows:
        return None
    transactions = pd.DataFrame(rows)
    return ParseResult(
        transactions.reset_index(drop=True),
        "position-aware PDF statement layout",
        ["Detected transaction columns from the PDF header. Wrapped narration text may be shortened; check the transaction preview."],
    )


def parse_pdf(contents: bytes, *, dayfirst: bool = True) -> ParseResult:
    """Extract a transaction table from a text-based PDF statement.

    Scanned PDFs intentionally produce a clear error instead of silently inventing rows.
    """
    try:
        import pdfplumber
    except ImportError as error:  # pragma: no cover - dependency is declared
        raise StatementParseError("PDF support is not installed. Run pip install -r requirements.txt.") from error

    try:
        with pdfplumber.open(io.BytesIO(contents)) as pdf:
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
            if len(text.strip()) < 30:
                raise StatementParseError(
                    "This looks like a scanned/image PDF. OCR is not enabled in this version; export CSV or use a text-based statement."
                )
            # HDFC renders a vertical-only table, which pdfplumber collapses into
            # multi-line cells. Use the dedicated reader before generic tables.
            if "WithdrawalAmt." in text and "DepositAmt." in text and "Narration" in text:
                hdfc_result = _parse_hdfc_pdf(pdf, dayfirst=dayfirst)
                if hdfc_result is not None:
                    return hdfc_result
            generic_result = _generic_positioned_pdf(pdf, dayfirst=dayfirst)
            if generic_result is not None:
                return generic_result
            for page in pdf.pages:
                for table in page.extract_tables() or []:
                    table_frame = _pdf_table_to_frame(table)
                    if table_frame is None:
                        continue
                    try:
                        parsed = normalise_frame(table_frame, dayfirst=dayfirst)
                        parsed.source = "PDF transaction table"
                        parsed.notes.append("Extracted from a text-based PDF. Please check the preview before analysing.")
                        return parsed
                    except StatementParseError:
                        continue
    except StatementParseError:
        raise
    except Exception as error:
        raise StatementParseError("We could not read this PDF. It may be password-protected or use an unsupported layout.") from error
    raise StatementParseError(
        "Text was found, but no supported transaction table could be detected. Export CSV from your bank for the most reliable result."
    )
