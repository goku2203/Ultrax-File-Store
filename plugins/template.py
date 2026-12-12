# Quality Post Template Builder (/post, /template) — 480p / 720p / 1080p
# Auto-deletes uploaded files immediately, generates links in parallel,
# includes Header/Footer ONLY if configured, and adds a 1-Tap Bold Copy Button!

import asyncio
import html
import logging
import re
import secrets
from typing import Dict, List, Tuple

import aiohttp
from pyrogram import Client, filters
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

try:
    from pyrogram.types import CopyTextButton
except ImportError:
    CopyTextButton = None

from config import Config, DEFAULT_SETTINGS
from helper.database import db
from helper.utils import (
    USER_STATES,
    clear_input_prompts,
    delete_message_ids,
    encode_b64,
    generate_bot_link,
    get_user_lock,
    is_admin,
    refill_verify_pool,
    reply_temp,
    runtime,
    safe_delete_msg,
    safe_edit,
    safe_edit_message,
    schedule_delete_msgs,
    store_message_in_db_channel,
)

logger = logging.getLogger("FileStoreBot.Template")


def html_to_bold_copy(html_text: str) -> str:
    """Convert HTML post text to Telegram Markdown **Bold** so pasting in any chat/channel renders Bold."""
    def _repl_link(m: re.Match) -> str:
        url = m.group(1).strip()
        label = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        if not label or label == url:
            return url
        return f"{label} - {url}"

    cleaned = re.sub(
        r"<a\s+href=['\"]([^'\"]+)['\"][^>]*>(.*?)</a>",
        _repl_link,
        html_text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    cleaned = html.unescape(cleaned)

    bold_lines: List[str] = []
    for line in cleaned.splitlines():
        stripped = line.strip()
        if stripped:
            bold_lines.append(f"**{stripped}**")
        else:
            bold_lines.append("")
    return "\n".join(bold_lines).strip()


def layout_menu(in_builder: bool) -> Tuple[str, InlineKeyboardMarkup]:
    column = db.get_settings().get("template_button_layout") == "column"
    origin = "builder" if in_builder else "settings"
    text = (
        "🎬 <b>Customize Buttons</b>\n\n"
        "Row Mode places qualities side by side. Column Mode puts each on its own line.\n"
        "Applies to the builder and posts using the Buttons link style."
    )
    return text, InlineKeyboardMarkup([
        [InlineKeyboardButton(("✅ " if not column else "") + "Row Mode",
                              callback_data=f"tpl:layout:{origin}:row")],
        [InlineKeyboardButton(("✅ " if column else "") + "Column Mode",
                              callback_data=f"tpl:layout:{origin}:column")],
        [InlineKeyboardButton("⬅️ Back", callback_data="tpl:dashboard" if in_builder else "set:templates")],
    ])


def template_controls(in_builder: bool) -> List[InlineKeyboardButton]:
    origin = "builder" if in_builder else "settings"
    return [
        InlineKeyboardButton("👁 Preview", callback_data=f"tpl:preview:{origin}"),
        InlineKeyboardButton("🎛 Customize Buttons", callback_data=f"tpl:layout:{origin}"),
    ]


def build_template_dashboard(user_id: int) -> Tuple[str, InlineKeyboardMarkup]:
    state = USER_STATES.get(user_id, {})
    data = state.get("data", {})
    title = data.get("title", "")
    has_poster = bool(data.get("poster"))
    slots: Dict[str, List[int]] = data.get("slots", {})
    active_q = data.get("active_quality")
    qualities = db.get_settings().get("template_qualities", ["480p", "720p", "1080p"])
    all_qualities = list(dict.fromkeys(list(qualities) + list(slots.keys())))

    lines = [
        "🎬 <b>Post Template Builder</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    if title:
        lines.append(f"📌 <b>Title:</b> {html.escape(title)}")
    lines.append(f"🖼️ <b>Poster:</b> {'✅ Attached' if has_poster else '❌ None'}")
    lines.append("")
    lines.append("📂 <b>Quality Slots:</b>")

    for q in all_qualities:
        cnt = len(slots.get(q, []))
        marker = "👈 <b>ACTIVE (Send files now!)</b>" if q == active_q else ""
        st = f"✅ ({cnt} file{'s' if cnt != 1 else ''})" if cnt else "⬜ Empty"
        lines.append(f"  • <b>{html.escape(q)}:</b> {st} {marker}")

    if active_q:
        lines.append(
            f"\n📤 <i>Send files now for <b>{html.escape(active_q)}</b> (auto-deleted after saving)!</i>"
        )
    else:
        lines.append("\n👇 <i>Tap a quality button below, then send file(s) for it!</i>")

    buttons = []
    width = 1 if db.get_settings().get("template_button_layout") == "column" else 3
    row = []
    for q in all_qualities:
        cnt = len(slots.get(q, []))
        prefix = "🟢 " if q == active_q else ("✅ " if cnt else "➕ ")
        row.append(InlineKeyboardButton(f"{prefix}{q}", callback_data=f"tpl:sel:{q}"))
        if len(row) == width:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    buttons.append(
        [
            InlineKeyboardButton("✨ Custom Quality", callback_data="tpl:add_custom"),
            InlineKeyboardButton("🖼️ Poster", callback_data="tpl:ask_poster"),
        ]
    )
    buttons.append(template_controls(in_builder=True))
    buttons.append(
        [
            InlineKeyboardButton("🚀 Generate Post", callback_data="tpl:finish"),
            InlineKeyboardButton("🗑️ Cancel", callback_data="tpl:cancel"),
        ]
    )
    return "\n".join(lines), InlineKeyboardMarkup(buttons)


async def _start_builder_session(client: Client, chat_id: int, user_id: int) -> None:
    await clear_input_prompts(client, chat_id, user_id)
    header_tpl = (db.get_settings().get("template_header") or "").strip()
    if header_tpl:
        p = await client.send_message(
            chat_id,
            "🎬 <b>Post Template Builder Started!</b>\n\n"
            "✏️ Send the <b>Movie / File Title</b> (or send a Poster Photo with Title as caption).\n"
            "<i>Type /cancel anytime to abort.</i>",
        )
        USER_STATES[user_id] = {
            "mode": "tpl_title",
            "data": {
                "title": "",
                "poster": "",
                "slots": {},
                "active_quality": None,
                "cleanup_ids": [p.id],
                "dash_chat_id": None,
                "dash_msg_id": None,
            },
        }
    else:
        USER_STATES[user_id] = {
            "mode": "tpl_collect",
            "data": {
                "title": "",
                "poster": "",
                "slots": {},
                "active_quality": None,
                "cleanup_ids": [],
                "dash_chat_id": None,
                "dash_msg_id": None,
            },
        }
        t, kb = build_template_dashboard(user_id)
        dash = await client.send_message(chat_id, t, reply_markup=kb)
        USER_STATES[user_id]["data"]["dash_chat_id"] = dash.chat.id
        USER_STATES[user_id]["data"]["dash_msg_id"] = dash.id


@Client.on_message(filters.command(["post", "template"]) & filters.private)
async def cmd_post_builder(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    await _start_builder_session(client, msg.chat.id, msg.from_user.id)
    if db.get_settings().get("temp_msg_auto_delete", True):
        await safe_delete_msg(msg)


async def _send_post_with_copy_button(
    client: Client,
    chat_id: int,
    final_text: str,
    copy_text_val: str,
    inline_buttons: List[List[InlineKeyboardButton]],
    poster: str = "",
) -> None:
    can_native_copy = bool(copy_text_val and len(copy_text_val) <= 256)

    # 1) Send via Official Telegram Bot API for 100% guaranteed Native 1-Tap Copy Button
    if runtime.http_session and Config.BOT_TOKEN and can_native_copy:
        bot_api_kb: List[List[dict]] = []
        for row in inline_buttons:
            bot_api_kb.append([{"text": b.text, "url": b.url} for b in row if b.url])
        bot_api_kb.append(
            [{"text": "📋 Copy Post", "copy_text": {"text": copy_text_val}}]
        )

        try:
            if poster:
                api_url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/sendPhoto"
                payload_json = {
                    "chat_id": chat_id,
                    "photo": poster,
                    "caption": final_text,
                    "parse_mode": "HTML",
                    "reply_markup": {"inline_keyboard": bot_api_kb},
                }
            else:
                api_url = f"https://api.telegram.org/bot{Config.BOT_TOKEN}/sendMessage"
                payload_json = {
                    "chat_id": chat_id,
                    "text": final_text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                    "reply_markup": {"inline_keyboard": bot_api_kb},
                }
            async with runtime.http_session.post(
                api_url,
                json=payload_json,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                if resp.status == 200:
                    res_data = await resp.json()
                    if res_data.get("ok"):
                        return
                logger.warning("Bot API template copy_text send failed (HTTP %s)", resp.status)
        except Exception as exc:
            logger.warning("Bot API template send fallback triggered: %s", exc)

    # 2) Safe fallback via Pyrogram Client
    kb_rows = [list(r) for r in inline_buttons]
    if CopyTextButton is not None and can_native_copy:
        kb_rows.append(
            [InlineKeyboardButton("📋 Copy Post", copy_text=CopyTextButton(text=copy_text_val))]
        )
    rm = InlineKeyboardMarkup(kb_rows) if kb_rows else None

    if poster:
        try:
            await client.send_photo(
                chat_id=chat_id, photo=poster, caption=final_text, reply_markup=rm
            )
            return
        except Exception as exc:
            logger.warning("Poster send failed: %s", exc)

    await client.send_message(
        chat_id=chat_id, text=final_text, reply_markup=rm, disable_web_page_preview=True
    )


def _render_post(data: dict, settings: dict, built_slots: List[Tuple[str, str]]):
    title = html.escape(data.get("title", "").strip())

    header_tpl = (settings.get("template_header") or "").strip()
    row_tpl = (settings.get("template_row") or DEFAULT_SETTINGS["template_row"]).strip()
    footer_tpl = (settings.get("template_footer") or "").strip()
    btn_mode = bool(settings.get("template_button_mode", False))

    width = 1 if settings.get("template_button_layout") == "column" else 2
    rows_text: List[str] = []
    plain_rows_for_copy: List[str] = []
    inline_buttons: List[List[InlineKeyboardButton]] = []
    btn_row: List[InlineKeyboardButton] = []

    for quality, primary_url in built_slots:
        plain_rows_for_copy.append(f"**{quality} - {primary_url}**")
        if btn_mode:
            btn_row.append(InlineKeyboardButton(f"📥 {quality}", url=primary_url))
            if len(btn_row) == width:
                inline_buttons.append(btn_row)
                btn_row = []
        else:
            try:
                rows_text.append(
                    row_tpl.format(quality=html.escape(quality), link=primary_url)
                )
            except Exception:
                rows_text.append(f"<b>{html.escape(quality)} - {primary_url}</b>")

    if btn_row:
        inline_buttons.append(btn_row)

    parts: List[str] = []
    if header_tpl:
        try:
            header = header_tpl.format(title=title) if title else header_tpl
        except Exception:
            header = header_tpl
        if header.strip():
            parts.append(header.strip())

    if rows_text:
        parts.append("\n\n".join(rows_text))

    if footer_tpl:
        parts.append(footer_tpl)

    final_text = "\n\n".join(parts)
    if not final_text:
        # Fallback if button mode is ON and no header/footer set
        final_text = "\n\n".join(
            f"<b>{html.escape(q)} - {u}</b>" for q, u in built_slots
        )

    # Build bold copy payload (so pasting into another chat or channel renders Bold!)
    copy_text_val = (
        html_to_bold_copy(final_text)
        if rows_text or header_tpl or footer_tpl
        else "\n\n".join(plain_rows_for_copy)
    )
    return final_text, copy_text_val, inline_buttons


async def _preview(client: Client, cb: CallbackQuery, data: dict) -> None:
    settings = db.get_settings()
    slots = data.get("slots", {})
    qualities = [q for q, ids in slots.items() if ids]
    if not qualities:
        qualities = list(dict.fromkeys([*settings.get("template_qualities", []), *slots]))
    if not qualities:
        await cb.answer("Add a quality first.", show_alert=True)
        return

    samples = [(q, f"https://example.com/{i}") for i, q in enumerate(qualities, 1)]
    text, _, rows = _render_post({"title": data.get("title") or "Sample Title"}, settings, samples)
    rows.append([InlineKeyboardButton("✖ Close Preview", callback_data="tpl:dismiss")])
    markup = InlineKeyboardMarkup(rows)
    try:
        if data.get("poster"):
            await client.send_photo(cb.message.chat.id, data["poster"], caption=text, reply_markup=markup)
        else:
            await client.send_message(cb.message.chat.id, text, reply_markup=markup, disable_web_page_preview=True)
    except Exception:
        await cb.answer("Cannot preview. Check the poster and template formatting.", show_alert=True)
        return
    await cb.answer("Preview only • Sample links")


async def generate_final_template_post(client: Client, chat_id: int, user_id: int) -> None:
    state = USER_STATES.pop(user_id, None)
    if not state:
        return
    data = state["data"]
    cids = list(data.get("cleanup_ids", []))
    if data.get("dash_msg_id"):
        cids.append(data["dash_msg_id"])
    if cids:
        await delete_message_ids(client, chat_id, cids)

    slots: Dict[str, List[int]] = data.get("slots", {})
    filled = {q: ids for q, ids in slots.items() if ids}
    if not filled:
        m = await client.send_message(chat_id, "⚠️ <b>No files added!</b> Builder closed.")
        schedule_delete_msgs(client, chat_id, [m.id], 6)
        return

    settings = db.get_settings()
    allow_sh = bool(settings.get("auto_shorten_template", True))

    async def _build_slot(quality: str, msg_ids: List[int]) -> Tuple[str, str]:
        if len(msg_ids) == 1:
            payload = f"get_{encode_b64(str(msg_ids[0]))}"
            await db.save_link(payload, "single", msg_ids, user_id)
        else:
            payload = f"bat_{secrets.token_urlsafe(7).replace('-', '').replace('_', '')[:10]}"
            await db.save_link(payload, "batch_list", msg_ids, user_id)
        primary_url, _, _ = await generate_bot_link(payload, allow_direct_shorten=allow_sh)
        return quality, primary_url

    built_slots = await asyncio.gather(
        *[_build_slot(q, ids) for q, ids in filled.items()]
    )

    asyncio.create_task(refill_verify_pool())
    final_text, copy_text_val, inline_buttons = _render_post(data, settings, built_slots)
    poster = data.get("poster", "")

    ready_note = await client.send_message(
        chat_id, "🎉 <b>Post Ready!</b> Tap <b>📋 Copy Post</b> below to paste in Bold:"
    )
    if db.get_settings().get("temp_msg_auto_delete", True):
        schedule_delete_msgs(client, chat_id, [ready_note.id], 10)

    await _send_post_with_copy_button(
        client=client,
        chat_id=chat_id,
        final_text=final_text,
        copy_text_val=copy_text_val,
        inline_buttons=inline_buttons,
        poster=poster,
    )


@Client.on_callback_query(filters.regex(r"^tpl:"))
async def template_callbacks(client: Client, cb: CallbackQuery) -> None:
    user_id = cb.from_user.id
    if not is_admin(user_id):
        await cb.answer("🔒 Admin only!", show_alert=True)
        return
    async with get_user_lock(user_id):
        await _template_action(client, cb, user_id)


async def _template_action(client: Client, cb: CallbackQuery, user_id: int) -> None:
    data = cb.data

    if data == "tpl:start_new":
        await cb.answer()
        await _start_builder_session(client, cb.message.chat.id, user_id)
        return

    if data == "tpl:dismiss":
        await safe_delete_msg(cb.message)
        await cb.answer()
        return

    if data in ("tpl:layout:settings", "tpl:preview:settings"):
        if USER_STATES.get(user_id, {}).get("mode") == "edit_setting":
            await clear_input_prompts(client, cb.message.chat.id, user_id)

    if data.startswith(("tpl:preview:", "tpl:layout:")) or data == "tpl:dashboard":
        parts = data.split(":")
        builder = data == "tpl:dashboard" or parts[2] == "builder"
        state = USER_STATES.get(user_id)
        if builder and (not state or state["mode"] != "tpl_collect"
                        or state["data"].get("dash_msg_id") != cb.message.id):
            await cb.answer("Finish the current input or use /post.", show_alert=True)
            return
        if parts[1] == "preview":
            await _preview(client, cb, state["data"] if builder else {})
            return
        if data == "tpl:dashboard":
            t, kb = build_template_dashboard(user_id)
        else:
            if len(parts) == 4 and parts[3] in ("row", "column"):
                await db.update_setting("template_button_layout", parts[3])
            t, kb = layout_menu(builder)
        await safe_edit(cb, t, kb)
        await cb.answer()
        return

    active = USER_STATES.get(user_id, {})
    if not active.get("mode", "").startswith("tpl_") or active["data"].get("dash_msg_id") != cb.message.id:
        await cb.answer("Session expired. Use /post", show_alert=True)
        return

    if data.startswith("tpl:sel:"):
        q = data.split(":", 2)[2]
        state = USER_STATES.get(user_id)
        if not state or state.get("mode") != "tpl_collect":
            await cb.answer("Session expired. Use /post", show_alert=True)
            return
        state["data"]["active_quality"] = q
        state["data"]["dash_chat_id"] = cb.message.chat.id
        state["data"]["dash_msg_id"] = cb.message.id
        t, kb = build_template_dashboard(user_id)
        await safe_edit(cb, t, kb)
        await cb.answer(f"Selected {q} — send files now!")
        return

    if data == "tpl:add_custom":
        state = USER_STATES.get(user_id)
        if not state or state.get("mode") != "tpl_collect":
            await cb.answer("Session expired.", show_alert=True)
            return
        state["mode"] = "tpl_custom_quality"
        await cb.answer()
        p = await cb.message.reply_text("✨ Send your <b>Custom Quality Label</b> (e.g. <code>4K UHD</code>):")
        state["data"].setdefault("cleanup_ids", []).append(p.id)
        return

    if data == "tpl:ask_poster":
        state = USER_STATES.get(user_id)
        if not state or state.get("mode") != "tpl_collect":
            await cb.answer("Session expired.", show_alert=True)
            return
        state["mode"] = "tpl_poster"
        await cb.answer()
        p = await cb.message.reply_text("🖼️ Send a <b>Poster Photo</b> (or Image URL):")
        state["data"].setdefault("cleanup_ids", []).append(p.id)
        return

    if data == "tpl:finish":
        await cb.answer("Building post...")
        await generate_final_template_post(client, cb.message.chat.id, user_id)
        return

    if data == "tpl:cancel":
        state = USER_STATES.pop(user_id, None)
        if state and state.get("data", {}).get("cleanup_ids"):
            await delete_message_ids(client, cb.message.chat.id, state["data"]["cleanup_ids"])
        await safe_delete_msg(cb.message)
        await cb.answer("Cancelled")


async def handle_template_state(client: Client, msg: Message, state: dict) -> None:
    user_id = msg.from_user.id
    mode = state["mode"]
    data = state["data"]

    async def _refresh_dash() -> None:
        t, kb = build_template_dashboard(user_id)
        d_chat = data.get("dash_chat_id")
        d_msg = data.get("dash_msg_id")
        updated = False
        if d_chat and d_msg:
            updated = await safe_edit_message(client, d_chat, d_msg, False, t, kb)
        if not updated:
            sent = await client.send_message(msg.chat.id, t, reply_markup=kb)
            data["dash_chat_id"] = sent.chat.id
            data["dash_msg_id"] = sent.id

    if mode == "tpl_title":
        title = (msg.text or msg.caption or "").strip()
        if not title:
            await reply_temp(client, msg, "❌ Please send a text title.", delete_user_msg=True)
            return
        data["title"] = title
        if msg.photo:
            data["poster"] = msg.photo.file_id
        state["mode"] = "tpl_collect"
        cids = data.get("cleanup_ids", []) + [msg.id]
        data["cleanup_ids"] = []
        await delete_message_ids(client, msg.chat.id, cids)
        await _refresh_dash()
        return

    if mode == "tpl_custom_quality":
        q = (msg.text or "").strip()
        if not q:
            await reply_temp(client, msg, "❌ Send a valid quality label.", delete_user_msg=True)
            return
        data["active_quality"] = q
        data["slots"].setdefault(q, [])
        state["mode"] = "tpl_collect"
        cids = data.get("cleanup_ids", []) + [msg.id]
        data["cleanup_ids"] = []
        await delete_message_ids(client, msg.chat.id, cids)
        await _refresh_dash()
        return

    if mode == "tpl_poster":
        if msg.photo:
            data["poster"] = msg.photo.file_id
        elif msg.text and msg.text.startswith("http"):
            data["poster"] = msg.text.strip()
        else:
            await reply_temp(client, msg, "❌ Send a Photo or Image URL.", delete_user_msg=True)
            return
        state["mode"] = "tpl_collect"
        cids = data.get("cleanup_ids", []) + [msg.id]
        data["cleanup_ids"] = []
        await delete_message_ids(client, msg.chat.id, cids)
        await _refresh_dash()
        return

    if mode == "tpl_collect":
        active_q = data.get("active_quality")
        if not active_q:
            await reply_temp(
                client, msg, "👆 Tap a quality button (e.g. <b>480p / 720p / 1080p</b>) first!", delete_user_msg=True
            )
            return
        db_id = await store_message_in_db_channel(client, msg)
        data["slots"].setdefault(active_q, []).append(db_id)
        await safe_delete_msg(msg)
        await _refresh_dash()
