"""
DB Channel Auto-Button Automation.
When 'Auto Channel Button' is toggled ON in /settings -> Security,
any new file posted directly in DB_CHANNEL_ID automatically gets a Share/Download button!
"""

import asyncio
import logging
from urllib.parse import quote

from pyrogram import Client, filters
from pyrogram.errors import FloodWait
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import Config
from helper.database import db
from helper.utils import encode_b64, generate_bot_link

logger = logging.getLogger("FileStoreBot.ChannelPost")


@Client.on_message(filters.channel)
async def db_channel_post_watcher(client: Client, msg: Message) -> None:
    if msg.chat.id != Config.DB_CHANNEL_ID:
        return
    if not db.get_settings().get("auto_channel_button", False):
        return
    if msg.reply_markup:
        return

    payload = f"get_{encode_b64(str(msg.id))}"
    await db.save_link(payload, "single", [msg.id], Config.OWNER_ID)
    primary, _, _ = await generate_bot_link(payload)

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("📥 Get File", url=primary),
                InlineKeyboardButton("📤 Share", url=f"https://t.me/share/url?url={quote(primary)}"),
            ]
        ]
    )

    try:
        await asyncio.sleep(0.5)
        await msg.edit_reply_markup(reply_markup=kb)
    except FloodWait as fw:
        await asyncio.sleep(fw.value + 1)
        try:
            await msg.edit_reply_markup(reply_markup=kb)
        except Exception:
            pass
    except Exception as exc:
        logger.debug("Channel post markup skipped: %s", exc)
