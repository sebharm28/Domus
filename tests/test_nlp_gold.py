"""Gold-set NLP phrases: actions must extract; chat-only must not fire work intents."""

import unittest

from domus.intents import SOCIAL_INTENT_NAMES, _rules_resolve, has_work_intents

ACTION_CASES: list[tuple[str, str, str | None]] = [
    ("add milk", "add_todo", "milk"),
    ("add milk to the list", "add_todo", "milk"),
    ("add eggs and bread to the list", "add_todo", "eggs"),
    ("we need butter", "add_todo", "butter"),
    ("add 2 milk to the list", "add_todo", "milk"),
    ("bought milk", "complete_todo", "milk"),
    ("check off milk", "complete_todo", "milk"),
    ("remove milk from the list", "remove_todo", "milk"),
    ("show me the shopping list", "list_todos", None),
    ("what's on today?", "daily_briefing", None),
    ("what should I eat for dinner?", "suggest_meal", None),
    ("clear the shopping list", "clear_shopping_list", None),
    ("empty the todo list", "clear_todos", None),
    ("export the list", "export_list", None),
    ("undo", "undo", None),
    ("help", "help", None),
    ("hi", "greeting", None),
    ("thanks", "thanks", None),
    ("add pay rent by friday category admin", "add_todo", "pay rent"),
    ("plan meals for this week", "plan_week", None),
    ("what's missing for dinner?", "missing_ingredients", None),
    ("I like currywurst", "log_preference", "currywurst"),
    ("I'm vegetarian", "update_profile", None),
    ("show my profile", "show_profile", None),
    ("remind me in 5 minutes that the oven is on", "add_relative_reminder", None),
    ("cancel the reminder", "cancel_timer", None),
    ("let's make curry with rice tonight", "plan_meal", None),
    ("I had pasta for dinner", "log_meal", None),
    ("I don't like olives", "log_dispreference", "olives"),
    ("what reminders are set", "list_reminders", None),
]

CHAT_CASES = [
    "how was your day?",
    "what's a good pasta sauce?",
    "tell me a joke",
    "why is the sky blue?",
    "can you explain photosynthesis?",
    "what's the weather like?",
    "I'm bored",
    "any movie recommendations?",
    "write a haiku about apartments",
    "is it going to rain?",
    "how many calories in an apple?",
    "what's 2 plus 2?",
    "tell me about yourself",
    "can we just talk?",
    "what do you think about shared living?",
    "recommend a podcast",
    "how do I stay motivated?",
    "what's your favorite color?",
    "explain how laundry works in general",
    "good vibes only today",
]


class NlpGoldSetTests(unittest.TestCase):
    def test_gold_set_counts(self) -> None:
        self.assertEqual(len(ACTION_CASES), 30)
        self.assertEqual(len(CHAT_CASES), 20)

    def test_action_phrases_extract_expected_intent(self) -> None:
        for phrase, expected, item_contains in ACTION_CASES:
            with self.subTest(phrase=phrase):
                intents = _rules_resolve(phrase)
                self.assertTrue(intents, f"no intents for {phrase!r}")
                self.assertEqual(intents[0].name, expected, phrase)
                if item_contains:
                    self.assertIn(item_contains, (intents[0].item or "").lower(), phrase)

    def test_chat_phrases_extract_zero_work_intents(self) -> None:
        for phrase in CHAT_CASES:
            with self.subTest(phrase=phrase):
                intents = _rules_resolve(phrase)
                work = [intent for intent in intents if intent.name not in SOCIAL_INTENT_NAMES]
                self.assertFalse(has_work_intents(intents), f"{phrase!r} -> {[i.name for i in work]}")
                self.assertTrue(
                    not intents or all(intent.name == "unknown" for intent in intents),
                    f"{phrase!r} -> {[i.name for i in intents]}",
                )


if __name__ == "__main__":
    unittest.main()
