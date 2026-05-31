"""
Central configuration.
All tunable values live here. No hardcoded values elsewhere.
Values can be overridden via environment variables (.env).
"""
import os
from dotenv import load_dotenv

load_dotenv()


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _int_list(name: str) -> list[int]:
    raw = os.getenv(name, "")
    out: list[int] = []
    for piece in raw.replace(";", ",").split(","):
        piece = piece.strip()
        if piece.lstrip("-").isdigit():
            out.append(int(piece))
    return out


CONFIG = {
    # ---- Telegram ----
    "BOT_TOKEN": os.getenv("BOT_TOKEN", ""),
    "ADMIN_IDS": _int_list("ADMIN_IDS"),

    # ---- Channels / groups ----
    "LOG_CHANNEL_ID": os.getenv("LOG_CHANNEL_ID", ""),
    "MAIN_CHANNEL_ID": os.getenv("MAIN_CHANNEL_ID", ""),
    "MAIN_CHANNEL_LINK": os.getenv("MAIN_CHANNEL_LINK", ""),
    "SUPPORT_GROUP_ID": os.getenv("SUPPORT_GROUP_ID", ""),

    # ---- Moderation ----
    "REPORT_THRESHOLD": _int("REPORT_THRESHOLD", 12),
    "TEMP_MUTE_HOURS": _int("TEMP_MUTE_HOURS", 2),
    "RATE_LIMIT_SECONDS": _int("RATE_LIMIT_SECONDS", 1),

    # ---- Growth ----
    "FORCE_JOIN_AFTER_USAGE": _int("FORCE_JOIN_AFTER_USAGE", 15),

    # ---- Storage ----
    "DATA_DIR": os.getenv("DATA_DIR", "data"),
}


# UI strings (centralized so style stays consistent)
TXT = {
    "welcome": (
        "✨ <b>Welcome to Anonymous Chat</b> ✨\n\n"
        "Meet random strangers from around the world — completely anonymously.\n"
        "No names. No numbers. Just real conversations.\n\n"
        "Tap <b>🔎 Find Partner</b> to begin."
    ),
    "searching": "🔎 <b>Searching for a partner…</b>\nWe'll connect you as soon as someone's available.",
    "matched": (
        "🎉 <b>You're now connected to a stranger!</b>\n\n"
        "• Be kind and respectful.\n"
        "• Use 🚨 Report if something feels wrong.\n"
        "• Tap ⏭ Next to find someone new, or ❌ Stop to end."
    ),
    "partner_left": "👋 <b>Your partner left the chat.</b>\nTap 🔎 Find Partner to meet someone new.",
    "stopped": "❌ <b>Chat ended.</b>\nReady whenever you are.",
    "not_in_chat": "ℹ️ You're not in a chat right now. Tap 🔎 <b>Find Partner</b>.",
    "already_searching": "⏳ Already searching… hang tight.",
    "already_in_chat": "💬 You're already chatting. Tap ⏭ Next or ❌ Stop first.",
    "muted": "⛔ You are temporarily muted due to multiple reports. Please try again later.",
    "rate_limited": "🐢 Slow down a bit — you're sending messages too fast.",
    "report_done": "✅ Report received. Thank you for helping keep the community safe.",
    "report_dup": "ℹ️ You've already reported this partner.",
    "report_self": "🙃 You can't report yourself.",
    "no_partner_to_report": "ℹ️ You're not chatting with anyone to report.",
    "growth_prompt": (
        "🔥 <b>Enjoying the bot?</b>\n\n"
        "Join our official community for updates, events, and premium features."
    ),
    "help": (
        "<b>How it works</b>\n\n"
        "🔎 <b>Find Partner</b> — match with a random stranger\n"
        "⏭ <b>Next</b> — leave current chat & find a new one\n"
        "❌ <b>Stop</b> — end the current chat\n"
        "🚨 <b>Report</b> — report abusive behavior\n"
        "👤 <b>Profile</b> — optional info shown to no one but you\n"
        "📊 <b>My Stats</b> — your activity\n\n"
        "Your identity is never shared. Stay safe ✨"
    ),
}
