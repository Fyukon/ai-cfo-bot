"""Tests for bot/utils.py."""

import pytest
from bot.utils import fmt_amount, md_escape, fmt_delta


class TestFmtAmount:
    def test_positive(self):
        assert fmt_amount(1500) == "1 500 ₽"

    def test_large_number(self):
        assert fmt_amount(1_234_567.89) == "1 234 568 ₽"

    def test_zero(self):
        assert fmt_amount(0) == "0 ₽"

    def test_negative(self):
        assert fmt_amount(-500) == "-500 ₽"

    def test_float(self):
        assert fmt_amount(1500.5) == "1 500 ₽"


class TestMdEscape:
    def test_underscore(self):
        assert md_escape("test_name") == r"test\_name"

    def test_asterisk(self):
        assert md_escape("bold*text") == r"bold\*text"

    def test_square_brackets(self):
        assert md_escape("text[link]") == r"text\[link\]"

    def test_multiple_chars(self):
        escaped = md_escape("ООО_Ромашка (премиум)")
        assert "_" not in escaped.replace("\\_", "")
        assert "(" not in escaped.replace("\\(", "")

    def test_plain_text(self):
        assert md_escape("hello world") == "hello world"

    def test_backtick(self):
        assert md_escape("`code`") == r"\`code\`"

    def test_tilde(self):
        assert md_escape("~strikethrough~") == r"\~strikethrough\~"


class TestFmtDelta:
    def test_positive(self):
        result = fmt_delta({"amount": 5000, "percent": 25})
        assert "📈" in result
        assert "+5 000 ₽" in result
        assert "+25%" in result

    def test_negative(self):
        result = fmt_delta({"amount": -5000, "percent": -25})
        assert "📉" in result
        assert "-5 000 ₽" in result
        assert "-25%" in result

    def test_zero(self):
        result = fmt_delta({"amount": 0, "percent": 0})
        assert "без изменений" in result
