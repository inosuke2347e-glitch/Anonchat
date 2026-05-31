"""
Entry point. Boots the application, loads stores, registers handlers,
and runs long-polling.
"""
from __future__ import annotations

import asyncio
import logging

from telegram.ext import Application, ApplicationBuilder, Defaults
from telegram.constants import ParseMode

from config import CONFIG
import storage
import handlers
import admin


logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("anonchat")


async def _post_init(app: Application) -> None:
    await storage.init_all()
    log.info("Storage initialized.")


async def _post_shutdown(app: Application) -> None:
    await storage.flush_all()
    log.info("Storage flushed.")


def build_app() -> Application:
    token = CONFIG["BOT_TOKEN"]
    if not token:
        raise SystemExit("BOT_TOKEN missing. Set it in .env")

    defaults = Defaults(parse_mode=ParseMode.HTML, block=False)
    app = (
        ApplicationBuilder()
        .token(token)
        .defaults(defaults)
        .post_init(_post_init)
        .post_shutdown(_post_shutdown)
        .concurrent_updates(True)
        .build()
    )

    # Admin first so /stats resolves to admin handler for admins
    admin.register(app)
    handlers.register(app)
    return app


def main() -> None:
    app = build_app()
    log.info("Bot starting…")
    app.run_polling(drop_pending_updates=True, allowed_updates=None)


if __name__ == "__main__":
    main()
