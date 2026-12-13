"""Private, admin-scoped destination selection for generated posts."""

import html
import re
import secrets

from pyrogram import enums, types, utils

from helper.database import db
from helper.utils import USER_STATES, clear_input_prompts, is_admin, safe_delete_msg, safe_edit

# One ready post per admin. Normal bot inputs stay available until Share is tapped.
_ready = {}


SHARE_TYPES = (enums.ChatType.CHANNEL, enums.ChatType.GROUP, enums.ChatType.SUPERGROUP)


def saved_chats():
    return db.get_settings().get("direct_share_chats", [])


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
    chats.append({"id": chat.id, "title": chat.title or str(chat.id)})
    await db.update_setting("direct_share_chats", chats)
    return chat


def button(label, action):
    return types.InlineKeyboardButton(label, callback_data="tpl:share:" + action)


def copy_button(text, with_buttons):
    label = "📋 Copy Post + Links" if with_buttons else "📋 Copy Post"
    if len(text) <= 256:
        try:
            # Pyrofork accepts a string directly. Older clients use the callback below.
            return types.InlineKeyboardButton(label, copy_text=text)
        except TypeError:
            pass
    return button(label, "copy")


async def offer_share(client, user_id, text, rows, poster, copy_text, native_copy):
    key = secrets.token_hex(6)
    controls = []
    if not native_copy:
        controls.append([copy_button(copy_text, bool(rows))])
    for chat in saved_chats():
        controls.append([button("📤 " + chat["title"][:48], f"saved:{chat['id']}")])
    controls.extend([[button("📤 Share to channel / group", key)], [button("Done", "done")]])
    note = ("Copy includes the quality links. Direct Share keeps the buttons."
            if rows else "Copy the post or share it with its links.")
    card = await client.send_message(
        user_id, f"✅ <b>Post ready</b>\n{note}\nDirect Share sends without a forward label.",
        reply_markup=types.InlineKeyboardMarkup(controls),
    )
    _ready[user_id] = dict(key=key, card=card.id, text=text, rows=rows, poster=poster, copy_text=copy_text)


async def send_copy_text(client, user_id, text):
    # Telegram limits copy_text buttons to 256 characters. Longer posts use copyable blocks.
    while text:
        end = len(text) if len(text) <= 4000 else (text.rfind("\n", 0, 4000) + 1 or 4000)
        chunk, text = text[:end], text[end:]
        await client.send_message(user_id, "<pre>" + html.escape(chunk) + "</pre>",
                                  disable_web_page_preview=True)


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
    action = cb.data.split(":", 2)[2]
    post = _ready.get(user_id)
    state = USER_STATES.get(user_id)
    if not post or cb.message.chat.id != user_id or not is_admin(user_id):
        return await cb.answer("Post expired. Use /post.", show_alert=True)

    if cb.message.id == post["card"] and action == "copy":
        await cb.answer("Tap the code block to copy the post and links.")
        return await send_copy_text(client, user_id, post["copy_text"])

    if cb.message.id == post["card"] and action.startswith("saved:"):
        if state:
            return await cb.answer("Finish the current step or use /cancel first.", show_alert=True)
        dest = next((item for item in saved_chats() if action == f"saved:{item['id']}"), None)
        if not dest:
            return await cb.answer("Destination removed. Choose another chat.", show_alert=True)
        try:
            chat = await resolve_chat(client, dest["id"])
        except Exception:
            return await cb.answer("Cannot access this chat. Check bot permissions.", show_alert=True)
        await confirm_destination(client, user_id, post["key"], chat, saved=True)
        return await cb.answer()

    if cb.message.id == post["card"] and action in (post["key"], "done"):
        if action == "done":
            if state and state["data"].get("post_key") == post["key"]:
                await clear_input_prompts(client, user_id, user_id)
            _ready.pop(user_id)
            await safe_delete_msg(cb.message)
            return await cb.answer()
        if state:
            return await cb.answer("Finish the current step or use /cancel first.", show_alert=True)
        request_id = secrets.randbelow(2**30) + 1
        prompt = ("Choose a channel or group, or send its @username or negative chat ID.\n"
                  "The bot needs permission to post. You’ll confirm before sending. /cancel")
        try:
            sent = await client.send_message(user_id, prompt, reply_markup=picker(request_id))
        except Exception:
            sent = await client.send_message(user_id, prompt)
        USER_STATES[user_id] = {
            "mode": "tpl_share",
            "data": {"post_key": post["key"], "request_id": request_id, "prompt_id": sent.id},
        }
        return await cb.answer()

    if (not state or state["mode"] != "tpl_confirm" or state["data"]["post_key"] != post["key"]
            or state["data"]["prompt_id"] != cb.message.id or action not in ("send", "cancel")):
        return await cb.answer("Selection expired. Use the latest Share button.", show_alert=True)
    if action == "cancel":
        await clear_input_prompts(client, user_id, user_id)
        return await cb.answer("Cancelled")

    target = state["data"]["target"]
    if state["data"].get("saved") and not any(item["id"] == target for item in saved_chats()):
        await clear_input_prompts(client, user_id, user_id)
        return await cb.answer("Destination removed. Choose another chat.", show_alert=True)
    markup = types.InlineKeyboardMarkup(post["rows"]) if post["rows"] else None
    await cb.answer("Sending…")
    # Send the exact rendered message once. Forwarding would expose the source.
    try:
        if post["poster"]:
            await client.send_photo(target, post["poster"], caption=post["text"], reply_markup=markup)
        else:
            await client.send_message(target, post["text"], reply_markup=markup, disable_web_page_preview=True)
    except Exception:
        await client.send_message(user_id, "Could not confirm delivery. Check the chat and bot permissions before retrying.")
        return
    USER_STATES.pop(user_id)
    await safe_edit(cb, f"✅ Sent to <code>{target}</code>")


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
    await client.send_message(user_id, "Destination selected.", reply_markup=types.ReplyKeyboardRemove())
    await confirm_destination(client, user_id, data["post_key"], chat)


async def confirm_destination(client, user_id, post_key, chat, saved=False):
    menu = types.InlineKeyboardMarkup([[button("📤 Send", "send"), button("Cancel", "cancel")]])
    confirm = await client.send_message(
        user_id, f"Send this post to <b>{html.escape(chat.title or '')}</b> (<code>{chat.id}</code>)?",
        reply_markup=menu,
    )
    await clear_input_prompts(client, user_id, user_id)
    USER_STATES[user_id] = {"mode": "tpl_confirm", "data": {
        "target": chat.id, "post_key": post_key, "prompt_id": confirm.id, "saved": saved,
    }}
