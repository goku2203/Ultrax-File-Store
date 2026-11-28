"""
UltraFileStoreBot v2.1 Pro — Main Entry Point
Fast, clean, 100% customizable modular Telegram File Store Bot.
Run with: python3 bot.py
"""

import asyncio
import logging
import sys
from datetime import datetime, timedelta, timezone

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
    logger.info("🚀 UltraFileStoreBot v2.1 Pro Started as @%s (ID: %s)", runtime.bot_username, me.id)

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

    # Send "Bot Started" notification to Log Channel (ideal for Render deploys/restarts!)
    ist = timezone(timedelta(hours=5, minutes=30))
    started_at = datetime.now(ist).strftime("%d-%b-%Y %I:%M:%S %p IST")
    startup_msg = Script.BOT_STARTED_LOG_TXT.format(
        bot_username=runtime.bot_username,
        bot_id=me.id,
        db_engine="MongoDB ⚡" if db.use_mongo else "SQLite Local ⚡",
        port=Config.PORT,
        started_at=started_at,
    )
    sent_to_log = await send_log(app, startup_msg)
    if not sent_to_log:
        # Fallback: notify Owner directly on Render deploy if LOG_CHANNEL_ID isn't set yet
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
