"""
Fast Batch Creator (/batch):
  1. Channel Range Batch (First + Last DB channel post)
  2. Interactive Multi-File Upload Batch
"""

from typing import Optional, Tuple

from pyrogram import Client, filters
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import Config
from helper.utils import (
    USER_STATES,
    can_upload,
    create_batch_link,
    is_admin,
    safe_edit,
    send_link_card,
    store_message_in_db_channel,
)


def build_batch_menu() -> Tuple[str, InlineKeyboardMarkup]:
    text = (
        "📦 <b>Fast Batch Link Creator</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "1️⃣ <b>Channel Range Batch (Fastest):</b>\n"
        "   Forward the <b>First</b> & <b>Last</b> post from DB Channel.\n\n"
        "2️⃣ <b>Multi-File Upload Batch:</b>\n"
        "   Send multiple files right here & click <b>Finish</b>."
    )
    kb = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("📡 Channel Range Batch", callback_data="bat:range")],
            [InlineKeyboardButton("📤 Multi-File Upload Batch", callback_data="bat:upload")],
            [InlineKeyboardButton("❌ Cancel", callback_data="util:close")],
        ]
    )
    return text, kb


def extract_channel_msg_id(msg: Message) -> Optional[int]:
    if msg.forward_from_chat and msg.forward_from_chat.id == Config.DB_CHANNEL_ID:
        return msg.forward_from_message_id
    if msg.text:
        txt = msg.text.strip()
        if txt.isdigit():
            return int(txt)
        if "t.me/" in txt:
            tail = txt.rstrip("/").split("/")[-1].split("?")[0]
            if tail.isdigit():
                return int(tail)
    return None


@Client.on_message(filters.command("batch") & filters.private)
async def cmd_batch(client: Client, msg: Message) -> None:
    if not can_upload(msg.from_user.id):
        await msg.reply_text("🔒 Only admins can create batch links right now.")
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
        return

    if data == "bat:range":
        if not is_admin(user_id):
            await cb.answer("🔒 Range batch is Admins only!", show_alert=True)
            return
        USER_STATES[user_id] = {"mode": "batch_range_1", "data": {}}
        await safe_edit(
            cb,
            "📡 <b>Channel Range Batch — Step 1/2</b>\n\n"
            "Forward the <b>FIRST message</b> from your DB Channel (or send its link/ID).\n"
            "<i>Send /cancel to abort.</i>",
        )
        return

    if data == "bat:upload":
        USER_STATES[user_id] = {"mode": "batch_upload", "data": {"msg_ids": []}}
        kb = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("✅ Finish & Generate Link", callback_data="bat:finish")],
                [InlineKeyboardButton("❌ Cancel", callback_data="util:close")],
            ]
        )
        await safe_edit(
            cb,
            "📤 <b>Multi-File Batch Upload Active!</b>\n\n"
            "Send or forward your files now, then click <b>✅ Finish & Generate Link</b>.",
            kb,
        )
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
        _, primary, raw, shortened = await create_batch_link(ids, user_id, is_range=False)
        await send_link_card(cb.message, primary, raw, shortened, label="Batch", count=len(ids))


async def handle_batch_state(client: Client, msg: Message, state: dict) -> None:
    user_id = msg.from_user.id
    mode = state["mode"]

    if mode == "batch_range_1":
        first_id = extract_channel_msg_id(msg)
        if not first_id:
            await msg.reply_text("❌ Forward the <b>FIRST post</b> from your DB Channel (or send its ID/link).")
            return
        state["data"]["first_id"] = first_id
        state["mode"] = "batch_range_2"
        await msg.reply_text(
            f"✅ First Post ID: <code>{first_id}</code>\n\n"
            "📡 <b>Step 2/2:</b> Forward the <b>LAST post</b> from your DB Channel."
        )
        return

    if mode == "batch_range_2":
        last_id = extract_channel_msg_id(msg)
        if not last_id:
            await msg.reply_text("❌ Forward the <b>LAST post</b> from your DB Channel (or send its ID/link).")
            return
        first_id = state["data"]["first_id"]
        USER_STATES.pop(user_id, None)
        count = abs(last_id - first_id) + 1
        _, primary, raw, shortened = await create_batch_link(
            [first_id, last_id], user_id, is_range=True
        )
        await send_link_card(msg, primary, raw, shortened, label="Range Batch", count=count)
        return

    if mode == "batch_upload":
        db_id = await store_message_in_db_channel(client, msg)
        state["data"]["msg_ids"].append(db_id)
        total = len(state["data"]["msg_ids"])
        kb = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton(f"✅ Finish Batch ({total} files)", callback_data="bat:finish")],
                [InlineKeyboardButton("❌ Cancel", callback_data="util:close")],
            ]
        )
        await msg.reply_text(
            f"📥 Added file <b>#{total}</b>! Send more or tap <b>Finish</b>.",
            reply_markup=kb,
            quote=True,
        )
