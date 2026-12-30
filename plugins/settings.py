# Full Live Custom /settings Panel (Zero-Restart Control)

import asyncio
import html
import logging
import re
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
from helper.post_share import my_channel, save_destination, saved_chats
from helper.post_templates import (
    BUTTON_LABEL, DETAIL_LINES, FIELD_NAMES, PROFILES, button_label, format_line, profile, setting_key,
)
from helper.utils import (
    ACTIVE_VERIFY_TOKENS,
    FSUB_PROMPT_MSGS,
    INVITE_LINK_CACHE,
    KNOWN_USERS_SET,
    SHORTLINK_CACHE,
    USER_STATES,
    VERIFY_POOL,
    VERIFY_POOL_SIZE,
    VERIFY_PROMPT_MSGS,
    VERIFY_SUCCESS_MSGS,
    clear_input_prompts,
    clear_verify_pool,
    delete_message_ids,
    format_duration,
    get_log_channel_id,
    get_user_lock,
    is_admin,
    normalize_fsub_channels,
    refill_verify_pool,
    reply_input_error,
    reply_temp,
    runtime,
    safe_delete_msg,
    safe_edit,
    schedule_confirmation_cleanup,
    schedule_delete_msgs,
    send_log,
    shorten_url,
    update_input_panel,
)
from plugins import automatic
from plugins.admin import render_stats
from plugins.template import template_controls
from script import Script

logger = logging.getLogger("FileStoreBot.Settings")

SHORTENER_MODE_LABELS = {
    "direct": "DIRECT",
    "per_link": "PER-LINK VERIFY",
    "verify": "UNLIMITED PASS",
}

EDIT_PROMPTS: Dict[str, str] = {
    **automatic.PROMPTS,
    "auto_delete_time": "⏲️ Send <b>File Auto-Delete Timer in seconds</b> (e.g. <code>300</code> = 5m, <code>600</code> = 10m):",
    "verify_success_delete_time": "⏲️ Send <b>Verify Success Auto-Delete Timer in seconds</b> (e.g. <code>10</code>, <code>15</code>):",
    "settings_delete_time": "⏲️ Send <b>Confirmation &amp; Input Error Auto-Delete Timer in seconds</b> (e.g. <code>3</code>, <code>5</code>):",
    "auto_delete_msg": "✏️ Send new <b>Auto-Delete Warning Message</b> (use <code>{time}</code>):",
    "after_delete_msg": "✏️ Send new <b>After-Delete Message</b> (HTML allowed):",
    "cancel_msg": "✏️ Send new <b>Custom Cancel Message</b> (shown when /cancel is clicked):",
    "maintenance_msg": "🔧 Send new <b>Maintenance Mode Message</b> (shown to users when Maintenance is ON):",
    "shortener_domain": "🌐 Send your <b>Shortener Domain</b> (e.g. <code>gplinks.com</code>):",
    "shortener_api": "🔑 Send your <b>Shortener API Key</b>:",
    "verify_expire": "⏳ Send <b>Unlimited Pass Duration in seconds</b> (e.g. <code>43200</code> = 12h):",
    "tutorial_url": "📺 Send <b>Tutorial URL</b> (https://...) or <code>none</code> to clear:",
    "start_text": "✏️ Send new <b>Start Message</b> (placeholders: <code>{mention}</code>, <code>{first}</code>, <code>{id}</code>):",
    "start_pic": "🖼️ Send a <b>Photo</b> or Image URL for Start Welcome Photo:",
    "about_text": "✏️ Send new <b>About Page Text</b> (HTML allowed):",
    "help_text": "✏️ Send new <b>Help Page Text</b> (HTML allowed):",
    "admin_text": "✏️ Send new <b>Admin Contact Page Text</b> (HTML allowed):",
    "force_sub_text": "✏️ Send new <b>Force-Sub Message</b> (HTML allowed):",
    "force_sub_pic": "🖼️ Send a <b>Photo</b> or Image URL for Force-Sub Banner Image:",
    "custom_caption": "✏️ Send new <b>Custom Caption</b> (<code>{filename}</code>, <code>{filesize}</code>, <code>{caption}</code>):",
    "add_quality": "➕ Send new <b>Quality Label</b> (e.g. <code>4K</code>, <code>HDRip</code>):",
    "rem_quality": "➖ Send exact <b>Quality Label</b> to remove (e.g. <code>480p</code>):",
    "add_share_chat": (
        "📤 <b>Direct Share</b>\nSend a chat ID, e.g. <code>-1001234567890</code>, "
        "or forward an original channel post here.\n"
        "The first saved chat becomes My Channel. Give the bot permission to post there."
    ),
    "add_fsub": "📢 Send <b>Channel ID</b> (<code>-100...</code>) OR forward a post from that channel:",
    "log_channel_id": "📋 Send <b>Log Channel ID</b> (<code>-100...</code>), forward a post from it, or send <code>0</code> to disable:",
    "add_admin": "👤 Send numeric <b>User ID</b> to add as Admin:",
    "rem_admin": "👤 Send numeric <b>User ID</b> to remove from Admins:",
}


def render_settings_home() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    mode = "Automatic" if s.get("automatic_mode") else "Manual"
    ad = "🟢 ON" if s["auto_delete"] else "🔴 OFF"
    sh = "🟢 ON" if s["shortener_enabled"] else "🔴 OFF"
    sh_mode = SHORTENER_MODE_LABELS.get(s.get("shortener_mode", "direct"), "DIRECT")
    ur = "🟢 ON" if s.get("user_reply_enabled", False) else "🔇 Silent"
    fsub_cnt = len(normalize_fsub_channels(s.get("force_sub_channels", [])))
    log_cid = get_log_channel_id()
    maint = "🔧 ON" if s.get("maintenance_mode", False) else "🟢 Live"

    text = (
        "⚙️ <b>UltraFileStoreBot v2.3 Master Panel</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🚦 <b>Bot Status:</b> {maint} | <b>User Replies:</b> {ur}\n"
        f"⏱️ <b>File Auto-Delete:</b> {ad} (<code>{format_duration(s['auto_delete_time'])}</code>)\n"
        f"🔗 <b>URL Shortener:</b> {sh} (<code>{sh_mode}</code>)\n"
        f"📢 <b>Force-Sub Channels:</b> <code>{fsub_cnt}</code>\n"
        f"📋 <b>Log Channel:</b> <code>{log_cid if log_cid else 'Not Set'}</code>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Tap any section below to customize live:"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"🎬 Post mode · {mode}", callback_data="set:automatic"),
                InlineKeyboardButton("📢 My Channel", callback_data="set:direct_share"),
            ],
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
                InlineKeyboardButton("👤 User Controls", callback_data="set:users"),
            ],
            [
                InlineKeyboardButton("🛡️ Admins & Logs", callback_data="set:security"),
                InlineKeyboardButton("♻️ Reset Data", callback_data="set:reset_confirm"),
            ],
            [
                InlineKeyboardButton("🔄 Reset Settings", callback_data="set:sreset_confirm"),
            ],
            [
                InlineKeyboardButton(Script.BTN_BACK, callback_data="start:home"),
                InlineKeyboardButton(Script.BTN_CLOSE, callback_data="util:close"),
            ],
        ]
    )
    return text, kb


def render_reset_confirm_menu() -> Tuple[str, InlineKeyboardMarkup]:
    text = (
        "⚠️ <b>Confirm Database Reset</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Are you sure you want to wipe all stored data?\n\n"
        "🗑️ <b>Will Be Deleted:</b>\n"
        "• All Bot Users (<code>users</code>)\n"
        "• All Force-Sub Join Requests (<code>join_requests</code>)\n"
        "• All Stored Links &amp; Delivery Stats (<code>links</code>)\n"
        "• All In-Memory Caches\n\n"
        "🛡️ <b>Safe (No Changes):</b>\n"
        "• All <b>Bot Settings</b> (FSub channels, Shortener, Templates, Admins, Messages, Auto-Delete) will remain <b>100% untouched</b>!"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Yes, Reset Now", callback_data="set:reset_execute"),
                InlineKeyboardButton("❌ No, Cancel", callback_data="set:home"),
            ]
        ]
    )
    return text, kb


def render_settings_reset_confirm_menu() -> Tuple[str, InlineKeyboardMarkup]:
    text = (
        "⚠️ <b>Confirm Settings Reset</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Are you sure you want to reset all bot settings to default?\n\n"
        "🔄 <b>Will Be Reset To Default:</b>\n"
        "• Auto-Delete, URL Shortener, Messages &amp; Pages\n"
        "• Templates, Force-Sub Channels &amp; Images\n"
        "• User Controls, Admins &amp; Log Channel\n\n"
        "🛡️ <b>Safe (No Changes):</b>\n"
        "• All <b>Users, Join Requests &amp; Stored Links</b> will remain <b>100% untouched</b>!"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Yes, Reset Settings", callback_data="set:sreset_execute"),
                InlineKeyboardButton("❌ No, Cancel", callback_data="set:home"),
            ]
        ]
    )
    return text, kb


def render_autodelete_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    ad = "🟢 ON" if s["auto_delete"] else "🔴 OFF"
    after_st = "🟢 ON" if s.get("after_delete_enabled", False) else "🔇 Silent"
    vd = "🟢 ON" if s.get("verify_success_auto_delete", True) else "🔴 OFF"
    sd = "🟢 ON" if s.get("settings_auto_delete", True) else "🔴 OFF"
    fd = "🟢 ON" if s.get("fsub_auto_delete", True) else "🔴 OFF"
    td = "🟢 ON" if s.get("temp_msg_auto_delete", True) else "🔴 OFF"

    text = (
        "⏱️ <b>Full Auto-Delete Controls</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Delivered Files:</b> {ad} (<code>{format_duration(s['auto_delete_time'])}</code>)\n"
        f"• <b>After-Delete Msg &amp; Retry Btn:</b> {after_st}\n"
        f"• <b>Verify Success Msg:</b> {vd} (<code>{s.get('verify_success_delete_time', 15)}s</code>)\n"
        f"• <b>/settings Command Cleanup:</b> {sd}\n"
        f"• <b>Confirmations &amp; Input Errors:</b> <code>{s.get('settings_delete_time', 5)}s</code>\n"
        f"• <b>Force-Sub Join Cleanup:</b> {fd}\n"
        f"• <b>Temp / Notice Auto-Clean:</b> {td}"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"Files Auto-Del ({ad})", callback_data="tog:auto_delete"),
                InlineKeyboardButton("⏲️ File Timer", callback_data="edit:auto_delete_time"),
            ],
            [
                InlineKeyboardButton(f"After-Del Msg ({after_st})", callback_data="tog:after_delete_enabled"),
                InlineKeyboardButton("✏️ After-Del Txt", callback_data="edit:after_delete_msg"),
            ],
            [
                InlineKeyboardButton(f"Verify Success ({vd})", callback_data="tog:verify_success_auto_delete"),
                InlineKeyboardButton("⏲️ Verify Timer", callback_data="edit:verify_success_delete_time"),
            ],
            [
                InlineKeyboardButton(f"/settings Del ({sd})", callback_data="tog:settings_auto_delete"),
                InlineKeyboardButton("⏲️ Confirmation Timer", callback_data="edit:settings_delete_time"),
            ],
            [
                InlineKeyboardButton(f"FSub Auto-Del ({fd})", callback_data="tog:fsub_auto_delete"),
                InlineKeyboardButton(f"Temp Clean ({td})", callback_data="tog:temp_msg_auto_delete"),
            ],
            [InlineKeyboardButton("✏️ File Warning Message", callback_data="edit:auto_delete_msg")],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def render_shortener_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    status = "🟢 ENABLED" if s["shortener_enabled"] else "🔴 DISABLED"
    mode = s.get("shortener_mode", "direct")
    mode_label = SHORTENER_MODE_LABELS.get(mode, "DIRECT")
    fast_pool = "🟢 ON" if s.get("fast_verify_pool", True) else "🔴 OFF"
    domain = s.get("shortener_domain") or "Not Set"
    api = s.get("shortener_api", "")
    api_masked = f"{api[:4]}...{api[-4:]}" if len(api) > 8 else ("Set" if api else "Not Set")
    tut = s.get("tutorial_url") or "Not Set"

    text = (
        "🔗 <b>URL Shortener Controls (3 Modes + Turbo Pool)</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Status:</b> {status}\n"
        f"• <b>Active Mode:</b> <code>{mode_label}</code>\n"
        f"• <b>Turbo Verify Pool:</b> {fast_pool} (<code>{len(VERIFY_POOL)}/{VERIFY_POOL_SIZE} ready</code>)\n"
        "   ↳ <i>Pre-shortens verify links in background for 0ms instant verify!</i>\n"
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
                ),
                InlineKeyboardButton(
                    f"⚡ Turbo Pool ({fast_pool})",
                    callback_data="tog:fast_verify_pool",
                ),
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
            [
                InlineKeyboardButton("🧪 Test API", callback_data="util:test_shortener"),
                InlineKeyboardButton("🔄 Warm Pool Now", callback_data="util:warm_pool"),
            ],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def render_messages_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    cap_st = "🟢 ON" if s["use_custom_caption"] else "🔴 OFF"
    pic_st = "✅ Set" if s.get("start_pic") else "❌ None"
    can_st = "🟢 ON" if s.get("cancel_msg_enabled", True) else "🔴 OFF"

    text = (
        "📝 <b>Messages, Pages &amp; Media</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>Start Photo:</b> {pic_st}\n"
        f"• <b>Custom File Caption:</b> {cap_st}\n"
        f"• <b>/cancel Notice Msg:</b> {can_st}\n\n"
        "Edit any text below or customize defaults in <code>script.py</code>."
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✏️ Start Msg", callback_data="edit:start_text"),
                InlineKeyboardButton("🖼️ Start Photo", callback_data="edit:start_pic"),
            ],
            [
                InlineKeyboardButton("🗑️ Clear Start Pic", callback_data="clear:start_pic"),
                InlineKeyboardButton("✏️ About Page", callback_data="edit:about_text"),
            ],
            [
                InlineKeyboardButton("✏️ Help Page", callback_data="edit:help_text"),
                InlineKeyboardButton("✏️ Admin Page", callback_data="edit:admin_text"),
            ],
            [
                InlineKeyboardButton(f"Caption ({cap_st})", callback_data="tog:use_custom_caption"),
                InlineKeyboardButton("✏️ Edit Caption", callback_data="edit:custom_caption"),
            ],
            [
                InlineKeyboardButton(f"Cancel Msg ({can_st})", callback_data="tog:cancel_msg_enabled"),
                InlineKeyboardButton("✏️ Cancel Txt", callback_data="edit:cancel_msg"),
            ],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


# Field values are entered in the builder. Templates only control visibility and formatting.
TEMPLATE_FIELDS = {}
LINE_FIELDS = {line: field for field, line in DETAIL_LINES.items()}
EXAMPLES = {
    "template_header": ("🎬 {title}", "🎬 Tomb Raider"),
    "template_footer": ("Watch more on @MyChannel", "Watch more on @MyChannel"),
    "template_row": ("🔗 {quality} • {link}", "🔗 480p • https://t.me/example"),
    "template_audio_line": ("🔊 Audio : {audio}", "🔊 Audio : Tamil | Eng"),
    "template_season_line": ("📅 Season : {season}", "📅 Season : 02"),
    "template_episode_line": ("▶️ Episode : {episode}", "▶️ Episode : 01-08"),
    "template_episodes_line": ("🎞 Total Episodes : {total_episodes}", "🎞 Total Episodes : 8"),
}
for kind, module in PROFILES.items():
    for name in ("add_quality", "rem_quality"):
        EDIT_PROMPTS[setting_key(kind, name)] = EDIT_PROMPTS[name]
        TEMPLATE_FIELDS[setting_key(kind, name)] = (kind, name)
    for name in ("template_button_mode", "auto_shorten_template", "template_button_label"):
        TEMPLATE_FIELDS[setting_key(kind, name)] = (kind, name)
    EDIT_PROMPTS[setting_key(kind, "template_button_label")] = (
        "📥 <b>Download button name</b>\nOnly used in Buttons mode.\n\n"
        "Type <code>Download Link</code> → 📥 Download Link 480p\n"
        "Type <code>⬇️ Get {quality}</code> → ⬇️ Get 480p\n"
        "Type <code>{quality}</code> → 480p\n"
        "<code>default</code> restores 📥 480p. Each quality keeps its own link."
    )
    tokens = "{title} {audio}" + (" {season} {episode} {total_episodes}" if kind == "series" else "")
    for name, (example, output) in EXAMPLES.items():
        if name not in module.DEFAULTS:
            continue
        key = setting_key(kind, name)
        TEMPLATE_FIELDS[key] = (kind, name)
        label = name.removeprefix("template_").replace("_", " ")
        if name in LINE_FIELDS:
            field = LINE_FIELDS[name]
            label = field.replace("_", " ") + " line"
            toggle = f"template_{field}_enabled"
            TEMPLATE_FIELDS[setting_key(kind, toggle)] = (kind, toggle)
        options = tokens + (" {quality} {link}" if name == "template_row" else "")
        hint = ("Include <code>{link}</code> for every quality." if name == "template_row"
                else "Send <code>none</code> to hide this line.")
        EDIT_PROMPTS[key] = (
            f"✏️ <b>{kind.title()} {label}</b>\n\n"
            f"<b>Custom</b> — send <code>{example}</code>\n"
            f"<b>Result</b> — {output}\n\n"
            "<code>auto</code> or <code>default</code> restores the standard format.\n"
            f"{hint}\nAvailable fields: <code>{options}</code>"
        )
TEMPLATE_FIELDS["template_header"] = ("movie", "template_header")
EDIT_PROMPTS["template_header"] = EDIT_PROMPTS["movie_template_header"]


def render_share_menu() -> Tuple[str, InlineKeyboardMarkup]:
    chats = saved_chats()
    primary = my_channel()
    text = (
        "📤 <b>Direct Share</b>\n"
        "Add a chat by ID or forward a channel post. Tap a saved chat to mark it ✅ My Channel.\n"
        "My Channel sends immediately to the selected chat. Share to Channel / Group sends as soon as you choose a chat.\n"
        "These settings apply to all bot admins. Use Remove to forget a chat."
    )
    rows = [[InlineKeyboardButton("➕ Add channel / group", callback_data="edit:add_share_chat")]]
    for item in chats:
        mark = "✅ " if item["id"] == primary else ""
        rows.append([
            InlineKeyboardButton(f"{mark}{item['title'][:30]} · {item['id']}",
                                 callback_data=f"set:my_channel:{item['id']}"),
            InlineKeyboardButton("➖ Remove", callback_data=f"set:remove_share:{item['id']}"),
        ])
    rows.append([InlineKeyboardButton("⬅️ Templates", callback_data="set:templates")])
    return text, InlineKeyboardMarkup(rows)


def render_templates_menu(kind="movie") -> Tuple[str, InlineKeyboardMarkup]:
    settings = profile(kind, db.get_settings())

    def control(label, name, action="edit"):
        return InlineKeyboardButton(label, callback_data=f"{action}:{setting_key(kind, name)}")

    def sample(name):
        fields = {"title": "Tomb Raider", "quality": "480p", "link": "https://t.me/example"}
        for key, sample_value in (("audio", "Tamil | Eng"), ("season", "01"),
                                  ("episode", "01-08"), ("total_episodes", "8")):
            if settings.get(f"template_{key}_enabled"):
                fields[key] = sample_value
        text = format_line(settings[name], fields)
        value = html.unescape(re.sub(r"<[^>]*>", "", text)) or "Hidden"
        return "<code>" + html.escape(value[:44] + ("…" if len(value) > 44 else "")) + "</code>"

    lines = [
        f"🎬 <b>{kind.title()} template</b>",
        "ON shows the field in Post Builder. OFF hides it from the builder and post.",
        "Use Line to change the format. Enter actual values in Post Builder.",
        "Tap Style to switch between links and buttons. Shorten uses the configured URL shortener.",
        "Qualities: " + html.escape(", ".join(settings["template_qualities"])[:80]),
        "<b>Example</b>",
        f"Header: {sample('template_header')}\nFooter: {sample('template_footer')}",
    ]
    rows = [
        [InlineKeyboardButton(("✅ " if kind == key else "") + key.title(),
                              callback_data=f"set:templates:{key}") for key in PROFILES],
        [control("➕ Quality", "add_quality"), control("➖ Quality", "rem_quality")],
        [control("Header", "template_header"), control("Footer", "template_footer")],
    ]
    for field, line in DETAIL_LINES.items():
        if line not in settings:
            continue
        toggle = f"template_{field}_enabled"
        enabled = settings[toggle]
        row = [control(FIELD_NAMES[field] + (" · ON" if enabled else " · OFF"), toggle, "tog")]
        if enabled:
            row.append(control(field.replace("_", " ").capitalize() + " line", line))
            lines.append(sample(line))
        rows.append(row)
    if settings["template_button_mode"]:
        label = button_label(settings["template_button_label"], "480p")
        lines.append(f"Example button: <code>{html.escape(label)}</code>")
        rows.append([control("📥 Download button name", "template_button_label")])
    else:
        lines.append(f"Link row: {sample('template_row')}")
        rows.append([control("🔗 Link row", "template_row")])
    rows.extend([
        [control("Style: " + ("Buttons" if settings["template_button_mode"] else "Links"), "template_button_mode", "tog"),
         control("Shorten: " + ("ON" if settings["auto_shorten_template"] else "OFF"), "auto_shorten_template", "tog")],
        template_controls(in_builder=False, kind=kind),
        [InlineKeyboardButton("📤 Direct Share", callback_data="set:direct_share")],
        [InlineKeyboardButton("🚀 Open Post Builder", callback_data="tpl:start_new")],
        [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
    ])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def render_fsub_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    channels = normalize_fsub_channels(s.get("force_sub_channels", []))
    pic_st = "✅ Set" if s.get("force_sub_pic") else "❌ None"
    ad_st = "🟢 ON" if s.get("fsub_auto_delete", True) else "🔴 OFF"

    lines = [
        "📢 <b>Force-Sub &amp; Join-Request Channels</b>",
        "━━━━━━━━━━━━━━━━━━━━",
        f"• <b>Force-Sub Image:</b> {pic_st}",
        f"• <b>Auto-Delete on Join:</b> {ad_st}",
        "",
        f"<b>Active Channels ({len(channels)}):</b>",
    ]
    buttons = []
    if not channels:
        lines.append("  <i>No channels configured.</i>")
    for ch in channels:
        cid = ch["id"]
        mode_lbl = "🚪 Req-Join" if ch["req"] else "📢 Normal"
        lines.append(f"  • <code>{cid}</code> — {mode_lbl}")
        buttons.append(
            [
                InlineKeyboardButton(f"{cid} ({mode_lbl})", callback_data=f"fsub:tog:{cid}"),
                InlineKeyboardButton("🗑️", callback_data=f"fsub:del:{cid}"),
            ]
        )

    buttons.append(
        [
            InlineKeyboardButton("➕ Add Channel", callback_data="edit:add_fsub"),
            InlineKeyboardButton("✏️ Force-Sub Text", callback_data="edit:force_sub_text"),
        ]
    )
    buttons.append(
        [
            InlineKeyboardButton("🖼️ Set FSub Image", callback_data="edit:force_sub_pic"),
            InlineKeyboardButton("👁 Image Preview", callback_data="fsub:preview"),
        ]
    )
    buttons.append([InlineKeyboardButton("🗑️ Clear FSub Img", callback_data="clear:force_sub_pic")])
    buttons.append([InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")])
    return "\n".join(lines), InlineKeyboardMarkup(buttons)


def render_users_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    ur = "🟢 ON" if s.get("user_reply_enabled", False) else "🔇 Silent"
    pr = "🟢 ON" if s["protect_content"] else "🔴 OFF"
    pub = "🟢 Public" if s["public_mode"] else "🔒 Admins"
    maint = "🔧 ON" if s.get("maintenance_mode", False) else "🔴 OFF"
    pro_fsub = "🟢 ON" if s.get("pro_bypass_fsub") else "🔴 OFF"
    b_plan = "🟢" if s.get("show_btn_myplan", True) else "🔴"
    b_about = "🟢" if s.get("show_btn_about", True) else "🔴"
    b_help = "🟢" if s.get("show_btn_help", True) else "🔴"
    b_admin = "🟢" if s.get("show_btn_admin", True) else "🔴"

    text = (
        "👤 <b>User Experience Controls</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>User Replies / Reaction:</b> {ur}\n"
        f"• <b>Protect Content (No Forward):</b> {pr}\n"
        f"• <b>Maintenance Mode:</b> {maint}\n"
        f"• <b>Auto-Link Access:</b> {pub}\n"
        f"• <b>VIP FSub Bypass:</b> {pro_fsub}\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🔘 <b>User /start Buttons Visibility:</b>\n"
        f"  {b_plan} My Plan  |  {b_about} About  |  {b_help} Help  |  {b_admin} Admin"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"User Replies ({ur})", callback_data="tog:user_reply_enabled"),
                InlineKeyboardButton(f"Protect ({pr})", callback_data="tog:protect_content"),
            ],
            [
                InlineKeyboardButton(f"Maintenance ({maint})", callback_data="tog:maintenance_mode"),
                InlineKeyboardButton("✏️ Maint Msg", callback_data="edit:maintenance_msg"),
            ],
            [
                InlineKeyboardButton(f"Auto-Link ({pub})", callback_data="tog:public_mode"),
                InlineKeyboardButton(f"VIP FSub Skip ({pro_fsub})", callback_data="tog:pro_bypass_fsub"),
            ],
            [
                InlineKeyboardButton(f"{b_plan} My Plan", callback_data="tog:show_btn_myplan"),
                InlineKeyboardButton(f"{b_about} About", callback_data="tog:show_btn_about"),
            ],
            [
                InlineKeyboardButton(f"{b_help} Help", callback_data="tog:show_btn_help"),
                InlineKeyboardButton(f"{b_admin} Admin", callback_data="tog:show_btn_admin"),
            ],
            [InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")],
        ]
    )
    return text, kb


def render_security_menu() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    ch_btn = "🟢 ON" if s.get("auto_channel_button") else "🔴 OFF"
    log_cid = get_log_channel_id()
    admins = s.get("admins", [])
    adm_list = ", ".join(str(a) for a in admins) if admins else "Owner Only"

    text = (
        "🛡️ <b>Admins, DB Automation &amp; Logs</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"• <b>DB Channel Auto-Button:</b> {ch_btn}\n"
        f"• <b>Log Channel ID:</b> <code>{log_cid if log_cid else 'Not Set'}</code>\n"
        f"• <b>Owner ID:</b> <code>{Config.OWNER_ID}</code>\n"
        f"• <b>Extra Admins:</b> <code>{adm_list}</code>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"DB Auto-Btn ({ch_btn})", callback_data="tog:auto_channel_button"),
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
    if field in (
        "auto_delete_time",
        "verify_success_delete_time",
        "settings_delete_time",
        "auto_delete_msg",
        "after_delete_msg",
    ):
        return render_autodelete_menu()
    if field in ("shortener_domain", "shortener_api", "verify_expire", "tutorial_url"):
        return render_shortener_menu()
    if field in automatic.PROMPTS:
        return automatic.settings_menu()
    if field == "add_share_chat":
        return render_share_menu()
    if field in TEMPLATE_FIELDS:
        return render_templates_menu(TEMPLATE_FIELDS[field][0])
    if field in ("add_fsub", "force_sub_pic", "force_sub_text"):
        return render_fsub_menu()
    if field == "maintenance_msg":
        return render_users_menu()
    if field in ("add_admin", "rem_admin", "log_channel_id"):
        return render_security_menu()
    return render_messages_menu()


@Client.on_message(filters.command("settings") & filters.private)
async def cmd_settings(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    if USER_STATES.get(msg.from_user.id, {}).get("mode") == "edit_setting":
        await clear_input_prompts(client, msg.chat.id, msg.from_user.id)
    t, kb = render_settings_home()
    await msg.reply_text(t, reply_markup=kb)
    if db.get_settings().get("settings_auto_delete", True):
        await safe_delete_msg(msg)


@Client.on_callback_query(
    filters.regex(r"^(set:|tog:|clear:|edit:|fsub:|shmode:|util:)")
)
async def settings_callback_router(client: Client, cb: CallbackQuery) -> None:
    user_id = cb.from_user.id
    if (cb.data or "").startswith(("edit:", "set:", "util:cancel_edit", "util:close")):
        async with get_user_lock(user_id):
            await _settings_action(client, cb, user_id)
    else:
        await _settings_action(client, cb, user_id)


async def _settings_action(client: Client, cb: CallbackQuery, user_id: int) -> None:
    data = cb.data or ""
    state = USER_STATES.get(user_id, {})
    pending = state.get("mode") == "edit_setting"
    if data == "util:close":
        if pending and state["data"]["panel_msg_id"] == cb.message.id:
            await clear_input_prompts(client, cb.message.chat.id, user_id)
        await safe_delete_msg(cb.message)
        return

    if not is_admin(user_id):
        await cb.answer("🔒 Admin access required!", show_alert=True)
        return

    if data == "util:cancel_edit":
        if not pending or state["data"]["prompt_id"] != cb.message.id:
            await safe_delete_msg(cb.message)
            await cb.answer("This prompt has expired.")
            return
        edit = state["data"]
        await clear_input_prompts(client, cb.message.chat.id, user_id)
        await update_input_panel(client, cb.message.chat.id, edit, *_menu_for_field(edit["field"]))
        s = db.get_settings()
        if s.get("cancel_msg_enabled", True):
            toast = await client.send_message(cb.message.chat.id, s.get("cancel_msg", Script.CANCEL_MSG_TXT))
            schedule_delete_msgs(client, toast.chat.id, [toast.id], 4)
        await cb.answer("Cancelled")
        return

    if pending and data.startswith("set:"):
        await clear_input_prompts(client, cb.message.chat.id, user_id)

    if data == "fsub:preview":
        picture = db.get_settings().get("force_sub_pic")
        if not picture:
            await cb.answer("Set an FSub image first.", show_alert=True)
            return
        try:
            preview = await client.send_photo(cb.message.chat.id, picture)
        except Exception:
            await cb.answer("Unable to load the FSub image. Try setting it again.", show_alert=True)
            return
        schedule_delete_msgs(client, cb.message.chat.id, [preview.id], 10)
        await cb.answer("Preview closes in 10 seconds.")
        return

    if data == "set:reset_confirm":
        t, kb = render_reset_confirm_menu()
        await safe_edit(cb, t, kb)
        await cb.answer()
        return

    if data == "set:reset_execute":
        await cb.answer("♻️ Cleaning database...")
        deleted = await db.reset_all_data()

        # Clear all runtime caches (without touching bot settings)
        KNOWN_USERS_SET.clear()
        ACTIVE_VERIFY_TOKENS.clear()
        FSUB_PROMPT_MSGS.clear()
        VERIFY_PROMPT_MSGS.clear()
        VERIFY_SUCCESS_MSGS.clear()
        SHORTLINK_CACHE.clear()
        INVITE_LINK_CACHE.clear()
        clear_verify_pool()
        asyncio.create_task(refill_verify_pool())

        result_text = (
            "✅ <b>Database Reset Complete!</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"👥 <b>Users Cleared:</b> <code>{deleted['users']}</code>\n"
            f"📢 <b>FSub Join Requests Cleared:</b> <code>{deleted['join_requests']}</code>\n"
            f"🔗 <b>Stored Links Cleared:</b> <code>{deleted['links']}</code>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "🛡️ <b>Bot Settings:</b> <code>Unchanged (Safe)</code>"
        )
        back_kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")]]
        )
        await safe_edit(cb, result_text, back_kb)
        await send_log(
            client,
            f"♻️ <b>Database Reset Executed by</b> <code>{user_id}</code>\n"
            f"Users: <code>{deleted['users']}</code> | FSub Reqs: <code>{deleted['join_requests']}</code> | Links: <code>{deleted['links']}</code>",
        )
        return

    if data == "set:sreset_confirm":
        t, kb = render_settings_reset_confirm_menu()
        await safe_edit(cb, t, kb)
        await cb.answer()
        return

    if data == "set:sreset_execute":
        await cb.answer("🔄 Resetting settings...")
        cleared = await db.reset_settings()

        # Clear runtime caches that depend on settings
        SHORTLINK_CACHE.clear()
        INVITE_LINK_CACHE.clear()
        clear_verify_pool()
        if db.get_settings().get("shortener_mode") in ("per_link", "verify"):
            asyncio.create_task(refill_verify_pool())

        result_text = (
            "✅ <b>Settings Reset Complete!</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            f"⚙️ <b>Saved Settings Cleared:</b> <code>{cleared}</code>\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "🛡️ <b>Users, Join Requests &amp; Links:</b> <code>Unchanged (Safe)</code>"
        )
        back_kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("⬅️ Back to Settings", callback_data="set:home")]]
        )
        await safe_edit(cb, result_text, back_kb)
        await send_log(
            client,
            f"🔄 <b>Settings Reset to Default by</b> <code>{user_id}</code>\n"
            f"Saved Settings Cleared: <code>{cleared}</code>",
        )
        return

    if data.startswith("shmode:"):
        new_mode = data.split(":", 1)[1]
        if new_mode in ("direct", "per_link", "verify"):
            await db.update_setting("shortener_mode", new_mode)
            if new_mode in ("per_link", "verify"):
                asyncio.create_task(refill_verify_pool())
            else:
                clear_verify_pool()
            await cb.answer(f"Mode set to {SHORTENER_MODE_LABELS[new_mode]}!")
            t, kb = render_shortener_menu()
            await safe_edit(cb, t, kb)
        return

    if data.startswith("fsub:tog:"):
        cid = int(data.split(":")[2])
        channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
        for ch in channels:
            if ch["id"] == cid:
                ch["req"] = not ch["req"]
                INVITE_LINK_CACHE.pop((cid, True), None)
                INVITE_LINK_CACHE.pop((cid, False), None)
                break
        await db.update_setting("force_sub_channels", channels)
        await cb.answer("Switched channel mode!")
        t, kb = render_fsub_menu()
        await safe_edit(cb, t, kb)
        return

    if data.startswith("fsub:del:"):
        cid = int(data.split(":")[2])
        channels = [
            c
            for c in normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
            if c["id"] != cid
        ]
        await db.update_setting("force_sub_channels", channels)
        await cb.answer("Removed channel!")
        t, kb = render_fsub_menu()
        await safe_edit(cb, t, kb)
        return

    if data.startswith("set:my_channel:"):
        target = data.split(":")[-1]
        if not any(str(chat["id"]) == target for chat in saved_chats()):
            return await cb.answer("This destination has been removed.", show_alert=True)
        chats = [dict(chat, primary=str(chat["id"]) == target) for chat in saved_chats()]
        await db.update_setting("direct_share_chats", chats)
        await safe_edit(cb, *render_share_menu())
        return await cb.answer("My Channel updated")

    if data.startswith("set:remove_share:"):
        target = data.split(":")[-1]
        chats = [item for item in saved_chats() if str(item["id"]) != target]
        await db.update_setting("direct_share_chats", chats)
        await safe_edit(cb, *render_share_menu())
        return await cb.answer("Destination removed")

    if data.startswith("set:ap:"):
        return await automatic.update_defaults(cb, data.split(":", 2)[2])

    nav_map = {
        "set:automatic": automatic.settings_menu,
        "set:direct_share": render_share_menu,
        "set:home": render_settings_home,
        "set:autodelete": render_autodelete_menu,
        "set:shortener": render_shortener_menu,
        "set:messages": render_messages_menu,
        "set:templates": render_templates_menu,
        "set:templates:movie": render_templates_menu,
        "set:templates:series": lambda: render_templates_menu("series"),
        "set:fsub": render_fsub_menu,
        "set:users": render_users_menu,
        "set:security": render_security_menu,
    }
    if data in nav_map:
        t, kb = nav_map[data]()
        await safe_edit(cb, t, kb)
        await cb.answer()
        return

    if data.startswith("tog:"):
        key = data.split(":", 1)[1]
        s = db.get_settings()
        if key in TEMPLATE_FIELDS:
            kind, name = TEMPLATE_FIELDS[key]
            current = profile(kind, s)[name]
        else:
            current = s.get(key, False)
        new_val = not bool(current)
        await db.update_setting(key, new_val)
        await cb.answer(f"Updated: {'ON' if new_val else 'OFF'}")

        if key in (
            "auto_delete",
            "after_delete_enabled",
            "verify_success_auto_delete",
            "settings_auto_delete",
            "fsub_auto_delete",
            "temp_msg_auto_delete",
        ):
            t, kb = render_autodelete_menu()
        elif key in ("shortener_enabled", "fast_verify_pool"):
            if db.get_settings().get("shortener_enabled") and db.get_settings().get("fast_verify_pool", True):
                asyncio.create_task(refill_verify_pool())
            else:
                clear_verify_pool()
            t, kb = render_shortener_menu()
        elif key in ("use_custom_caption", "cancel_msg_enabled"):
            t, kb = render_messages_menu()
        elif key in TEMPLATE_FIELDS:
            t, kb = render_templates_menu(kind)
        elif key in (
            "user_reply_enabled",
            "protect_content",
            "maintenance_mode",
            "public_mode",
            "pro_bypass_fsub",
            "show_btn_myplan",
            "show_btn_about",
            "show_btn_help",
            "show_btn_admin",
        ):
            t, kb = render_users_menu()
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

    if data == "clear:force_sub_pic":
        await db.update_setting("force_sub_pic", "")
        await cb.answer("Force-Sub image cleared!")
        t, kb = render_fsub_menu()
        await safe_edit(cb, t, kb)
        return

    if data.startswith("edit:"):
        if state.get("mode") == "automatic":
            if data == "edit:add_share_chat":
                await cb.answer()
                return await automatic.prompt(client, user_id, state["data"], "channel")
            return await cb.answer("Finish or cancel your draft before editing settings.", show_alert=True)
        field = data.split(":", 1)[1]
        if field in ("template_audio", "series_template_audio", "series_template_season",
                     "series_template_episode", "series_template_total_episodes"):
            return await cb.answer("Set this value in Post Builder.", show_alert=True)
        if field in ("add_admin", "rem_admin") and user_id != Config.OWNER_ID:
            await cb.answer("🔒 Only Owner can manage admins!", show_alert=True)
            return
        await clear_input_prompts(client, cb.message.chat.id, user_id)
        await cb.answer()
        prompt_kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("❌ Cancel", callback_data="util:cancel_edit")]]
        )
        prompt_msg = await cb.message.reply_text(
            f"{EDIT_PROMPTS.get(field, 'Send new value:')}\n\n<i>Tap Cancel or send /cancel to abort.</i>",
            reply_markup=prompt_kb,
        )
        USER_STATES[user_id] = {
            "mode": "edit_setting",
            "data": {
                "field": field,
                "prompt_id": prompt_msg.id,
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
            else "❌ <b>Shortener Test Failed!</b> Check Domain &amp; API Key."
        )
        res_msg = await cb.message.reply_text(txt, disable_web_page_preview=True)
        if db.get_settings().get("temp_msg_auto_delete", True):
            schedule_delete_msgs(client, res_msg.chat.id, [res_msg.id], 15)
        return

    if data == "util:warm_pool":
        await cb.answer("⚡ Warming Turbo Verify Pool...")
        ready = await refill_verify_pool()
        t, kb = render_shortener_menu()
        await safe_edit(cb, t, kb)
        toast = await cb.message.reply_text(
            f"⚡ <b>Turbo Verify Pool Ready:</b> <code>{ready}/{VERIFY_POOL_SIZE}</code> instant links cached!"
        )
        schedule_delete_msgs(client, toast.chat.id, [toast.id], 6)
        return

    if data == "util:stats":
        await cb.answer()
        back_kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton(Script.BTN_BACK, callback_data="start:home")]]
        )
        await safe_edit(cb, await render_stats(), back_kb)


async def handle_setting_input(client: Client, msg: Message, state_data: dict) -> None:
    user_id = msg.from_user.id
    field = state_data["field"]
    prompt_id = state_data.get("prompt_id")
    text_val = (msg.text or msg.caption or "").strip()

    async def _finish(confirm_txt: str) -> None:
        current = USER_STATES.get(user_id)
        if current and current["data"] is not state_data:
            await delete_message_ids(client, msg.chat.id, [msg.id, prompt_id])
            return
        USER_STATES.pop(user_id, None)
        await asyncio.gather(
            safe_delete_msg(msg),
            delete_message_ids(client, msg.chat.id, [prompt_id]),
        )
        await update_input_panel(client, msg.chat.id, state_data, *_menu_for_field(field))

        toast = await client.send_message(msg.chat.id, confirm_txt)
        schedule_confirmation_cleanup(client, toast)

    async def _invalid(err_txt: str) -> None:
        await reply_input_error(client, msg, err_txt)

    try:
        if field in automatic.PROMPTS:
            if not is_admin(user_id):
                return await clear_input_prompts(client, msg.chat.id, user_id)
            try:
                label = automatic.validate_label(field[3:], msg.text or "")
            except ValueError as exc:
                return await _invalid(str(exc))
            await db.update_setting(field, label)
            return await _finish("✅ Automatic label saved.")
        if field == "add_share_chat":
            if not is_admin(user_id):
                return await clear_input_prompts(client, msg.chat.id, user_id)
            try:
                chat = await save_destination(client, msg)
            except ValueError as exc:
                return await _invalid(str(exc))
            return await _finish(f"✅ Saved <b>{html.escape(chat.title or str(chat.id))}</b> for Direct Share.")

        if field in ("start_pic", "force_sub_pic"):
            if msg.photo:
                await db.update_setting(field, msg.photo.file_id)
            elif text_val.startswith("http"):
                await db.update_setting(field, text_val)
            else:
                await _invalid("❌ Please send a valid Photo or Image URL.")
                return
            lbl = "Start Photo" if field == "start_pic" else "Force-Sub Image"
            await _finish(f"✅ <b>{lbl} updated!</b>")
            return

        if field in (
            "auto_delete_time",
            "verify_expire",
            "verify_success_delete_time",
            "settings_delete_time",
        ):
            min_v = 2 if field == "settings_delete_time" else (3 if field == "verify_success_delete_time" else 10)
            if not text_val.isdigit() or int(text_val) < min_v:
                await _invalid(f"❌ Send valid seconds (minimum {min_v}).")
                return
            await db.update_setting(field, int(text_val))
            await _finish(f"✅ Timer updated to <b>{format_duration(int(text_val))}</b>!")
            return

        if field in TEMPLATE_FIELDS:
            kind, name = TEMPLATE_FIELDS[field]
            if name in ("add_quality", "rem_quality"):
                quals = list(profile(kind, db.get_settings())["template_qualities"])
                if name == "add_quality":
                    if not text_val or len(text_val.encode()) > 56 or text_val in quals:
                        return await _invalid("Send a new quality label of 1–56 bytes.")
                    quals.append(text_val)
                elif text_val in quals:
                    quals.remove(text_val)
                else:
                    return await _invalid("Quality not found. Send its exact label.")
                await db.update_setting(setting_key(kind, "template_qualities"), quals)
            elif name == "template_button_label":
                val = BUTTON_LABEL if text_val.lower() in ("auto", "default") else text_val
                remainder = val.replace("{quality}", "")
                if (not val or len(val) > 48 or "\n" in val or text_val.lower() == "none"
                        or "{" in remainder or "}" in remainder or val.count("{quality}") > 1):
                    return await _invalid("Send one short label, e.g. <code>⬇️ Download {quality}</code> or <code>default</code>.")
                await db.update_setting(field, val)
            elif name in EXAMPLES:
                if text_val.lower() in ("auto", "default"):
                    val = PROFILES[kind].DEFAULTS[name]
                elif text_val.lower() == "none" and name != "template_row":
                    val = ""
                elif not text_val or (name == "template_row" and "{link}" not in text_val):
                    return await _invalid("Example: <code>🔗 {quality} - {link}</code>. A link row needs <code>{link}</code>.")
                else:
                    val = getattr(msg.text or msg.caption, "html", text_val)
                if name in LINE_FIELDS:
                    toggle = f"template_{LINE_FIELDS[name]}_enabled"
                    await db.update_setting(setting_key(kind, toggle), bool(val))
                if val or name not in LINE_FIELDS:
                    await db.update_setting(setting_key(kind, name), val)
            else:
                return await _invalid("Use the toggle in Templates.")
            return await _finish(f"✅ <b>{kind.title()} template saved.</b>")

        if field == "add_fsub":
            cid: Optional[int] = None
            if msg.forward_from_chat:
                cid = msg.forward_from_chat.id
            else:
                try:
                    cid = int(text_val)
                except ValueError:
                    await _invalid("❌ Send a valid numeric Channel ID (e.g. <code>-100...</code>).")
                    return
            channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
            if not any(c["id"] == cid for c in channels):
                channels.append({"id": cid, "req": False})
                await db.update_setting("force_sub_channels", channels)
                await _finish(f"✅ Added Force-Sub channel: <code>{cid}</code>")
            else:
                await _finish("ℹ️ Channel already exists.")
            return

        if field == "log_channel_id":
            cid: Optional[int] = None
            if msg.forward_from_chat:
                cid = msg.forward_from_chat.id
            else:
                try:
                    cid = int(text_val)
                except ValueError:
                    await _invalid("❌ Send a valid numeric Channel ID (or <code>0</code> to disable).")
                    return
            await db.update_setting("log_channel_id", cid)
            await _finish(
                f"✅ Log Channel updated to <code>{cid}</code>!" if cid else "✅ Log Channel disabled!"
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

        if field in ("shortener_domain", "shortener_api", "tutorial_url"):
            val = "" if text_val.lower() == "none" else text_val
        else:
            val = msg.text.html if msg.text else text_val

        await db.update_setting(field, val)
        if field in ("shortener_domain", "shortener_api"):
            clear_verify_pool()
            asyncio.create_task(refill_verify_pool())
        await _finish("✅ <b>Setting saved successfully!</b>")
    except Exception as exc:
        logger.error("Setting update error (%s): %s", field, exc)
        await reply_temp(
            client, msg, f"❌ Error: <code>{html.escape(str(exc))}</code>", delay=5,
            delete_user_msg=bool(db.get_settings().get("settings_auto_delete", True)),
        )
