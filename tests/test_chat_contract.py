import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from domus import db
from domus.config import Settings
from domus.intents import (
    Intent,
    ParsedMessage,
    _executable_intents,
    _parsed_message_from_payload,
    parse_message,
)
from domus.memory import build_household_snapshot
from domus.router import _compose_reply, route_message
from domus.todos import _add_or_merge_todo


def _test_settings(db_path: Path, api_key: str | None = "test-key") -> Settings:
    return Settings(
        telegram_bot_token="test-token",
        openrouter_api_key=api_key,
        openrouter_model="test-model",
        database_path=db_path,
        briefing_hour=8,
        evening_briefing_hour=20,
        quiet_hours_enabled=True,
        quiet_hours_start=22,
        quiet_hours_end=7,
        redaction_enabled=False,
        redaction_patterns=(),
    )


class PayloadContractTests(unittest.TestCase):
    def test_reply_and_intents_payload(self) -> None:
        parsed = _parsed_message_from_payload(
            {
                "reply": "A tomato-garlic sauce is a solid default.",
                "intents": [{"intent": "add_todo", "item": "milk", "category": "shopping"}],
            }
        )
        self.assertEqual(parsed.chat_reply, "A tomato-garlic sauce is a solid default.")
        self.assertEqual(parsed.intents[0].name, "add_todo")
        self.assertEqual(parsed.intents[0].item, "milk")

    def test_chat_only_payload(self) -> None:
        parsed = _parsed_message_from_payload(
            {"reply": "Hi — what's on your mind?", "intents": []}
        )
        self.assertEqual(parsed.chat_reply, "Hi — what's on your mind?")
        self.assertEqual(parsed.intents, [])

    def test_unknown_and_itemless_add_are_dropped(self) -> None:
        parsed = _parsed_message_from_payload(
            {
                "reply": "",
                "intents": [
                    {"intent": "unknown"},
                    {"intent": "add_todo", "item": None},
                    {"intent": "list_todos"},
                ],
            }
        )
        self.assertEqual([intent.name for intent in parsed.intents], ["list_todos"])

    def test_caps_intents_at_eight(self) -> None:
        intents = [
            Intent(name="add_todo", item=f"item-{i}", category="shopping") for i in range(12)
        ]
        self.assertEqual(len(_executable_intents(intents)), 8)

    def test_compose_prefers_handler_then_chat(self) -> None:
        parsed = ParsedMessage(
            intents=[Intent(name="help")],
            chat_reply="Also, garlic and oil is a classic.",
        )
        reply = _compose_reply(
            parsed,
            user_text="help, also sauce?",
            db_path=Path("data/unused.db"),
            created_by="Sebastian",
        )
        self.assertIn("add milk to the list", reply)
        self.assertIn("garlic and oil", reply)

    def test_compose_chat_only(self) -> None:
        parsed = ParsedMessage(intents=[], chat_reply="Carbonara is a good weeknight pasta.")
        reply = _compose_reply(
            parsed,
            user_text="pasta ideas?",
            db_path=Path("data/unused.db"),
            created_by="Sebastian",
        )
        self.assertEqual(reply, "Carbonara is a good weeknight pasta.")


class ParseMessageChatTests(unittest.IsolatedAsyncioTestCase):
    async def test_llm_chat_reply_used_when_rules_unknown(self) -> None:
        settings = _test_settings(Path("data/unused.db"))
        with patch("domus.intents._parse_with_openrouter", new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = ParsedMessage(
                intents=[],
                chat_reply="A simple tomato sauce works well.",
            )
            parsed = await parse_message("what's a good pasta sauce?", settings)
            mock_llm.assert_called_once()
            self.assertEqual(parsed.intents, [])
            self.assertIn("tomato", parsed.chat_reply or "")

    async def test_route_message_chat_only(self) -> None:
        db_path = Path("data/test_chat_contract_route.db")
        if db_path.exists():
            db_path.unlink()
        db.init_db(db_path)
        settings = _test_settings(db_path)
        try:
            with patch("domus.intents._parse_with_openrouter", new_callable=AsyncMock) as mock_llm:
                mock_llm.return_value = ParsedMessage(
                    intents=[],
                    chat_reply="I'm well, thanks for asking.",
                )
                reply = await route_message(
                    "how was your day?",
                    settings,
                    chat_id=100,
                    telegram_user_id=3,
                    display_name="Sebastian",
                )
            self.assertEqual(reply, "I'm well, thanks for asking.")
        finally:
            if db_path.exists():
                db_path.unlink()


class SnapshotTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db_path = Path("data/test_household_snapshot.db")
        if self.db_path.exists():
            self.db_path.unlink()
        db.init_db(self.db_path)

    def tearDown(self) -> None:
        if self.db_path.exists():
            self.db_path.unlink()

    def test_snapshot_lists_open_shopping(self) -> None:
        _add_or_merge_todo(self.db_path, "milk", "Sebastian", due_date=None, category="shopping")
        snapshot = build_household_snapshot(self.db_path, user_id=None)
        self.assertIn("Open shopping:", snapshot)
        self.assertIn("milk", snapshot)


if __name__ == "__main__":
    unittest.main()
