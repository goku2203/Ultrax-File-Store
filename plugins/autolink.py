"""
Automatic Link Generator (send any file -> instant link), /genlink & State Router.
"""

import html
import logging

from pyrogram import Client, filters
from pyrogram.types import Message

from config import Config
from database import db
from plugins.batch import handle_batch_state
from plugins.settings import handle_setting_input
from plugins.template import handle_template_state
from utils import (
    USER_STATES,
    can_upload,
    create_single_link,
    encode_b64,
    generate_bot_link,
    get_user_lock,
    is_admin,
    send_link_card,
)

logger = logging.getLogger("FileStoreBot.AutoLink")

RESERVED_COMMANDS = [
    "start",
    "help",
    "settings",
    "batch",
    "genlink",
    "post",
    "template",
    "broadcast",
    "stats",
    "ping",
    "cancel",
]


@Client.on_message(filters.command("genlink") & filters.private)
async def cmd_genlink(client: Client, msg: Message) -> None:
    if not can_upload(msg.from_user.id):
        await msg.reply_text("🔒 Only admins can generate links right now.")
        return

    target = msg.reply_to_message
    if not target:
        await msg.reply_text(
            "🔗 Reply to any file with <code>/genlink</code> — or just send any file directly!"
        )
        return

    if (
        target.forward_from_chat
        and target.forward_from_chat.id == Config.DB_CHANNEL_ID
        and target.forward_from_message_id
    ):
        db_id = target.forward_from_message_id
        payload = f"get_{encode_b64(str(db_id))}"
        await db.save_link(payload, "single", [db_id], msg.from_user.id)
        primary, raw, shortened = await generate_bot_link(payload)
    else:
        _, primary, raw, shortened = await create_single_link(client, target, msg.from_user.id)

    await send_link_card(msg, primary, raw, shortened, label="Single File")


@Client.on_message(filters.private & ~filters.command(RESERVED_COMMANDS))
async def private_message_router(client: Client, msg: Message) -> None:
    user = msg.from_user
    if not user:
        return

    async with get_user_lock(user.id):
        state = USER_STATES.get(user.id)
        if state:
            mode = state["mode"]
            if mode == "edit_setting":
                await handle_setting_input(client, msg, state["data"]["field"])
                return
            if mode.startswith("batch_"):
                await handle_batch_state(client, msg, state)
                return
            if mode.startswith("tpl_"):
                await handle_template_state(client, msg, state)
                return

    # Automatic Single File Link Generation
    if not can_upload(user.id):
        await msg.reply_text(
            "👋 Send me a valid file link to download files!\n"
            "<i>(Direct file upload is restricted to Admins.)</i>"
        )
        return

    has_media = bool(
        msg.document
        or msg.video
        or msg.audio
        or msg.photo
        or msg.animation
        or msg.voice
        or msg.video_note
    )
    if not has_media and not is_admin(user.id):
        return

    status = await msg.reply_text("⚡ <b>Generating instant link...</b>", quote=True)
    try:
        if (
            msg.forward_from_chat
            and msg.forward_from_chat.id == Config.DB_CHANNEL_ID
            and msg.forward_from_message_id
        ):
            db_id = msg.forward_from_message_id
            payload = f"get_{encode_b64(str(db_id))}"
            await db.save_link(payload, "single", [db_id], user.id)
            primary, raw, shortened = await generate_bot_link(payload)
        else:
            _, primary, raw, shortened = await create_single_link(client, msg, user.id)

        await status.delete()
        await send_link_card(msg, primary, raw, shortened, label="Auto Single File")
    except Exception as exc:
        logger.error("Auto-link error: %s", exc)
        await status.edit_text(
            f"❌ <b>Failed to store file!</b> Make sure I am Admin in DB Channel.\n"
            f"<code>{html.escape(str(exc))}</code>"
        )
