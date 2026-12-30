"""Automatic admin posts. Only message IDs and parsed tags live in a draft."""

import asyncio
import html
import logging
import re
import secrets
from collections import Counter, defaultdict
from dataclasses import dataclass, replace

from pyrogram import Client, enums, filters
from pyrogram.types import InlineKeyboardButton as Button, InlineKeyboardMarkup as Keyboard

from helper.database import db
from helper.post_series import episode_label
from helper.post_share import my_channel, result_markup, save_destination, saved_chats
from helper.post_templates import FULL_NAMES, LANGUAGES, detect_audio
from helper.utils import (
    USER_STATES, clear_input_prompts, delete_message_ids, encode_b64, generate_bot_link,
    get_user_lock, is_admin, safe_delete_msg, safe_edit, safe_edit_message, store_message_in_db_channel,
)

log = logging.getLogger(__name__)
LIMIT = 100
QUIET_SECONDS = 2
FIELD_NAMES = {
    "title": "Title", "year": "Year", "language": "Language",
    "season": "Season", "total_episodes": "Total episodes", "episodes": "Episodes",
}
FIELDS = tuple(FIELD_NAMES)
SERIES_FIELDS = ("season", "total_episodes", "episodes")
VALUE_EXAMPLES = {
    "title": "Blue Sky", "year": "2025", "language": "Tamil + English",
    "season": "01", "total_episodes": "12", "episodes": "01–05, 07",
}
TEXT_FIELDS = {**FIELD_NAMES, "header": "Header", "footer": "Footer", "link": "Link row"}
FONTS = ("Regular", "Bold", "Italic", "Bold italic")
OUTPUTS = ("buttons", "links", "both")
DEFAULTS = {
    "title": "🎬 Title", "year": "📅 Year", "language": "🔊 Language",
    "season": "📺 Season", "total_episodes": "🎞 Total episodes", "episodes": "▶️ Episodes",
    "download": "📥 {quality}", "output": "buttons", "column": False,
    "header": "", "footer": "", "separator": "·",
}
FORMAT_HELP = (
    "Use Telegram’s Bold or Italic formatting, or type <code>**bold**</code> or "
    "<code>__italic__</code>.\n\n"
    "You can use <code>{title}</code>, <code>{year}</code>, <code>{language}</code>, "
    "<code>{season}</code>, <code>{total_episodes}</code> and <code>{episodes}</code>. "
    "Each field you use here moves out of the details list.\n\n"
    "Send up to 300 characters. You can use emoji and multiple lines. Send <code>none</code> to clear it."
)
PROMPTS = {
    "ap_header": ("📝 <b>Header</b> appears above the details.\n\n"
                  "<b>Example</b>\n<code>🎬 **{title}**\n✨ __Now available__</code>\n\n" + FORMAT_HELP),
    "ap_footer": ("📝 <b>Footer</b> appears below the details and text links.\n\n"
                  "<b>Example</b>\n<code>📢 **Follow @YourChannel**\n"
                  "💬 __Tell us what you think!__</code>\n\n" + FORMAT_HELP),
    "ap_separator": "Send a tag separator such as <code>:</code>, <code>•</code> or <code>→</code>. "
                    "Send <code>none</code> for a space.",
    **{f"ap_{key}": f"Send the {FIELD_NAMES[key].lower()} tag with any emoji, e.g. {DEFAULTS[key]}. "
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
BARE_HEIGHT = re.compile(rf"(?i)(?<![a-z0-9])({HEIGHTS})(?![a-z0-9]|\s*[kmg]i?b\b)")
YEAR = re.compile(r"(?<!\d)(?:19|20)\d{2}(?!\d|\s*[x×]\s*\d|\s*(?:mb|gb)\b)", re.I)
PART = re.compile(r"(?i)(?<![a-z])(?:part|pt|cd|disc|disk|vol|(?<!\d)p)[ ._#-]*(\d{1,4})(?!\d)")
# Keep the episode count separate from individual episode numbers.
DELIM = r"[ ._:#=·•–—-]*"
TOTAL = re.compile(
    rf"(?i)(?<![a-z0-9])(?:total[ ._]*(?:episodes?|eps?)|episode[ ._]*count){DELIM}"
    r"(\d{1,5})(?!\d)"
)
SEASON = re.compile(rf"(?i)(?<![a-z0-9])s(?:eason)?{DELIM}(\d{{1,3}})(?!\d)")
PAIR = re.compile(r"(?i)(?<![a-z0-9])(\d{1,2})x(\d{1,4})(?![a-z0-9])")
EP_TAG = r"e(?:p(?:isodes?|s)?)?"
EP_NUM = r"\d{1,4}(?!\d|p\b)"
EP_RANGE = rf"{EP_NUM}(?:[ ]*(?:[-–—]|to)[ ]*(?:{EP_TAG}[ ]*)?{EP_NUM})?"
EPISODE = re.compile(
    rf"(?i)(?<![a-z]){EP_TAG}{DELIM}({EP_RANGE}(?:[ ]*,[ ]*(?:{EP_TAG})?{EP_RANGE})*)"
)
TITLE_LABEL = re.compile(
    r"(?i)(?<![a-z0-9])(?:(?:movie|film|web[ _-]*series|anime|series)[ ]*)?"
    r"(?:name|title)[ ]*[:=·•–—-][ ]*|(?<![a-z0-9])(?:movie|film|anime|web series|series)[ ]*[:=][ ]*"
)
OTHER_LABEL = re.compile(
    r"(?i)(?<![a-z0-9])(?:language[s]?|audio|lang|year|release year|quality|resolution|"
    r"size|duration|subtitles?|format|season|episodes?|total episodes?)[ ]*[:=·•–—-]"
)
GENERIC = re.compile(r"(?i)(?:(?:video|file|vid|document|doc|download|upload|clip|img|media)[ ._\d-]*|\d{5,}|[a-f0-9]{16,})")
RELEASE = re.compile(r"(?i)(?<![a-z0-9])(?:web[ ._-]?(?:dl|rip)|hdrip|blu[ ._-]?ray|hevc|x26[45]|h\.?26[45]|aac|dual[ ._-]audio|multi[ ._-]audio|webrip|\d+(?:\.\d+)?\s*[mg]b)(?![a-z0-9])")
AUDIO = re.compile(r"(?i)(?<![a-z])(?:" + "|".join(
    re.escape(word) for names in LANGUAGES.values() for word in names.split() if len(word) >= 3
) + r")(?![a-z])")
# A bare sequel number or a file size is not enough to identify an episode.
ANIME = re.compile(
    r"(?i)(?:[ ]+[-–][ ]*|\[)((?!(?:19|20)\d{2}\b)\d{2,4})(?:v\d+)?"
    r"(?=[ ]|\]|$)(?![ ]*(?:[kmg]i?b|fps|bit|mins?|minutes?|hours?|hz)\b)"
)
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
    total: int | None = None


def resolution(text):
    match = QUALITY.search(text)
    if match:
        if match[3]:
            return 2160 if match[3].lower() == "4k" else 1080
        return int(match[1] or match[2])
    bare = BARE_HEIGHT.search(text)
    return int(bare[1]) if bare else 0


def clean_source(text):
    """Ignore channel handles, links and common promo lines in forwarded posts."""
    lines = []
    for line in text.splitlines():
        if re.match(r"(?i)^\W*(?:join|subscribe|follow|uploaded by)\b", line) and re.search(
            r"(?i)@|https?://|t\.me/|\bchannel\b", line
        ):
            continue
        lines.append(re.sub(r"(?i)(?:https?://|t\.me/)\S+|@\w+", " ", line).strip())
    return "\n".join(lines)


def sequence(text, allow_anime):
    # Do not let dimensions, sizes or "Total episodes 12" become episode tags.
    clean = TOTAL.sub(" ", text)
    clean = QUALITY.sub(" ", clean) if QUALITY.search(clean) else BARE_HEIGHT.sub(" ", clean)
    clean = RELEASE.sub(" ", clean)
    pair = PAIR.search(clean)
    season_tag = SEASON.search(clean)
    season = int(season_tag[1]) if season_tag else int(pair[1]) if pair else None
    eps = {int(pair[2])} if pair else set()
    for match in EPISODE.finditer(clean):
        for item in match[1].split(","):
            first, *end = map(int, re.findall(r"\d+", item))
            eps.add(first)
            if end and first < end[0] <= first + 500:
                eps.update(range(first + 1, end[0] + 1))
    if not eps and allow_anime:
        anime = ANIME.search(SEASON.sub(" ", clean))
        if anime:
            eps.add(int(anime[1]))
    return season, eps


def read_title(source, allow_anime):
    """Prefer a named title. Skip metadata lines and generated Telegram names."""
    label = TITLE_LABEL.search(source)
    candidates = [source[label.end():].split("\n", 1)[0]] if label else source.splitlines()
    for line in candidates:
        title = EXT.sub("", line)
        title = re.sub(r"(?i)^(?:\[[^\]]*\]|(?:www\.)?\S+\.(?:com|in|net|org))\s*[-–_ ]*", "", title)
        title = re.sub(r"^[^\w]+", "", title).strip(" ._-")
        if not title or OTHER_LABEL.match(title):
            continue
        # Remove leading technical tags before looking for the title itself.
        for pattern in (SEASON, EPISODE, PAIR, QUALITY, PART, RELEASE):
            if prefix := pattern.match(title):
                title = title[prefix.end():].strip(" ._-[]()|")
        patterns = [QUALITY, TOTAL, SEASON, EPISODE, PAIR, PART, YEAR, RELEASE, AUDIO, OTHER_LABEL]
        if allow_anime:
            patterns.append(ANIME)
        if not QUALITY.search(title):
            patterns.append(BARE_HEIGHT)
        for pattern in patterns:
            match = pattern.search(title)
            if match and title[:match.start()].strip(" ._-[("):
                title = title[:match.start()]
        title = re.sub(r"[._]+", " ", title).strip(" -–—[]()|•·:")
        title = re.sub(r"\s+[^\w\s]+$", "", title).strip()
        title = " ".join(title.split())
        if not title or GENERIC.fullmatch(title):
            continue
        if any(p.fullmatch(title) for p in (YEAR, QUALITY, BARE_HEIGHT, TOTAL, AUDIO, RELEASE, SEASON, EPISODE, PART)):
            continue
        return title[:120]
    return ""


def source_languages(text):
    """Read audio tags without treating subtitle languages as audio."""
    text = re.sub(r"(?i)\b(?:subtitles?|subs?)\s*[:=·•–—-][^\n|•]*", " ", text)
    tags = re.findall(r"(?i)\b(?:languages?|lang|audio) *[:=·•–—-] *([^\n]+)", text)
    if tags:
        return detect_audio(" ".join(tags))
    # A title like "Hi Nanna" can start with a two-letter language code.
    text = re.sub(r"(?im)^(?:\W*(?:title|name)\s*:\s*)?[a-z]{2}[ ._]+(?=[a-z]{3})", "", text)
    return detect_audio(text)


def parse(mid, filename, caption="", video_height=None):
    """Use the filename first. Fill each missing field from the caption."""
    name = str(filename or "").strip()[:400]
    caption = clean_source(str(caption or "").strip()[:4096])
    ext = EXT.search(name)
    base = clean_source(EXT.sub("", name))
    height = resolution(base) or resolution(caption)
    if not height and video_height in RESOLUTIONS:
        height = video_height
    part = PART.search(base)
    part_no = int(part[1]) if part else None
    if part_no is None and ext and ext[1]:
        part_no = int(ext[1])
    if part_no is None and (part := PART.search(caption)):
        part_no = int(part[1])

    def release_year(source):
        # Episode IDs and totals can also contain four digits.
        return YEAR.search(EPISODE.sub(" ", TOTAL.sub(" ", source)))

    year = release_year(base) or release_year(caption)
    total = TOTAL.search(base) or TOTAL.search(caption)
    allow_anime = part_no is None and not re.search(r"(?i)\b(?:movie|film)\b", base + "\n" + caption)
    season, eps = sequence(base, allow_anime)
    cap_season, cap_eps = sequence(caption, allow_anime)
    if season is None:
        season = cap_season
    title = read_title(base, allow_anime)
    if not title or title.isdecimal() or title.casefold() in {"movie", "series", "anime", "web series"}:
        title = read_title(caption, allow_anime) or title
    languages = source_languages(base) or source_languages(caption)
    return Entry(
        mid=mid, name=name or caption[:120] or f"File {mid}", quality=height,
        season=season, episodes=tuple(sorted(eps or cap_eps)), part=part_no,
        title=title, year=year[0] if year else "", languages=frozenset(languages),
        total=int(total[1]) if total else None,
    )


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


def summary(entries, overrides=()):
    seasons = defaultdict(set)
    parts = set()
    for item in entries:
        # Do not repeat old file tags below a corrected or hidden post field.
        season = None if "season" in overrides else item.season
        episodes = () if "episodes" in overrides else item.episodes
        if season is not None or episodes:
            seasons[season].update(episodes)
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


def series_details(files, *, show_seasons=True):
    """Count each season/episode once, even across resolutions and split files."""
    seasons = {f.season for f in files if f.season is not None}
    fallback = next(iter(seasons)) if len(seasons) == 1 else None
    by_season = defaultdict(set)
    for f in files:
        if f.episodes:
            by_season[f.season if f.season is not None else fallback].update(f.episodes)
    result = {}
    if seasons:
        result["season"] = ", ".join(f"{n:02}" for n in sorted(seasons))
    # A declared season total can exceed the number of episodes in this upload.
    totals = {f.total for f in files if f.total}
    if len(totals) == 1 and len(seasons) <= 1:
        result["total_episodes"] = str(next(iter(totals)))
    if by_season:
        ranges = []
        for season in sorted(by_season, key=lambda n: -1 if n is None else n):
            eps = by_season[season]
            label = episode_label(eps) or ", ".join(f"{ep:02}" for ep in sorted(eps))
            if len(seasons) > 1 and show_seasons:
                label = (f"S{season:02} " if season is not None else "") + label
            ranges.append(label)
        count = sum(map(len, by_season.values()))
        result["total_episodes"] = str(max(count, int(result.get("total_episodes", 0))))
        result["episodes"] = " | ".join(ranges)
    return result


def post_values(data):
    files, edits = data["files"], data["values"]
    series = series_details(files, show_seasons="season" not in edits)
    return {**details(files), **series, **edits}


def detail_fields(data, expand=False):
    """Only include series fields when detected or requested in this draft."""
    values = post_values(data)
    series = expand or any(key in values for key in SERIES_FIELDS)
    fields = [key for key in FIELDS if series or key not in SERIES_FIELDS]
    missing = [key for key in fields if not values.get(key) and key not in data["values"]]
    return values, fields, missing


def style_defaults():
    settings = db.get_settings()
    style = {key: settings.get("ap_" + key, default) for key, default in DEFAULTS.items()}
    for field in TEXT_FIELDS:
        # Keep the previous version's saved Bold settings until the admin changes them.
        old_bold = settings.get("ap_" + field + "_bold", field == "title")
        font = settings.get("ap_" + field + "_font", "Bold" if old_bold else "Regular")
        style[field + "_font"] = font if font in FONTS else "Regular"
    return style


def label_input(key, msg):
    """Preserve native Telegram bold and italic using its UTF-16 entity offsets."""
    text = msg.text or ""
    value = validate_label(key, text)
    if key not in ("header", "footer") or not value:
        return value
    markers = {enums.MessageEntityType.BOLD: "**", enums.MessageEntityType.ITALIC: "__"}
    spans = [(e.offset, e.offset + e.length, markers[e.type])
             for e in (getattr(msg, "entities", None) or []) if e.type in markers]
    if not spans:
        return value
    encoded = text.encode("utf-16-le")
    # Split native formatting at line and style boundaries. Each line stays
    # balanced if a missing placeholder causes another line to be left out.
    bounds = {0, len(encoded) // 2}
    for start, end, _ in spans:
        bounds.update((start, end))
    for pos in range(0, len(encoded), 2):
        if encoded[pos:pos + 2] == b"\n\x00":
            bounds.update((pos // 2, pos // 2 + 1))
    parts = []
    bounds = sorted(bounds)
    for start, end in zip(bounds, bounds[1:]):
        part = encoded[2 * start:2 * end].decode("utf-16-le")
        if part.strip():
            for marker in markers.values():
                if any(a <= start and end <= b and mark == marker for a, b, mark in spans):
                    part = marker + part + marker
        parts.append(part)
    return "".join(parts).strip()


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


def styled(style, field, line):
    font = style[field + "_font"]
    if font in ("Italic", "Bold italic"):
        line = f"<i>{line}</i>"
    if font in ("Bold", "Bold italic"):
        line = f"<b>{line}</b>"
    return line


PLACEHOLDER = re.compile(r"\{(" + "|".join(FIELDS) + r")\}")


def optional_fields(line, values):
    """Remove missing fields in a shared movie and series template."""
    fields = PLACEHOLDER.findall(line)
    if not fields or all(values.get(field) for field in fields):
        return line
    if not any(values.get(field) for field in fields):
        return ""
    # For example, "{title} ({year}) | Season {season}" can reduce to just the title.
    pieces = re.split(r"(\s*[|•·,]\s*|\s+[-–—/]\s+)", line)
    kept = []
    for index in range(0, len(pieces), 2):
        piece = pieces[index]
        keys = PLACEHOLDER.findall(piece)
        if keys and not any(values.get(field) for field in keys):
            continue
        for field in keys:
            if values.get(field):
                continue
            label = FIELD_NAMES[field]
            token = r"\{" + field + r"\}"
            piece = re.sub(rf"(?i)\s*[\[(]?\s*(?:{label}\s*[:=]?\s*)?{token}\s*[\])]?", " ", piece)
        if piece.strip():
            kept.append((pieces[index-1] if kept else "") + piece.strip())
    return "".join(kept)


def section_text(style, key, values):
    """Render only supported styles. Treat all user input and filenames as text."""
    lines = []
    for line in style[key].splitlines():
        if PLACEHOLDER.search(line):
            line = optional_fields(line, values)
            if not line:
                continue
        line = html.escape(line)
        line = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", line)
        line = re.sub(r"__(.+?)__", r"<i>\1</i>", line)
        line = PLACEHOLDER.sub(lambda match: html.escape(values.get(match[1], "")), line)
        lines.append(line)
    section = "\n".join(lines).strip()
    return styled(style, key, section) if section else ""


def tag_lines(style, values):
    lines = []
    moved = set(PLACEHOLDER.findall(style["header"] + "\n" + style["footer"]))
    separator = f" {style['separator']} " if style["separator"] else " "
    for key in FIELDS:
        if not values.get(key) or key in moved:
            continue
        label = style[key]
        line = html.escape((label + separator if label else "") + values[key])
        lines.append(styled(style, key, line))
    return lines


class PostTooLong(ValueError):
    """The post exceeds Telegram’s limit even with compact links."""


def compose(style, values, lines, link_rows):
    sections = (section_text(style, "header", values), "\n".join(lines), "\n".join(link_rows),
                section_text(style, "footer", values))
    return "\n\n".join(section for section in sections if section) or "📥 Downloads"


def link_line(style, label, url, compact=False):
    label = html.escape(label)
    url = html.escape(url, quote=True)
    if compact:
        line = f'<a href="{url}">{label}</a>'
    elif style["link_font"] != "Regular":
        line = f'{label} · <a href="{url}">{url}</a>'
    else:
        line = f"{label} · {url}"
    return styled(style, "link", line)


def short_example(style, values):
    sample = dict(style)
    for key in ("header", "footer"):
        text = style[key]
        sample[key] = text if len(text) <= 80 else text[:79] + "…"
    label = style["download"].replace("{quality}", "720p").replace("{count}", "5")
    example = (html.escape(label) if style["output"] == "buttons"
               else link_line(style, label, "https://example.com"))
    return compose(sample, values, tag_lines(sample, values), [example])


def font_menu(style, prefix, back):
    rows = []
    for key, label in TEXT_FIELDS.items():
        current = style[key + "_font"]
        rows.append([Button(f"{label} · {current}", callback_data=prefix + "font:" + key)])
    rows.append([Button("⬅️ Back", callback_data=back)])
    return ("🎨 <b>Text style</b>\nTap a line to switch between Regular, <b>Bold</b>, "
            "<i>Italic</i> and <b><i>Bold italic</i>.\n"
            "You can also format individual words in the header and footer.", Keyboard(rows))


def next_font(style, key):
    current = FONTS.index(style[key + "_font"])
    return FONTS[(current + 1) % len(FONTS)]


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
                 btn("🎨 Text style", "fonts")])
    tags = []
    for key, name in FIELD_NAMES.items():
        tag = Button("🏷 " + name + " tag", callback_data=edit_prefix + key)
        if draft:
            rows.append([btn("✏️ " + name, "value:" + key), tag])
        else:
            tags.append(tag)
    rows.extend(tags[i:i+2] for i in range(0, len(tags), 2))
    return rows


def change_style(style, action):
    if action in OUTPUTS:
        return "output", action
    if action == "column":
        return action, not style[action]
    raise ValueError("Unknown option.")


def settings_menu():
    style = style_defaults()
    auto = db.get_settings().get("automatic_mode", False)
    sample = short_example(style, {
        "title": "Blue Sky", "year": "2025", "language": "Tamil + English",
        "season": "01", "total_episodes": "5", "episodes": "01–05",
    })
    text = ("🎬 <b>Post mode</b>\nIn Manual mode, use /post to choose each quality. In Automatic mode, send "
            "videos or documents for one title. The bot sorts them for you.\n\n"
            "<b>Default style for new posts</b>\n\n" + sample
            + "\n\nSeason and episode details only appear on series. Use Text style to change fonts.")
    rows = [[Button(("✓ " if not auto else "") + "Manual", callback_data="set:ap:manual"),
             Button(("✓ " if auto else "") + "Automatic", callback_data="set:ap:auto")]]
    rows += style_rows(style, "set:ap:", "edit:ap_")
    rows += [[Button("📢 My Channel", callback_data="set:direct_share:automatic"),
              Button("⬅️ Settings", callback_data="set:home")]]
    return text, Keyboard(rows)


async def update_defaults(cb, action):
    if action == "fonts" or action.startswith("font:"):
        if action != "fonts":
            key = action.split(":", 1)[1]
            if key not in TEXT_FIELDS:
                return await cb.answer("Unknown field.")
            await db.update_setting("ap_" + key + "_font", next_font(style_defaults(), key))
        await safe_edit(cb, *font_menu(style_defaults(), "set:ap:", "set:automatic"))
        return await cb.answer()
    if action not in ("manual", "auto", "column", *OUTPUTS):
        return await cb.answer("Open /settings again for the new controls.")
    if action in ("manual", "auto"):
        await db.update_setting("automatic_mode", action == "auto")
    else:
        key, value = change_style(style_defaults(), action)
        await db.update_setting("ap_" + key, value)
    await safe_edit(cb, *settings_menu())
    await cb.answer("Saved for new posts")


async def build_output(data, uid, values):
    """Build immutable links once per ordered group, reusing them across edits."""
    files = data["files"]
    style = data["style"]
    groups = grouped(files)
    lines = tag_lines(style, values)
    descriptions = {q: summary(entries, data["values"]) for q, entries in groups.items()}
    if len(set(descriptions.values())) == 1:
        # Shared season and episode details already appear in the editable tags.
        parts = {e.part for e in files if e.part is not None}
        if parts:
            lines.append("Part " + (episode_label(parts) or f"× {len(parts)}"))
    else:
        for q, desc in descriptions.items():
            lines.append(f"{q}p · {desc or str(len(groups[q])) + ' files'}")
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
        body = compose(style, values, lines, [link_line(style, label, url, compact) for label, url in links])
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


async def clear_processing(client, uid, data):
    # The shared /cancel handler also removes prompt_id when a draft is closed.
    if mid := data.pop("prompt_id", None):
        await delete_message_ids(client, uid, [mid])


async def preview(client, uid, data, *, fresh=False):
    try:
        await render_preview(client, uid, data, fresh=fresh)
    finally:
        await clear_processing(client, uid, data)


async def render_preview(client, uid, data, *, fresh=False):
    invalidate(data)
    files = data["files"]
    rows = []
    poster = data["poster"]
    values, _, missing = detail_fields(data)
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
            text, rows = await build_output(data, uid, values)
        except PostTooLong as exc:
            text = html.escape(str(exc))
            if poster:
                text += " You can also remove the image."
        except Exception:
            log.exception("Cannot build automatic links")
            text = "I could not create the links. Check the storage channel and try /post again."
        else:
            data["preview"] = (text, list(rows), my_channel())
    image = button(data, "🖼 Change image" if poster else "🖼 Add image", "image")
    controls = [button(data, "🎨 Customize", "style")]
    if files:
        label = "✏️ Edit details" + (f" · ⚠️ {len(missing)}" if missing else "")
        rows.append([image, button(data, label, "details")])
    else:
        controls.insert(0, image)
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
        if USER_STATES.get(uid, {}).get("data") is not data or data["rev"] != revision:
            return
        if not is_admin(uid):
            return await clear_input_prompts(client, uid, uid)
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


async def show_details(client, uid, data, expand=False):
    invalidate(data)
    data["value_back"] = "details:series" if expand else "details"
    values, fields, missing = detail_fields(data, expand)
    text = ("✏️ <b>Edit details</b>\nTap a field to add or correct it. "
            "Only this post will change.\n\n")
    if missing:
        text += "⚠️ Missing · " + ", ".join(FIELD_NAMES[key] for key in missing)
        text += "\nYou can leave these blank."
    else:
        text += "All visible fields have values."
    if (values.get("total_episodes") and "total_episodes" not in data["values"]
            and not any(f.total for f in data["files"])):
        text += ("\n\nI counted the episodes you sent. "
                 "Tap Total episodes to enter the full season total.")
    rows = []
    for key in fields:
        value = values.get(key) or ("Missing" if key in missing else "Hidden")
        short = value if len(value) <= 25 else value[:24] + "…"
        prefix = "⚠️ " if key in missing else ""
        rows.append([button(data, f"{prefix}{FIELD_NAMES[key]} · {short}", "value:" + key)])
    if "season" not in fields:
        rows.append([button(data, "＋ Add series details", "details:series")])
    rows.append([button(data, "⬅️ Preview", "preview")])
    await panel(client, uid, data, text, rows, data["panel_photo"])


async def show_style(client, uid, data):
    invalidate(data)
    data["value_back"] = "style"
    style = data["style"]
    values = post_values(data)
    sample = short_example(style, values)
    text = ("🎨 <b>Customize this post</b>\n\n" + sample
            + "\n\nEdit a value or tag, or tap Text style. "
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
    await clear_processing(client, uid, data)
    key, _, arg = action.partition(":")
    if key == "label":
        text = PROMPTS["ap_" + arg]
    elif key == "value":
        current = post_values(data).get(arg)
        status = "Hidden" if arg in data["values"] else "⚠️ Missing"
        if current:
            status = html.escape(current[:180]) + ("…" if len(current) > 180 else "")
        text = (f"✏️ <b>{FIELD_NAMES[arg]}</b>\nCurrent value · {status}\n\n"
                f"Send a new value, for example <code>{VALUE_EXAMPLES[arg]}</code>.\n"
                "Use Auto to read the files and captions again, or Hide to leave this field out.")
        back = data["value_back"]
        rows = [[button(data, "↻ Auto", "restore:" + arg), button(data, "Hide", "hide:" + arg)],
                [button(data, "⬅️ Back", back), button(data, "👁 Preview", "preview")]]
        data["edit"] = action
        return await panel(client, uid, data, text, rows, data["panel_photo"])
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
        data["style"][arg] = label_input(arg, msg)
    elif key == "value":
        if not text or len(text) > 120 or "\n" in text:
            raise ValueError("Send one line of 1–120 characters.")
        if text.casefold() == "auto":
            data["values"].pop(arg, None)
        elif text.casefold() == "none":
            data["values"][arg] = ""
        elif arg == "total_episodes" and not re.fullmatch(r"[1-9][0-9]{0,5}", text):
            raise ValueError("Send a positive episode count, auto or none.")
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
    if key == "image" and data["panel_photo"] == data["poster"] and msg.chat.id == uid:
        # Keep the upload if Telegram rejected the new photo.
        await safe_delete_msg(msg)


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
    if not data.get("prompt_id"):
        try:
            status = await client.send_message(uid, "Processing...")
            data["prompt_id"] = status.id
        except Exception:
            log.warning("Could not show upload status", exc_info=True)
    try:
        mid = await store_message_in_db_channel(client, msg)
        if not isinstance(mid, int) or mid <= 0:
            raise ValueError("Storage returned no message ID")
        entry = parse(mid, getattr(media, "file_name", ""), msg.caption, getattr(msg.video, "height", None))
    except Exception:
        log.exception("Automatic storage failed for message %s", msg.id)
        if not data.get("timer"):
            await clear_processing(client, uid, data)
        return await msg.reply_text("⚠️ I could not save this file. Check that I can post in the storage channel, then send it again.", quote=True)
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
        if key == "details":
            return await show_details(client, uid, data, expand=args == ["series"])
        if key in ("restore", "hide"):
            if key == "restore":
                data["values"].pop(args[0], None)
            else:
                data["values"][args[0]] = ""
            return await preview(client, uid, data)
        if key in ("fonts", "font"):
            invalidate(data)
            if key == "font":
                data["style"][args[0] + "_font"] = next_font(data["style"], args[0])
            prefix = f"ap:{data['rev']}:"
            text, kb = font_menu(data["style"], prefix, prefix + "style")
            return await panel(client, uid, data, text, kb.inline_keyboard)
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
