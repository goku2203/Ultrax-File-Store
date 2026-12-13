"""Private, admin-scoped destination selection for generated posts."""

import re
import secrets
import time

from pyrogram import enums, types, utils

from helper.database import db
from helper.utils import USER_STATES, clear_input_prompts, is_admin, schedule_confirmation_cleanup

# Protect against a double tap while the first send is still finishing.
_last_send = {}


SHARE_TYPES = (enums.ChatType.CHANNEL, enums.ChatType.GROUP, enums.ChatType.SUPERGROUP)


def saved_chats():
    return db.get_settings().get("direct_share_chats", [])


def my_channel():
    chats = saved_chats()
    if len(chats) == 1 and "primary" not in chats[0]:
        return chats[0]["id"]  # Existing single destination from the previous release.
    return next((item["id"] for item in chats if item.get("primary")), None)


async def resolve_chat(client, value):
    chat = await client.get_chat(value)
    if chat.type not in SHARE_TYPES or chat.id >= 0:
        raise ValueError("Choose a channel or group")
    return chat


async def save_destination(client, msg):
    origin = getattr(msg, "forward_origin", None)
    source = getattr(origin, "chat", None) or getattr(origin, "sender_chat", None)
    if origin is None:
        source = getattr(msg, "forward_from_chat", None)
    if source:
        value = source.id
    elif not origin and re.fullmatch(r"-[0-9]{1,18}", (msg.text or "").strip()):
        value = int(msg.text.strip())
    else:
        raise ValueError("Send a negative chat ID or forward an original post with a visible channel name.")
    try:
        chat = await resolve_chat(client, value)
    except Exception as exc:
        raise ValueError("Cannot access this channel or group. Add the bot and check the chat ID.") from exc
    # Read after the lookup so a simultaneous save from another admin is retained.
    chats = [item for item in saved_chats() if item["id"] != chat.id]
    primary = my_channel() if chats else chat.id
    chats = [dict(item, primary=item["id"] == primary) for item in chats]
    chats.append({"id": chat.id, "title": chat.title or str(chat.id), "primary": chat.id == primary})
    await db.update_setting("direct_share_chats", chats)
    return chat


def button(label, action):
    return types.InlineKeyboardButton(label, callback_data="tpl:share:" + action)


def result_markup(rows):
    return types.InlineKeyboardMarkup([
        *rows,
        [button("📤 My Channel", "mine")],
        [button("📤 Share to Channel / Group", "pick")],
    ])


async def publish(source, target):
    # Copy the actual tapped result, preserving poster and Telegram entities.
    # Only URL buttons belong in the destination, never the admin actions.
    rows = [[b for b in row if b.url] for row in source.reply_markup.inline_keyboard]
    rows = [row for row in rows if row]
    markup = types.InlineKeyboardMarkup(rows) if rows else None
    await source.copy(chat_id=target, reply_markup=markup)


def picker(request_id):
    if not hasattr(types, "RequestPeerTypeChannel") or not hasattr(types, "RequestPeerTypeChat"):
        return None
    channel = types.RequestPeerTypeChannel(button_id=request_id, is_photo_requested=False)
    group = types.RequestPeerTypeChat(button_id=request_id + 1, is_photo_requested=False)
    return types.ReplyKeyboardMarkup([
        [types.KeyboardButton("📢 Channel", request_chat=channel),
         types.KeyboardButton("👥 Group", request_chat=group)],
        ["/cancel"],
    ], resize_keyboard=True, one_time_keyboard=True)


async def share_action(client, cb, user_id):
    source = cb.message
    if not source or source.chat.id != user_id or not is_admin(user_id):
        return await cb.answer("Open the original result in your private chat.", show_alert=True)
    rows = getattr(source.reply_markup, "inline_keyboard", [])
    if (cb.data not in ("tpl:share:mine", "tpl:share:pick")
            or not any(b.callback_data == cb.data for row in rows for b in row)):
        return await cb.answer("Use a new Post Builder result.", show_alert=True)
    if user_id in USER_STATES:
        return await cb.answer("Finish the current step or use /cancel first.", show_alert=True)

    if cb.data == "tpl:share:mine":
        target = my_channel()
        if target is None:
            return await cb.answer("Choose My Channel in Settings → Templates → Direct Share.", show_alert=True)
        last = _last_send.get(user_id)
        if last and last[:2] == (source.id, target) and time.monotonic() - last[2] < 3:
            return await cb.answer("Already sent.")
        try:
            await publish(source, target)
        except Exception:
            return await cb.answer("Send failed. Check the destination and bot permissions.", show_alert=True)
        _last_send[user_id] = (source.id, target, time.monotonic())
        return await cb.answer("✅ Sent to My Channel")

    request_id = secrets.randbelow(2**30) + 1
    prompt = ("📤 Choose a channel or group. The post goes there immediately.\n"
              "Or send its @username or chat ID, e.g. <code>-1001234567890</code>.\n"
              "Use /cancel to go back.")
    try:
        sent = await client.send_message(user_id, prompt, reply_markup=picker(request_id))
    except Exception:
        sent = await client.send_message(user_id, prompt)
    USER_STATES[user_id] = {
        "mode": "tpl_share",
        "data": {"source": source, "request_id": request_id, "prompt_id": sent.id},
    }
    await cb.answer()


async def choose_destination(client, msg, data):
    user_id = msg.from_user.id
    shared = getattr(msg, "chats_shared", None)
    value = (msg.text or "").strip()
    if shared and shared.chats:
        if shared.button_id not in (data["request_id"], data["request_id"] + 1):
            return await client.send_message(user_id, "Use the latest picker.")
        selected = shared.chats[0]
        value = selected.chat_id
        # Pyrofork also applies the channel offset to basic group IDs.
        if selected.chat_type == enums.ChatType.GROUP and value < utils.MAX_CHANNEL_ID:
            value -= utils.MAX_CHANNEL_ID
    elif re.fullmatch(r"-[0-9]{1,18}", value):
        value = int(value)
    elif not re.fullmatch(r"@[A-Za-z0-9_]{4,32}", value):
        return await client.send_message(user_id, "Choose a channel or group, send @username or -100… or use /cancel.")
    try:
        chat = await resolve_chat(client, value)
    except Exception:
        return await client.send_message(user_id, "Cannot access that channel or group. Add the bot or try another chat.")
    await clear_input_prompts(client, user_id, user_id)
    try:
        await publish(data["source"], chat.id)
    except Exception:
        status = "Send failed. Check the destination and bot permissions."
    else:
        status = "✅ Post sent."
    note = await client.send_message(user_id, status, reply_markup=types.ReplyKeyboardRemove())
    schedule_confirmation_cleanup(client, note)
