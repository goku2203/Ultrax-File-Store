# Fast Batch Creator (/batch):
# 1. Channel Range Batch (DB Channel OR ANY Private/Public Channel where Bot is Admin)
# 2. Clean Multi-File Upload Batch (auto-deletes uploaded files & updates same button in-place!)

import asyncio
import re
from typing import Optional, Tuple

from pyrogram import Client, filters
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import Config
from helper.database import db
from helper.utils import (
    USER_STATES,
    can_upload,
    clear_input_prompts,
    create_batch_link,
    get_user_lock,
    is_admin,
    refill_verify_pool,
    reply_temp,
    safe_delete_msg,
    safe_edit,
    update_input_panel,
    send_link_card,
    store_message_in_db_channel,
)
from script import Script


def build_batch_menu() -> Tuple[str, InlineKeyboardMarkup]:
    text = (
        "📦 <b>Fast Batch Link Creator</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "1️⃣ <b>Channel Range Batch (Fastest):</b>\n"
        "   Forward the <b>First</b> &amp; <b>Last</b> post (or send links) from your <b>DB Channel OR ANY Private Channel</b> where I am Admin!\n\n"
        "2️⃣ <b>Multi-File Upload Batch:</b>\n"
        "   Send files, forwards, or private channel links — auto-saved &amp; auto-cleaned live!"
    )
    kb = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📡 Channel Range Batch", callback_data="bat:range")],
            [InlineKeyboardButton("📤 Multi-File Upload Batch", callback_data="bat:upload")],
            [
                InlineKeyboardButton(Script.BTN_BACK, callback_data="start:home"),
                InlineKeyboardButton(Script.BTN_CLOSE, callback_data="util:close"),
            ],
        ]
    )
    return text, kb


def range_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton("❌ Cancel", callback_data="bat:back")]])


def build_upload_panel(count: int) -> Tuple[str, InlineKeyboardMarkup]:
    if count > 0:
        text = (
            "📤 <b>Multi-File Batch Upload Active!</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"📥 <b>Files Saved:</b> <code>{count}</code>\n\n"
            "<i>Keep sending/forwarding files (auto-deleted from chat) or tap Finish below!</i>"
        )
        finish_lbl = f"✅ Finish Batch ({count} file{'s' if count != 1 else ''})"
    else:
        text = (
            "📤 <b>Multi-File Batch Upload Active!</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "Send files, forwards, or private channel links (<code>t.me/c/...</code>).\n"
            "<i>Each file is auto-deleted after saving and the Finish counter updates right here!</i>"
        )
        finish_lbl = "✅ Finish & Generate Link"

    kb = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(finish_lbl, callback_data="bat:finish")],
            [
                InlineKeyboardButton(Script.BTN_BACK, callback_data="bat:back"),
                InlineKeyboardButton("❌ Cancel", callback_data="bat:close"),
            ],
        ]
    )
    return text, kb


async def extract_channel_and_msg_id(
    client: Client, msg: Message
) -> Tuple[Optional[int], Optional[int]]:
    if msg.forward_from_chat and msg.forward_from_message_id:
        return msg.forward_from_chat.id, msg.forward_from_message_id

    txt = (msg.text or "").strip()
    if not txt:
        return None, None

    if txt.isdigit():
        return Config.DB_CHANNEL_ID, int(txt)

    priv = re.search(r"t\.me/c/(\d+)/(\d+)", txt)
    if priv:
        return int(f"-100{priv.group(1)}"), int(priv.group(2))

    pub = re.search(r"t\.me/([A-Za-z][A-Za-z0-9_]{3,})/(\d+)", txt)
    if pub:
        try:
            chat = await client.get_chat(pub.group(1))
            return chat.id, int(pub.group(2))
        except Exception:
            return None, None

    return None, None


@Client.on_message(filters.command("batch") & filters.private)
async def cmd_batch(client: Client, msg: Message) -> None:
    if not can_upload(msg.from_user.id):
        return
    await clear_input_prompts(client, msg.chat.id, msg.from_user.id)
    text, kb = build_batch_menu()
    await msg.reply_text(text, reply_markup=kb)
    if db.get_settings().get("temp_msg_auto_delete", True):
        await safe_delete_msg(msg)


@Client.on_callback_query(filters.regex(r"^bat:"))
async def batch_callback_handler(client: Client, cb: CallbackQuery) -> None:
    user_id = cb.from_user.id
    if not can_upload(user_id):
        await cb.answer("🔒 Access denied!", show_alert=True)
        return

    async with get_user_lock(user_id):
        await _batch_action(client, cb, user_id)


async def _batch_action(client: Client, cb: CallbackQuery, user_id: int) -> None:
    data = cb.data
    if data in ("bat:back", "bat:close", "bat:finish"):
        state = USER_STATES.get(user_id)
        if (not state or not state["mode"].startswith("batch_")
                or state["data"].get("panel_msg_id") != cb.message.id):
            await cb.answer("No active batch session.", show_alert=True)
            return
        if data == "bat:close":
            await clear_input_prompts(client, cb.message.chat.id, user_id)
            await cb.answer("Cancelled")
            return
        if data == "bat:back":
            USER_STATES.pop(user_id, None)
            data = "bat:menu"

    if data == "bat:menu":
        t, kb = build_batch_menu()
        await safe_edit(cb, t, kb)
        await cb.answer()
        return

    if data == "bat:range":
        if not is_admin(user_id):
            await cb.answer("🔒 Range batch is Admins only!", show_alert=True)
            return
        await clear_input_prompts(client, cb.message.chat.id, user_id)
        USER_STATES[user_id] = {
            "mode": "batch_range_1",
            "data": {
                "panel_chat_id": cb.message.chat.id,
                "panel_msg_id": cb.message.id,
                "panel_is_media": bool(cb.message.media),
            },
        }
        await safe_edit(
            cb,
            "📡 <b>Channel Range Batch — Step 1/2</b>\n\n"
            "Forward the <b>FIRST post</b> OR send its message link from your <b>DB Channel or ANY Private Channel</b> (Bot must be Admin there).\n"
            "<i>Tap Cancel or send /cancel to abort.</i>",
            range_keyboard(),
        )
        await cb.answer()
        return

    if data == "bat:upload":
        await clear_input_prompts(client, cb.message.chat.id, user_id)
        t, kb = build_upload_panel(0)
        await safe_edit(cb, t, kb)
        USER_STATES[user_id] = {
            "mode": "batch_upload",
            "data": {
                "msg_ids": [],
                "panel_chat_id": cb.message.chat.id,
                "panel_msg_id": cb.message.id,
                "panel_is_media": bool(cb.message.media),
            },
        }
        await cb.answer("Send files now!")
        return

    if data == "bat:finish":
        if state["mode"] != "batch_upload":
            await cb.answer("No active batch session.", show_alert=True)
            return
        ids = state["data"].get("msg_ids", [])
        if not ids:
            await cb.answer("Send at least 1 file first!", show_alert=True)
            return
        await cb.answer("Generating batch link...")
        _, primary, raw, shortened = await create_batch_link(ids, user_id, is_range=False)
        await send_link_card(cb.message, primary, raw, shortened, label="Batch", count=len(ids))
        USER_STATES.pop(user_id, None)
        if state["data"].get("panel_is_media"):
            await safe_edit(cb, *build_batch_menu())
        else:
            await safe_delete_msg(cb.message)
        asyncio.create_task(refill_verify_pool())


async def handle_batch_state(client: Client, msg: Message, state: dict) -> None:
    user_id = msg.from_user.id
    mode = state["mode"]

    if mode == "batch_range_1":
        chat_id, first_id = await extract_channel_and_msg_id(client, msg)
        if not chat_id or not first_id:
            await reply_temp(
                client,
                msg,
                "❌ Forward the <b>FIRST post</b> or send its link (<code>t.me/c/.../id</code>) from DB or Private Channel.",
                delete_user_msg=True,
            )
            return

        try:
            test_msg = await client.get_messages(chat_id, first_id)
            if not test_msg or test_msg.empty:
                raise ValueError("Empty or inaccessible")
        except Exception:
            await reply_temp(
                client,
                msg,
                f"❌ Cannot read channel <code>{chat_id}</code>! Make sure I am an <b>Admin</b> in that private channel.",
                delay=8,
                delete_user_msg=True,
            )
            return

        state["data"]["source_chat_id"] = chat_id
        state["data"]["first_id"] = first_id
        state["mode"] = "batch_range_2"
        await safe_delete_msg(msg)
        ch_lbl = "DB Channel" if chat_id == Config.DB_CHANNEL_ID else f"Channel <code>{chat_id}</code>"
        await update_input_panel(
            client, msg.chat.id, state["data"],
            f"✅ First Post ID: <code>{first_id}</code> ({ch_lbl})\n\n"
            "📡 <b>Step 2/2:</b> Now forward the <b>LAST post</b> or send its link from the <b>same channel</b>.",
            range_keyboard(),
        )
        return

    if mode == "batch_range_2":
        chat_id, last_id = await extract_channel_and_msg_id(client, msg)
        if not chat_id or not last_id:
            await reply_temp(
                client,
                msg,
                "❌ Forward the <b>LAST post</b> or send its link from the same channel.",
                delete_user_msg=True,
            )
            return

        src_chat_id = state["data"]["source_chat_id"]
        if chat_id != src_chat_id:
            await reply_temp(
                client,
                msg,
                f"❌ Both posts must be from the <b>same channel</b> (<code>{src_chat_id}</code>)!",
                delete_user_msg=True,
            )
            return

        first_id = state["data"]["first_id"]
        count = abs(last_id - first_id) + 1
        if src_chat_id == Config.DB_CHANNEL_ID:
            _, primary, raw, shortened = await create_batch_link(
                [first_id, last_id], user_id, is_range=True
            )
            label = "Range Batch"
        else:
            _, primary, raw, shortened = await create_batch_link(
                [src_chat_id, first_id, last_id],
                user_id,
                link_type="batch_channel_range",
            )
            label = "Private Channel Batch"

        await send_link_card(msg, primary, raw, shortened, label=label, count=count)
        USER_STATES.pop(user_id, None)
        await safe_delete_msg(msg)
        await update_input_panel(client, msg.chat.id, state["data"], *build_batch_menu())
        asyncio.create_task(refill_verify_pool())
        return

    if mode == "batch_upload":
        src_chat_id, src_msg_id = await extract_channel_and_msg_id(client, msg)
        if src_chat_id and src_msg_id and not msg.media and not msg.forward_from_chat:
            if src_chat_id == Config.DB_CHANNEL_ID:
                db_id = src_msg_id
            else:
                try:
                    fetched = await client.get_messages(src_chat_id, src_msg_id)
                    if not fetched or fetched.empty:
                        raise ValueError("Not accessible")
                    db_id = await store_message_in_db_channel(client, fetched)
                except Exception:
                    await reply_temp(
                        client,
                        msg,
                        "❌ Cannot fetch that private channel link! Add me as Admin there first.",
                        delete_user_msg=True,
                    )
                    return
        else:
            db_id = await store_message_in_db_channel(client, msg)

        state["data"]["msg_ids"].append(db_id)
        total = len(state["data"]["msg_ids"])

        await safe_delete_msg(msg)

        await update_input_panel(client, msg.chat.id, state["data"], *build_upload_panel(total))
