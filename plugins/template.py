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
from helper.post_share import choose_destination, offer_share, share_action
from helper.post_templates import (
    DETAIL_LINES, PROFILES, audio_labels, format_line, has_placeholder, metadata, profile, setting_key,
    track_file, validate_default,
)
from helper.utils import (
    USER_STATES,
    clear_input_prompts,
    delete_message_ids,
    encode_b64,
    generate_bot_link,
    get_user_lock,
    is_admin,
    refill_verify_pool,
    reply_input_error,
    runtime,
    safe_delete_msg,
    safe_edit,
    safe_edit_message,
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


def layout_menu(in_builder: bool, kind: str, settings: dict) -> Tuple[str, InlineKeyboardMarkup]:
    column = settings.get("template_button_layout") == "column"
    origin = "builder" if in_builder else kind
    text = (
        "🎬 <b>Customize Buttons</b>\n\n"
        "Row Mode places qualities side by side. Column Mode puts each on its own line.\n"
        "Applies to this draft only." if in_builder else
        "🎛 <b>Button layout</b>\nChoose side by side (row) or stacked (column) for this template."
    )
    return text, InlineKeyboardMarkup([
        [InlineKeyboardButton(("✅ " if not column else "") + "Row Mode",
                              callback_data=f"tpl:layout:{origin}:row")],
        [InlineKeyboardButton(("✅ " if column else "") + "Column Mode",
                              callback_data=f"tpl:layout:{origin}:column")],
        [InlineKeyboardButton("⬅️ Back", callback_data="tpl:dashboard" if in_builder else f"set:templates:{kind}")],
    ])


def template_controls(in_builder: bool, kind: str) -> List[InlineKeyboardButton]:
    origin = "builder" if in_builder else kind
    return [
        InlineKeyboardButton("👁 Preview", callback_data=f"tpl:preview:{origin}"),
        InlineKeyboardButton("🎛 Customize Buttons", callback_data=f"tpl:layout:{origin}"),
    ]


def build_template_dashboard(user_id: int) -> Tuple[str, InlineKeyboardMarkup]:
    state = USER_STATES.get(user_id, {})
    data = state.get("data", {})
    kind = data["kind"]
    settings = profile(kind, db.get_settings())
    title = data.get("title", "")
    has_poster = bool(data.get("poster"))
    slots: Dict[str, List[int]] = data.get("slots", {})
    active_q = data.get("active_quality")
    qualities = settings["template_qualities"]
    all_qualities = list(dict.fromkeys(list(qualities) + list(slots.keys())))

    lines = [
        f"🎬 <b>{kind.title()} Post Builder</b>",
        "━━━━━━━━━━━━━━━━━━━━",
    ]
    if title:
        lines.append(f"📌 <b>Title:</b> {html.escape(title)}")
    for key, val in metadata(data).items():
        status = "Hidden" if data[key] == "none" else "Auto • waiting for tags"
        lines.append(f"<b>{key.replace('_', ' ').title()}:</b> {html.escape(val or status)}")
    if kind == "series" and data["total_episodes"] == "auto":
        lines.append("<i>Auto counts tagged episodes in this post. Set Total Episodes for the full season.</i>")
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
    width = 1 if data["layout"] == "column" else 3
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
    buttons.append([
        InlineKeyboardButton("✏️ Title", callback_data="tpl:edit:title"),
        InlineKeyboardButton("🔊 Audio", callback_data="tpl:audio"),
    ])
    if kind == "series":
        buttons.append([
            InlineKeyboardButton("📅 Season", callback_data="tpl:edit:season"),
            InlineKeyboardButton("▶️ Episode", callback_data="tpl:edit:episode"),
            InlineKeyboardButton("🎞 Total Episodes", callback_data="tpl:edit:total_episodes"),
        ])
    buttons.append(template_controls(in_builder=True, kind=kind))
    buttons.append(
        [
            InlineKeyboardButton("🚀 Generate Post", callback_data="tpl:finish"),
            InlineKeyboardButton("🗑️ Cancel", callback_data="tpl:cancel"),
        ]
    )
    return "\n".join(lines), InlineKeyboardMarkup(buttons)


def audio_menu(data):
    saved = profile(data["kind"], db.get_settings())["template_audio"]
    full = data["audio_full"]
    example = audio_labels("Tamil | Hin | Tel | Eng | Jap", full)
    rows = [[InlineKeyboardButton("🔍 Auto detect", callback_data="tpl:audio:auto"),
             InlineKeyboardButton("✏️ Custom audio", callback_data="tpl:edit:audio")]]
    rows.append([InlineKeyboardButton(
        "Audio format: " + ("Full names" if full else "Short tags"), callback_data="tpl:audio_format"
    )])
    if saved not in ("auto", "none"):
        rows.append([InlineKeyboardButton("Use saved audio", callback_data="tpl:audio:saved")])
    rows.append([InlineKeyboardButton("Skip audio", callback_data="tpl:audio:none"),
                 InlineKeyboardButton("Cancel", callback_data="tpl:cancel")])
    return (
        "🔊 <b>Audio languages</b>\nAuto reads tags in the title, filenames and captions.\n"
        f"Example: {example}\n"
        f"Saved default: <b>{html.escape(audio_labels(saved, full))}</b>\n"
        "Send a custom list now or choose below.",
        InlineKeyboardMarkup(rows),
    )


async def _start_builder_session(client: Client, chat_id: int, user_id: int) -> None:
    await clear_input_prompts(client, chat_id, user_id)
    menu = InlineKeyboardMarkup([
        [InlineKeyboardButton("🎬 Movie", callback_data="tpl:kind:movie"),
         InlineKeyboardButton("📺 Series", callback_data="tpl:kind:series")],
        [InlineKeyboardButton("Cancel", callback_data="tpl:cancel")],
    ])
    sent = await client.send_message(chat_id, "🎬 <b>Post Builder</b>\nChoose a template.", reply_markup=menu)
    USER_STATES[user_id] = {"mode": "tpl_kind", "data": {
        "title": "", "poster": "", "slots": {}, "active_quality": None,
        "cleanup_ids": [], "dash_chat_id": chat_id, "dash_msg_id": sent.id,
    }}


@Client.on_message(filters.command(["post", "template"]) & filters.private)
async def cmd_post_builder(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    async with get_user_lock(msg.from_user.id):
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
) -> bool:
    """Return whether a native copy button was attached to this private post."""
    copy_label = "📋 Copy Post + Links" if inline_buttons else "📋 Copy Post"
    can_native_copy = bool(copy_text_val and len(copy_text_val) <= 256)

    # 1) Send via Official Telegram Bot API for 100% guaranteed Native 1-Tap Copy Button
    if runtime.http_session and Config.BOT_TOKEN and can_native_copy:
        bot_api_kb: List[List[dict]] = []
        for row in inline_buttons:
            bot_api_kb.append([{"text": b.text, "url": b.url} for b in row if b.url])
        bot_api_kb.append(
            [{"text": copy_label, "copy_text": {"text": copy_text_val}}]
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
                        return True
                logger.warning("Bot API template copy_text send failed (HTTP %s)", resp.status)
        except Exception as exc:
            logger.warning("Bot API template send fallback triggered: %s", exc)

    # 2) Safe fallback via Pyrogram Client
    kb_rows = [list(r) for r in inline_buttons]
    with_copy = CopyTextButton is not None and can_native_copy
    if with_copy:
        kb_rows.append(
            [InlineKeyboardButton(copy_label, copy_text=CopyTextButton(text=copy_text_val))]
        )
    rm = InlineKeyboardMarkup(kb_rows) if kb_rows else None

    if poster:
        try:
            await client.send_photo(
                chat_id=chat_id, photo=poster, caption=final_text, reply_markup=rm
            )
            return with_copy
        except Exception as exc:
            logger.warning("Poster send failed: %s", exc)

    await client.send_message(
        chat_id=chat_id, text=final_text, reply_markup=rm, disable_web_page_preview=True
    )
    return with_copy


def _render_post(data: dict, settings: dict, built_slots: List[Tuple[str, str]]):
    values = {"title": data.get("title", "").strip(), **metadata(data)}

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
                    format_line(row_tpl, dict(values, quality=quality, link=primary_url))
                )
            except Exception:
                rows_text.append(f"<b>{html.escape(quality)} - {primary_url}</b>")

    if btn_row:
        inline_buttons.append(btn_row)

    parts: List[str] = []
    header = format_line(header_tpl, values)
    if header:
        parts.append(header)

    detail_lines = []
    for field, line_key in DETAIL_LINES.items():
        if values.get(field) and not has_placeholder(field, settings):
            line = format_line(settings.get(line_key, ""), values)
            if line:
                detail_lines.append(line)
    if detail_lines:
        parts.append("\n".join(detail_lines))

    if rows_text:
        parts.append("\n\n".join(rows_text))

    if footer_tpl:
        parts.append(format_line(footer_tpl, values))

    final_text = "\n\n".join(parts)
    if not final_text:
        # Fallback if button mode is ON and no header/footer set
        final_text = "\n\n".join(
            f"<b>{html.escape(q)} - {u}</b>" for q, u in built_slots
        )

    # Clipboard text cannot carry an inline keyboard. Include every quality URL.
    copy_text_val = html_to_bold_copy(final_text)
    if btn_mode and parts:
        copy_text_val += "\n\n" + "\n\n".join(plain_rows_for_copy)
    return final_text, copy_text_val, inline_buttons


async def _preview(client: Client, cb: CallbackQuery, data: dict) -> None:
    settings = profile(data["kind"], db.get_settings())
    if "layout" in data:
        settings["template_button_layout"] = data["layout"]
    slots = data.get("slots", {})
    qualities = [q for q, ids in slots.items() if ids]
    if not qualities:
        qualities = list(dict.fromkeys([*settings.get("template_qualities", []), *slots]))
    if not qualities:
        await cb.answer("Add a quality first.", show_alert=True)
        return

    samples = [(q, f"https://example.com/{i}") for i, q in enumerate(qualities, 1)]
    if not data.get("title"):
        data = dict(data, title="Sample Title", audio_full=settings["template_audio_full"], languages={"Tamil", "Eng"}, seasons={1},
                    episode_ids={(1, i) for i in range(1, 9)})
        for key in metadata(data):
            data[key] = settings["template_" + key]
    text, _, rows = _render_post(data, settings, samples)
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
    state = USER_STATES[user_id]
    data = state["data"]
    filled = {q: ids for q, ids in data["slots"].items() if ids}
    settings = profile(data["kind"], db.get_settings())
    settings["template_button_layout"] = data["layout"]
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

    native_copy = await _send_post_with_copy_button(
        client=client,
        chat_id=chat_id,
        final_text=final_text,
        copy_text_val=copy_text_val,
        inline_buttons=inline_buttons,
        poster=poster,
    )
    await clear_input_prompts(client, chat_id, user_id)
    await offer_share(client, user_id, final_text, inline_buttons, poster, copy_text_val, native_copy)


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

    if data.startswith("tpl:share:"):
        await share_action(client, cb, user_id)
        return

    state = USER_STATES.get(user_id, {})
    mode = state.get("mode")
    draft = state.get("data", {})
    if data.startswith(("tpl:preview:", "tpl:layout:")) or data == "tpl:dashboard":
        parts = data.split(":")
        builder = data == "tpl:dashboard" or parts[2] == "builder"
        if builder:
            if mode != "tpl_collect" or draft.get("dash_msg_id") != cb.message.id:
                return await cb.answer("Finish the current input or use /post.", show_alert=True)
            kind = draft["kind"]
        else:
            kind = "movie" if parts[2] == "settings" else parts[2]
            if kind not in PROFILES:
                return await cb.answer("Unknown template.")
            if mode == "edit_setting":
                await clear_input_prompts(client, cb.message.chat.id, user_id)
        if parts[1] == "preview":
            return await _preview(client, cb, draft if builder else {"kind": kind})
        if data == "tpl:dashboard":
            t, kb = build_template_dashboard(user_id)
        else:
            if len(parts) == 4 and parts[3] in ("row", "column"):
                if builder:
                    draft["layout"] = parts[3]
                else:
                    await db.update_setting(setting_key(kind, "template_button_layout"), parts[3])
            settings = profile(kind, db.get_settings())
            if builder:
                settings["template_button_layout"] = draft["layout"]
            t, kb = layout_menu(builder, kind, settings)
        await safe_edit(cb, t, kb)
        return await cb.answer()

    if not mode or not mode.startswith("tpl_") or draft.get("dash_msg_id") != cb.message.id:
        return await cb.answer("Session expired. Use /post", show_alert=True)

    if data == "tpl:cancel":
        await clear_input_prompts(client, cb.message.chat.id, user_id)
        return await cb.answer("Cancelled")

    if mode == "tpl_kind" and data.startswith("tpl:kind:"):
        kind = data.split(":")[-1]
        if kind not in PROFILES:
            return await cb.answer("Unknown template.")
        settings = profile(kind, db.get_settings())
        draft.update(kind=kind, layout=settings["template_button_layout"],
                     audio_full=settings["template_audio_full"])
        for field in metadata(draft):
            draft[field] = settings["template_" + field]
        state["mode"] = "tpl_title"
        await safe_edit(cb, f"✏️ Send the <b>{kind.title()} title</b> or a poster photo with the title as caption.\n/cancel")
        return await cb.answer()

    if mode == "tpl_collect" and data == "tpl:audio":
        state["mode"] = "tpl_audio"
        await safe_edit(cb, *audio_menu(draft))
        return await cb.answer()

    if mode == "tpl_audio" and data == "tpl:audio_format":
        draft["audio_full"] = not draft["audio_full"]
        await safe_edit(cb, *audio_menu(draft))
        return await cb.answer("Audio format changed for this post.")

    if mode == "tpl_audio" and data.startswith("tpl:audio:"):
        choice = data.split(":")[-1]
        if choice == "saved":
            choice = profile(draft["kind"], db.get_settings())["template_audio"]
        draft["audio"] = choice
        state["mode"] = "tpl_collect"
        await safe_edit(cb, *build_template_dashboard(user_id))
        return await cb.answer()

    if mode in ("tpl_collect", "tpl_audio") and data.startswith("tpl:edit:"):
        field = data.split(":")[-1]
        prompts = {
            "title": "Send the new title.",
            "audio": "Send audio languages, e.g. Tamil | Hin | Tel | Eng | Jap.",
            "season": "Send the season number, e.g. 02.",
            "episode": "Send the episode number or range, e.g. 03 or 01-08.",
            "total_episodes": "Send the total episode count, e.g. 12.",
        }
        if field != "title" and field not in metadata(draft):
            return await cb.answer("Unknown field.")
        state["mode"] = "tpl_edit"
        draft["editing"] = field
        hint = "" if field == "title" else "\nSend <code>auto</code> to detect or <code>none</code> to hide."
        menu = InlineKeyboardMarkup([[InlineKeyboardButton("Back", callback_data="tpl:back")]])
        await safe_edit(cb, prompts[field] + hint + "\nOnly this post will change.", menu)
        return await cb.answer()

    if mode == "tpl_edit" and data == "tpl:back":
        state["mode"] = "tpl_collect"
        await safe_edit(cb, *build_template_dashboard(user_id))
        return await cb.answer()

    if mode != "tpl_collect":
        return await cb.answer("Finish the current input first.", show_alert=True)

    if data.startswith("tpl:sel:"):
        q = data.split(":", 2)[2]
        state["data"]["active_quality"] = q
        state["data"]["dash_chat_id"] = cb.message.chat.id
        state["data"]["dash_msg_id"] = cb.message.id
        t, kb = build_template_dashboard(user_id)
        await safe_edit(cb, t, kb)
        await cb.answer(f"Selected {q} — send files now!")
        return

    if data == "tpl:add_custom":
        state["mode"] = "tpl_custom_quality"
        await cb.answer()
        p = await cb.message.reply_text("✨ Send your <b>Custom Quality Label</b> (e.g. <code>4K UHD</code>):")
        state["data"].setdefault("cleanup_ids", []).append(p.id)
        return

    if data == "tpl:ask_poster":
        state["mode"] = "tpl_poster"
        await cb.answer()
        p = await cb.message.reply_text("🖼️ Send a <b>Poster Photo</b> (or Image URL):")
        state["data"].setdefault("cleanup_ids", []).append(p.id)
        return

    if data == "tpl:finish":
        if not any(draft["slots"].values()):
            return await cb.answer("Add at least one file.", show_alert=True)
        settings = profile(draft["kind"], db.get_settings())
        missing = [
            key.replace("_", " ") for key, value in metadata(draft).items()
            if not value and draft[key] == "auto" and key != "episode"
            and (settings.get(DETAIL_LINES[key]) or has_placeholder(key, settings))
        ]
        if missing:
            return await cb.answer("No tags found for " + ", ".join(missing)
                                   + ". Set manually or choose none to hide.", show_alert=True)
        await cb.answer("Building post...")
        try:
            await generate_final_template_post(client, cb.message.chat.id, user_id)
        except Exception:
            logger.exception("Post generation or share menu failed")
            await client.send_message(user_id, "Could not finish. Check the template, post length and bot permissions.")


async def handle_template_state(client: Client, msg: Message, state: dict) -> None:
    user_id = msg.from_user.id
    mode = state["mode"]
    data = state["data"]

    if not is_admin(user_id):
        await clear_input_prompts(client, msg.chat.id, user_id)
        return
    if mode == "tpl_share":
        return await choose_destination(client, msg, data)
    if mode == "tpl_confirm":
        return await reply_input_error(client, msg, "Tap Send or Cancel first.")
    if mode == "tpl_kind":
        return await reply_input_error(client, msg, "Choose Movie or Series first.")

    async def _refresh_dash() -> None:
        t, kb = audio_menu(data) if state["mode"] == "tpl_audio" else build_template_dashboard(user_id)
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
        if not title or len(title) > 300:
            await reply_input_error(client, msg, "❌ Send a title of 1–300 characters.")
            return
        data["title"] = title
        if msg.photo:
            data["poster"] = msg.photo.file_id
        state["mode"] = "tpl_audio"
        await safe_delete_msg(msg)
        await _refresh_dash()
        return

    if mode in ("tpl_audio", "tpl_edit"):
        field = "audio" if mode == "tpl_audio" else data["editing"]
        text = (msg.text or "").strip()
        try:
            if field == "title":
                if not text or len(text) > 300:
                    raise ValueError("Send a title of 1–300 characters.")
                data[field] = text
            else:
                data[field] = validate_default(field, text)
        except ValueError as exc:
            return await reply_input_error(client, msg, str(exc))
        state["mode"] = "tpl_collect"
        await safe_delete_msg(msg)
        await _refresh_dash()
        return

    if mode == "tpl_custom_quality":
        q = (msg.text or "").strip()
        if not q or len(q.encode()) > 56:
            await reply_input_error(client, msg, "❌ Send a quality label of 1–56 bytes.")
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
            await reply_input_error(client, msg, "❌ Send a Photo or Image URL.")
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
            await reply_input_error(
                client, msg, "👆 Tap a quality button (e.g. <b>480p / 720p / 1080p</b>) first!"
            )
            return
        db_id = await store_message_in_db_channel(client, msg)
        track_file(data, msg)
        data["slots"].setdefault(active_q, []).append(db_id)
        await safe_delete_msg(msg)
        await _refresh_dash()
