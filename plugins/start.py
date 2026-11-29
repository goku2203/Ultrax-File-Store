"""
User & Admin Start Page, Smooth Inline Navigation (start:home / myplan / about / help / admin),
Verify Success Auto-Delete & Silent-Mode Safe Commands.
"""

import html
import logging
import time
from typing import Tuple

from pyrogram import Client, filters
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    User,
)

from helper.database import db
from helper.utils import (
    USER_STATES,
    VERIFY_PROMPT_MSGS,
    VERIFY_SUCCESS_MSGS,
    clear_tracked_prompts,
    delete_message_ids,
    format_duration,
    is_admin,
    reply_temp,
    runtime,
    safe_delete_msg,
    safe_edit,
    schedule_delete_msgs,
    send_log,
    user_replies_allowed,
)
from plugins.delivery import deliver_payload
from plugins.pro_users import build_plan_text
from script import Script

logger = logging.getLogger("FileStoreBot.Start")


def build_start_view(user: User) -> Tuple[str, InlineKeyboardMarkup]:
    """Builds the Start Page text & buttons for either Admin or Normal User."""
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

    if is_admin(user.id):
        buttons = [
            [
                InlineKeyboardButton("⚙️ Bot Settings", callback_data="set:home"),
                InlineKeyboardButton("🎬 Post Builder", callback_data="tpl:start_new"),
            ],
            [
                InlineKeyboardButton("📦 Create Batch", callback_data="bat:menu"),
                InlineKeyboardButton("📊 Live Stats", callback_data="util:stats"),
            ],
        ]
    else:
        # User Side: Strictly 4 clean buttons — My Plan, About, Help, Admin!
        buttons = [
            [
                InlineKeyboardButton(Script.BTN_MY_PLAN, callback_data="start:myplan"),
                InlineKeyboardButton(Script.BTN_ABOUT, callback_data="start:about"),
            ],
            [
                InlineKeyboardButton(Script.BTN_HELP, callback_data="start:help"),
                InlineKeyboardButton(Script.BTN_ADMIN, callback_data="start:admin"),
            ],
        ]

    return welcome, InlineKeyboardMarkup(buttons)


@Client.on_message(filters.command("start") & filters.private)
async def cmd_start(client: Client, msg: Message) -> None:
    user = msg.from_user
    is_new = await db.add_user(user.id)
    USER_STATES.pop(user.id, None)

    if is_new:
        first = html.escape(user.first_name or "User")
        mention = f"<a href='tg://user?id={user.id}'>{first}</a>"
        uname = f"@{user.username}" if user.username else "None"
        await send_log(
            client,
            Script.NEW_USER_LOG_TXT.format(
                mention=mention, user_id=user.id, username=uname
            ),
        )

    args = (msg.text or "").split(maxsplit=1)
    if len(args) > 1 and args[1].strip():
        payload = args[1].strip()

        # Handle Verification Callback (Supports Per-Link & Unlimited Pass + Previous Verify Auto-Delete!)
        if payload.startswith("verify_"):
            token = payload[7:]
            user_doc = await db.get_user(user.id)
            settings = db.get_settings()

            # Immediately auto-delete any previous verify prompt & previous verify success!
            await clear_tracked_prompts(client, VERIFY_PROMPT_MSGS, user.id)
            await clear_tracked_prompts(client, VERIFY_SUCCESS_MSGS, user.id)

            if user_doc.get("verify_token") and user_doc.get("verify_token") == token:
                pending = user_doc.get("pending_payload", "")
                short_mode = settings.get("shortener_mode", "direct")

                if short_mode == "per_link":
                    await db.consume_verify_token(user.id)
                    ok_text = Script.VERIFY_PER_LINK_SUCCESS_TXT
                else:
                    expire = int(settings.get("verify_expire", 43200))
                    await db.mark_verified(user.id, expire)
                    ok_text = Script.VERIFY_SUCCESS_TXT.format(expire=format_duration(expire))

                ok_msg = await msg.reply_text(ok_text)
                VERIFY_SUCCESS_MSGS.setdefault(user.id, []).append((ok_msg.chat.id, ok_msg.id))

                # Auto-Delete 'Verification Successful!' message (Controlled via /settings)
                if settings.get("verify_success_auto_delete", True):
                    ver_del_sec = max(3, int(settings.get("verify_success_delete_time", 15)))
                    schedule_delete_msgs(client, ok_msg.chat.id, [ok_msg.id], ver_del_sec)

                if pending:
                    await deliver_payload(client, msg, pending, verified_once=True)
                return

            await reply_temp(
                client, msg, "⚠️ <b>Invalid or expired verification link!</b>", delay=10
            )
            return

        await deliver_payload(client, msg, payload)
        return

    welcome, kb = build_start_view(user)
    start_pic = db.get_settings().get("start_pic", "").strip()
    if start_pic:
        try:
            await msg.reply_photo(photo=start_pic, caption=welcome, reply_markup=kb)
            return
        except Exception as exc:
            logger.warning("Failed sending start_pic: %s", exc)

    await msg.reply_text(welcome, reply_markup=kb, disable_web_page_preview=True)


@Client.on_callback_query(filters.regex(r"^start:"))
async def start_navigation_callbacks(client: Client, cb: CallbackQuery) -> None:
    """Handles smooth in-place edits for Home, My Plan, About, Help & Admin pages!"""
    action = cb.data.split(":", 1)[1]
    user = cb.from_user
    settings = db.get_settings()

    if action == "home":
        USER_STATES.pop(user.id, None)
        welcome, kb = build_start_view(user)
        await safe_edit(cb, welcome, kb)
        await cb.answer()
        return

    back_kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton(Script.BTN_BACK, callback_data="start:home")]]
    )

    if action == "myplan":
        plan_txt = await build_plan_text(user.id)
        await safe_edit(cb, plan_txt, back_kb)
        await cb.answer()
        return

    if action == "about":
        raw_about = settings.get("about_text", Script.ABOUT_TXT)
        try:
            about_txt = raw_about.format(bot_username=runtime.bot_username)
        except Exception:
            about_txt = raw_about
        await safe_edit(cb, about_txt, back_kb)
        await cb.answer()
        return

    if action == "help":
        help_txt = settings.get("help_text", Script.HELP_TXT)
        await safe_edit(cb, help_txt, back_kb)
        await cb.answer()
        return

    if action == "admin":
        admin_txt = settings.get("admin_text", Script.ADMIN_TXT)
        contact_url = (settings.get("admin_contact_url") or Script.ADMIN_CONTACT_URL).strip()
        rows = []
        if contact_url.startswith("http"):
            rows.append([InlineKeyboardButton("📩 Contact Admin", url=contact_url)])
        rows.append([InlineKeyboardButton(Script.BTN_BACK, callback_data="start:home")])
        await safe_edit(cb, admin_txt, InlineKeyboardMarkup(rows))
        await cb.answer()


@Client.on_message(filters.command("help") & filters.private)
async def cmd_help(client: Client, msg: Message) -> None:
    if not user_replies_allowed(msg.from_user.id):
        return
    if is_admin(msg.from_user.id):
        admin_help = (
            "🛠️ <b>Admin Commands:</b>\n"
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
        await msg.reply_text(admin_help)
    else:
        await msg.reply_text(db.get_settings().get("help_text", Script.HELP_TXT))


@Client.on_message(filters.command("cancel") & filters.private)
async def cmd_cancel(client: Client, msg: Message) -> None:
    if not user_replies_allowed(msg.from_user.id):
        return
    s = db.get_settings()
    del_on = bool(s.get("settings_auto_delete", True))
    state = USER_STATES.pop(msg.from_user.id, None)
    if state:
        # Clean up any hanging prompt or builder messages + /cancel command
        ids_to_clean = list(state.get("data", {}).get("cleanup_ids", []))
        prompt_id = state.get("data", {}).get("prompt_msg_id")
        if prompt_id:
            ids_to_clean.append(prompt_id)
        if ids_to_clean:
            await delete_message_ids(client, msg.chat.id, ids_to_clean)
        if del_on:
            await safe_delete_msg(msg)

        # Honor Settings ON/OFF toggle & Custom Cancel Message!
        if s.get("cancel_msg_enabled", True):
            cancel_txt = s.get("cancel_msg", Script.CANCEL_TXT)
            toast = await client.send_message(msg.chat.id, cancel_txt)
            if del_on or s.get("temp_msg_auto_delete", True):
                schedule_delete_msgs(client, toast.chat.id, [toast.id], int(s.get("settings_delete_time", 5)))
    else:
        if del_on:
            await safe_delete_msg(msg)
        if s.get("cancel_msg_enabled", True):
            await reply_temp(client, msg, "ℹ️ Nothing active to cancel.", delete_user_msg=False)


@Client.on_message(filters.command("ping") & filters.private)
async def cmd_ping(client: Client, msg: Message) -> None:
    if not user_replies_allowed(msg.from_user.id):
        return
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
    if db.get_settings().get("temp_msg_auto_delete", True):
        schedule_delete_msgs(client, m.chat.id, [m.id, msg.id], 15)
