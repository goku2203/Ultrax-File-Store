"""
Automatic Link Generator & Central Private Message Router.
Silent User Mode: When User Replies = OFF (default) and Public Mode = OFF,
normal users sending files, links, texts, or unknown commands receive ZERO reaction/message!
"""

import html
import logging

from pyrogram import Client, filters
from pyrogram.types import Message

from config import Config
from helper.database import db
from helper.utils import (
    USER_STATES,
    can_upload,
    create_single_link,
    encode_b64,
    generate_bot_link,
    get_user_lock,
    is_admin,
    reply_temp,
    send_link_card,
    user_replies_allowed,
)
from plugins.batch import handle_batch_state
from plugins.settings import handle_setting_input
from plugins.template import handle_template_state
from script import Script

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
    "pbroadcast",
    "stats",
    "ping",
    "cancel",
    "addpro",
    "delpro",
    "prolist",
    "myplan",
    "ban",
    "unban",
    "banlist",
]


@Client.on_message(filters.command("genlink") & filters.private)
async def cmd_genlink(client: Client, msg: Message) -> None:
    if not can_upload(msg.from_user.id):
        return

    target = msg.reply_to_message
    if not target:
        await reply_temp(
            client,
            msg,
            "🔗 Reply to any file with <code>/genlink</code> — or just send any file/link directly!",
            delay=8,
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

    if not is_admin(user.id) and await db.is_banned(user.id):
        return

    async with get_user_lock(user.id):
        state = USER_STATES.get(user.id)
        if state:
            mode = state["mode"]
            if mode == "edit_setting":
                await handle_setting_input(client, msg, state["data"])
                return
            if mode.startswith("batch_"):
                await handle_batch_state(client, msg, state)
                return
            if mode.startswith("tpl_"):
                await handle_template_state(client, msg, state)
                return

    # Silent User Gate: Normal users get NO reply & NO reaction unless Admin enables it in /settings!
    if not can_upload(user.id):
        if user_replies_allowed(user.id):
            await reply_temp(client, msg, Script.USER_DEFAULT_REPLY_TXT, delay=8)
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
    txt_body = (msg.text or "").strip()
    has_link = any(prefix in txt_body for prefix in ("http://", "https://", "t.me/"))

    if not has_media and not has_link and not is_admin(user.id):
        return

    status = await msg.reply_text("⚡ <b>Generating instant link...</b>", quote=True)
    try:
        import re as _re

        db_short_id = str(Config.DB_CHANNEL_ID).replace("-100", "", 1)
        db_id = None
        priv_match = _re.search(r"t.me/c/(d+)/(d+)", txt_body)

        if (
            msg.forward_from_chat
            and msg.forward_from_chat.id == Config.DB_CHANNEL_ID
            and msg.forward_from_message_id
        ):
            db_id = msg.forward_from_message_id
        elif f"t.me/c/{db_short_id}/" in txt_body:
            tail = txt_body.split(f"t.me/c/{db_short_id}/", 1)[1].split()[0].split("?")[0].rstrip("/")
            if tail.isdigit():
                db_id = int(tail)
        elif priv_match and not has_media:
            # Support pasting ANY private channel post link (if Bot is Admin there!)
            src_cid = int(f"-100{priv_match.group(1)}")
            src_mid = int(priv_match.group(2))
            fetched = await client.get_messages(src_cid, src_mid)
            if fetched and not fetched.empty:
                _, primary, raw, shortened = await create_single_link(client, fetched, user.id)
                await status.delete()
                await send_link_card(msg, primary, raw, shortened, label="Private Channel Auto")
                return

        if db_id:
            payload = f"get_{encode_b64(str(db_id))}"
            await db.save_link(payload, "single", [db_id], user.id)
            primary, raw, shortened = await generate_bot_link(payload)
        else:
            _, primary, raw, shortened = await create_single_link(client, msg, user.id)

        await status.delete()
        await send_link_card(msg, primary, raw, shortened, label="Auto Instant")
    except Exception as exc:
        logger.error("Auto-link error: %s", exc)
        await status.edit_text(
            f"❌ <b>Failed to store file!</b> Make sure I am Admin in DB Channel.\n"
            f"<code>{html.escape(str(exc))}</code>"
        )
