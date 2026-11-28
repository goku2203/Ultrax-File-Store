"""
Full Live Custom /settings Panel (Zero-Restart Control).
Features:
  • 3-Mode URL Shortener: Direct | Per-Link Verify | Unlimited Pass Verify
  • Silent Auto-Delete toggle (After-Del Msg & Retry Button OFF by default)
  • Custom /cancel message & ON/OFF toggle + inline Cancel button on prompts
  • Force-Sub Custom Image + 1-Tap Normal ↔ Req-Join toggle
  • User Replies / Silent Mode toggle + Log Channel live editor
"""

import html
import logging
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
    delete_message_ids,
    format_duration,
    get_log_channel_id,
    is_admin,
    normalize_fsub_channels,
    reply_temp,
    runtime,
    safe_delete_msg,
    safe_edit,
    safe_edit_message,
    schedule_delete_msgs,
    shorten_url,
)
from script import Script

logger = logging.getLogger("FileStoreBot.Settings")

EDIT_PROMPTS: Dict[str, str] = {
    "auto_delete_time": "⏲️ Send <b>File Auto-Delete Timer in seconds</b> (e.g., <code>300</code> = 5m, <code>600</code> = 10m):",
    "verify_success_delete_time": "⏲️ Send <b>Verify Success Auto-Delete Timer in seconds</b> (e.g., <code>10</code>, <code>15</code>, <code>30</code>):",
    "settings_delete_time": "⏲️ Send <b>Settings Toast Auto-Delete Timer in seconds</b> (e.g., <code>3</code>, <code>5</code>, <code>10</code>):",
    "auto_delete_msg": "✏️ Send new <b>Auto-Delete Warning Message</b> (HTML allowed, use <code>{time}</code>):",
    "after_delete_msg": "✏️ Send new <b>After-Delete Message</b> (HTML allowed):",
    "cancel_msg": "✏️ Send new <b>Custom Cancel Message</b> (shown when /cancel is clicked):",
    "shortener_domain": "🌐 Send your <b>Shortener Domain</b> (e.g., <code>gplinks.com</code>):",
    "shortener_api": "🔑 Send your <b>Shortener API Key</b>:",
    "verify_expire": "⏳ Send <b>Unlimited Verify Pass Duration in seconds</b> (e.g., <code>43200</code> = 12h):",
    "tutorial_url": "📺 Send your <b>Tutorial URL</b> (https://...) or <code>none</code> to remove:",
    "start_text": "✏️ Send new <b>Start Message</b> (placeholders: <code>{mention}</code>, <code>{first}</code>, <code>{id}</code>):",
    "start_pic": "🖼️ Send a <b>Photo</b> or direct Image URL for Start Welcome Photo:",
    "about_text": "ℹ️ Send new <b>About Page Text</b> (HTML allowed; <code>{bot_username}</code> supported):",
    "help_text": "📚 Send new <b>Help Page Text</b> (HTML allowed):",
    "admin_text": "👨‍💻 Send new <b>Admin Page Text</b> (HTML allowed):",
    "admin_contact_url": "🔗 Send <b>Admin Contact URL</b> (e.g., <code>https://t.me/YourUsername</code>) or <code>none</code>:",
    "force_sub_text": "✏️ Send new <b>Force-Subscribe Message</b> (HTML allowed):",
    "force_sub_pic": "🖼️ Send a <b>Photo</b> or direct Image URL for Force-Sub Banner Image:",
    "custom_caption": "✏️ Send new <b>Custom Caption</b> (placeholders: <code>{filename}</code>, <code>{filesize}</code>, <code>{caption}</code>):",
    "add_quality": "➕ Send a <b>New Quality Label</b> (e.g., <code>4K</code>, <code>HDRip</code>, <code>360p</code>):",
    "rem_quality": "➖ Send the exact <b>Quality Label</b> to remove (e.g., <code>480p</code>):",
    "template_header": "✏️ Send new <b>Template Header</b> (use <code>{title}</code>):",
    "template_row": "✏️ Send new <b>Template Row Format</b> (use <code>{quality}</code> & <code>{link}</code>):",
    "template_footer": "✏️ Send new <b>Template Footer</b> (or <code>none</code> to clear):",
    "add_fsub": "📢 Send <b>Channel ID</b> (e.g., <code>-1001234567890</code>) OR forward a post from that channel:",
    "log_channel_id": "📋 Send <b>Log Channel ID</b> (e.g., <code>-1001234567890</code>), forward a post from it, or send <code>0</code> to disable:",
    "add_admin": "👤 Send numeric <b>Telegram User ID</b> to promote as Admin:",
    "rem_admin": "👤 Send numeric <b>Telegram User ID</b> to remove from Admins:",
}

SHORTENER_MODE_LABELS = {
    "direct": "DIRECT",
    "per_link": "PER-LINK VERIFY",
    "verify": "UNLIMITED VERIFY",
}


def render_settings_home() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    ad = "🟢 ON" if s["auto_delete"] else "🔴 OFF"
    sh = "🟢 ON" if s["shortener_enabled"] else "🔴 OFF"
    sh_mode = SHORTENER_MODE_LABELS.get(s.get("shortener_mode", "direct"), "DIRECT")
    ur = "🟢 ON" if s.get("user_reply_enabled", False) else "🔇 Silent"
    fsub_cnt = len(normalize_fsub_channels(s.get("force_sub_channels", [])))
    log_cid = get_log_channel_id()

    text = (
        "⚙️ <b>UltraFileStoreBot v2.2 Master Panel</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"⏱️ <b>File Auto-Delete:</b> {ad} (<code>{format_duration(s['auto_delete_time'])}</code>)\n"
        f"🔗 <b>URL Shortener:</b> {sh} (<code>{sh_mode}</code>)\n"
        f"📢 <b>Force-Sub Channels:</b> <code>{fsub_cnt}</code>\n"
        f"💬 <b>User Replies:</b> {ur}\n"
        f"📋 <b>Log Channel:</b> <code>{log_cid if log_cid else 'Not Set'}</code>\n"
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
                InlineKeyboardButton("📝 Messages & Pages", callback_data="set:messages"),
                InlineKeyboardButton("🎬 Templates", callback_data="set:templates"),
            ],
            [
                InlineKeyboardButton("📢 Force-Sub & Img", callback_data="set:fsub"),
                InlineKeyboardButton("🛡️ Security & Logs", callback_data="set:security"),
            ],
            [
                InlineKeyboardButton(Script.BTN_BACK, callback_data="start:home"),
                InlineKeyboardButton(Script.BTN_CLOSE, callback_data="util:close"),
            ],
        ]
    )
    return text, kb


def render_autodelete_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    ad = "🟢 ON" if s["auto_delete"] else "🔴 OFF"
    aft = "🟢 ON" if s.get("after_delete_msg_enabled", False) else "🔴 OFF"
    vs = "🟢 ON" if s.get("verify_success_auto_delete", True) else "🔴 OFF"
    fs = "🟢 ON" if s.get("fsub_auto_delete", True) else "🔴 OFF"
    sa = "🟢 ON" if s.get("settings_auto_delete", True) else "🔴 OFF"
    tm = "🟢 ON" if s.get("temp_msg_auto_delete", True) else "🔴 OFF"

    text = (
        "⏱️ <b>Full Auto-Delete Controls</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Files Auto-Delete:</b> {ad} (<code>{format_duration(s['auto_delete_time'])}</code>)\n"
        f"• <b>After-Del Msg &amp; Retry Btn:</b> {aft}\n"
        f"• <b>Verify Success Auto-Del:</b> {vs} (<code>{s.get('verify_success_delete_time', 15)}s</code>)\n"
        f"• <b>FSub Join Auto-Del:</b> {fs}\n"
        f"• <b>Settings/Input Auto-Del:</b> {sa} (<code>{s.get('settings_delete_time', 5)}s</code>)\n"
        f"• <b>Temp &amp; Template Auto-Del:</b> {tm}"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"Files Auto-Del ({ad})", callback_data="tog:auto_delete"),
                InlineKeyboardButton("⏲️ File Timer", callback_data="edit:auto_delete_time"),
            ],
            [
                InlineKeyboardButton(f"After-Del Msg ({aft})", callback_data="tog:after_delete_msg_enabled"),
                InlineKeyboardButton("✏️ Warning Msg", callback_data="edit:auto_delete_msg"),
            ],
            [
                InlineKeyboardButton(f"Verify OK Del ({vs})", callback_data="tog:verify_success_auto_delete"),
                InlineKeyboardButton("⏲️ Verify Timer", callback_data="edit:verify_success_delete_time"),
            ],
            [
                InlineKeyboardButton(f"FSub Join Del ({fs})", callback_data="tog:fsub_auto_delete"),
                InlineKeyboardButton(f"Settings Del ({sa})", callback_data="tog:settings_auto_delete"),
            ],
            [
                InlineKeyboardButton(f"Temp/Tpl Del ({tm})", callback_data="tog:temp_msg_auto_delete"),
                InlineKeyboardButton("⏲️ Toast Timer", callback_data="edit:settings_delete_time"),
            ],
            [InlineKeyboardButton("✏️ After-Del Msg Text", callback_data="edit:after_delete_msg")],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def render_shortener_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    status = "🟢 ENABLED" if s["shortener_enabled"] else "🔴 DISABLED"
    mode = s.get("shortener_mode", "direct")
    mode_label = SHORTENER_MODE_LABELS.get(mode, "DIRECT")
    domain = s.get("shortener_domain") or "Not Set"
    api = s.get("shortener_api", "")
    api_masked = f"{api[:4]}...{api[-4:]}" if len(api) > 8 else ("Set" if api else "Not Set")
    tut = s.get("tutorial_url") or "Not Set"

    text = (
        "🔗 <b>URL Shortener Controls (3 Modes)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Status:</b> {status}\n"
        f"• <b>Active Mode:</b> <code>{mode_label}</code>\n"
        "   ↳ <b>DIRECT:</b> Shortens every generated share link\n"
        "   ↳ <b>PER-LINK:</b> Verify every clicked link (auto-deletes old verify)\n"
        "   ↳ <b>UNLIMITED:</b> Verify once -> unlimited files for X hours\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Domain:</b> <code>{html.escape(domain)}</code>\n"
        f"• <b>API Key:</b> <code>{html.escape(api_masked)}</code>\n"
        f"• <b>Unlimited Pass Expiry:</b> <code>{format_duration(int(s['verify_expire']))}</code>\n"
        f"• <b>Tutorial URL:</b> <code>{html.escape(tut)}</code>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Shortener ({'Turn OFF' if s['shortener_enabled'] else 'Turn ON'})",
                    callback_data="tog:shortener_enabled",
                )
            ],
            [
                InlineKeyboardButton(
                    f"{'✅ ' if mode == 'direct' else ''}🔗 Direct",
                    callback_data="shmode:direct",
                ),
                InlineKeyboardButton(
                    f"{'✅ ' if mode == 'per_link' else ''}🎟️ Per-Link",
                    callback_data="shmode:per_link",
                ),
                InlineKeyboardButton(
                    f"{'✅ ' if mode == 'verify' else ''}♾️ Unlimited",
                    callback_data="shmode:verify",
                ),
            ],
            [
                InlineKeyboardButton("🌐 Set Domain", callback_data="edit:shortener_domain"),
                InlineKeyboardButton("🔑 Set API Key", callback_data="edit:shortener_api"),
            ],
            [
                InlineKeyboardButton("⏳ Pass Expiry", callback_data="edit:verify_expire"),
                InlineKeyboardButton("📺 Tutorial URL", callback_data="edit:tutorial_url"),
            ],
            [InlineKeyboardButton("🧪 Test Shortener Now", callback_data="util:test_shortener")],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def render_messages_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    cap_status = "🟢 ON" if s["use_custom_caption"] else "🔴 OFF"
    pic_status = "✅ Set" if s.get("start_pic") else "❌ None"
    cancel_st = "🟢 ON" if s.get("cancel_msg_enabled", True) else "🔴 OFF"
    contact_url = s.get("admin_contact_url") or "Not Set"
    text = (
        "📝 <b>Messages, Pages &amp; Cancel Control</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Start Photo:</b> {pic_status}\n"
        f"• <b>Custom File Caption:</b> {cap_status}\n"
        f"• <b>/cancel Confirm Msg:</b> {cancel_st}\n"
        f"• <b>Admin Contact URL:</b> <code>{html.escape(contact_url)}</code>\n"
        "<i>Tip: You can also edit defaults directly in script.py!</i>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✏️ Start Msg", callback_data="edit:start_text"),
                InlineKeyboardButton("🖼️ Start Photo", callback_data="edit:start_pic"),
                InlineKeyboardButton("🗑️ Clear Pic", callback_data="clear:start_pic"),
            ],
            [
                InlineKeyboardButton("ℹ️ About Txt", callback_data="edit:about_text"),
                InlineKeyboardButton("📚 Help Txt", callback_data="edit:help_text"),
            ],
            [
                InlineKeyboardButton("👨‍💻 Admin Txt", callback_data="edit:admin_text"),
                InlineKeyboardButton("🔗 Admin URL", callback_data="edit:admin_contact_url"),
            ],
            [
                InlineKeyboardButton(f"Cancel Msg ({cancel_st})", callback_data="tog:cancel_msg_enabled"),
                InlineKeyboardButton("✏️ Cancel Txt", callback_data="edit:cancel_msg"),
            ],
            [
                InlineKeyboardButton(f"Caption ({cap_status})", callback_data="tog:use_custom_caption"),
                InlineKeyboardButton("✏️ Edit Caption", callback_data="edit:custom_caption"),
            ],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def render_templates_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    quals = s.get("template_qualities", [])
    btn_mode = "🔘 Buttons" if s.get("template_button_mode") else "🔗 Links"
    auto_sh = "🟢 ON" if s.get("auto_shorten_template", True) else "🔴 OFF"
    text = (
        "🎬 <b>Post Template Settings</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Qualities:</b> <code>{html.escape(', '.join(quals))}</code>\n"
        f"• <b>Link Style:</b> {btn_mode}\n"
        f"• <b>Auto-Shorten:</b> {auto_sh}\n\n"
        f"📌 <b>Header:</b> <code>{html.escape(s['template_header'])}</code>"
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
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def render_fsub_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    channels = normalize_fsub_channels(s.get("force_sub_channels", []))
    pic_st = "✅ Set" if s.get("force_sub_pic") else "❌ None"
    ad_st = "🟢 ON" if s.get("fsub_auto_delete", True) else "🔴 OFF"

    lines = [
        "📢 <b>Force-Sub, Banner Image &amp; Req-Join</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Force-Sub Image:</b> {pic_st}",
        f"• <b>Auto-Delete After Join:</b> {ad_st}",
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
            InlineKeyboardButton(f"Auto-Del Join ({ad_st})", callback_data="tog:fsub_auto_delete"),
        ]
    )
    kb_rows.append(
        [
            InlineKeyboardButton("🖼️ Set FSub Image", callback_data="edit:force_sub_pic"),
            InlineKeyboardButton("🗑️ Clear FSub Img", callback_data="clear:force_sub_pic"),
        ]
    )
    kb_rows.append([InlineKeyboardButton("✏️ Edit FSub Text", callback_data="edit:force_sub_text")])
    kb_rows.append([InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")])
    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


def render_security_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    pr = "🟢 ON" if s["protect_content"] else "🔴 OFF"
    pub = "🟢 Public" if s["public_mode"] else "🔒 Admins"
    ur = "🟢 ON" if s.get("user_reply_enabled", False) else "🔇 Silent"
    ch_btn = "🟢 ON" if s.get("auto_channel_button") else "🔴 OFF"
    pro_fsub = "🟢 ON" if s.get("pro_bypass_fsub") else "🔴 OFF"
    log_cid = get_log_channel_id()
    admins = s.get("admins", [])
    adm_list = ", ".join(str(a) for a in admins) if admins else "Owner Only"

    text = (
        "🛡️ <b>Security, Silent Mode &amp; Logs</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>User Replies / Reaction:</b> {ur}\n"
        f"• <b>Protect Content:</b> {pr}\n"
        f"• <b>Auto-Link Mode:</b> {pub}\n"
        f"• <b>DB Auto-Button:</b> {ch_btn} | <b>VIP FSub Skip:</b> {pro_fsub}\n"
        f"• <b>Log Channel ID:</b> <code>{log_cid if log_cid else 'Not Set'}</code>\n"
        f"• <b>Extra Admins:</b> <code>{adm_list}</code>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"User Replies ({ur})", callback_data="tog:user_reply_enabled"),
                InlineKeyboardButton(f"Protect ({pr})", callback_data="tog:protect_content"),
            ],
            [
                InlineKeyboardButton(f"Auto-Link ({pub})", callback_data="tog:public_mode"),
                InlineKeyboardButton(f"DB Auto-Btn ({ch_btn})", callback_data="tog:auto_channel_button"),
            ],
            [
                InlineKeyboardButton(f"VIP FSub Skip ({pro_fsub})", callback_data="tog:pro_bypass_fsub"),
                InlineKeyboardButton("📋 Set Log Channel", callback_data="edit:log_channel_id"),
            ],
            [
                InlineKeyboardButton("➕ Add Admin", callback_data="edit:add_admin"),
                InlineKeyboardButton("➖ Remove Admin", callback_data="edit:rem_admin"),
            ],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def _menu_for_field(field: str) -> Tuple[str, InlineKeyboardMarkup]:
    if field in ("auto_delete_time", "verify_success_delete_time", "settings_delete_time", "auto_delete_msg", "after_delete_msg"):
        return render_autodelete_menu()
    if field in ("shortener_domain", "shortener_api", "verify_expire", "tutorial_url"):
        return render_shortener_menu()
    if field in ("add_quality", "rem_quality", "template_header", "template_row", "template_footer"):
        return render_templates_menu()
    if field in ("add_fsub", "force_sub_pic", "force_sub_text"):
        return render_fsub_menu()
    if field in ("add_admin", "rem_admin", "log_channel_id"):
        return render_security_menu()
    return render_messages_menu()


@Client.on_message(filters.command("settings") & filters.private)
async def cmd_settings(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    text, kb = render_settings_home()
    await msg.reply_text(text, reply_markup=kb)
    if db.get_settings().get("settings_auto_delete", True):
        await safe_delete_msg(msg)


@Client.on_callback_query(filters.regex(r"^(set|tog|shmode|clear|edit|fsub|util):"))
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

    if data == "util:cancel_action":
        USER_STATES.pop(user_id, None)
        await safe_delete_msg(cb.message)
        s = db.get_settings()
        if s.get("cancel_msg_enabled", True):
            cancel_txt = s.get("cancel_msg", Script.CANCEL_TXT)
            toast = await client.send_message(cb.message.chat.id, cancel_txt)
            if s.get("settings_auto_delete", True) or s.get("temp_msg_auto_delete", True):
                schedule_delete_msgs(client, toast.chat.id, [toast.id], int(s.get("settings_delete_time", 5)))
        await cb.answer("Cancelled")
        return

    if not is_admin(user_id):
        await cb.answer("🔒 Admin access required!", show_alert=True)
        return

    # 3-Mode Shortener Selector (Direct / Per-Link / Unlimited)
    if data.startswith("shmode:"):
        new_mode = data.split(":", 1)[1]
        if new_mode in ("direct", "per_link", "verify"):
            await db.update_setting("shortener_mode", new_mode)
            await cb.answer(f"Mode set to {SHORTENER_MODE_LABELS[new_mode]}!")
            t, kb = render_shortener_menu()
            await safe_edit(cb, t, kb)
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
        await cb.answer()
        return

    if data.startswith("tog:"):
        key = data.split(":", 1)[1]
        s = db.get_settings()
        new_val = not bool(s.get(key, False))
        await db.update_setting(key, new_val)
        await cb.answer(f"Updated: {'ON' if new_val else 'OFF'}")

        if key in (
            "auto_delete",
            "after_delete_msg_enabled",
            "verify_success_auto_delete",
            "settings_auto_delete",
            "temp_msg_auto_delete",
        ):
            t, kb = render_autodelete_menu()
        elif key == "fsub_auto_delete":
            if cb.message and "Force-Sub" in (cb.message.text or cb.message.caption or ""):
                t, kb = render_fsub_menu()
            else:
                t, kb = render_autodelete_menu()
        elif key == "shortener_enabled":
            t, kb = render_shortener_menu()
        elif key in ("use_custom_caption", "cancel_msg_enabled"):
            t, kb = render_messages_menu()
        elif key in ("template_button_mode", "auto_shorten_template"):
            t, kb = render_templates_menu()
        else:
            t, kb = render_security_menu()
        await safe_edit(cb, t, kb)
        return

    if data.startswith("clear:"):
        field = data.split(":", 1)[1]
        await db.update_setting(field, "")
        await cb.answer("Cleared!")
        t, kb = render_fsub_menu() if field == "force_sub_pic" else render_messages_menu()
        await safe_edit(cb, t, kb)
        return

    if data.startswith("edit:"):
        field = data.split(":", 1)[1]
        if field in ("add_admin", "rem_admin") and user_id != Config.OWNER_ID:
            await cb.answer("🔒 Only Owner can manage admins!", show_alert=True)
            return

        await cb.answer()
        cancel_kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("❌ Cancel", callback_data="util:cancel_action")]]
        )
        prompt_msg = await cb.message.reply_text(
            f"{EDIT_PROMPTS.get(field, 'Send new value:')}\n\n<i>Tap Cancel or send /cancel to abort.</i>",
            reply_markup=cancel_kb,
        )
        USER_STATES[user_id] = {
            "mode": "edit_setting",
            "data": {
                "field": field,
                "prompt_msg_id": prompt_msg.id,
                "panel_chat_id": cb.message.chat.id,
                "panel_msg_id": cb.message.id,
                "panel_is_media": bool(cb.message.media),
            },
        }
        return

    if data == "util:test_shortener":
        await cb.answer("Testing shortener...")
        test_url = f"https://t.me/{runtime.bot_username}?start=test_ping"
        short, ok = await shorten_url(test_url, force=True)
        txt = (
            f"✅ <b>Shortener Working!</b>\n🔗 Result: <code>{short}</code>"
            if ok
            else "❌ <b>Shortener Test Failed!</b> Check Domain & API Key."
        )
        res_msg = await cb.message.reply_text(txt, disable_web_page_preview=True)
        if db.get_settings().get("temp_msg_auto_delete", True):
            schedule_delete_msgs(client, res_msg.chat.id, [res_msg.id], 15)
        return

    if data == "util:stats":
        await cb.answer()
        stats = await db.get_stats()
        stats_txt = (
            "📊 <b>Bot Live Statistics</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"👥 <b>Total Users:</b> <code>{stats['users']}</code>\n"
            f"💎 <b>Active VIP Pro:</b> <code>{stats['pro']}</code>\n"
            f"🚫 <b>Banned Users:</b> <code>{stats['banned']}</code>\n"
            f"🔗 <b>Stored Links:</b> <code>{stats['links']}</code>\n"
            f"📥 <b>Total Deliveries:</b> <code>{stats['downloads']}</code>"
        )
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("🔄 Refresh", callback_data="util:stats"),
                    InlineKeyboardButton(Script.BTN_BACK, callback_data="start:home"),
                ]
            ]
        )
        await safe_edit(cb, stats_txt, kb)


async def handle_setting_input(client: Client, msg: Message, state_data: dict) -> None:
    """
    Saves live setting changes AND auto-deletes the bot prompt + admin's sent input/ID,
    while refreshing the original settings panel in-place!
    """
    user_id = msg.from_user.id
    field = state_data["field"]
    prompt_msg_id = state_data.get("prompt_msg_id")
    panel_chat_id = state_data.get("panel_chat_id")
    panel_msg_id = state_data.get("panel_msg_id")
    panel_is_media = bool(state_data.get("panel_is_media", False))
    auto_del_on = bool(db.get_settings().get("settings_auto_delete", True))
    toast_delay = max(2, int(db.get_settings().get("settings_delete_time", 5)))
    text_val = (msg.text or msg.caption or "").strip()

    async def _finish(confirm_text: str) -> None:
        USER_STATES.pop(user_id, None)
        if auto_del_on:
            ids_to_del = [msg.id]
            if prompt_msg_id:
                ids_to_del.append(prompt_msg_id)
            await delete_message_ids(client, msg.chat.id, ids_to_del)

        t, kb = _menu_for_field(field)
        updated_panel = False
        if panel_chat_id and panel_msg_id:
            updated_panel = await safe_edit_message(
                client, panel_chat_id, panel_msg_id, panel_is_media, t, kb
            )
        if not updated_panel:
            await client.send_message(msg.chat.id, t, reply_markup=kb)

        toast = await client.send_message(msg.chat.id, confirm_text, disable_web_page_preview=True)
        if auto_del_on:
            schedule_delete_msgs(client, toast.chat.id, [toast.id], toast_delay)

    async def _invalid(err_text: str) -> None:
        await reply_temp(client, msg, err_text, delay=toast_delay, delete_user_msg=auto_del_on)

    try:
        if field in ("start_pic", "force_sub_pic"):
            if msg.photo:
                await db.update_setting(field, msg.photo.file_id)
            elif text_val.startswith("http"):
                await db.update_setting(field, text_val)
            else:
                await _invalid("❌ Please send a valid Photo or Image URL.")
                return
            label = "Start Photo" if field == "start_pic" else "Force-Sub Image"
            await _finish(f"✅ <b>{label} updated!</b>")
            return

        if field in ("auto_delete_time", "verify_expire", "verify_success_delete_time", "settings_delete_time"):
            min_sec = 2 if field in ("verify_success_delete_time", "settings_delete_time") else 10
            if not text_val.isdigit() or int(text_val) < min_sec:
                await _invalid(f"❌ Send a valid number of seconds (minimum {min_sec}).")
                return
            await db.update_setting(field, int(text_val))
            await _finish(f"✅ Timer updated to <b>{format_duration(int(text_val))}</b>!")
            return

        if field in ("add_quality", "rem_quality"):
            quals = list(db.get_settings().get("template_qualities", []))
            if field == "add_quality":
                if text_val and text_val not in quals:
                    quals.append(text_val)
                    await db.update_setting("template_qualities", quals)
                    await _finish(f"✅ Added quality: <b>{html.escape(text_val)}</b>")
                else:
                    await _invalid("⚠️ Quality already exists or empty.")
            else:
                if text_val in quals:
                    quals.remove(text_val)
                    await db.update_setting("template_qualities", quals)
                    await _finish(f"✅ Removed quality: <b>{html.escape(text_val)}</b>")
                else:
                    await _invalid("❌ Quality not found.")
            return

        if field == "add_fsub":
            cid: Optional[int] = msg.forward_from_chat.id if msg.forward_from_chat else None
            if cid is None:
                try:
                    cid = int(text_val)
                except ValueError:
                    await _invalid("❌ Send a valid Channel ID (<code>-100...</code>) or forward a post.")
                    return
            channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
            if not any(c["id"] == cid for c in channels):
                channels.append({"id": cid, "request": False})
                await db.update_setting("force_sub_channels", channels)
                await _finish(f"✅ Added Force-Sub channel: <code>{cid}</code>")
            else:
                await _finish("ℹ️ Channel is already in Force-Sub list.")
            return

        if field == "log_channel_id":
            cid: Optional[int] = msg.forward_from_chat.id if msg.forward_from_chat else None
            if cid is None:
                try:
                    cid = int(text_val)
                except ValueError:
                    await _invalid("❌ Send a valid Channel ID (<code>-100...</code>), forward a post, or send <code>0</code>.")
                    return
            await db.update_setting("log_channel_id", cid)
            await _finish(
                f"✅ Log Channel updated to <code>{cid}</code>!" if cid else "🗑️ Log Channel disabled."
            )
            return

        if field in ("add_admin", "rem_admin"):
            try:
                tid = int(text_val)
            except ValueError:
                await _invalid("❌ Send a valid numeric Telegram User ID.")
                return
            admins = list(db.get_settings().get("admins", []))
            if field == "add_admin":
                if tid not in admins:
                    admins.append(tid)
                    await db.update_setting("admins", admins)
                await _finish(f"✅ Added Admin: <code>{tid}</code>")
            else:
                if tid in admins:
                    admins.remove(tid)
                    await db.update_setting("admins", admins)
                await _finish(f"✅ Removed Admin: <code>{tid}</code>")
            return

        clearable = ("tutorial_url", "template_footer", "admin_contact_url")
        plain_fields = ("shortener_domain", "shortener_api", "tutorial_url", "admin_contact_url")
        if text_val.lower() == "none" and field in clearable:
            val = ""
        elif field in plain_fields:
            val = text_val
        else:
            val = msg.text.html if msg.text else text_val

        await db.update_setting(field, val)
        await _finish("✅ <b>Setting saved successfully!</b>")

    except Exception as exc:
        logger.error("Setting update error (%s): %s", field, exc)
        await _invalid(f"❌ Error: <code>{html.escape(str(exc))}</code>")
