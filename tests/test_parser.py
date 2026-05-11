"""Tests for CSV/XLSX statement parser."""

import io
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from core.parser import statement_parser


class TestStatementParser:
    """Test the CSV/XLSX statement parser."""

    def test_detect_format_csv(self):
        assert statement_parser.detect_format("report.csv") == "csv"
        assert statement_parser.detect_format("report.CSV") == "csv"

    def test_detect_format_xlsx(self):
        assert statement_parser.detect_format("report.xlsx") == "xlsx"
        assert statement_parser.detect_format("report.xls") == "xlsx"

    def test_detect_format_unknown(self):
        assert statement_parser.detect_format("report.pdf") == "unknown"
        assert statement_parser.detect_format("report") == "unknown"

    def test_validate_empty_file(self):
        valid, error = statement_parser.validate_content(b"", "test.csv")
        assert not valid
        assert "пуст" in error.lower()

    def test_validate_unknown_format(self):
        valid, error = statement_parser.validate_content(b"data", "test.pdf")
        assert not valid

    def test_validate_valid_csv(self):
        valid, error = statement_parser.validate_content(
            b"date,description,amount\n2024-01-01,Test,100", "test.csv"
        )
        assert valid

    def test_parse_dataframe_debit_credit(self):
        """Test parsing with separate debit/credit columns."""
        df = pd.DataFrame({
            "date": ["2024-01-15", "2024-01-16"],
            "description": ["Payment received", "Rent paid"],
            "credit": [5000.0, 0.0],
            "debit": [0.0, 2000.0],
        })
        operations = statement_parser._parse_dataframe(df)
        assert len(operations) == 2
        assert operations[0]["type"] == "income"
        assert operations[0]["amount"] == Decimal("5000")
        assert operations[1]["type"] == "expense"
        assert operations[1]["amount"] == Decimal("2000")

    def test_parse_dataframe_amount_with_sign(self):
        """Test parsing with signed amount column."""
        df = pd.DataFrame({
            "date": ["2024-01-15", "2024-01-16"],
            "description": ["Income", "Expense"],
            "amount": [10000.0, -3000.0],
        })
        operations = statement_parser._parse_dataframe(df)
        assert len(operations) == 2
        assert operations[0]["type"] == "income"
        assert operations[0]["amount"] == Decimal("10000")
        assert operations[1]["type"] == "expense"
        assert operations[1]["amount"] == Decimal("3000")

    def test_parse_date_formats(self):
        """Test date parsing from different formats."""
        assert statement_parser._parse_date("2024-01-15") == date(2024, 1, 15)
        assert statement_parser._parse_date("15.01.2024") == date(2024, 1, 15)
        assert statement_parser._parse_date("15/01/2024") == date(2024, 1, 15)

    def test_parse_date_none(self):
        assert statement_parser._parse_date("not a date") is None
        assert statement_parser._parse_date("") is None

    def test_parse_csv_utf8(self):
        """Test CSV parsing with UTF-8 content."""
        csv_content = (
            "дата,описание,дебет,кредит\n"
            "15.01.2024,Оплата от клиента,0,15000\n"
            "16.01.2024,Аренда офиса,5000,0\n"
        )
        operations = statement_parser.parse_csv(csv_content.encode("utf-8"))
        assert len(operations) == 2
        assert operations[0]["type"] == "income"
        assert operations[0]["amount"] == Decimal("15000")
        assert operations[1]["type"] == "expense"
        assert operations[1]["amount"] == Decimal("5000")

    def test_parse_skips_zero_amount_rows(self):
        """Test that rows with zero amount are skipped."""
        df = pd.DataFrame({
            "date": ["2024-01-15"],
            "description": ["Header or empty row"],
            "credit": [0.0],
            "debit": [0.0],
        })
        operations = statement_parser._parse_dataframe(df)
        assert len(operations) == 0

    def test_parse_xlsx(self):
        """Test XLSX parsing."""
        df = pd.DataFrame({
            "date": ["2024-01-15", "2024-01-16"],
            "description": ["Payment", "Expense"],
            "amount": [5000.0, -2000.0],
        })
        output = io.BytesIO()
        df.to_excel(output, index=False, engine="openpyxl")
        content = output.getvalue()

        operations = statement_parser.parse_xlsx(content)
        assert len(operations) == 2
