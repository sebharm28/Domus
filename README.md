# Domus

Telegram household assistant for a shared group chat. See [domus_dev_brief.md](./domus_dev_brief.md) for the full plan. Planning notes and backlog live in [docs/](./docs/).

## Setup

### 1. Telegram bot

1. Message [@BotFather](https://t.me/BotFather) → `/newbot`
2. Copy the API token into `.env` as `TELEGRAM_BOT_TOKEN`
3. `/setprivacy` → your bot → **Disable** (needed for the "Domus" wake word in groups)
4. Add the bot to your shared group

### 2. Environment file

```bash
cp .env.example .env
```

Fill in at least `TELEGRAM_BOT_TOKEN` for the bot. For the **web UI**, add `OPENROUTER_API_KEY` from [openrouter.ai/keys](https://openrouter.ai/keys) — enables native chat when built-in rules don't match (JSON `{reply, intents}`; the program still performs list/meal actions). Without it, basic list and meal commands still work via rules.

### 3. Run the web UI (recommended product surface)

```bash
cd ~/Projects/domus
source .venv/bin/activate
PYTHONPATH=src python ui/server.py    # http://127.0.0.1:8765
```

Open in browser → **Chat** tab for natural-language chat (Home is the daily briefing). Check **Household → Settings** for OpenRouter status.

The API requires a household login. See [Security and households](#security-and-households).

### 4. Run the Telegram bot (optional test harness)

```bash
cd ~/Projects/domus
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=src python -m domus
```

Run only **one** instance at a time.

## Try it

In your group chat:

- `Domus, add milk to the list`
- `Domus, what's on the list?`
- `Domus, check off milk`
- `Domus, remove milk`

## Project layout

```
src/domus/
  bot.py       # Telegram polling and handlers
  config.py    # settings from .env
  db.py        # SQLite schema and queries
  intents.py   # OpenRouter + fallback intent parsing
  router.py    # message routing
  todos.py     # shopping list logic
data/
  domus.db     # created automatically on first run
logs/
  session_*.log  # one conversation log per bot session (not pushed to GitHub)
```

## Security and households

Each household is a separate account. Shopping, tasks, reminders, recipes you add, the meal plan, kitchen notes, bath, and the cleaning plan stay inside that household. The shared Domus recipe catalog (seeded dishes) is still visible to every household.

1. Open the app and choose **Create household**. You set the household name, your name, and a password. You are the admin.
2. In **Household**, copy the invite link (or, as a member, the legacy join code). Someone else opens the link, enters their name, and the household password or a one-time code you generate there.
3. On another device, use **Log in** with the invite link, pick the member, and enter the password or code.
4. **Sign out on this device** drops that browser session. **Sign out all devices** drops every session for that member.

A development seed household is not created unless you set `DOMUS_DEV_SEED=1` before starting the server. Do not use that on a shared machine.

Requests without a valid session get `401 {"error":"unauthorized"}`. These endpoints stay open so someone can get in:

- `POST /api/auth/create-household`
- `POST /api/auth/join`
- `POST /api/auth/login`
- `GET /api/auth/invite` (invite preview: household name and member names)

Login and join are limited to 10 attempts per 10 minutes per IP and household.
