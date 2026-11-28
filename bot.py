"""
UltraFileStoreBot v2.2 Pro — Main Entry Point
Fast, clean, 100% customizable modular Telegram File Store Bot.
Run with: python3 bot.py
"""

import asyncio
import logging
import sys

import aiohttp

if sys.platform != "win32":
    try:
        import uvloop
        uvloop.install()
    except ImportError:
        pass

from pyrogram import Client, enums

from config import Config
from helper.database import db
from helper.utils import runtime, send_log
from script import Script
from web_server import start_web_server

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logging.getLogger("pyrogram").setLevel(logging.WARNING)
logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
logger = logging.getLogger("FileStoreBot")


async def main() -> None:
    Config.validate()
    await db.connect()

    runtime.http_session = aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(limit=100, ttl_dns_cache=300)
    )

    app = Client(
        name="UltraFileStoreBotPro",
        api_id=Config.API_ID,
        api_hash=Config.API_HASH,
        bot_token=Config.BOT_TOKEN,
        workers=Config.WORKERS,
        parse_mode=enums.ParseMode.HTML,
        plugins=dict(root="plugins"),
    )

    await app.start()
    me = await app.get_me()
    runtime.bot_username = me.username or ""
    logger.info("🚀 UltraFileStoreBot v2.2 Pro Started as @%s (ID: %s)", runtime.bot_username, me.id)

    try:
        db_chat = await app.get_chat(Config.DB_CHANNEL_ID)
        logger.info("📦 DB Storage Channel Verified: %s (%s)", db_chat.title, db_chat.id)
    except Exception as exc:
        logger.warning(
            "⚠️ Could not verify DB_CHANNEL_ID (%s): %s — Ensure Bot is Admin!",
            Config.DB_CHANNEL_ID,
            exc,
        )

    runner = await start_web_server()

    # Send simple 1-line "Bot Started Successfully!" message to Log Channel
    startup_msg = Script.BOT_STARTED_LOG_TXT
    sent_to_log = await send_log(app, startup_msg)
    if not sent_to_log:
        try:
            await app.send_message(Config.OWNER_ID, startup_msg, disable_web_page_preview=True)
        except Exception as exc:
            logger.debug("Owner startup notify skipped: %s", exc)

    stop_event = asyncio.Event()
    try:
        await stop_event.wait()
    except (KeyboardInterrupt, SystemExit, asyncio.CancelledError):
        pass
    finally:
        logger.info("🛑 Shutting down bot cleanly...")
        await runner.cleanup()
        if runtime.http_session:
            await runtime.http_session.close()
        await app.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
