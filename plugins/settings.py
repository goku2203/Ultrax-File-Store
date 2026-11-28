"""
Full Live Custom /settings Panel (Zero-Restart Control).
Includes 1-Tap Join-Request Mode toggle per Force-Sub channel!
"""

import html
import logging
import time
from typing import Dict, Optional, Tuple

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
    INVITE_LINK_CACHE,
    USER_STATES,
    format_duration,
    is_admin,
    normalize_fsub_channels,
    runtime,
    safe_edit,
    shorten_url,
)

logger = logging.getLogger("FileStoreBot.Settings")

EDIT_PROMPTS: Dict[str, str] = {
    "auto_delete_time": "⏲️ Send <b>Auto-Delete Timer in seconds</b> (e.g., <code>300</code> = 5m, <code>600</code> = 10m):",
    "auto_delete_msg": "✏️ Send new <b>Auto-Delete Warning Message</b> (HTML allowed, use <code>{time}</code>):",
    "after_delete_msg": "✏️ Send new <b>After-Delete Message</b> (HTML allowed):",
    "shortener_domain": "🌐 Send your <b>Shortener Domain</b> (e.g., <code>gplinks.com</code>):",
    "shortener_api": "🔑 Send your <b>Shortener API Key</b>:",
    "verify_expire": "⏳ Send <b>Verify Pass Duration in seconds</b> (e.g., <code>43200</code> = 12h):",
    "tutorial_url": "📺 Send your <b>Tutorial URL</b> (https://...) or <code>none</code> to remove:",
    "start_text": "✏️ Send new <b>Start Message</b> (placeholders: <code>{mention}</code>, <code>{first}</code>, <code>{id}</code>):",
    "start_pic": "🖼️ Send a <b>Photo</b> or direct Image URL for Start Welcome Photo:",
    "force_sub_text": "✏️ Send new <b>Force-Subscribe Message</b> (HTML allowed):",
    "custom_caption": "✏️ Send new <b>Custom Caption</b> (placeholders: <code>{filename}</code>, <code>{filesize}</code>, <code>{caption}</code>):",
    "add_quality": "➕ Send a <b>New Quality Label</b> (e.g., <code>4K</code>, <code>HDRip</code>, <code>360p</code>):",
    "rem_quality": "➖ Send the exact <b>Quality Label</b> to remove (e.g., <code>480p</code>):",
    "template_header": "✏️ Send new <b>Template Header</b> (use <code>{title}</code>):",
    "template_row": "✏️ Send new <b>Template Row Format</b> (use <code>{quality}</code> & <code>{link}</code>):",
    "template_footer": "✏️ Send new <b>Template Footer</b> (or <code>none</code> to clear):",
    "add_fsub": "📢 Send <b>Channel ID</b> (e.g., <code>-1001234567890</code>) OR forward a post from that channel:",
    "add_admin": "👤 Send numeric <b>Telegram User ID</b> to promote as Admin:",
    "rem_admin": "👤 Send numeric <b>Telegram User ID</b> to remove from Admins:",
}


def render_settings_home() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    ad = "🟢 ON" if s["auto_delete"] else "🔴 OFF"
    sh = "🟢 ON" if s["shortener_enabled"] else "🔴 OFF"
    pr = "🟢 ON" if s["protect_content"] else "🔴 OFF"
    pub = "🟢 Public" if s["public_mode"] else "🔒 Admins Only"
    fsub_cnt = len(normalize_fsub_channels(s.get("force_sub_channels", [])))
    q_list = ", ".join(s.get("template_qualities", []))

    text = (
        "⚙️ <b>UltraFileStoreBot v2.0 Master Panel</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"⏱️ <b>Auto-Delete:</b> {ad} (<code>{format_duration(s['auto_delete_time'])}</code>)\n"
        f"🔗 <b>URL Shortener:</b> {sh} (<code>{s['shortener_mode'].upper()}</code>)\n"
        f"📢 <b>Force-Sub Channels:</b> <code>{fsub_cnt}</code>\n"
        f"🎬 <b>Template Qualities:</b> <code>{html.escape(q_list)}</code>\n"
        f"🛡️ <b>Protect Content:</b> {pr}\n"
        f"🌐 <b>Auto-Link Access:</b> {pub}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Tap any section below to customize live:"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("⏱️ Auto-Delete", callback_data="set:autodelete"),
                InlineKeyboardButton("🔗 URL Shortener", callback_data="set:shortener"),
            ],
            [
                InlineKeyboardButton("📝 Messages & Caption", callback_data="set:messages"),
                InlineKeyboardButton("🎬 Templates", callback_data="set:templates"),
            ],
            [
                InlineKeyboardButton("📢 Force-Sub & Req", callback_data="set:fsub"),
                InlineKeyboardButton("🛡️ Security & Pro", callback_data="set:security"),
            ],
            [InlineKeyboardButton("❌ Close Panel", callback_data="util:close")],
        ]
    )
    return text, kb


def render_autodelete_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    status = "🟢 ENABLED" if s["auto_delete"] else "🔴 DISABLED"
    text = (
        "⏱️ <b>Auto-Delete Controls</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Status:</b> {status}\n"
        f"• <b>Timer:</b> <code>{s['auto_delete_time']}s</code> ({format_duration(s['auto_delete_time'])})\n\n"
        f"📨 <b>Warning Msg:</b>\n<blockquote>{s['auto_delete_msg']}</blockquote>\n\n"
        f"🗑️ <b>After-Delete Msg:</b>\n<blockquote>{s['after_delete_msg']}</blockquote>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Toggle Auto-Delete ({'Turn OFF' if s['auto_delete'] else 'Turn ON'})",
                    callback_data="tog:auto_delete",
                )
            ],
            [InlineKeyboardButton("⏲️ Set Timer (Seconds)", callback_data="edit:auto_delete_time")],
            [
                InlineKeyboardButton("✏️ Warning Msg", callback_data="edit:auto_delete_msg"),
                InlineKeyboardButton("✏️ After-Delete Msg", callback_data="edit:after_delete_msg"),
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data="set:home")],
        ]
    )
    return text, kb


def render_shortener_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    status = "🟢 ENABLED" if s["shortener_enabled"] else "🔴 DISABLED"
    mode = s.get("shortener_mode", "direct")
    domain = s.get("shortener_domain") or "Not Set"
    api = s.get("shortener_api", "")
    api_masked = f"{api[:4]}...{api[-4:]}" if len(api) > 8 else ("Set" if api else "Not Set")
    tut = s.get("tutorial_url") or "Not Set"

    text = (
        "🔗 <b>URL Shortener Controls</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Status:</b> {status}\n"
        f"• <b>Mode:</b> <code>{mode.upper()}</code>\n"
        "   ↳ <i>DIRECT = Shortens every generated link</i>\n"
        "   ↳ <i>VERIFY = User verifies once for X hours (VIP bypasses!)</i>\n"
        f"• <b>Domain:</b> <code>{html.escape(domain)}</code>\n"
        f"• <b>API Key:</b> <code>{html.escape(api_masked)}</code>\n"
        f"• <b>Verify Expiry:</b> <code>{format_duration(int(s['verify_expire']))}</code>\n"
        f"• <b>Tutorial URL:</b> <code>{html.escape(tut)}</code>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Toggle Shortener ({'Turn OFF' if s['shortener_enabled'] else 'Turn ON'})",
                    callback_data="tog:shortener_enabled",
                )
            ],
            [InlineKeyboardButton(f"🔁 Switch Mode (Now: {mode.upper()})", callback_data="tog:shortener_mode")],
            [
                InlineKeyboardButton("🌐 Set Domain", callback_data="edit:shortener_domain"),
                InlineKeyboardButton("🔑 Set API Key", callback_data="edit:shortener_api"),
            ],
            [
                InlineKeyboardButton("⏳ Verify Expiry", callback_data="edit:verify_expire"),
                InlineKeyboardButton("📺 Tutorial URL", callback_data="edit:tutorial_url"),
            ],
            [InlineKeyboardButton("🧪 Test Shortener Now", callback_data="util:test_shortener")],
            [InlineKeyboardButton("⬅️ Back", callback_data="set:home")],
        ]
    )
    return text, kb


def render_messages_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    cap_status = "🟢 ON" if s["use_custom_caption"] else "🔴 OFF"
    pic_status = "✅ Set" if s.get("start_pic") else "❌ None"
    text = (
        "📝 <b>Messages & Media Customization</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Start Photo:</b> {pic_status}\n"
        f"• <b>Custom File Caption:</b> {cap_status}\n\n"
        f"💬 <b>Current Start Msg:</b>\n<blockquote>{s['start_text']}</blockquote>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✏️ Start Msg", callback_data="edit:start_text"),
                InlineKeyboardButton("🖼️ Start Photo", callback_data="edit:start_pic"),
            ],
            [
                InlineKeyboardButton("🗑️ Clear Photo", callback_data="clear:start_pic"),
                InlineKeyboardButton("✏️ Force-Sub Msg", callback_data="edit:force_sub_text"),
            ],
            [
                InlineKeyboardButton(f"Caption ({cap_status})", callback_data="tog:use_custom_caption"),
                InlineKeyboardButton("✏️ Edit Caption", callback_data="edit:custom_caption"),
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data="set:home")],
        ]
    )
    return text, kb


def render_templates_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    quals = s.get("template_qualities", [])
    btn_mode = "🔘 Inline Buttons" if s.get("template_button_mode") else "🔗 Text Hyperlinks"
    auto_sh = "🟢 ON" if s.get("auto_shorten_template", True) else "🔴 OFF"
    text = (
        "🎬 <b>Post Template Settings</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Qualities:</b> <code>{html.escape(', '.join(quals))}</code>\n"
        f"• <b>Link Style:</b> {btn_mode}\n"
        f"• <b>Auto-Shorten:</b> {auto_sh}\n\n"
        f"📌 <b>Header:</b> <code>{html.escape(s['template_header'])}</code>\n"
        f"📌 <b>Row:</b> <code>{html.escape(s['template_row'])}</code>\n"
        f"📌 <b>Footer:</b> <code>{html.escape(s['template_footer'])}</code>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("➕ Add Quality", callback_data="edit:add_quality"),
                InlineKeyboardButton("➖ Remove Quality", callback_data="edit:rem_quality"),
            ],
            [
                InlineKeyboardButton("✏️ Header", callback_data="edit:template_header"),
                InlineKeyboardButton("✏️ Row", callback_data="edit:template_row"),
                InlineKeyboardButton("✏️ Footer", callback_data="edit:template_footer"),
            ],
            [
                InlineKeyboardButton(f"Style: {btn_mode}", callback_data="tog:template_button_mode"),
                InlineKeyboardButton(f"Shorten: {auto_sh}", callback_data="tog:auto_shorten_template"),
            ],
            [InlineKeyboardButton("🚀 Open Post Builder", callback_data="tpl:start_new")],
            [InlineKeyboardButton("⬅️ Back", callback_data="set:home")],
        ]
    )
    return text, kb


def render_fsub_menu() -> Tuple[str, InlineKeyboardMarkup]:
    channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
    lines = [
        "📢 <b>Force-Sub & Join-Request Manager</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        "• <b>Normal:</b> User must join channel.",
        "• <b>Req-Join 🚪:</b> User clicks 'Request to Join' & gets instant access!",
        "",
    ]
    kb_rows = []
    if channels:
        lines.append(f"<b>Active Channels ({len(channels)}):</b>")
        for idx, ch in enumerate(channels, start=1):
            cid = ch["id"]
            mode_lbl = "🚪 Req-Join" if ch["request"] else "📢 Normal"
            lines.append(f"  {idx}. <code>{cid}</code> — <b>{mode_lbl}</b>")
            kb_rows.append(
                [
                    InlineKeyboardButton(f"🔁 {cid} ({mode_lbl})", callback_data=f"fsub:tog:{cid}"),
                    InlineKeyboardButton("🗑️", callback_data=f"fsub:del:{cid}"),
                ]
            )
    else:
        lines.append("<i>No Force-Sub channels added yet.</i>")

    kb_rows.append(
        [
            InlineKeyboardButton("➕ Add Channel", callback_data="edit:add_fsub"),
            InlineKeyboardButton("✏️ FSub Message", callback_data="edit:force_sub_text"),
        ]
    )
    kb_rows.append([InlineKeyboardButton("⬅️ Back", callback_data="set:home")])
    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


def render_security_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    pr = "🟢 ON (Forward Disabled)" if s["protect_content"] else "🔴 OFF"
    pub = "🟢 ON (Anyone Auto-Link)" if s["public_mode"] else "🔒 OFF (Admins Only)"
    ch_btn = "🟢 ON" if s.get("auto_channel_button") else "🔴 OFF"
    pro_fsub = "🟢 ON" if s.get("pro_bypass_fsub") else "🔴 OFF"
    admins = s.get("admins", [])
    adm_list = ", ".join(str(a) for a in admins) if admins else "None (Owner only)"

    text = (
        "🛡️ <b>Security, Automation & VIP Controls</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Protect Content:</b> {pr}\n"
        f"• <b>Public Auto-Link Mode:</b> {pub}\n"
        f"• <b>DB Channel Auto-Button:</b> {ch_btn}\n"
        f"• <b>VIP Pro Bypass FSub:</b> {pro_fsub}\n"
        f"• <b>Owner ID:</b> <code>{Config.OWNER_ID}</code>\n"
        f"• <b>Extra Admins:</b> <code>{adm_list}</code>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Protect Content ({'OFF' if s['protect_content'] else 'ON'})",
                    callback_data="tog:protect_content",
                ),
                InlineKeyboardButton(
                    f"Public Mode ({'OFF' if s['public_mode'] else 'ON'})",
                    callback_data="tog:public_mode",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"DB Auto-Btn ({ch_btn})", callback_data="tog:auto_channel_button"
                ),
                InlineKeyboardButton(
                    f"VIP FSub Skip ({pro_fsub})", callback_data="tog:pro_bypass_fsub"
                ),
            ],
            [
                InlineKeyboardButton("➕ Add Admin", callback_data="edit:add_admin"),
                InlineKeyboardButton("➖ Remove Admin", callback_data="edit:rem_admin"),
            ],
            [InlineKeyboardButton("⬅️ Back", callback_data="set:home")],
        ]
    )
    return text, kb


@Client.on_message(filters.command("settings") & filters.private)
async def cmd_settings(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        await msg.reply_text("🔒 Only bot admins can open Settings.")
        return
    text, kb = render_settings_home()
    await msg.reply_text(text, reply_markup=kb)


@Client.on_callback_query(filters.regex(r"^(set|tog|clear|edit|fsub|util):"))
async def settings_callback_handler(client: Client, cb: CallbackQuery) -> None:
    user_id = cb.from_user.id
    data = cb.data or ""

    if data == "util:close":
        USER_STATES.pop(user_id, None)
        try:
            await cb.message.delete()
        except Exception:
            await cb.answer("Closed.")
        return

    if data == "util:help":
        await cb.answer()
        await cb.message.reply_text("📚 Click any shared file link to receive files immediately!")
        return

    if data == "util:myplan":
        await cb.answer()
        doc = await db.get_user(user_id)
        pro_until = float(doc.get("pro_until", 0))
        now = time.time()
        status = (
            f"💎 VIP Pro Active ({format_duration(int(pro_until - now))})"
            if pro_until > now
            else "🆓 Free Plan"
        )
        await cb.message.reply_text(f"🪪 <b>Your Plan:</b> {status}\nUse <code>/myplan</code> for full details.")
        return

    if not is_admin(user_id):
        await cb.answer("🔒 Admin access required!", show_alert=True)
        return

    # 1-Tap Force-Sub Channel Toggle / Delete
    if data.startswith("fsub:"):
        _, action, cid_str = data.split(":", 2)
        cid = int(cid_str)
        channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
        if action == "tog":
            for ch in channels:
                if ch["id"] == cid:
                    ch["request"] = not ch["request"]
                    INVITE_LINK_CACHE.pop((cid, True), None)
                    INVITE_LINK_CACHE.pop((cid, False), None)
                    await cb.answer(f"Switched to {'Req-Join 🚪' if ch['request'] else 'Normal 📢'}")
                    break
        elif action == "del":
            channels = [ch for ch in channels if ch["id"] != cid]
            await cb.answer(f"Removed {cid}")
        await db.update_setting("force_sub_channels", channels)
        t, kb = render_fsub_menu()
        await safe_edit(cb, t, kb)
        return

    nav_map = {
        "set:home": render_settings_home,
        "set:autodelete": render_autodelete_menu,
        "set:shortener": render_shortener_menu,
        "set:messages": render_messages_menu,
        "set:templates": render_templates_menu,
        "set:fsub": render_fsub_menu,
        "set:security": render_security_menu,
    }
    if data in nav_map:
        text, kb = nav_map[data]()
        await safe_edit(cb, text, kb)
        return

    if data.startswith("tog:"):
        key = data.split(":", 1)[1]
        s = db.get_settings()
        if key == "shortener_mode":
            new_val = "verify" if s.get("shortener_mode") == "direct" else "direct"
            await db.update_setting("shortener_mode", new_val)
            await cb.answer(f"Mode: {new_val.upper()}")
            t, kb = render_shortener_menu()
            await safe_edit(cb, t, kb)
            return

        new_val = not bool(s.get(key, False))
        await db.update_setting(key, new_val)
        await cb.answer(f"Updated: {'ON' if new_val else 'OFF'}")

        if key == "auto_delete":
            t, kb = render_autodelete_menu()
        elif key == "shortener_enabled":
            t, kb = render_shortener_menu()
        elif key == "use_custom_caption":
            t, kb = render_messages_menu()
        elif key in ("template_button_mode", "auto_shorten_template"):
            t, kb = render_templates_menu()
        else:
            t, kb = render_security_menu()
        await safe_edit(cb, t, kb)
        return

    if data == "clear:start_pic":
        await db.update_setting("start_pic", "")
        await cb.answer("Start photo cleared!")
        t, kb = render_messages_menu()
        await safe_edit(cb, t, kb)
        return

    if data.startswith("edit:"):
        field = data.split(":", 1)[1]
        if field in ("add_admin", "rem_admin") and user_id != Config.OWNER_ID:
            await cb.answer("🔒 Only Owner can manage admins!", show_alert=True)
            return
        USER_STATES[user_id] = {"mode": "edit_setting", "data": {"field": field}}
        await cb.answer()
        await cb.message.reply_text(
            f"{EDIT_PROMPTS.get(field, 'Send new value:')}\n\n<i>Send /cancel to abort.</i>"
        )
        return

    if data == "util:test_shortener":
        await cb.answer("Testing shortener...")
        test_url = f"https://t.me/{runtime.bot_username}?start=test_ping"
        short, ok = await shorten_url(test_url, force=True)
        if ok:
            await cb.message.reply_text(
                f"✅ <b>Shortener Working!</b>\n🔗 Result: <code>{short}</code>",
                disable_web_page_preview=True,
            )
        else:
            await cb.message.reply_text("❌ <b>Shortener Test Failed!</b> Check Domain & API Key.")
        return

    if data == "util:stats":
        await cb.answer()
        stats = await db.get_stats()
        await cb.message.reply_text(
            f"📊 <b>Live Stats</b>\n"
            f"👥 Users: <code>{stats['users']}</code> | 💎 Pro: <code>{stats['pro']}</code> | 🚫 Banned: <code>{stats['banned']}</code>\n"
            f"🔗 Links: <code>{stats['links']}</code> | 📥 Deliveries: <code>{stats['downloads']}</code>"
        )


async def handle_setting_input(client: Client, msg: Message, field: str) -> None:
    user_id = msg.from_user.id
    text_val = (msg.text or msg.caption or "").strip()

    try:
        if field == "start_pic":
            if msg.photo:
                await db.update_setting("start_pic", msg.photo.file_id)
            elif text_val.startswith("http"):
                await db.update_setting("start_pic", text_val)
            else:
                await msg.reply_text("❌ Please send a Photo or Image URL.")
                return
            USER_STATES.pop(user_id, None)
            await msg.reply_text("✅ <b>Start Photo updated!</b>")
            t, kb = render_messages_menu()
            await msg.reply_text(t, reply_markup=kb)
            return

        if field in ("auto_delete_time", "verify_expire"):
            if not text_val.isdigit() or int(text_val) < 10:
                await msg.reply_text("❌ Send a valid number of seconds (min 10).")
                return
            await db.update_setting(field, int(text_val))
            USER_STATES.pop(user_id, None)
            await msg.reply_text(f"✅ Updated to <b>{format_duration(int(text_val))}</b>!")
            t, kb = render_autodelete_menu() if field == "auto_delete_time" else render_shortener_menu()
            await msg.reply_text(t, reply_markup=kb)
            return

        if field in ("add_quality", "rem_quality"):
            quals = list(db.get_settings().get("template_qualities", []))
            if field == "add_quality":
                if text_val and text_val not in quals:
                    quals.append(text_val)
                    await db.update_setting("template_qualities", quals)
                    await msg.reply_text(f"✅ Added quality: <b>{html.escape(text_val)}</b>")
                else:
                    await msg.reply_text("⚠️ Already exists or empty.")
            else:
                if text_val in quals:
                    quals.remove(text_val)
                    await db.update_setting("template_qualities", quals)
                    await msg.reply_text(f"✅ Removed quality: <b>{html.escape(text_val)}</b>")
                else:
                    await msg.reply_text("❌ Quality not found.")
            USER_STATES.pop(user_id, None)
            t, kb = render_templates_menu()
            await msg.reply_text(t, reply_markup=kb)
            return

        if field == "add_fsub":
            cid: Optional[int] = msg.forward_from_chat.id if msg.forward_from_chat else None
            if cid is None:
                try:
                    cid = int(text_val)
                except ValueError:
                    await msg.reply_text("❌ Send a valid Channel ID (e.g., <code>-1001234567890</code>) or forward a channel post.")
                    return
            channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
            if not any(c["id"] == cid for c in channels):
                channels.append({"id": cid, "request": False})
                await db.update_setting("force_sub_channels", channels)
                await msg.reply_text(f"✅ Added Force-Sub channel: <code>{cid}</code> (Tap it below to switch Normal ↔ Req-Join!)")
            else:
                await msg.reply_text("ℹ️ Channel is already in Force-Sub list.")
            USER_STATES.pop(user_id, None)
            t, kb = render_fsub_menu()
            await msg.reply_text(t, reply_markup=kb)
            return

        if field in ("add_admin", "rem_admin"):
            try:
                tid = int(text_val)
            except ValueError:
                await msg.reply_text("❌ Send a valid numeric Telegram User ID.")
                return
            admins = list(db.get_settings().get("admins", []))
            if field == "add_admin" and tid not in admins:
                admins.append(tid)
                await db.update_setting("admins", admins)
                await msg.reply_text(f"✅ Added Admin: <code>{tid}</code>")
            elif field == "rem_admin" and tid in admins:
                admins.remove(tid)
                await db.update_setting("admins", admins)
                await msg.reply_text(f"✅ Removed Admin: <code>{tid}</code>")
            USER_STATES.pop(user_id, None)
            t, kb = render_security_menu()
            await msg.reply_text(t, reply_markup=kb)
            return

        val = (
            ""
            if text_val.lower() == "none" and field in ("tutorial_url", "template_footer")
            else (msg.text.html if msg.text else text_val)
        )
        if field in ("shortener_domain", "shortener_api", "tutorial_url"):
            val = "" if text_val.lower() == "none" else text_val

        await db.update_setting(field, val)
        USER_STATES.pop(user_id, None)
        await msg.reply_text("✅ <b>Setting saved!</b>")

        if field in ("auto_delete_msg", "after_delete_msg"):
            t, kb = render_autodelete_menu()
        elif field in ("shortener_domain", "shortener_api", "tutorial_url"):
            t, kb = render_shortener_menu()
        elif field in ("template_header", "template_row", "template_footer"):
            t, kb = render_templates_menu()
        else:
            t, kb = render_messages_menu()
        await msg.reply_text(t, reply_markup=kb)

    except Exception as exc:
        logger.error("Setting update error (%s): %s", field, exc)
        await msg.reply_text(f"❌ Error: <code>{html.escape(str(exc))}</code>")
