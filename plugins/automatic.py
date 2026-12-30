"""Automatic admin posts. Only message IDs and parsed tags live in a draft."""

import asyncio
import html
import logging
import re
import secrets
from collections import Counter, defaultdict
from dataclasses import dataclass, replace

from pyrogram import Client, filters
from pyrogram.types import InlineKeyboardButton as Button, InlineKeyboardMarkup as Keyboard

from helper.database import db
from helper.post_series import episode_label, numbers
from helper.post_share import my_channel, result_markup, save_destination, saved_chats
from helper.post_templates import FULL_NAMES, LANGUAGES, detect_audio
from helper.utils import (
    USER_STATES, clear_input_prompts, delete_message_ids, encode_b64, generate_bot_link,
    get_user_lock, is_admin, safe_delete_msg, safe_edit, safe_edit_message, store_message_in_db_channel,
)

log = logging.getLogger(__name__)
LIMIT = 100
QUIET_SECONDS = 2
FIELDS = ("title", "year", "language")
OUTPUTS = ("buttons", "links", "both")
DEFAULTS = {
    "title": "🎬 Title", "year": "📅 Year", "language": "🔊 Language",
    "title_bold": True, "year_bold": False, "language_bold": False,
    "download": "📥 {quality}", "output": "buttons", "column": False,
    "header": "", "footer": "", "separator": "·", "link_bold": False,
}
PROMPTS = {
    **{f"ap_{key}": f"Send a {key} of up to 300 characters. Emoji and multiple lines are welcome. "
                   "Send <code>none</code> to clear it." for key in ("header", "footer")},
    "ap_separator": "Send a tag separator such as <code>:</code>, <code>•</code> or <code>→</code>. "
                    "Send <code>none</code> for a space.",
    **{f"ap_{key}": f"Send the {key} tag with any emoji, e.g. {DEFAULTS[key]}. "
                   "Send <code>none</code> to show only the value." for key in FIELDS},
    "ap_download": "Send a download label, e.g. <code>⬇️ Get {quality}</code>. "
                   "You can also use <code>{count}</code> for the file count.",
}
RESOLUTIONS = (2160, 1440, 1080, 720, 576, 540, 480, 360, 240)
HEIGHTS = "|".join(map(str, RESOLUTIONS))
QUALITY = re.compile(
    rf"(?i)(?<!\d)(?:(?:\d{{3,4}}\s*[x×]\s*)?({HEIGHTS})p(?!\d)"
    rf"|\d{{3,4}}\s*[x×]\s*({HEIGHTS})(?!\d)"
    r"|(?<![a-z])(4k|fhd|full[ ._-]*hd)(?![a-z0-9]))"
)
BARE_HEIGHT = re.compile(rf"(?i)(?<![a-z0-9])({HEIGHTS})(?![a-z0-9])")
YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d|\s*[x×]\s*\d)", re.I)
PART = re.compile(r"(?i)(?<![a-z])(?:part|pt|cd|disc|disk|vol|(?<!\d)p)[ ._#-]*(\d{1,4})(?!\d)")
SEQUENCE = re.compile(r"(?i)(?<![a-z0-9])(?:s(?:eason)?[ ._-]*\d{1,3}|e(?:p(?:isodes?)?)?[ ._-]*\d{1,4}|\d{1,2}x\d{1,3})(?!\d)")
RELEASE = re.compile(r"(?i)(?<![a-z0-9])(?:web[ ._-]?(?:dl|rip)|hdrip|blu[ ._-]?ray|hevc|x26[45]|h\.?26[45]|aac|dual[ ._-]audio|multi[ ._-]audio|webrip|\d+(?:\.\d+)?\s*[mg]b)(?![a-z0-9])")
AUDIO = re.compile(r"(?i)(?<![a-z])(?:" + "|".join(
    re.escape(word) for names in LANGUAGES.values() for word in names.split() if len(word) >= 3
) + r")(?![a-z])")
ANIME = re.compile(r"(?:\s+[-–]\s*|\[)((?!(?:19|20)\d{2}\b)\d{1,4})(?:v\d+)?(?=\s|\]|$)", re.I)
EXT = re.compile(r"(?i)\.(?:mkv|mp4|avi|mov|webm|m4v|ts|zip|rar|7z)(?:\.(\d{1,4}))?$")


@dataclass(frozen=True)
class Entry:
    mid: int
    name: str
    quality: int
    season: int | None
    episodes: tuple
    part: int | None
    title: str
    year: str
    languages: frozenset


def resolution(text):
    match = QUALITY.search(text)
    if match:
        if match[3]:
            return 2160 if match[3].lower() == "4k" else 1080
        return int(match[1] or match[2])
    bare = BARE_HEIGHT.search(text)
    return int(bare[1]) if bare else 0


def parse(mid, filename, caption="", video_height=None):
    """Prefer explicit filename tags. Captions fill gaps in Telegram video names."""
    name = (filename or "").strip()[:400]
    caption = (caption or "").strip()[:600]
    ext = EXT.search(name)
    base = EXT.sub("", name)
    text = base + "\n" + caption
    height = resolution(base) or resolution(caption)
    if not height and video_height in RESOLUTIONS:
        height = video_height
    part = PART.search(text)
    part_no = int(part[1]) if part else None
    if part_no is None and ext and ext[1]:
        part_no = int(ext[1])

    # Never interpret "E02 - 720" as an episode range.
    def sequence(source):
        clean = QUALITY.sub(" ", source) if QUALITY.search(source) else BARE_HEIGHT.sub(" ", source)
        season, eps = numbers(clean)
        if not eps and part_no is None and (anime := ANIME.search(clean)):
            eps = {int(anime[1])}
        return season, eps

    season, eps = sequence(base)
    if not eps or season is None:
        s, e = sequence(caption)
        season = s if season is None else season
        eps = eps or e
    year = YEAR.search(text)
    title = base or (caption.splitlines() or [""])[0]
    title = re.sub(r"^(?:\[[^\]]*\]|@\w+|(?:https?://)?(?:www\.)?\S+\.(?:com|in|net|org))\s*[-–_ ]*", "", title, flags=re.I)
    if re.fullmatch(r"(?i)(?:video|file|vid)[- _\d]*", title):
        title = (caption.splitlines() or [""])[0]
    patterns = [QUALITY, SEQUENCE, PART, YEAR, RELEASE, AUDIO, ANIME]
    if not QUALITY.search(title):
        patterns.append(BARE_HEIGHT)
    for pattern in patterns:
        match = pattern.search(title)
        if match and title[:match.start()].strip(" ._-[("):
            title = title[:match.start()]
    title = re.sub(r"[._]+", " ", title).strip(" -–[]()|")
    title = " ".join(title.split())[:120]
    return Entry(mid, name or caption[:120] or f"File {mid}", height, season, tuple(sorted(eps)),
                 part_no, title, year[0] if year else "", frozenset(detect_audio(text)))


def episode_order(entry):
    season = entry.season if entry.season is not None else 1
    return season, entry.episodes or (0,), entry.part or 0, entry.mid


def grouped(files):
    groups = defaultdict(list)
    for entry in files:
        groups[entry.quality].append(entry)
    return {q: sorted(groups[q], key=episode_order) for q in sorted(groups)}


def details(files):
    def common(values):
        counts = Counter(x for x in values if x)
        return counts.most_common(1)[0][0] if counts else ""

    langs = set().union(*(f.languages for f in files))
    return {
        "title": common(f.title for f in files),
        "year": common(f.year for f in files),
        "language": " + ".join(FULL_NAMES[x] for x in LANGUAGES if x in langs),
    }


def summary(entries):
    seasons = defaultdict(set)
    parts = set()
    for item in entries:
        if item.season is not None or item.episodes:
            seasons[item.season].update(item.episodes)
        if item.part is not None:
            parts.add(item.part)
    chunks = []
    for season in sorted(seasons, key=lambda n: -1 if n is None else n):
        prefix = f"S{season:02}" if season is not None else ""
        eps = seasons[season]
        label = episode_label(eps)
        if label:
            prefix += "E" + label
        elif eps:
            prefix += f" · {len(eps)} episodes"
        chunks.append(prefix)
    if parts:
        chunks.append("Part " + (episode_label(parts) or f"× {len(parts)}"))
    return " · ".join(chunks)


def style_defaults():
    settings = db.get_settings()
    return {key: settings.get("ap_" + key, default) for key, default in DEFAULTS.items()}


def validate_label(key, text):
    text = text.strip()
    if key in ("header", "footer"):
        if not text or len(text) > 300:
            raise ValueError("Send 1–300 characters or none to clear.")
        return "" if text.casefold() == "none" else text
    if key == "separator":
        if not text or len(text) > 16 or len(text.splitlines()) != 1:
            raise ValueError("Use a single line of 1–16 characters.")
        return "" if text.casefold() == "none" else text
    if not text or len(text) > 40 or "\n" in text:
        raise ValueError("Use one line of 1–40 characters, including emoji.")
    if key == "download":
        if "{quality}" not in text:
            text += " {quality}"
    elif text.casefold() == "none":
        return ""
    return text


def tag_lines(style, values):
    lines = []
    separator = f" {style['separator']} " if style["separator"] else " "
    for key in FIELDS:
        if not values.get(key):
            continue
        label = style[key]
        line = html.escape((label + separator if label else "") + values[key])
        lines.append(f"<b>{line}</b>" if style[key + "_bold"] else line)
    return lines


class PostTooLong(ValueError):
    """The post exceeds Telegram’s limit even with compact links."""


def compose(style, lines, link_rows=()):
    sections = (html.escape(style["header"]), "\n".join(lines), "\n".join(link_rows),
                html.escape(style["footer"]))
    return "\n\n".join(section for section in sections if section)


def link_line(style, label, url, compact=False):
    label = html.escape(label)
    url = html.escape(url, quote=True)
    if compact:
        line = f'<a href="{url}">{label}</a>'
    elif style["link_bold"]:
        line = f'{label} · <a href="{url}">{url}</a>'
    else:
        line = f"{label} · {url}"
    return f"<b>{line}</b>" if style["link_bold"] else line


def short_example(style, values):
    # Keep menus readable even when both custom sections span several lines.
    sample = dict(style)
    for key in ("header", "footer"):
        text = " ".join(style[key].split())
        sample[key] = text if len(text) <= 60 else text[:59] + "…"
    label = style["download"].replace("{quality}", "720p").replace("{count}", "5")
    example = (html.escape(label) if style["output"] == "buttons"
               else link_line(style, label, "https://example.com"))
    return compose(sample, tag_lines(style, values), [example])


def style_rows(style, prefix, edit_prefix, draft=False):
    def btn(text, action):
        return Button(text, callback_data=prefix + action)

    rows = [[btn(("✓ " if style["output"] == value else "") + value.title(), value)
             for value in OUTPUTS]]
    rows.append([btn("Layout · " + ("Column" if style["column"] else "Row"), "column"),
                 Button("✏️ Download label", callback_data=edit_prefix + "download")])
    rows.append([Button("📝 Header", callback_data=edit_prefix + "header"),
                 Button("📝 Footer", callback_data=edit_prefix + "footer")])
    rows.append([Button("Separator " + (style["separator"] or "(space)"), callback_data=edit_prefix + "separator"),
                 btn("Link row · " + ("Bold" if style["link_bold"] else "Regular"), "link_bold")])
    for key in FIELDS:
        bold = key + "_bold"
        row = [Button("🏷 " + key.title() + " tag", callback_data=edit_prefix + key),
               btn("Bold" if style[bold] else "Regular", bold)]
        if draft:
            row.insert(0, btn("✏️ " + key.title(), "value:" + key))
        rows.append(row)
    return rows


def change_style(style, action):
    if action in OUTPUTS:
        return "output", action
    if action in ("column", "title_bold", "year_bold", "language_bold", "link_bold"):
        return action, not style[action]
    raise ValueError("Unknown option.")


def settings_menu():
    style = style_defaults()
    auto = db.get_settings().get("automatic_mode", False)
    sample = short_example(style, {"title": "Blue Sky", "year": "2025", "language": "Tamil + English"})
    text = ("🎬 <b>Post mode</b>\nIn Manual mode, use /post to choose each quality. In Automatic mode, send "
            "videos or documents for one title. The bot sorts them for you.\n\n"
            "<b>Default style for new posts</b>\n\n" + sample
            + "\n\nTap Bold or Regular to switch text style.")
    rows = [[Button(("✓ " if not auto else "") + "Manual", callback_data="set:ap:manual"),
             Button(("✓ " if auto else "") + "Automatic", callback_data="set:ap:auto")]]
    rows += style_rows(style, "set:ap:", "edit:ap_")
    rows += [[Button("📢 My Channel", callback_data="set:direct_share"),
              Button("⬅️ Settings", callback_data="set:home")]]
    return text, Keyboard(rows)


async def update_defaults(cb, action):
    if action in ("manual", "auto"):
        await db.update_setting("automatic_mode", action == "auto")
    else:
        key, value = change_style(style_defaults(), action)
        await db.update_setting("ap_" + key, value)
    await safe_edit(cb, *settings_menu())
    await cb.answer("Saved for new posts")


async def build_output(data, uid):
    """Build immutable links once per ordered group, reusing them across edits."""
    files = data["files"]
    style = data["style"]
    groups = grouped(files)
    values = {**details(files), **data["values"]}
    lines = tag_lines(style, values)
    descriptions = {q: summary(entries) for q, entries in groups.items()}
    if len(set(descriptions.values())) == 1:
        description = next(iter(descriptions.values()))
        if description:
            lines.append(description)
    else:
        for q, desc in descriptions.items():
            lines.append(f"{q}p · {desc or str(len(groups[q])) + ' files'}")
    if not lines and not (style["header"] or style["footer"]):
        lines.append("📥 Downloads")
    links, buttons = [], []
    cache = data["links"]
    for q, entries in groups.items():
        ids = tuple(f.mid for f in entries)
        if q not in cache or cache[q][0] != ids:
            single = len(ids) == 1
            payload = ("get_" + encode_b64(str(ids[0])) if single
                       else "bat_" + secrets.token_urlsafe(9))
            await db.save_link(payload, "single" if single else "batch_list", list(ids), uid)
            url, _, _ = await generate_bot_link(
                payload, allow_direct_shorten=db.get_settings().get("auto_shorten_template", True)
            )
            cache[q] = (ids, url)
        url = cache[q][1]
        label = style["download"].replace("{quality}", f"{q}p").replace("{count}", str(len(ids)))
        if style["output"] != "links":
            buttons.append(Button(label, url=url))
        if style["output"] != "buttons":
            links.append((label, url))
    width = 1 if style["column"] else 2
    rows = [buttons[i:i + width] for i in range(0, len(buttons), width)]
    limit = 1024 if data["poster"] else 4096
    # Count visible text after HTML parsing. Switch to compact clickable labels
    # before asking the admin to shorten a post. Never truncate a URL or footer.
    for compact in (False, True):
        body = compose(style, lines, [link_line(style, label, url, compact) for label, url in links])
        visible = html.unescape(re.sub(r"<[^>]+>", "", body))
        if len(visible.encode("utf-16-le")) <= limit * 2:
            return body, rows
    raise PostTooLong(f"Post exceeds the {limit}-character limit. Shorten the header, footer or tags.")


def new_draft(uid):
    data = {"files": [], "links": {}, "poster": "", "values": {}, "style": style_defaults(),
            "rev": 0, "page": 0, "panel_photo": "", "edit": "", "timer": None}
    USER_STATES[uid] = {"mode": "automatic", "data": data}
    return data


def button(data, label, action):
    return Button(label, callback_data=f"ap:{data['rev']}:{action}")


def channel_label(target):
    title = next((c["title"] for c in saved_chats() if c["id"] == target), "")
    return "📢 My Channel" + (" · " + title[:20] if title else "")


async def send_post(client, target, poster, text, markup):
    if poster:
        return await client.send_photo(target, poster, caption=text, reply_markup=markup)
    return await client.send_message(target, text, reply_markup=markup, disable_web_page_preview=True)


async def panel(client, uid, data, text, rows, poster="", *, fresh=False):
    """Keep one private panel. Replace it after an upload to bring it below the files."""
    old = data.get("dash_msg_id")
    markup = Keyboard(rows)
    data["actions"] = {b.callback_data for row in rows for b in row if b.callback_data}
    if old and not fresh and poster == data["panel_photo"]:
        if await safe_edit_message(client, uid, old, bool(poster), text, markup):
            return
    sent = await send_post(client, uid, poster, text, markup)
    data.update(dash_msg_id=sent.id, panel_photo=poster)
    if old:
        await delete_message_ids(client, uid, [old])


def invalidate(data):
    if timer := data.pop("timer", None):
        timer.cancel()
    data.pop("preview", None)
    data.pop("actions", None)
    data["rev"] += 1
    data["edit"] = ""


async def preview(client, uid, data, *, fresh=False):
    invalidate(data)
    files = data["files"]
    rows = []
    poster = data["poster"]
    unknown = sum(not f.quality for f in files)
    if not files:
        text = ("🎬 <b>Automatic post</b>\nSend files for one movie, series or anime in any order. "
                "I’ll sort them and show a preview after a short pause.\n\n"
                "<code>Blue Sky (2025) S01E04 Tamil 720p.mkv</code>\n"
                "<code>Blue Sky 1080p Part 2.mkv</code>\n\n"
                f"Up to {LIMIT} files. Use /post to see the preview or /cancel to close the draft.")
    elif unknown:
        text = (f"⚠️ <b>Unknown quality for {unknown} of {len(files)} files.</b>\n"
                "Open Files and choose a quality for each file marked ⚠️.")
    else:
        try:
            text, rows = await build_output(data, uid)
        except PostTooLong as exc:
            text = html.escape(str(exc))
            if poster:
                text += " You can also remove the image."
        except Exception:
            log.exception("Cannot build automatic links")
            text = "I could not create the links. Check the storage channel and try /post again."
        else:
            data["preview"] = (text, list(rows), my_channel())
    controls = [button(data, "🖼 Change image" if poster else "🖼 Add image", "image"),
                button(data, "🎨 Customize", "style")]
    if poster:
        controls.append(button(data, "Remove image", "remove_image"))
    rows.append(controls)
    if files:
        counts = " · ".join(f"{str(q) + 'p' if q else '⚠️'} × {len(items)}"
                            for q, items in grouped(files).items())
        rows.append([button(data, f"📂 Files ({len(files)}) · {counts}"[:60], "files")])
    if "preview" in data:
        rows.append([button(data, "✅ Done", "done"),
                     button(data, channel_label(data["preview"][2]), "channel")])
    rows.append([button(data, "✖ Cancel", "cancel")])
    try:
        await panel(client, uid, data, text, rows, poster, fresh=fresh)
    except Exception:
        log.warning("Automatic preview rejected", exc_info=True)
        invalidate(data)
        rows = [[button(data, "🎨 Customize", "style"), button(data, "Retry", "preview")]]
        if poster:
            rows.append([button(data, "Remove image", "remove_image")])
        await panel(client, uid, data, "I could not show the preview. Check the image and post length, then try again.", rows, fresh=True)


async def open_post(client, uid):
    state = USER_STATES.get(uid, {})
    if state.get("mode") == "automatic":
        data = state["data"]
    else:
        await clear_input_prompts(client, uid, uid)
        data = new_draft(uid)
    await preview(client, uid, data, fresh=True)


# Delay the Telegram/DB work until uploads stop. Queued updates share the same user lock.
_tasks = set()


async def _after_upload(client, uid, revision, data):
    async with get_user_lock(uid):
        if (USER_STATES.get(uid, {}).get("data") is not data or data["rev"] != revision
                or not is_admin(uid)):
            return
        try:
            await preview(client, uid, data, fresh=True)
        except Exception:
            log.exception("Cannot send automatic preview. Retry with /post")


def _schedule(client, uid, data):
    invalidate(data)
    revision = data["rev"]

    def ready():
        task = asyncio.create_task(_after_upload(client, uid, revision, data))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)

    data["timer"] = asyncio.get_running_loop().call_later(QUIET_SECONDS, ready)


async def show_style(client, uid, data):
    invalidate(data)
    style = data["style"]
    values = {**details(data["files"]), **data["values"]}
    sample = short_example(style, {k: values[k] or "—" for k in FIELDS})
    text = ("🎨 <b>Customize this post</b>\n\n" + sample
            + "\n\nEdit the value or its tag, or tap Bold / Regular. "
              "Use Settings → Post mode to save a style for new posts.")
    prefix = f"ap:{data['rev']}:"
    rows = style_rows(style, prefix, prefix + "label:", draft=True)
    rows.append([button(data, "👁 Preview", "preview")])
    await panel(client, uid, data, text, rows)


async def show_files(client, uid, data, page):
    invalidate(data)
    files = data["files"]
    order = sorted(range(len(files)), key=lambda i: (files[i].quality, episode_order(files[i])))
    page = data["page"] = max(0, min(page, (len(order) - 1) // 8))
    rows = []
    for i in order[page * 8:page * 8 + 8]:
        entry = files[i]
        label = f"{entry.quality}p" if entry.quality else "⚠️"
        rows.append([button(data, f"{label} · {entry.name[:46]}", f"file:{i}")])
    nav = []
    if page:
        nav.append(button(data, "‹ Prev", f"page:{page-1}"))
    nav.append(button(data, "👁 Preview", "preview"))
    if (page + 1) * 8 < len(order):
        nav.append(button(data, "Next ›", f"page:{page+1}"))
    rows.append(nav)
    await panel(client, uid, data, "📂 <b>Files</b> · Select a file to correct its tags or remove it.", rows)


async def show_file(client, uid, data, index):
    invalidate(data)
    entry = data["files"][index]
    text = (f"<b>{html.escape(entry.name)}</b>\n{summary([entry])}\n"
            "Choose a quality or tap Edit filename to fix the tags. Only this draft will change.")
    rows = [[button(data, f"{q}p", f"quality:{index}:{q}") for q in heights]
            for heights in ((480, 720, 1080), (360, 540, 2160))]
    rows += [[button(data, "✏️ Edit filename", f"rename:{index}"),
              button(data, "Remove", f"drop:{index}")],
             [button(data, "⬅️ Files", "files"), button(data, "👁 Preview", "preview")]]
    await panel(client, uid, data, text, rows)


async def prompt(client, uid, data, action):
    invalidate(data)
    key, _, arg = action.partition(":")
    if key == "label":
        text = PROMPTS["ap_" + arg]
    elif key == "value":
        text = (f"Send a new <b>{arg}</b>, or <code>auto</code> to read the file tags. "
                "Send <code>none</code> to hide it.")
    elif key == "rename":
        text = "Send the new filename with tags, for example <code>Sky S01E03 720p Part 2.mkv</code>."
    elif key == "channel":
        text = ("📢 Send the channel ID, e.g. <code>-1001234567890</code>, or forward a channel post. "
                "This saves My Channel for all admins. Tap My Channel again to publish.")
    else:
        text = "🖼 Send a Telegram photo or a direct HTTPS image URL."
    data["edit"] = action
    await panel(client, uid, data, text, [[button(data, "⬅️ Preview", "preview")]], fresh=key == "channel")


async def edit_input(client, msg, data):
    uid = msg.from_user.id
    key, _, arg = data["edit"].partition(":")
    text = (msg.text or "").strip()
    if key == "image":
        if msg.photo:
            data["poster"] = msg.photo.file_id
        elif re.fullmatch(r"https://[^\s<>]{4,1500}", text, re.I):
            data["poster"] = text
        else:
            raise ValueError("Send a photo or a direct HTTPS image URL.")
    elif key == "channel":
        chat = await save_destination(client, msg)
        if my_channel() != chat.id:
            await db.update_setting("direct_share_chats", [
                dict(c, primary=c["id"] == chat.id) for c in saved_chats()
            ])
    elif key == "label":
        data["style"][arg] = validate_label(arg, text)
    elif key == "value":
        if not text or len(text) > 120 or "\n" in text:
            raise ValueError("Send one line of 1–120 characters.")
        if text.casefold() == "auto":
            data["values"].pop(arg, None)
        elif text.casefold() == "none":
            data["values"][arg] = ""
        elif arg == "year" and not re.fullmatch(r"[0-9]{4}", text):
            raise ValueError("Send a four-digit year, auto or none.")
        else:
            data["values"][arg] = text
    elif key == "rename":
        if not text or len(text) > 400:
            raise ValueError("Send a filename of 1–400 characters.")
        index = int(arg)
        data["files"][index] = parse(data["files"][index].mid, text)
    await preview(client, uid, data, fresh=True)


async def handle_input(client, msg):
    """Called by the existing locked private router for admins only."""
    uid = msg.from_user.id
    if not is_admin(uid):
        return await clear_input_prompts(client, uid, uid)
    data = USER_STATES.get(uid, {}).get("data") or new_draft(uid)
    if data["edit"]:
        try:
            await edit_input(client, msg, data)
        except ValueError as exc:
            await client.send_message(uid, html.escape(str(exc)))
        except Exception:
            log.exception("Automatic draft edit failed")
            await client.send_message(uid, "Could not save that edit. Use /post to review your draft.")
        return
    media = msg.video or msg.document
    if not media or (getattr(media, "mime_type", "") or "").startswith("image/"):
        return await client.send_message(uid, "Send videos or documents. Use Add image for a poster, /post to preview.")
    if len(data["files"]) >= LIMIT:
        return await client.send_message(uid, f"Limit reached ({LIMIT}). Finish this draft before starting another.")
    try:
        mid = await store_message_in_db_channel(client, msg)
        if not isinstance(mid, int) or mid <= 0:
            raise ValueError("Storage returned no message ID")
    except Exception:
        log.exception("Automatic storage failed for message %s", msg.id)
        return await msg.reply_text("⚠️ I could not save this file. Check that I can post in the storage channel, then send it again.", quote=True)
    entry = parse(mid, getattr(media, "file_name", ""), msg.caption, getattr(msg.video, "height", None))
    data["files"].append(entry)
    _schedule(client, uid, data)
    # Only remove the sender's private upload after recording the DB copy.
    if msg.chat.id == uid:
        await safe_delete_msg(msg)


async def finish(client, cb, uid, data, channel):
    text, rows, target = data["preview"]
    if channel:
        if target != my_channel():
            await cb.answer("My Channel changed. Check the new preview before sending.", show_alert=True)
            return await preview(client, uid, data)
        if target is None:
            await cb.answer()
            return await prompt(client, uid, data, "channel")
        markup = Keyboard(rows) if rows else None
    else:
        target = uid
        markup = result_markup(rows)
    await cb.answer("Sending…")
    try:
        await send_post(client, target, data["poster"], text, markup)
    except Exception:
        log.exception("Automatic post failed")
        return await client.send_message(uid, "Send failed. Check the image and bot permissions. Your draft is still open.")
    await clear_input_prompts(client, uid, uid)
    if channel:
        await client.send_message(uid, "✅ Sent to My Channel.")


@Client.on_callback_query(filters.regex(r"^ap:\d+:"))
async def automatic_callback(client, cb):
    uid = cb.from_user.id
    if not cb.message or cb.message.chat.id != uid or not is_admin(uid):
        return await cb.answer("Only admins can use this in a private chat.", show_alert=True)
    async with get_user_lock(uid):
        state = USER_STATES.get(uid, {})
        data = state.get("data", {})
        _, rev, action = cb.data.split(":", 2)
        if (state.get("mode") != "automatic" or str(data["rev"]) != rev
                or data.get("dash_msg_id") != cb.message.id
                or cb.data not in data.get("actions", ())):
            return await cb.answer("Use the latest preview or /post.", show_alert=True)
        if action in ("done", "channel"):
            return await finish(client, cb, uid, data, action == "channel")
        await cb.answer()
        key, *args = action.split(":")
        if key == "cancel":
            return await clear_input_prompts(client, uid, uid)
        if key in ("label", "value", "image", "rename"):
            return await prompt(client, uid, data, action)
        if key in ("files", "page"):
            return await show_files(client, uid, data, int(args[0]) if args else data["page"])
        if key == "file":
            return await show_file(client, uid, data, int(args[0]))
        if key in ("quality", "drop"):
            index = int(args[0])
            if key == "drop":
                data["files"].pop(index)
            else:
                data["files"][index] = replace(data["files"][index], quality=int(args[1]))
            if any(not f.quality for f in data["files"]):
                return await show_files(client, uid, data, data["page"])
        elif key == "remove_image":
            data["poster"] = ""
        elif key != "preview":
            if key != "style":
                option, value = change_style(data["style"], key)
                data["style"][option] = value
            return await show_style(client, uid, data)
        await preview(client, uid, data)
