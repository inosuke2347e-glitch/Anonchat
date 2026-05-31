"""
Admin commands. Restricted to CONFIG["ADMIN_IDS"].
"""
from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, ContextTypes

from config import CONFIG
from matchmaking import matchmaker
import storage


def _is_admin(uid: int) -> bool:
    return uid in CONFIG["ADMIN_IDS"]


async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update.effective_user.id):
        return
    text = (
        "🛠 <b>Admin Panel</b>\n\n"
        "/stats — global stats\n"
        "/muted — list muted users\n"
        "/users — total users\n"
        "/broadcast &lt;msg&gt; — message all users"
    )
    await update.message.reply_html(text)


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update.effective_user.id):
        return
    stats = await storage.load("stats")
    users = await storage.load("users")
    today = datetime.now(timezone.utc).date().isoformat()
    daily = sum(1 for u in users.values() if u.get("last_msg_ts", 0) and
                datetime.fromtimestamp(u["last_msg_ts"], timezone.utc).date().isoformat() == today)
    text = (
        "📈 <b>Global Stats</b>\n\n"
        f"• Total users: <b>{stats.get('total_users', len(users))}</b>\n"
        f"• Active today: <b>{daily}</b>\n"
        f"• Total chats: <b>{stats.get('total_chats', 0)}</b>\n"
        f"• Total matches: <b>{stats.get('total_matches', 0)}</b>\n"
        f"• Total reports: <b>{stats.get('total_reports', 0)}</b>\n"
        f"• Total media shared: <b>{stats.get('total_media', 0)}</b>\n"
        f"• Active chats now: <b>{matchmaker.active_chats()}</b>\n"
        f"• Queue size: <b>{matchmaker.queue_size()}</b>"
    )
    await update.message.reply_html(text)


async def cmd_muted(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update.effective_user.id):
        return
    mutes = await storage.load("mutes")
    now = time.time()
    rows = [f"• <code>{uid}</code> — {int((rec['until'] - now)/60)} min left"
            for uid, rec in mutes.items() if rec.get("until", 0) > now]
    await update.message.reply_html("⛔ <b>Muted users</b>\n\n" + ("\n".join(rows) or "None"))


async def cmd_users(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update.effective_user.id):
        return
    users = await storage.load("users")
    await update.message.reply_html(f"👥 Total users: <b>{len(users)}</b>")


async def cmd_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: /broadcast <message>")
        return
    msg = update.message.text.split(None, 1)[1]
    users = await storage.load("users")
    sent = failed = 0
    for uid in list(users.keys()):
        try:
            await context.bot.send_message(int(uid), msg, parse_mode=ParseMode.HTML)
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.05)  # gentle throttle
    await update.message.reply_html(f"📣 Broadcast done.\nSent: <b>{sent}</b>  Failed: <b>{failed}</b>")


def register(app: Application) -> None:
    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("muted", cmd_muted))
    app.add_handler(CommandHandler("users", cmd_users))
    app.add_handler(CommandHandler("broadcast", cmd_broadcast))
