# Anonymous Chat Telegram Bot

A production-ready anonymous random chat bot built with `python-telegram-bot` v21.

## Features

- 🔎 Random anonymous matchmaking (queue-based, no self/duplicate matches)
- 💬 Full media relay: text, photos, videos, voice, audio, documents, stickers, video notes, GIFs/animations — captions preserved, identity stripped (uses `copy_message`)
- 👤 **Optional** profile (nickname, age, gender, country, interests) — never asked again once set, never shown to partners
- 🚨 Report system — one report per session, no self-reports, threshold-based **temporary mute only** (no permanent bans)
- 🛡 Rate limiting, mute enforcement, safe disconnect, partner-left notifications
- 🚀 Soft growth prompt after N interactions (configurable), shown once
- 🛠 Admin panel: `/admin /stats /muted /users /broadcast`
- 🧾 Event logging to a Telegram log channel
- 💾 Atomic JSON storage with corruption recovery
- 🩹 Global error handler — bot never crashes on user errors

## Project structure

```
anonchat/
├── bot.py             # entry point
├── config.py          # single source of truth for config + UI strings
├── storage.py         # async JSON storage (atomic, corruption-safe)
├── matchmaking.py     # in-memory matchmaker
├── handlers.py        # user-facing handlers, relay, profile, reports
├── admin.py           # admin commands
├── requirements.txt
├── .env.example
└── data/              # JSON stores (auto-created)
    ├── users.json
    ├── profiles.json
    ├── reports.json
    ├── mutes.json
    ├── sessions.json
    └── stats.json
```

## Run locally

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env — at minimum set BOT_TOKEN and ADMIN_IDS
python bot.py
```

## Deploy on Render

1. Push this folder to a Git repo.
2. On [Render](https://render.com) create a **Background Worker** (not a web service — this bot uses long polling).
3. Settings:
   - **Environment**: Python 3.11
   - **Build command**: `pip install -r requirements.txt`
   - **Start command**: `python bot.py`
4. Add environment variables from `.env.example` (BOT_TOKEN, ADMIN_IDS, channel IDs, etc.).
5. Add a **Persistent Disk** mounted at `/opt/render/project/src/data` (≥ 1 GB) and set `DATA_DIR=/opt/render/project/src/data` so JSON survives restarts.
6. Deploy.

> For webhook mode you'd use a Web Service + `app.run_webhook(...)`. Long-polling on a Background Worker is simpler and fits the JSON-storage design.

## Configuration

Every setting lives in `config.py` (`CONFIG` dict) and can be overridden by `.env`.

| Key | Purpose |
|---|---|
| `BOT_TOKEN` | Bot token from @BotFather |
| `ADMIN_IDS` | Telegram user IDs that can run admin commands |
| `LOG_CHANNEL_ID` | Channel for event logs (bot must be admin there) |
| `MAIN_CHANNEL_ID` / `MAIN_CHANNEL_LINK` | Your community channel — used in growth prompt |
| `SUPPORT_GROUP_ID` | Reserved for support workflows |
| `REPORT_THRESHOLD` | Reports needed to trigger a temp mute (default 12) |
| `TEMP_MUTE_HOURS` | Duration of the temp mute (default 2h) |
| `RATE_LIMIT_SECONDS` | Min seconds between user messages |
| `FORCE_JOIN_AFTER_USAGE` | Show channel CTA after N interactions (once) |

## Safety guarantees

- `copy_message` is used to relay — Telegram strips the original sender, so identity is never exposed.
- No usernames, IDs, phone numbers, or names are ever forwarded to partners.
- No permanent bans — only configurable temporary mutes that auto-expire.
