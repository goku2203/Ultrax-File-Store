# UltraFileStoreBot v2.3 Pro — Main Entry Point
# Run with: python3 bot.py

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
from helper.utils import refill_verify_pool, runtime, send_log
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
        name="UltraFileStoreBot",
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
    logger.info("UltraFileStoreBot v2.3 Pro Started as @%s (ID: %s)", runtime.bot_username, me.id)

    try:
        db_chat = await app.get_chat(Config.DB_CHANNEL_ID)
        logger.info("DB Storage Channel Verified: %s (%s)", db_chat.title, db_chat.id)
    except Exception as exc:
        logger.warning("Could not verify DB_CHANNEL_ID (%s): %s", Config.DB_CHANNEL_ID, exc)

    runner = await start_web_server()

    # Pre-warm Turbo Verify Link Pool in background for instant 0ms verify pages
    asyncio.create_task(refill_verify_pool())

    # Send simple 1-line startup alert to Log Channel
    await send_log(app, Script.BOT_STARTED_LOG_TXT)

    stop_event = asyncio.Event()
    try:
        await stop_event.wait()
    except (KeyboardInterrupt, SystemExit, asyncio.CancelledError):
        pass
    finally:
        logger.info("Shutting down cleanly...")
        await runner.cleanup()
        if runtime.http_session:
            await runtime.http_session.close()
        await app.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
