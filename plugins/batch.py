"""
Fast Batch Creator (/batch):
  1. Channel Range Batch (Works with DB Channel AND ANY Private/Public Channel where Bot is Admin!)
  2. Interactive Multi-File Upload Batch (Accepts files, forwards & private channel post links!)
"""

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
    create_batch_link,
    delete_message_ids,
    is_admin,
    reply_temp,
    safe_edit,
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
        "   Send files, forwards, or private channel links right here &amp; click <b>Finish</b>."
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


async def extract_channel_and_msg_id(
    client: Client, msg: Message
) -> Tuple[Optional[int], Optional[int]]:
    """
    Extracts (chat_id, message_id) from:
      • Forwarded post from DB Channel OR ANY Private/Public Channel
      • Private channel link: https://t.me/c/1234567890/45
      • Public channel link:  https://t.me/channel_username/45
      • Raw message ID integer (defaults to DB_CHANNEL_ID)
    """
    if msg.forward_from_chat and msg.forward_from_message_id:
        return msg.forward_from_chat.id, msg.forward_from_message_id

    txt = (msg.text or "").strip()
    if not txt:
        return None, None

    if txt.isdigit():
        return Config.DB_CHANNEL_ID, int(txt)

    priv = re.search(r"t.me/c/(d+)/(d+)", txt)
    if priv:
        return int(f"-100{priv.group(1)}"), int(priv.group(2))

    pub = re.search(r"t.me/([A-Za-z][A-Za-z0-9_]{3,})/(d+)", txt)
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
    text, kb = build_batch_menu()
    await msg.reply_text(text, reply_markup=kb)


@Client.on_callback_query(filters.regex(r"^bat:"))
async def batch_callback_handler(client: Client, cb: CallbackQuery) -> None:
    user_id = cb.from_user.id
    if not can_upload(user_id):
        await cb.answer("🔒 Access denied!", show_alert=True)
        return

    data = cb.data
    if data == "bat:menu":
        t, kb = build_batch_menu()
        await safe_edit(cb, t, kb)
        await cb.answer()
        return

    if data == "bat:range":
        if not is_admin(user_id):
            await cb.answer("🔒 Range batch is Admins only!", show_alert=True)
            return
        USER_STATES[user_id] = {"mode": "batch_range_1", "data": {"cleanup_ids": []}}
        await safe_edit(
            cb,
            "📡 <b>Channel Range Batch — Step 1/2</b>\n\n"
            "Forward the <b>FIRST post</b> OR send its message link from your <b>DB Channel or ANY Private Channel</b> (Bot must be Admin there).\n"
            "<i>Send /cancel to abort.</i>",
        )
        await cb.answer()
        return

    if data == "bat:upload":
        USER_STATES[user_id] = {"mode": "batch_upload", "data": {"msg_ids": [], "cleanup_ids": []}}
        kb = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("✅ Finish & Generate Link", callback_data="bat:finish")],
                [InlineKeyboardButton("❌ Cancel", callback_data="util:close")],
            ]
        )
        await safe_edit(
            cb,
            "📤 <b>Multi-File Batch Upload Active!</b>\n\n"
            "Send files, forwards, or private channel links (<code>t.me/c/...</code>), then tap <b>✅ Finish</b>.",
            kb,
        )
        await cb.answer()
        return

    if data == "bat:finish":
        state = USER_STATES.pop(user_id, None)
        if not state or state.get("mode") != "batch_upload":
            await cb.answer("No active batch session.", show_alert=True)
            return
        ids = state["data"].get("msg_ids", [])
        if not ids:
            await cb.answer("Send at least 1 file first!", show_alert=True)
            USER_STATES[user_id] = state
            return
        await cb.answer("Generating batch link...")
        if db.get_settings().get("temp_msg_auto_delete", True):
            cleanup = state["data"].get("cleanup_ids", [])
            if cleanup:
                await delete_message_ids(client, cb.message.chat.id, cleanup)
        _, primary, raw, shortened = await create_batch_link(ids, user_id, is_range=False)
        await send_link_card(cb.message, primary, raw, shortened, label="Batch", count=len(ids))


async def handle_batch_state(client: Client, msg: Message, state: dict) -> None:
    user_id = msg.from_user.id
    mode = state["mode"]
    cleanup_ids = state["data"].setdefault("cleanup_ids", [])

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

        # Verify bot has access to read that channel
        try:
            test_msg = await client.get_messages(chat_id, first_id)
            if not test_msg or test_msg.empty:
                raise ValueError("Empty or inaccessible message")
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
        cleanup_ids.append(msg.id)
        ch_lbl = "DB Channel" if chat_id == Config.DB_CHANNEL_ID else f"Channel <code>{chat_id}</code>"
        p = await msg.reply_text(
            f"✅ First Post ID: <code>{first_id}</code> ({ch_lbl})\n\n"
            "📡 <b>Step 2/2:</b> Now forward the <b>LAST post</b> or send its link from the <b>same channel</b>."
        )
        cleanup_ids.append(p.id)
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
        cleanup_ids.append(msg.id)
        USER_STATES.pop(user_id, None)
        if db.get_settings().get("temp_msg_auto_delete", True):
            await delete_message_ids(client, msg.chat.id, cleanup_ids)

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
        return

    if mode == "batch_upload":
        # Allow pasting a private/public channel link directly into Multi-File Upload Batch!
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
        kb = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton(f"✅ Finish Batch ({total} files)", callback_data="bat:finish")],
                [InlineKeyboardButton("❌ Cancel", callback_data="util:close")],
            ]
        )
        ack = await msg.reply_text(
            f"📥 Added file <b>#{total}</b>! Send more or tap <b>Finish</b>.",
            reply_markup=kb,
            quote=True,
        )
        cleanup_ids.append(ack.id)
