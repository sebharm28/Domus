from domus.config import Settings
from domus import db
from domus.intents import Intent, has_work_intents, parse_message
from domus.memory import record_exchange
from domus.todos import handle_intents


def _compose_reply(parsed, *, user_text: str, **handler_kwargs) -> str:
    """Execute validated intents in code; use the LLM sentence only for chat."""
    intents = [intent for intent in parsed.intents if intent.name != "unknown"]
    chat_reply = (parsed.chat_reply or "").strip() or None

    if has_work_intents(intents):
        action_reply = handle_intents(
            intents,
            user_text=user_text,
            **handler_kwargs,
        )
        if chat_reply:
            return f"{action_reply}\n\n{chat_reply}"
        return action_reply

    if chat_reply:
        return chat_reply

    return handle_intents(
        intents or [Intent(name="unknown")],
        user_text=user_text,
        **handler_kwargs,
    )


async def route_message(
    text: str,
    settings: Settings,
    *,
    chat_id: int,
    telegram_user_id: int,
    display_name: str,
    username: str | None = None,
    private_mode: bool = False,
) -> str:
    db.upsert_user_profile(
        settings.database_path,
        telegram_user_id,
        display_name,
        username=username,
    )
    parsed = await parse_message(
        text,
        settings,
        private_mode=private_mode,
        db_path=settings.database_path,
        chat_id=chat_id,
        user_id=telegram_user_id,
    )
    reply = _compose_reply(
        parsed,
        user_text=text,
        db_path=settings.database_path,
        created_by=display_name,
        chat_id=chat_id,
        telegram_user_id=telegram_user_id,
    )
    record_exchange(
        settings.database_path,
        chat_id=chat_id,
        user_id=telegram_user_id,
        user_text=text,
        assistant_text=reply,
        intents=parsed.intents,
        private_mode=private_mode,
        display_name=display_name,
    )
    if private_mode and reply.startswith("I'm not sure"):
        return (
            f"{reply}\n\n(Private mode: I only use local rules here, not OpenRouter.)"
        )
    return reply
