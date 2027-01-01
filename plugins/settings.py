# Full Live Custom /settings Panel (Zero-Restart Control)

import asyncio
import html
import logging
import re
from typing import Dict, Tuple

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
    BUTTON_LABEL, DETAIL_LINES, FIELD_NAMES, PROFILES, button_label, format_line, has_placeholder,
    profile, setting_key,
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
    runtime,
    safe_delete_msg,
    safe_edit,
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
    "auto_delete_time": "⏲️ <b>File Auto-Delete Timer</b>\n<blockquote>Send duration in seconds (e.g. <code>300</code> = 5m, <code>600</code> = 10m).</blockquote>",
    "verify_success_delete_time": "⏲️ <b>Verify Success Timer</b>\n<blockquote>Send duration in seconds (e.g. <code>10</code>, <code>15</code>).</blockquote>",
    "auto_delete_msg": "✏️ <b>Auto-Delete Warning Message</b>\n<blockquote>Send the new text. Use <code>{time}</code> for the countdown.</blockquote>",
    "after_delete_msg": "✏️ <b>After-Delete Message</b>\n<blockquote>Send the new text (HTML supported).</blockquote>",
    "cancel_msg": "✏️ <b>Custom Cancel Message</b>\n<blockquote>Send the message shown when /cancel is used.</blockquote>",
    "maintenance_msg": "🔧 <b>Maintenance Message</b>\n<blockquote>Send the message shown to users when Maintenance is ON.</blockquote>",
    "shortener_domain": "🌐 <b>Shortener Domain</b>\n<blockquote>Send your domain (e.g. <code>gplinks.com</code>).</blockquote>",
    "shortener_api": "🔑 <b>Shortener API Key</b>\n<blockquote>Send your API key.</blockquote>",
    "verify_expire": "⏳ <b>Unlimited Pass Duration</b>\n<blockquote>Send duration in seconds (e.g. <code>43200</code> = 12h).</blockquote>",
    "tutorial_url": "📺 <b>Tutorial URL</b>\n<blockquote>Send a link (https://...) or <code>none</code> to clear.</blockquote>",
    "start_text": "✏️ <b>Start Message</b>\n<blockquote>Placeholders: <code>{mention}</code>, <code>{first}</code>, <code>{id}</code>.</blockquote>",
    "start_pic": "🖼️ <b>Start Photo</b>\n<blockquote>Send a photo or direct image URL.</blockquote>",
    "about_text": "✏️ <b>About Page</b>\n<blockquote>Send the new text (HTML supported).</blockquote>",
    "help_text": "✏️ <b>Help Page</b>\n<blockquote>Send the new text (HTML supported).</blockquote>",
    "admin_text": "✏️ <b>Admin Contact Page</b>\n<blockquote>Send the new text (HTML supported).</blockquote>",
    "force_sub_text": "✏️ <b>Force-Sub Message</b>\n<blockquote>Send the new text (HTML supported).</blockquote>",
    "force_sub_pic": "🖼️ <b>Force-Sub Banner</b>\n<blockquote>Send a photo or direct image URL.</blockquote>",
    "custom_caption": "✏️ <b>Custom Caption</b>\n<blockquote>Placeholders: <code>{filename}</code>, <code>{filesize}</code>, <code>{caption}</code>.</blockquote>",
    "add_quality": "➕ <b>Add Quality</b>\n<blockquote>Send a quality label (e.g. <code>4K</code>, <code>HDRip</code>).</blockquote>",
    "rem_quality": "➖ <b>Remove Quality</b>\n<blockquote>Send the exact quality label to remove (e.g. <code>480p</code>).</blockquote>",
    "add_share_chat": (
        "📢 <b>Add My Channel</b>\n"
        "<blockquote>Send a chat ID (e.g. <code>-1001234567890</code>) or forward a channel post.</blockquote>\n"
        "<i>Make sure the bot is an admin with permission to post there.</i>"
    ),
    "add_fsub": "📢 <b>Add Force-Sub Channel</b>\n<blockquote>Send a Channel ID (<code>-100...</code>) or forward a post from it.</blockquote>",
    "log_channel_id": "📋 <b>Log Channel</b>\n<blockquote>Send a Channel ID (<code>-100...</code>), forward a post, or send <code>0</code> to disable.</blockquote>",
    "add_admin": "👤 <b>Add Admin</b>\n<blockquote>Send a numeric Telegram User ID.</blockquote>",
    "rem_admin": "👤 <b>Remove Admin</b>\n<blockquote>Send the numeric Telegram User ID to remove.</blockquote>",
}


def render_settings_home() -> Tuple[str, InlineKeyboardMarkup]:
    s = db.get_settings()
    mode = "ON" if s.get("automatic_mode") else "OFF"
    ad = "🟢 ON" if s["auto_delete"] else "🔴 OFF"
    sh = "🟢 ON" if s["shortener_enabled"] else "🔴 OFF"
    sh_mode = SHORTENER_MODE_LABELS.get(s.get("shortener_mode", "direct"), "DIRECT")
    ur = "🟢 ON" if s.get("user_reply_enabled", False) else "🔇 Silent"
    fsub_cnt = len(normalize_fsub_channels(s.get("force_sub_channels", [])))
    log_cid = get_log_channel_id()
    maint = "🔧 ON" if s.get("maintenance_mode", False) else "🟢 Live"

    text = (
        "⚙️ <b>Bot settings</b>\n"
        f"<blockquote>Bot · {maint}\nAuto Post Mode · {mode}\nUser replies · {ur}</blockquote>\n"
        f"<b>File cleanup</b> · {ad} ({format_duration(s['auto_delete_time'])})\n"
        f"<b>Short links</b> · {sh} ({sh_mode})\n"
        f"<b>Required channels</b> · {fsub_cnt}\n"
        f"<b>Log channel</b> · <code>{log_cid or 'Not set'}</code>\n\n"
        "<i>Choose a section to change its settings.</i>"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🎬 Auto Post Mode", callback_data="set:automatic"),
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
        "⚠️ <b>Delete all bot data?</b>\n"
        "<blockquote>This removes users, join requests, stored links, delivery stats and cached data. "
        "You cannot undo this action.</blockquote>\n"
        "<i>Your bot settings will stay the same.</i>"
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
        "⚠️ <b>Reset all settings?</b>\n"
        "<blockquote>This restores the defaults for admins, channels, messages, templates, "
        "short links, cleanup and user controls. You cannot undo this action.</blockquote>\n"
        "<i>Users, join requests and stored links will stay in place.</i>"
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
        "⏱️ <b>Auto-delete</b>\n"
        f"<blockquote>Files · {ad} ({format_duration(s['auto_delete_time'])})\n"
        f"After-delete message · {after_st}\n"
        f"Verification notice · {vd} ({s.get('verify_success_delete_time', 15)}s)</blockquote>\n"
        f"Delete /settings command · {sd}\n"
        f"Clean up join requests · {fd}\n"
        f"Temporary notices · {td}\n\n"
        "<i>Settings save silently. Input errors disappear automatically.</i>"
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
        "🔗 <b>Short links</b>\n"
        f"<blockquote>Status · {status}\nMode · {mode_label}\n"
        f"Ready links · {len(VERIFY_POOL)}/{VERIFY_POOL_SIZE} ({fast_pool})</blockquote>\n"
        f"Domain · <code>{html.escape(domain)}</code>\n"
        f"API key · <code>{html.escape(api_masked)}</code>\n"
        f"Pass duration · {format_duration(int(s['verify_expire']))}\n"
        f"Tutorial · <code>{html.escape(tut)}</code>\n\n"
        "<i>Test a link after changing your domain or API key.</i>"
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
        "📝 <b>Messages and pages</b>\n"
        f"<blockquote>Start photo · {pic_st}\nCustom captions · {cap_st}\n"
        f"Cancel message · {can_st}</blockquote>\n"
        "<i>Choose a message or photo to edit.</i>"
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
        "📥 <b>Download button name</b>\n<i>Only used in Buttons mode.</i>\n\n"
        "<blockquote>Type <code>Download Link</code> → 📥 Download Link 480p\n"
        "Type <code>⬇️ Get {quality}</code> → ⬇️ Get 480p\n"
        "Type <code>{quality}</code> → 480p</blockquote>\n"
        "<i>Send <code>default</code> to restore 📥 480p.</i>"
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
            f"<blockquote><b>Custom:</b> <code>{example}</code>\n"
            f"<b>Result:</b> {output}</blockquote>\n\n"
            "<i>Send <code>default</code> to restore standard format.</i>\n"
            f"<i>{hint}</i>\nAvailable fields: <code>{options}</code>"
        )
        if name in ("template_header", "template_footer"):
            sample = ("🎬 <b>{title}</b>" if name == "template_header"
                      else "<blockquote>Watch {title}</blockquote>\n<i>Follow @MyChannel</i>")
            EDIT_PROMPTS[key] = (
                f"📝 <b>{kind.title()} {label}</b>\nCopy this example and change the text.\n"
                f"<pre>{html.escape(sample)}</pre>\n<b>Preview</b>\n{sample.replace('{title}', 'Blue Sky')}\n\n"
                f"<b>Available tags</b>\n<code>{options}</code>\n\n" + automatic.FORMAT_HELP +
                "\n\n<i>Send <code>clear</code> to remove it or <code>default</code> to restore it.</i>"
            )
TEMPLATE_FIELDS["template_header"] = ("movie", "template_header")
EDIT_PROMPTS["template_header"] = EDIT_PROMPTS["movie_template_header"]
CLEARABLE = {"ap_header", "ap_footer"} | {
    key for key, (_, name) in TEMPLATE_FIELDS.items() if name in ("template_header", "template_footer")
}


SHARE_BACK = {
    "home": "set:home",
    "movie": "set:templates:movie",
    "series": "set:templates:series",
}


def render_share_menu(origin="home") -> Tuple[str, InlineKeyboardMarkup]:
    # Keep the source menu in each action so multiple open panels work independently.
    if origin not in SHARE_BACK:
        origin = "home"
    suffix = "" if origin == "home" else ":" + origin
    chats = saved_chats()
    primary = my_channel()
    text = (
        "📢 <b>My Channel</b>\nAdd a chat ID or forward a channel post.\n"
        "<blockquote>Tap a saved chat to select it. The ✅ marks your current destination.</blockquote>\n"
        "<i>All admins share this list. My Channel sends the post immediately.</i>"
    )
    rows = [[InlineKeyboardButton("➕ Add channel / group", callback_data="edit:add_share_chat" + suffix)]]
    for item in chats:
        mark = "✅ " if item["id"] == primary else ""
        rows.append([
            InlineKeyboardButton(f"{mark}{item['title'][:30]} · {item['id']}",
                                 callback_data=f"set:my_channel{suffix}:{item['id']}"),
            InlineKeyboardButton("➖ Remove", callback_data=f"set:remove_share{suffix}:{item['id']}"),
        ])
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data=SHARE_BACK[origin])])
    return text, InlineKeyboardMarkup(rows)


def render_templates_menu(kind="movie") -> Tuple[str, InlineKeyboardMarkup]:
    settings = profile(kind, db.get_settings())

    def control(label, name, action="edit"):
        return InlineKeyboardButton(label, callback_data=f"{action}:{setting_key(kind, name)}")

    def sample(name):
        fields = {"title": "Blue Sky", "quality": "480p", "link": "https://t.me/example"}
        for key, sample_value in (("audio", "Tamil | Eng"), ("season", "01"),
                                  ("episode", "01-08"), ("total_episodes", "8")):
            if settings.get(f"template_{key}_enabled"):
                fields[key] = sample_value
        text = format_line(settings[name], fields)
        if text and len(text) <= 120:
            try:
                automatic.validate_format(text)
            except ValueError:
                pass
            else:
                return text
        value = html.unescape(re.sub(r"<[^>]*>", "", text)) or "Hidden"
        return "<code>" + html.escape(value[:44] + ("…" if len(value) > 44 else "")) + "</code>"

    lines = [
        f"🎬 <b>{kind.title()} template</b>",
        "<i>Choose what appears in each post. Enter the details in Post Builder.</i>\n",
        "<blockquote><b>ON</b> shows a field. <b>OFF</b> hides it.\n"
        "Tap a line to edit its format. Use Style for buttons or links.</blockquote>",
        "<b>Qualities</b> · " + html.escape(", ".join(settings["template_qualities"])[:80]),
        "\n<b>Example post</b>",
    ]
    if settings.get("template_header"):
        lines.append(sample("template_header"))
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
            if not has_placeholder(field, settings):
                lines.append(sample(line))
        rows.append(row)
    if settings["template_button_mode"]:
        label = button_label(settings["template_button_label"], "480p")
        lines.append(f"Button · <code>{html.escape(label)}</code>")
        rows.append([control("📥 Download button name", "template_button_label")])
    else:
        lines.append(sample("template_row"))
        rows.append([control("🔗 Link row", "template_row")])
    if settings.get("template_footer"):
        lines.append(sample("template_footer"))
    rows.extend([
        [control("Style: " + ("Buttons" if settings["template_button_mode"] else "Links"), "template_button_mode", "tog"),
         control("Shorten: " + ("ON" if settings["auto_shorten_template"] else "OFF"), "auto_shorten_template", "tog")],
        template_controls(in_builder=False, kind=kind),
        [InlineKeyboardButton("📤 Direct Share", callback_data=f"set:direct_share:{kind}")],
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
        "📢 <b>Required channels</b>",
        f"<blockquote>Join image · {pic_st}\nClean up after joining · {ad_st}</blockquote>",
        "<i>Tap a channel to switch between joining and requesting access.</i>",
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
        "👤 <b>User controls</b>\n"
        f"<blockquote>Replies · {ur}\nContent protection · {pr}\n"
        f"Maintenance · {maint}\nAuto links · {pub}\nSkip joins for VIPs · {pro_fsub}</blockquote>\n"
        "<b>Start menu</b>\n"
        f"{b_plan} My Plan   {b_about} About   {b_help} Help   {b_admin} Admin\n\n"
        "<i>Tap a button to show or hide it.</i>"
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
        "🛡️ <b>Admins and logs</b>\n"
        f"<blockquote>Owner · {Config.OWNER_ID}\nAdmins · {adm_list}</blockquote>\n"
        f"<b>Log channel</b> · <code>{log_cid or 'Not set'}</code>\n"
        f"<b>Storage channel button</b> · {ch_btn}\n\n"
        "<i>Only the owner can add or remove admins.</i>"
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
        "auto_delete_msg",
        "after_delete_msg",
    ):
        return render_autodelete_menu()
    if field in ("shortener_domain", "shortener_api", "verify_expire", "tutorial_url"):
        return render_shortener_menu()
    if field in automatic.PROMPTS:
        return automatic.settings_menu()
    if field.partition(":")[0] == "add_share_chat":
        return render_share_menu(field.partition(":")[2])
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
    if (cb.data or "").startswith(("edit:", "set:", "util:cancel_edit", "util:clear_edit", "util:close")):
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

    if data in ("util:cancel_edit", "util:clear_edit"):
        if not pending or state["data"]["prompt_id"] != cb.message.id:
            await safe_delete_msg(cb.message)
            await cb.answer("This prompt has expired.")
            return
        edit = state["data"]
        if data == "util:clear_edit":
            if edit["field"] not in CLEARABLE:
                return await cb.answer("This field cannot be cleared.", show_alert=True)
            await db.update_setting(edit["field"], "")
        await clear_input_prompts(client, cb.message.chat.id, user_id)
        await update_input_panel(client, cb.message.chat.id, edit, *_menu_for_field(edit["field"]))
        if data == "util:clear_edit":
            return await cb.answer()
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
            "✅ <b>Database reset complete</b>\n\n"
            "<blockquote>"
            f"👥 <b>Users cleared:</b> <code>{deleted['users']}</code>\n"
            f"📢 <b>FSub requests cleared:</b> <code>{deleted['join_requests']}</code>\n"
            f"🔗 <b>Stored links cleared:</b> <code>{deleted['links']}</code>\n"
            "🛡️ <b>Bot settings:</b> Unchanged"
            "</blockquote>"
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
            "✅ <b>Settings reset complete</b>\n\n"
            "<blockquote>"
            f"⚙️ <b>Saved settings cleared:</b> <code>{cleared}</code>\n"
            "🛡️ <b>Users, join requests &amp; links:</b> Unchanged"
            "</blockquote>"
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
            await cb.answer()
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
        await cb.answer()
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
        await cb.answer()
        t, kb = render_fsub_menu()
        await safe_edit(cb, t, kb)
        return

    if data.startswith("set:my_channel:"):
        target = data.split(":")[-1]
        if not any(str(chat["id"]) == target for chat in saved_chats()):
            return await cb.answer("This destination has been removed.", show_alert=True)
        chats = [dict(chat, primary=str(chat["id"]) == target) for chat in saved_chats()]
        await db.update_setting("direct_share_chats", chats)
        await safe_edit(cb, *render_share_menu(data.split(":")[-2]))
        return await cb.answer()

    if data.startswith("set:remove_share:"):
        target = data.split(":")[-1]
        chats = [item for item in saved_chats() if str(item["id"]) != target]
        await db.update_setting("direct_share_chats", chats)
        await safe_edit(cb, *render_share_menu(data.split(":")[-2]))
        return await cb.answer()

    if data.startswith("set:ap:"):
        return await automatic.update_defaults(cb, data.split(":", 2)[2])

    if data.startswith("set:direct_share:"):
        await safe_edit(cb, *render_share_menu(data.split(":")[-1]))
        return await cb.answer()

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
        await cb.answer()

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
        await cb.answer()
        t, kb = render_messages_menu()
        await safe_edit(cb, t, kb)
        return

    if data == "clear:force_sub_pic":
        await db.update_setting("force_sub_pic", "")
        await cb.answer()
        t, kb = render_fsub_menu()
        await safe_edit(cb, t, kb)
        return

    if data.startswith("edit:"):
        if state.get("mode") == "automatic":
            if data.split(":")[1] == "add_share_chat":
                await cb.answer()
                return await automatic.prompt(client, user_id, state["data"], "channel")
            return await cb.answer("Finish or cancel your draft before editing settings.", show_alert=True)
        field = data.split(":", 1)[1]
        if field.partition(":")[0] not in EDIT_PROMPTS:
            return await cb.answer("Open /settings again.", show_alert=True)
        if field in ("add_admin", "rem_admin") and user_id != Config.OWNER_ID:
            await cb.answer("🔒 Only Owner can manage admins!", show_alert=True)
            return
        await clear_input_prompts(client, cb.message.chat.id, user_id)
        await cb.answer()
        row = [InlineKeyboardButton("❌ Cancel", callback_data="util:cancel_edit")]
        if field in CLEARABLE:
            row.insert(0, InlineKeyboardButton("Clear", callback_data="util:clear_edit"))
        prompt_kb = InlineKeyboardMarkup([row])
        prompt_msg = await cb.message.reply_text(
            f"{EDIT_PROMPTS[field.partition(':')[0]]}\n\n<i>Tap Cancel or send /cancel to go back.</i>",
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
            f"✅ <b>Shortener working</b>\n<blockquote><code>{short}</code></blockquote>"
            if ok
            else "❌ <b>Shortener test failed.</b> Check your Domain and API Key."
        )
        res_msg = await cb.message.reply_text(txt, disable_web_page_preview=True)
        schedule_delete_msgs(client, res_msg.chat.id, [res_msg.id], 10)
        return

    if data == "util:warm_pool":
        await cb.answer("⚡ Warming Turbo Verify Pool...")
        await refill_verify_pool()
        t, kb = render_shortener_menu()
        await safe_edit(cb, t, kb)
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

    async def _finish() -> None:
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

    async def _invalid(err_txt: str) -> None:
        await reply_input_error(client, msg, err_txt)

    if not is_admin(user_id) or field.partition(":")[0] not in EDIT_PROMPTS:
        return await clear_input_prompts(client, msg.chat.id, user_id)
    try:
        if field in automatic.PROMPTS:
            try:
                label = automatic.label_input(field[3:], msg)
            except ValueError as exc:
                return await _invalid(f"❌ {html.escape(str(exc))}")
            await db.update_setting(field, label)
            return await _finish()
        if field.partition(":")[0] == "add_share_chat":
            try:
                await save_destination(client, msg)
            except ValueError as exc:
                return await _invalid(f"❌ {html.escape(str(exc))}")
            return await _finish()

        if field in ("start_pic", "force_sub_pic"):
            if msg.photo:
                await db.update_setting(field, msg.photo.file_id)
            elif text_val.startswith("http"):
                await db.update_setting(field, text_val)
            else:
                await _invalid("❌ Please send a valid Photo or Image URL.")
                return
            await _finish()
            return

        if field in (
            "auto_delete_time",
            "verify_expire",
            "verify_success_delete_time",
        ):
            min_v = 3 if field == "verify_success_delete_time" else 10
            if not text_val.isdecimal() or int(text_val) < min_v:
                await _invalid(f"❌ Send valid seconds (minimum {min_v}).")
                return
            await db.update_setting(field, int(text_val))
            await _finish()
            return

        if field in TEMPLATE_FIELDS:
            kind, name = TEMPLATE_FIELDS[field]
            if name in ("add_quality", "rem_quality"):
                quals = list(profile(kind, db.get_settings())["template_qualities"])
                if name == "add_quality":
                    if not text_val or len(text_val.encode()) > 56 or text_val in quals:
                        return await _invalid("❌ Send a new quality label of 1–56 bytes.")
                    quals.append(text_val)
                elif text_val in quals:
                    quals.remove(text_val)
                else:
                    return await _invalid("❌ Quality not found. Send its exact label.")
                await db.update_setting(setting_key(kind, "template_qualities"), quals)
            elif name == "template_button_label":
                val = BUTTON_LABEL if text_val.lower() in ("auto", "default") else text_val
                remainder = val.replace("{quality}", "")
                if (not val or len(val) > 48 or "\n" in val or text_val.lower() == "none"
                        or "{" in remainder or "}" in remainder or val.count("{quality}") > 1):
                    return await _invalid("❌ Send one short label, e.g. <code>⬇️ Download {quality}</code> or <code>default</code>.")
                await db.update_setting(field, val)
            elif name in EXAMPLES:
                if text_val.lower() in ("auto", "default"):
                    val = PROFILES[kind].DEFAULTS[name]
                elif text_val.lower() in ("none", "clear") and name != "template_row":
                    val = ""
                elif not text_val or (name == "template_row" and "{link}" not in text_val):
                    return await _invalid("❌ Example: <code>🔗 {quality} - {link}</code>. A link row needs <code>{link}</code>.")
                else:
                    allowed = ["title", "audio"]
                    if kind == "series":
                        allowed.extend(["season", "episode", "total_episodes"])
                    if name == "template_row":
                        allowed.extend(["quality", "link"])
                    try:
                        automatic.validate_tokens(text_val, allowed)
                        if "<" in text_val:
                            automatic.validate_format(text_val)
                            val = automatic.format_template(text_val, {k: "{" + k + "}" for k in allowed})
                        else:
                            val = getattr(msg.text or msg.caption, "html", html.escape(text_val))
                    except ValueError as exc:
                        return await _invalid(f"❌ {html.escape(str(exc))}")
                if name in LINE_FIELDS:
                    toggle = f"template_{LINE_FIELDS[name]}_enabled"
                    await db.update_setting(setting_key(kind, toggle), bool(val))
                if val or name not in LINE_FIELDS:
                    await db.update_setting(setting_key(kind, name), val)
            else:
                return await _invalid("❌ Use the toggle in Templates.")
            return await _finish()

        if field in ("add_fsub", "log_channel_id"):
            origin = getattr(msg, "forward_origin", None)
            source = getattr(origin, "chat", None) or getattr(msg, "forward_from_chat", None)
            raw = str(source.id) if source else text_val
            if not re.fullmatch(r"-[1-9][0-9]{0,15}", raw) and not (field == "log_channel_id" and raw == "0"):
                return await _invalid("❌ Invalid channel ID. Send a negative ID or forward a channel post.")
            cid = int(raw)
            if field == "add_fsub":
                channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
                if any(c["id"] == cid for c in channels):
                    return await _invalid("❌ This channel is already on the list.")
                channels.append({"id": cid, "req": False})
                await db.update_setting("force_sub_channels", channels)
            else:
                await db.update_setting("log_channel_id", cid)
            return await _finish()

        if field in ("add_admin", "rem_admin"):
            if user_id != Config.OWNER_ID:
                return await clear_input_prompts(client, msg.chat.id, user_id)
            if not re.fullmatch(r"[1-9][0-9]{0,15}", text_val) or int(text_val) >= 2**52:
                return await _invalid("❌ Invalid user ID. Send a positive Telegram user ID.")
            tid = int(text_val)
            admins = list(db.get_settings().get("admins", []))
            if tid == Config.OWNER_ID:
                return await _invalid("❌ The owner already has access. Send a different user ID.")
            if field == "add_admin":
                if tid in admins:
                    return await _invalid("❌ This user is already an admin.")
                admins.append(tid)
            else:
                if tid not in admins:
                    return await _invalid("❌ This ID is not on the admin list.")
                admins.remove(tid)
            await db.update_setting("admins", admins)
            return await _finish()

        if field in ("shortener_domain", "shortener_api", "tutorial_url"):
            val = "" if text_val.lower() == "none" else text_val
        else:
            val = getattr(msg.text, "html", text_val)

        await db.update_setting(field, val)
        if field in ("shortener_domain", "shortener_api"):
            clear_verify_pool()
            asyncio.create_task(refill_verify_pool())
        await _finish()
    except Exception as exc:
        logger.error("Setting update error (%s): %s", field, exc)
        await _invalid("❌ Could not save this setting. Check your input and try again.")
