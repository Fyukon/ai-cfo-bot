"""CSV/XLSX bank statement parser."""

import io
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd
from loguru import logger


class StatementParser:
    """Parse bank statements from CSV and XLSX files."""

    # Common column name patterns for amount detection
    AMOUNT_PATTERNS = [
        "сумма", "amount", "sum", "summa", "сумма операции",
        "сумма в валюте счета", "сумма операции", "оборот",
    ]
    DEBIT_PATTERNS = [
        "дебет", "debit", "расход", "списание", "debit_amount",
    ]
    CREDIT_PATTERNS = [
        "кредит", "credit", "доход", "поступление", "credit_amount", "приход",
    ]
    DATE_PATTERNS = [
        "дата", "date", "дата операции", "дата проводки", "transaction_date",
    ]
    DESCRIPTION_PATTERNS = [
        "назначение", "описание", "description", "назначение платежа",
        "контрагент", "counterparty", "memo", "details",
    ]

    @staticmethod
    def parse_csv(content: bytes) -> list[dict[str, Any]]:
        """Parse CSV bank statement into list of operations."""
        df = pd.read_csv(
            io.BytesIO(content),
            encoding="utf-8",
            sep=None,
            engine="python",
        )
        # Try different encodings if utf-8 fails
        if df.empty or len(df.columns) <= 1:
            for enc in ["cp1251", "windows-1251", "latin-1"]:
                try:
                    df = pd.read_csv(
                        io.BytesIO(content), encoding=enc, sep=None, engine="python"
                    )
                    if len(df.columns) > 1:
                        break
                except Exception:
                    continue

        return StatementParser._parse_dataframe(df)

    @staticmethod
    def parse_xlsx(content: bytes) -> list[dict[str, Any]]:
        """Parse XLSX bank statement into list of operations."""
        df = pd.read_excel(io.BytesIO(content), engine="openpyxl")
        return StatementParser._parse_dataframe(df)

    @staticmethod
    def _parse_dataframe(df: pd.DataFrame) -> list[dict[str, Any]]:
        """Extract operations from a pandas DataFrame."""
        if df.empty:
            return []

        columns_lower = {col.lower().strip(): col for col in df.columns}
        operations = []

        # Detect columns
        date_col = StatementParser._find_column(columns_lower, StatementParser.DATE_PATTERNS)
        desc_col = StatementParser._find_column(
            columns_lower, StatementParser.DESCRIPTION_PATTERNS
        )
        debit_col = StatementParser._find_column(columns_lower, StatementParser.DEBIT_PATTERNS)
        credit_col = StatementParser._find_column(
            columns_lower, StatementParser.CREDIT_PATTERNS
        )
        amount_col = StatementParser._find_column(
            columns_lower, StatementParser.AMOUNT_PATTERNS
        )

        # If no separate debit/credit, use amount column with sign
        for _, row in df.iterrows():
            try:
                operation = StatementParser._parse_row(
                    row, date_col, desc_col, debit_col, credit_col, amount_col
                )
                if operation:
                    operations.append(operation)
            except Exception as e:
                logger.warning(f"Failed to parse row: {e}")
                continue

        return operations

    @staticmethod
    def _find_column(columns: dict[str, str], patterns: list[str]) -> str | None:
        """Find a column name matching one of the patterns."""
        for col_lower, col_original in columns.items():
            for pattern in patterns:
                if pattern in col_lower:
                    return col_original
        return None

    @staticmethod
    def _parse_row(
        row: pd.Series,
        date_col: str | None,
        desc_col: str | None,
        debit_col: str | None,
        credit_col: str | None,
        amount_col: str | None,
    ) -> dict[str, Any] | None:
        """Parse a single row into an operation dict."""
        # Date
        tx_date = None
        if date_col and date_col in row:
            val = row[date_col]
            if pd.notna(val):
                tx_date = StatementParser._parse_date(val)

        # Description
        description = ""
        if desc_col and desc_col in row:
            val = row[desc_col]
            if pd.notna(val):
                description = str(val).strip()

        # Amount and type
        tx_type = "expense"
        amount = Decimal("0")

        if debit_col and debit_col in row and pd.notna(row[debit_col]):
            try:
                amount = Decimal(str(row[debit_col]).replace(",", ".").replace(" ", ""))
                if amount > 0:
                    tx_type = "expense"
            except (InvalidOperation, ValueError):
                pass

        if credit_col and credit_col in row and pd.notna(row[credit_col]):
            try:
                amount = Decimal(str(row[credit_col]).replace(",", ".").replace(" ", ""))
                if amount > 0:
                    tx_type = "income"
            except (InvalidOperation, ValueError):
                pass

        # Fallback to single amount column (sign-based)
        if amount == 0 and amount_col and amount_col in row and pd.notna(row[amount_col]):
            try:
                val = float(str(row[amount_col]).replace(",", ".").replace(" ", ""))
                if val < 0:
                    tx_type = "expense"
                    amount = Decimal(str(abs(val)))
                else:
                    tx_type = "income"
                    amount = Decimal(str(val))
            except (ValueError, InvalidOperation):
                pass

        if amount == 0:
            return None  # Skip rows without amount

        return {
            "type": tx_type,
            "amount": amount,
            "description": description,
            "date": tx_date or date.today(),
            "source": "file_import",
        }

    @staticmethod
    def _parse_date(val: Any) -> date | None:
        """Parse a date value from various formats."""
        if isinstance(val, datetime):
            return val.date()
        if isinstance(val, date):
            return val
        if isinstance(val, str):
            formats = [
                "%Y-%m-%d",
                "%d.%m.%Y",
                "%d/%m/%Y",
                "%m/%d/%Y",
                "%Y.%m.%d",
            ]
            for fmt in formats:
                try:
                    return datetime.strptime(val.strip(), fmt).date()
                except ValueError:
                    continue
        return None

    @staticmethod
    def detect_format(filename: str) -> str:
        """Detect file format from filename."""
        name = filename.lower()
        if name.endswith(".csv"):
            return "csv"
        if name.endswith((".xlsx", ".xls")):
            return "xlsx"
        return "unknown"

    @staticmethod
    def validate_content(content: bytes, filename: str) -> tuple[bool, str]:
        """Validate file before parsing. Returns (is_valid, error_message)."""
        fmt = StatementParser.detect_format(filename)
        if fmt == "unknown":
            return False, "Неподдерживаемый формат. Разрешены только CSV и XLSX."

        if len(content) == 0:
            return False, "Файл пуст."

        if fmt == "csv":
            try:
                text = content.decode("utf-8")
                if len(text.strip().split("\n")) < 2:
                    return False, "CSV-файл должен содержать заголовок и хотя бы одну строку данных."
            except UnicodeDecodeError:
                return False, "Не удалось прочитать CSV. Попробуйте сохранить в UTF-8."

        return True, ""


# Singleton
statement_parser = StatementParser()
