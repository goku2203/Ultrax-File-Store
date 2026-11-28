"""
User Commands: /start, /help, /ping, /cancel
"""

import html
import logging
import time

from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from helper.database import db
from helper.utils import USER_STATES, format_duration, is_admin, runtime
from plugins.delivery import deliver_payload

logger = logging.getLogger("FileStoreBot.Start")


@Client.on_message(filters.command("start") & filters.private)
async def cmd_start(client: Client, msg: Message) -> None:
    user = msg.from_user
    await db.add_user(user.id)
    USER_STATES.pop(user.id, None)

    if not is_admin(user.id) and await db.is_banned(user.id):
        await msg.reply_text("🚫 <b>You are banned from using this bot.</b>")
        return

    args = msg.text.split(maxsplit=1)
    if len(args) > 1:
        payload = args[1].strip()

        if payload.startswith("verify_"):
            token = payload[7:]
            user_doc = await db.get_user(user.id)
            if user_doc.get("verify_token") and user_doc.get("verify_token") == token:
                expire = int(db.get_settings().get("verify_expire", 43200))
                pending = user_doc.get("pending_payload", "")
                await db.mark_verified(user.id, expire)
                await msg.reply_text(
                    f"✅ <b>Verification Successful!</b>\n"
                    f"Unlimited fast access unlocked for <b>{format_duration(expire)}</b>."
                )
                if pending:
                    await deliver_payload(client, msg, pending)
                return
            await msg.reply_text("⚠️ <b>Invalid or expired verification link!</b>")
            return

        await deliver_payload(client, msg, payload)
        return

    settings = db.get_settings()
    first = html.escape(user.first_name or "User")
    last = html.escape(user.last_name or "")
    mention = f"<a href='tg://user?id={user.id}'>{first}</a>"
    username = f"@{user.username}" if user.username else "None"

    try:
        welcome = settings["start_text"].format(
            first=first, last=last, mention=mention, id=user.id, username=username
        )
    except Exception:
        welcome = settings["start_text"]

    buttons = []
    if is_admin(user.id):
        buttons.append(
            [
                InlineKeyboardButton("⚙️ Bot Settings", callback_data="set:home"),
                InlineKeyboardButton("🎬 Post Builder", callback_data="tpl:start_new"),
            ]
        )
        buttons.append(
            [
                InlineKeyboardButton("📦 Create Batch", callback_data="bat:menu"),
                InlineKeyboardButton("📊 Live Stats", callback_data="util:stats"),
            ]
        )
    else:
        buttons.append(
            [
                InlineKeyboardButton("🪪 My Plan", callback_data="util:myplan"),
                InlineKeyboardButton("ℹ️ Help", callback_data="util:help"),
            ]
        )

    kb = InlineKeyboardMarkup(buttons)
    start_pic = settings.get("start_pic", "").strip()
    if start_pic:
        try:
            await msg.reply_photo(photo=start_pic, caption=welcome, reply_markup=kb)
            return
        except Exception as exc:
            logger.warning("Failed sending start_pic: %s", exc)

    await msg.reply_text(welcome, reply_markup=kb, disable_web_page_preview=True)


@Client.on_message(filters.command("help") & filters.private)
async def cmd_help(client: Client, msg: Message) -> None:
    admin_help = ""
    if is_admin(msg.from_user.id):
        admin_help = (
            "\n\n🛠️ <b>Admin Commands:</b>\n"
            "• <b>Send any File / Link</b> — Instant copyable link!\n"
            "• <code>/settings</code> — Master live settings panel\n"
            "• <code>/batch</code> — Range or Multi-File Batch\n"
            "• <code>/post</code> — Quality Template Builder (480p/720p/1080p)\n"
            "• <code>/genlink</code> — Reply to file for link\n"
            "• <code>/addpro</code> / <code>/delpro</code> / <code>/prolist</code> — VIP Users\n"
            "• <code>/ban</code> / <code>/unban</code> / <code>/banlist</code> — Moderation\n"
            "• <code>/broadcast</code> & <code>/pbroadcast</code> (Pin) — Broadcast\n"
            "• <code>/stats</code> | <code>/ping</code> | <code>/cancel</code>"
        )
    await msg.reply_text(
        "📚 <b>How to Use This Bot</b>\n\n"
        "• Click any shared link to receive files immediately.\n"
        "• Use <code>/myplan</code> to check your VIP / Verify status.\n"
        "• Forward received files to <b>Saved Messages</b> before auto-delete!"
        + admin_help
    )


@Client.on_message(filters.command("cancel") & filters.private)
async def cmd_cancel(client: Client, msg: Message) -> None:
    if USER_STATES.pop(msg.from_user.id, None):
        await msg.reply_text("🚫 <b>Active action cancelled.</b>")
    else:
        await msg.reply_text("ℹ️ Nothing active to cancel.")


@Client.on_message(filters.command("ping") & filters.private)
async def cmd_ping(client: Client, msg: Message) -> None:
    t0 = time.perf_counter()
    m = await msg.reply_text("🏓 Pinging...")
    ms = (time.perf_counter() - t0) * 1000
    uptime = format_duration(int(time.time() - runtime.start_time))
    db_mode = "MongoDB ⚡" if db.use_mongo else "SQLite Local ⚡"
    await m.edit_text(
        f"🏓 <b>Pong!</b> <code>{ms:.1f} ms</code>\n"
        f"⏱️ <b>Uptime:</b> <code>{uptime}</code>\n"
        f"🗄️ <b>Database:</b> <code>{db_mode}</code>"
    )
