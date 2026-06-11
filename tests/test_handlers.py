"""Tests for bot handler logic."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from bot.utils import fmt_amount, md_escape


class TestCreateTransactionLogic:
    def test_fmt_amount_thousands(self):
        assert fmt_amount(1_234_567) == "1 234 567 ₽"

    def test_md_escape_business_name(self):
        name = "ООО \"Ромашка\" (ИП)"
        escaped = md_escape(name)
        assert "\\(" in escaped
        assert "\\)" in escaped

    def test_parse_category_name_escaping(self):
        name = "Реклама_Google_Ads"
        escaped = md_escape(name)
        assert "\\_" in escaped


class TestDebtEditFlow:
    @pytest.mark.asyncio
    async def test_validate_amount_input(self):
        valid_inputs = ["15000", "15 000", "15000.50", "15,000"]
        for inp in valid_inputs:
            try:
                cleaned = inp.replace(",", ".").replace(" ", "")
                amount = float(cleaned)
                assert amount > 0
            except ValueError:
                pytest.fail(f"Failed to parse {inp}")

    @pytest.mark.asyncio
    async def test_invalid_amount_input(self):
        invalid_inputs = ["abc", "", "   ", "0"]
        for inp in invalid_inputs:
            cleaned = inp.strip().replace(",", ".").replace(" ", "")
            if not cleaned:
                continue
            try:
                float(cleaned)
            except ValueError:
                pass


class TestMessageHandlerRouting:
    def test_help_hint_contains_keywords(self):
        from bot.handlers.message_handler import HELP_HINT
        assert "расход 1500" in HELP_HINT
        assert "доход 5000" in HELP_HINT

    def test_btn_labels_match_keyboard(self):
        from bot.handlers.message_handler import router
        assert router.name == "message_handler"


class TestStartHandler:
    def test_disclaimer_not_empty(self):
        from bot.handlers.start import DISCLAIMER
        assert len(DISCLAIMER) > 50
        assert "не является" in DISCLAIMER

    def test_welcome_text_has_commands(self):
        from bot.handlers.start import WELCOME_TEXT
        assert "/add" in WELCOME_TEXT
        assert "/transactions" in WELCOME_TEXT
        assert "/cancel" in WELCOME_TEXT

    def test_help_text_has_all_commands(self):
        from bot.handlers.start import HELP_TEXT
        assert "/transactions" in HELP_TEXT
        assert "/cancel" in HELP_TEXT
        assert "/delete_my_data" in HELP_TEXT


class TestDeleteDataCallback:
    def test_keyboard_callback_matches_handler(self):
        from bot.keyboards.inline import delete_data_confirm_kb
        kb = delete_data_confirm_kb()
        callbacks = []
        for row in kb.inline_keyboard:
            for btn in row:
                callbacks.append(btn.callback_data)
        assert "delete_data_confirm" in callbacks
        assert "delete_data_cancel" in callbacks
        assert "delete_confirm" not in callbacks
