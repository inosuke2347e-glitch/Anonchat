"""
User-facing handlers: commands, reply-keyboard buttons, media relay,
profile flow, reporting, and growth prompt.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone, timedelta
from typing import Optional

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.constants import ChatAction, ParseMode
from telegram.error import Forbidden, BadRequest
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from config import CONFIG, TXT
from matchmaking import matchmaker
import storage

log = logging.getLogger(__name__)

# Button labels
BTN_FIND = "🔎 Find Partner"
BTN_NEXT = "⏭ Next Partner"
BTN_STOP = "❌ Stop Chat"
BTN_REPORT = "🚨 Report User"
BTN_PROFILE = "👤 Profile"
BTN_STATS = "📊 My Stats"
BTN_HELP = "❓ Help"


def main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(BTN_FIND), KeyboardButton(BTN_NEXT)],
            [KeyboardButton(BTN_STOP), KeyboardButton(BTN_REPORT)],
            [KeyboardButton(BTN_PROFILE), KeyboardButton(BTN_STATS), KeyboardButton(BTN_HELP)],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


# ---------------------------------------------------------------- helpers ----

async def _log_event(app: Application, text: str) -> None:
    chan = CONFIG["LOG_CHANNEL_ID"]
    if not chan:
        return
    try:
        await app.bot.send_message(chan, text, parse_mode=ParseMode.HTML)
    except Exception as e:  # pragma: no cover
        log.warning("log channel send failed: %s", e)


async def _ensure_user(user_id: int, tg_user) -> dict:
    users = await storage.load("users")
    key = str(user_id)
    is_new = key not in users
    if is_new:
        users[key] = {
            "joined_at": datetime.now(timezone.utc).isoformat(),
            "lang": (tg_user.language_code or "en") if tg_user else "en",
            "interactions": 0,
            "joined_channel": False,
            "msgs_sent": 0,
            "chats_done": 0,
            "reports_received": 0,
            "last_msg_ts": 0.0,
        }
        await storage.save("users")
    return users[key]


async def _is_muted(user_id: int) -> bool:
    mutes = await storage.load("mutes")
    rec = mutes.get(str(user_id))
    if not rec:
        return False
    if time.time() >= rec.get("until", 0):
        mutes.pop(str(user_id), None)
        await storage.save("mutes")
        return False
    return True


async def _bump_interaction(app: Application, user_id: int) -> bool:
    """Increment counter; returns True if growth prompt should be shown now."""
    users = await storage.load("users")
    u = users.get(str(user_id))
    if not u:
        return False
    u["interactions"] = u.get("interactions", 0) + 1
    threshold = CONFIG["FORCE_JOIN_AFTER_USAGE"]
    should_prompt = (
        not u.get("joined_channel", False)
        and CONFIG["MAIN_CHANNEL_LINK"]
        and u["interactions"] == threshold
    )
    await storage.save("users")
    return bool(should_prompt)


async def _send_growth_prompt(update: Update) -> None:
    link = CONFIG["MAIN_CHANNEL_LINK"]
    if not link:
        return
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("🚀 Join Community", url=link),
          InlineKeyboardButton("✅ I Joined", callback_data="growth:joined")]]
    )
    await update.effective_chat.send_message(
        TXT["growth_prompt"], reply_markup=kb, parse_mode=ParseMode.HTML
    )


# ----------------------------------------------------------------- /start ----

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    tg = update.effective_user
    is_new = str(tg.id) not in await storage.load("users")
    await _ensure_user(tg.id, tg)
    if is_new:
        await _log_event(
            context.application,
            f"🆕 <b>New user</b>: <code>{tg.id}</code> (lang {tg.language_code or '?'})",
        )
        stats = await storage.load("stats")
        stats["total_users"] = stats.get("total_users", 0) + 1
        await storage.save("stats")
    await update.message.reply_html(TXT["welcome"], reply_markup=main_keyboard())


# ------------------------------------------------------------- search/stop ----

async def _start_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    if await _is_muted(uid):
        await update.message.reply_html(TXT["muted"])
        return
    if matchmaker.is_chatting(uid):
        await update.message.reply_html(TXT["already_in_chat"])
        return
    if matchmaker.is_searching(uid):
        await update.message.reply_html(TXT["already_searching"])
        return

    partner = await matchmaker.enqueue(uid)
    if partner is None:
        await update.message.reply_html(TXT["searching"])
        return

    # Matched — notify both
    for side in (uid, partner):
        try:
            await context.bot.send_message(side, TXT["matched"], parse_mode=ParseMode.HTML,
                                           reply_markup=main_keyboard())
        except Forbidden:
            # one side blocked the bot — tear down
            await matchmaker.disconnect(side)

    stats = await storage.load("stats")
    stats["total_matches"] = stats.get("total_matches", 0) + 1
    await storage.save("stats")
    await _log_event(context.application, f"💞 Match: <code>{uid}</code> ↔ <code>{partner}</code>")


async def _stop_chat(update: Update, context: ContextTypes.DEFAULT_TYPE,
                     silent: bool = False) -> Optional[int]:
    uid = update.effective_user.id
    was_searching = matchmaker.is_searching(uid)
    partner = await matchmaker.disconnect(uid)

    if partner:
        # count completed chat
        users = await storage.load("users")
        for x in (uid, partner):
            u = users.get(str(x))
            if u:
                u["chats_done"] = u.get("chats_done", 0) + 1
        await storage.save("users")
        stats = await storage.load("stats")
        stats["total_chats"] = stats.get("total_chats", 0) + 1
        await storage.save("stats")

        try:
            await context.bot.send_message(partner, TXT["partner_left"],
                                           parse_mode=ParseMode.HTML,
                                           reply_markup=main_keyboard())
        except Forbidden:
            pass

    if not silent:
        if partner or was_searching:
            await update.message.reply_html(TXT["stopped"], reply_markup=main_keyboard())
        else:
            await update.message.reply_html(TXT["not_in_chat"], reply_markup=main_keyboard())
    return partner


async def cmd_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _start_search(update, context)


async def cmd_next(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _stop_chat(update, context, silent=True)
    await _start_search(update, context)


async def cmd_stop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _stop_chat(update, context)


# ----------------------------------------------------------------- report ----

async def cmd_report(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    sess = matchmaker.session_of(uid)
    if not sess:
        await update.message.reply_html(TXT["no_partner_to_report"])
        return
    partner = matchmaker.partner_of(uid)
    if partner == uid:
        await update.message.reply_html(TXT["report_self"])
        return
    if uid in sess.reports:
        await update.message.reply_html(TXT["report_dup"])
        return
    sess.reports.add(uid)

    reports = await storage.load("reports")
    rec = reports.setdefault(str(partner), {"count": 0, "history": []})
    rec["count"] += 1
    rec["history"].append({"by": uid, "at": time.time()})
    await storage.save("reports")

    users = await storage.load("users")
    pu = users.get(str(partner))
    if pu:
        pu["reports_received"] = pu.get("reports_received", 0) + 1
        await storage.save("users")

    stats = await storage.load("stats")
    stats["total_reports"] = stats.get("total_reports", 0) + 1
    await storage.save("stats")

    await update.message.reply_html(TXT["report_done"])
    await _log_event(
        context.application,
        f"🚨 Report: <code>{partner}</code> reported by <code>{uid}</code> "
        f"(total {rec['count']})",
    )

    # Threshold -> temp mute (NO permanent ban)
    if rec["count"] >= CONFIG["REPORT_THRESHOLD"]:
        mutes = await storage.load("mutes")
        until = time.time() + CONFIG["TEMP_MUTE_HOURS"] * 3600
        mutes[str(partner)] = {"until": until, "reason": "report_threshold"}
        await storage.save("mutes")
        rec["count"] = 0  # reset window
        await storage.save("reports")
        try:
            await context.bot.send_message(partner, TXT["muted"], parse_mode=ParseMode.HTML)
        except Forbidden:
            pass
        await _stop_chat_for(context, partner)
        await _log_event(
            context.application,
            f"⛔ Mute applied to <code>{partner}</code> for "
            f"{CONFIG['TEMP_MUTE_HOURS']}h",
        )


async def _stop_chat_for(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> None:
    partner = await matchmaker.disconnect(user_id)
    if partner:
        try:
            await context.bot.send_message(partner, TXT["partner_left"],
                                           parse_mode=ParseMode.HTML,
                                           reply_markup=main_keyboard())
        except Forbidden:
            pass


# ---------------------------------------------------------------- profile ----

(PF_NICK, PF_AGE, PF_GENDER, PF_COUNTRY, PF_INTERESTS) = range(5)


async def profile_show(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    profiles = await storage.load("profiles")
    p = profiles.get(str(uid))
    if not p:
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("✏️ Create Profile",
                                                          callback_data="profile:edit")]])
        await update.effective_chat.send_message(
            "👤 <b>Profile</b>\n\nYou don't have a profile yet. "
            "Creating one is <i>optional</i> and never shared with partners.",
            parse_mode=ParseMode.HTML, reply_markup=kb)
        return
    text = (
        "👤 <b>Your Profile</b>\n\n"
        f"• Nickname: <b>{p.get('nickname') or '—'}</b>\n"
        f"• Age: <b>{p.get('age') or '—'}</b>\n"
        f"• Gender: <b>{p.get('gender') or '—'}</b>\n"
        f"• Country: <b>{p.get('country') or '—'}</b>\n"
        f"• Interests: <b>{p.get('interests') or '—'}</b>\n\n"
        "<i>This info is private — never sent to chat partners.</i>"
    )
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("✏️ Edit", callback_data="profile:edit"),
                                InlineKeyboardButton("🗑 Delete", callback_data="profile:delete")]])
    await update.effective_chat.send_message(text, parse_mode=ParseMode.HTML, reply_markup=kb)


async def profile_edit_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    await q.message.reply_text("Nickname? (or send /skip)")
    return PF_NICK


async def _pf_step(update: Update, context: ContextTypes.DEFAULT_TYPE, key: str,
                   next_state: int, prompt: str) -> int:
    text = update.message.text.strip()
    if text.lower() != "/skip":
        context.user_data.setdefault("_profile", {})[key] = text[:64]
    await update.message.reply_text(prompt)
    return next_state


async def pf_nick(update, ctx):     return await _pf_step(update, ctx, "nickname", PF_AGE,      "Age? (or /skip)")
async def pf_age(update, ctx):      return await _pf_step(update, ctx, "age",      PF_GENDER,   "Gender? (or /skip)")
async def pf_gender(update, ctx):   return await _pf_step(update, ctx, "gender",   PF_COUNTRY,  "Country? (or /skip)")
async def pf_country(update, ctx):  return await _pf_step(update, ctx, "country",  PF_INTERESTS,"Interests (comma separated)? (or /skip)")


async def pf_interests(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    data = context.user_data.pop("_profile", {})
    if text.lower() != "/skip":
        data["interests"] = text[:128]
    profiles = await storage.load("profiles")
    is_new = str(update.effective_user.id) not in profiles
    profiles[str(update.effective_user.id)] = data
    await storage.save("profiles")
    await update.message.reply_html("✅ Profile saved.", reply_markup=main_keyboard())
    if is_new:
        await _log_event(context.application,
                         f"👤 Profile created: <code>{update.effective_user.id}</code>")
    return ConversationHandler.END


async def pf_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop("_profile", None)
    await update.message.reply_text("Cancelled.", reply_markup=main_keyboard())
    return ConversationHandler.END


async def profile_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await q.answer("Deleted")
    profiles = await storage.load("profiles")
    profiles.pop(str(q.from_user.id), None)
    await storage.save("profiles")
    await q.edit_message_text("🗑 Profile deleted.")


# ------------------------------------------------------------------ stats ----

async def cmd_my_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    users = await storage.load("users")
    u = users.get(str(uid), {})
    joined = u.get("joined_at", "—")[:10]
    text = (
        "📊 <b>Your Stats</b>\n\n"
        f"• Chats completed: <b>{u.get('chats_done', 0)}</b>\n"
        f"• Messages sent: <b>{u.get('msgs_sent', 0)}</b>\n"
        f"• Reports received: <b>{u.get('reports_received', 0)}</b>\n"
        f"• Joined: <b>{joined}</b>"
    )
    await update.message.reply_html(text)


# ------------------------------------------------------------------- help ----

async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_html(TXT["help"])


# ----------------------------------------------------- growth join callback --

async def cb_growth_joined(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    await q.answer("Thanks for joining! 🚀")
    users = await storage.load("users")
    u = users.get(str(q.from_user.id))
    if u:
        u["joined_channel"] = True
        await storage.save("users")
    try:
        await q.edit_message_text("🚀 You're in. Enjoy the community!")
    except BadRequest:
        pass


# ---------------------------------------------------------------- relaying ----

# Allowed media (everything we forward anonymously)
MEDIA_FILTERS = (
    filters.TEXT
    | filters.PHOTO
    | filters.VIDEO
    | filters.VOICE
    | filters.AUDIO
    | filters.Document.ALL
    | filters.Sticker.ALL
    | filters.VIDEO_NOTE
    | filters.ANIMATION
)


async def relay(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message:
        return
    uid = update.effective_user.id

    # button intercepts
    text = update.message.text or ""
    if text in (BTN_FIND,):
        await _start_search(update, context); return
    if text in (BTN_NEXT,):
        await cmd_next(update, context); return
    if text in (BTN_STOP,):
        await cmd_stop(update, context); return
    if text in (BTN_REPORT,):
        await cmd_report(update, context); return
    if text in (BTN_PROFILE,):
        await profile_show(update, context); return
    if text in (BTN_STATS,):
        await cmd_my_stats(update, context); return
    if text in (BTN_HELP,):
        await cmd_help(update, context); return

    # safety: mute check
    if await _is_muted(uid):
        await update.message.reply_html(TXT["muted"])
        return

    # rate limit
    users = await storage.load("users")
    u = users.get(str(uid))
    if u is None:
        await _ensure_user(uid, update.effective_user)
        u = (await storage.load("users")).get(str(uid))
    now = time.time()
    if now - u.get("last_msg_ts", 0) < CONFIG["RATE_LIMIT_SECONDS"]:
        await update.message.reply_html(TXT["rate_limited"])
        return
    u["last_msg_ts"] = now

    partner = matchmaker.partner_of(uid)
    if not partner:
        await update.message.reply_html(TXT["not_in_chat"])
        return

    # typing indicator for partner
    try:
        await context.bot.send_chat_action(partner, ChatAction.TYPING)
    except Exception:
        pass

    # Use copy_message to strip sender identity but preserve media + caption
    try:
        await context.bot.copy_message(
            chat_id=partner,
            from_chat_id=update.effective_chat.id,
            message_id=update.message.message_id,
        )
    except Forbidden:
        # partner blocked the bot
        await context.bot.send_message(uid, TXT["partner_left"],
                                       parse_mode=ParseMode.HTML,
                                       reply_markup=main_keyboard())
        await matchmaker.disconnect(uid)
        return
    except BadRequest as e:
        log.warning("relay failed: %s", e)
        await update.message.reply_text("⚠️ Couldn't deliver that message.")
        return

    # stats + media counter
    u["msgs_sent"] = u.get("msgs_sent", 0) + 1
    await storage.save("users")
    if update.message.text is None:
        stats = await storage.load("stats")
        stats["total_media"] = stats.get("total_media", 0) + 1
        await storage.save("stats")

    # growth prompt at threshold
    if await _bump_interaction(context.application, uid):
        await _send_growth_prompt(update)


# ---------------------------------------------------------------- mute job ----

async def unmute_sweeper(context: ContextTypes.DEFAULT_TYPE) -> None:
    mutes = await storage.load("mutes")
    now = time.time()
    changed = False
    for k in list(mutes.keys()):
        if mutes[k].get("until", 0) <= now:
            mutes.pop(k, None)
            changed = True
    if changed:
        await storage.save("mutes")


# ------------------------------------------------- error handler (no crash) --

async def on_error(update, context) -> None:
    log.exception("Unhandled error: %s", context.error)
    try:
        await _log_event(context.application, f"⚠️ Error: <code>{context.error}</code>")
    except Exception:
        pass


# ---------------------------------------------------------- registration -----

def build_profile_conversation() -> ConversationHandler:
    from telegram.ext import CallbackQueryHandler
    return ConversationHandler(
        entry_points=[CallbackQueryHandler(profile_edit_entry, pattern=r"^profile:edit$")],
        states={
            PF_NICK:      [MessageHandler(filters.TEXT & ~filters.COMMAND, pf_nick)],
            PF_AGE:       [MessageHandler(filters.TEXT & ~filters.COMMAND, pf_age)],
            PF_GENDER:    [MessageHandler(filters.TEXT & ~filters.COMMAND, pf_gender)],
            PF_COUNTRY:   [MessageHandler(filters.TEXT & ~filters.COMMAND, pf_country)],
            PF_INTERESTS: [MessageHandler(filters.TEXT & ~filters.COMMAND, pf_interests)],
        },
        fallbacks=[CommandHandler("cancel", pf_cancel)],
        per_message=False,
        allow_reentry=True,
    )


def register(app: Application) -> None:
    from telegram.ext import CallbackQueryHandler

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("search", cmd_search))
    app.add_handler(CommandHandler("next", cmd_next))
    app.add_handler(CommandHandler("stop", cmd_stop))
    app.add_handler(CommandHandler("report", cmd_report))
    app.add_handler(CommandHandler("profile", profile_show))
    app.add_handler(CommandHandler("stats", cmd_my_stats))
    app.add_handler(CommandHandler("help", cmd_help))

    app.add_handler(build_profile_conversation())
    app.add_handler(CallbackQueryHandler(profile_delete, pattern=r"^profile:delete$"))
    app.add_handler(CallbackQueryHandler(cb_growth_joined, pattern=r"^growth:joined$"))

    app.add_handler(MessageHandler(MEDIA_FILTERS, relay))
    app.add_error_handler(on_error)

    # periodic sweep of expired mutes
    if app.job_queue:
        app.job_queue.run_repeating(unmute_sweeper, interval=300, first=60)
