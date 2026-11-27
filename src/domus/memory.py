import json
from pathlib import Path

from domus import db
from domus.conversation_log import ConversationLog

_file_log: ConversationLog | None = None


def set_file_log(log: ConversationLog | None) -> None:
    """Attach a session log file (used by ui/server.py during testing)."""
    global _file_log
    _file_log = log


def record_exchange(
    db_path: Path,
    *,
    chat_id: int,
    user_id: int | None,
    user_text: str,
    assistant_text: str,
    intents: list | None = None,
    private_mode: bool = False,
    display_name: str | None = None,
) -> None:
    """Persist a user/assistant turn for long-term context."""
    if private_mode:
        return
    intent_json = None
    if intents:
        intent_json = json.dumps(
            [
                {
                    "name": intent.name,
                    "item": intent.item,
                    "category": intent.category,
                }
                for intent in intents
            ]
        )
    db.record_conversation_turn(
        db_path,
        chat_id=chat_id,
        user_id=user_id,
        role="user",
        text=user_text,
        intent_json=intent_json,
    )
    db.record_conversation_turn(
        db_path,
        chat_id=chat_id,
        user_id=None,
        role="assistant",
        text=assistant_text,
    )
    if _file_log is not None:
        profile = db.get_user_profile(db_path, user_id) if user_id is not None else None
        name = display_name or (profile.display_name if profile else None) or "You"
        apartment = profile.apartment if profile else None
        _file_log.log_exchange(
            name,
            user_text,
            assistant_text,
            apartment=apartment,
            chat_id=chat_id,
            intents_json=intent_json,
        )


def remember_user_fact(
    db_path: Path,
    *,
    user_id: int | None,
    key: str,
    value: str,
    source: str = "conversation",
) -> None:
    if user_id is None:
        return
    db.upsert_memory_fact(db_path, user_id=user_id, fact_key=key, fact_value=value, source=source)


def build_openrouter_context(
    db_path: Path,
    *,
    chat_id: int | None,
    user_id: int | None,
    limit: int = 5,
) -> str:
    """Build a short memory block to inject into the OpenRouter system prompt."""
    lines: list[str] = []

    if user_id is not None:
        profile = db.get_user_profile(db_path, user_id)
        if profile:
            profile_bits: list[str] = [f"name={profile.display_name}"]
            if profile.diet:
                profile_bits.append(f"diet={profile.diet}")
            if profile.apartment:
                profile_bits.append(f"apartment={profile.apartment}")
            if profile.allergies:
                profile_bits.append(f"allergies={profile.allergies}")
            if profile.likes:
                profile_bits.append(f"likes={profile.likes}")
            if profile.dislikes:
                profile_bits.append(f"dislikes={profile.dislikes}")
            lines.append(f"Speaker ({profile.display_name}): " + "; ".join(profile_bits))

        facts = db.list_memory_facts(db_path, user_id=user_id, limit=8)
        if facts:
            fact_line = ", ".join(f"{fact.fact_key}={fact.fact_value}" for fact in facts)
            lines.append(f"Remembered facts: {fact_line}")

    if chat_id is not None:
        turns = db.list_recent_turns(db_path, chat_id=chat_id, limit=limit)
        if turns:
            lines.append("Recent conversation:")
            for turn in reversed(turns):
                speaker = "User" if turn.role == "user" else "Domus"
                lines.append(f"- {speaker}: {turn.text[:160]}")

        context = db.get_chat_context(db_path, chat_id)
        if context and (context.last_intent or context.last_item):
            hint = context.last_intent or "unknown"
            item = context.last_item or "none"
            lines.append(f"Short-term focus: last_intent={hint}, last_item={item!r}")

    if not lines:
        return ""
    return "Household memory (local only):\n" + "\n".join(lines)


def build_household_snapshot(
    db_path: Path,
    *,
    chat_id: int | None = None,
    user_id: int | None = None,
    shopping_limit: int = 10,
    task_limit: int = 10,
) -> str:
    """Compact open-list snapshot so the LLM can fill slots without guessing."""
    from datetime import date as date_cls

    from domus.food_db import get_meal_plan_for_day

    _ = chat_id  # reserved for future member-chat threading
    lines: list[str] = []
    apartment: str | None = None
    if user_id is not None:
        profile = db.get_user_profile(db_path, user_id)
        if profile and profile.apartment:
            apartment = profile.apartment

    shopping = db.list_open_todos(db_path, category="shopping")[:shopping_limit]
    if shopping:
        labels = []
        for todo in shopping:
            qty = f"{todo.quantity}× " if getattr(todo, "quantity", 1) and todo.quantity > 1 else ""
            labels.append(f"{qty}{todo.text}")
        lines.append("Open shopping: " + "; ".join(labels))
    else:
        lines.append("Open shopping: (empty)")

    tasks = [
        todo
        for todo in db.list_open_todos(db_path, apartment=apartment)
        if todo.category != "shopping"
    ][:task_limit]
    if tasks:
        labels = []
        for todo in tasks:
            due = f" due {todo.due_date}" if todo.due_date else ""
            labels.append(f"{todo.text} [{todo.category}]{due}")
        lines.append("Open tasks: " + "; ".join(labels))
    else:
        lines.append("Open tasks: (empty)")

    today = date_cls.today().isoformat()
    try:
        meal = get_meal_plan_for_day(db_path, today, apartment=apartment)
    except Exception:
        meal = None
    if meal and getattr(meal, "dish", None):
        lines.append(f"Today's planned meal: {meal.dish}")

    return "Household snapshot (authoritative, local):\n" + "\n".join(lines)
