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
    get_user_lock, is_admin, reply_input_error, safe_delete_msg, safe_edit,
    safe_edit_message, schedule_delete_msgs, store_message_in_db_channel,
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
FONTS = ("Regular", "Bold", "Italic", "Bold italic", "Quote", "Bold quote", "Italic quote")
OUTPUTS = ("buttons", "links", "both")
DEFAULTS = {
    "title": "🎬 Title", "year": "📅 Year", "language": "🔊 Language",
    "season": "📺 Season", "total_episodes": "🎞 Total episodes", "episodes": "▶️ Episodes",
    "download": "📥 {quality}", "output": "buttons", "column": False,
    "header": "", "footer": "", "order": FIELDS,
}
FORMAT_HELP = (
    "<b>Formatting</b>\n<code>&lt;b&gt;Bold&lt;/b&gt;</code>   "
    "<code>&lt;i&gt;Italic&lt;/i&gt;</code>\n"
    "<code>&lt;blockquote&gt;Quote&lt;/blockquote&gt;</code>"
)
FIELD_HELP = "  ".join("<code>{" + key + "}</code>" for key in FIELDS)


def section_prompt(key):
    if key == "header":
        position = "above the details"
        example = "🎬 <b>{title}</b> ({year})\n<i>Now available</i>"
        result = "🎬 <b>Blue Sky</b> (2025)\n<i>Now available</i>"
    else:
        position = "below the details and links"
        example = "<blockquote>Watch {title}</blockquote>\n<i>Follow @MyChannel</i>"
        result = "<blockquote>Watch Blue Sky</blockquote>\n<i>Follow @MyChannel</i>"
    return (f"📝 <b>{key.title()}</b> · This appears {position}.\n\n"
            f"<b>Example</b> · Copy and edit this text.\n<pre>{html.escape(example)}</pre>\n"
            f"<b>Preview</b>\n{result}\n\n"
            f"<b>Available tags</b>\n{FIELD_HELP}\n"
            "Keep the braces. The bot fills each tag and skips its usual detail line.\n\n"
            + FORMAT_HELP + "\n\n<i>Use up to 300 characters. Send</i> <code>clear</code> <i>to remove it.</i>")


def tag_prompt(key):
    label = FIELD_NAMES[key]
    token = "{" + key + "}"
    example = DEFAULTS[key] + ": " + token
    return (f"🏷 <b>{label} tag</b>\nSend one line with <code>{token}</code>. "
            "Choose your own emoji and punctuation.\n\n"
            f"<b>Example</b>\n<code>{example}</code>\n"
            f"<blockquote>{example.replace(token, VALUE_EXAMPLES[key])}</blockquote>\n\n"
            + FORMAT_HELP + f"\n\n<i>Send just</i> <code>{token}</code> <i>to show only the value.</i>")


PROMPTS = {
    "ap_header": section_prompt("header"),
    "ap_footer": section_prompt("footer"),
    **{f"ap_{key}": tag_prompt(key) for key in FIELDS},
    "ap_download": ("📥 <b>Download label</b>\nSend <code>⬇️ {quality} • {count} files</code>."
                    "\n<blockquote>⬇️ 720p • 5 files</blockquote>"),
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
    fields = [key for key in data["style"]["order"] if series or key not in SERIES_FIELDS]
    missing = [key for key in fields if not values.get(key) and key not in data["values"]]
    return values, fields, missing


def style_defaults():
    settings = db.get_settings()
    style = {key: settings.get("ap_" + key, default) for key, default in DEFAULTS.items()}
    # Keep punctuation on labels saved before full tag templates were available.
    style["legacy_separator"] = settings.get("ap_separator", "·")
    order = style["order"]
    if not isinstance(order, (list, tuple)) or sorted(map(str, order)) != sorted(FIELDS):
        style["order"] = FIELDS
    for field in TEXT_FIELDS:
        # Keep the previous version's saved Bold settings until the admin changes them.
        old_bold = settings.get("ap_" + field + "_bold", field == "title")
        font = settings.get("ap_" + field + "_font", "Bold" if old_bold else "Regular")
        style[field + "_font"] = font if font in FONTS else "Regular"
    return style


def label_input(key, msg):
    """Preserve Telegram formatting using UTF-16 entity offsets."""
    text = msg.text or ""
    value = validate_label(key, text)
    if key == "download" or not value:
        return value
    markers = {enums.MessageEntityType.BOLD: "b", enums.MessageEntityType.ITALIC: "i",
               enums.MessageEntityType.BLOCKQUOTE: "blockquote"}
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
                    part = f"<{marker}>{part}</{marker}>"
        parts.append(part)
    result = "".join(parts).strip()
    validate_format(result)
    return result


FORMAT_TAG = re.compile(r"</?(?:b|i|blockquote|quote)>", re.I)


def validate_format(text):
    stack = []
    for tag in re.findall(r"<[^<>\n]*>", text):
        if not FORMAT_TAG.fullmatch(tag):
            raise ValueError("Use only bold, italic or quote tags.")
        name = tag.strip("</>").lower()
        if tag.startswith("</"):
            if not stack or stack.pop() != name:
                raise ValueError("Check the closing tags. Close the last tag first.")
        else:
            if name in ("quote", "blockquote") and any(t in ("quote", "blockquote") for t in stack):
                raise ValueError("Use one quote at a time.")
            stack.append(name)
    if stack or re.search(r"</?[a-zA-Z]", FORMAT_TAG.sub("", text)):
        raise ValueError("Close each formatting tag, for example <b>text</b>.")


def validate_tokens(text, allowed):
    rest = re.sub(r"\{(" + "|".join(allowed) + r")\}", "", text)
    if "{" in rest or "}" in rest:
        raise ValueError("Invalid tag. Use " + ", ".join("{" + key + "}" for key in allowed) + ".")


def validate_label(key, text):
    text = text.strip()
    if key in ("header", "footer") and text.casefold() in ("none", "clear"):
        return ""
    if key in FIELDS and text.casefold() == "none":
        return ""
    if key == "download":
        if not text or len(text) > 40 or len(text.splitlines()) != 1:
            raise ValueError("Send one line of 1–40 characters.")
        validate_tokens(text, ("quality", "count"))
        return text if "{quality}" in text else text + " {quality}"
    section = key in ("header", "footer")
    if key not in FIELDS and not section:
        raise ValueError("Open the latest settings panel.")
    if not text or len(text) > (300 if section else 120) or (not section and len(text.splitlines()) != 1):
        raise ValueError("Send 1–300 characters." if section else "Send one line of 1–120 characters.")
    validate_tokens(text, FIELDS if section else (key,))
    validate_format(text)
    if not FORMAT_TAG.sub("", text).strip():
        raise ValueError("Add text or a field inside the formatting tags.")
    return text


def styled(style, field, line):
    font = style[field + "_font"]
    has_fmt = bool(FORMAT_TAG.search(line))
    if font == "Quote":
        return line if "<blockquote" in line else f"<blockquote>{line}</blockquote>"
    if font == "Bold quote":
        if not has_fmt:
            line = f"<b>{line}</b>"
        return line if "<blockquote" in line else f"<blockquote>{line}</blockquote>"
    if font == "Italic quote":
        if not has_fmt:
            line = f"<i>{line}</i>"
        return line if "<blockquote" in line else f"<blockquote>{line}</blockquote>"
    # Explicit formatting takes priority over the default whole-line font.
    if has_fmt:
        return line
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
    wrapper = re.fullmatch(r"<(b|i|blockquote|quote)>(.*)</\1>", line, re.I)
    if wrapper and f"</{wrapper[1]}>" not in wrapper[2]:
        inner = optional_fields(wrapper[2], values)
        return f"<{wrapper[1]}>{inner}</{wrapper[1]}>" if inner else ""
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


def balanced_lines(text):
    """Keep formatting balanced even if a line with a missing field is skipped."""
    stack = []
    for line in text.splitlines():
        prefix = "".join(f"<{tag}>" for tag in stack)
        for match in FORMAT_TAG.finditer(line):
            tag = match[0].lower().strip("</>")
            if match[0].startswith("</"):
                if stack and stack[-1] == tag:
                    stack.pop()
            else:
                stack.append(tag)
        yield prefix + line + "".join(f"</{tag}>" for tag in reversed(stack))


def format_template(text, values):
    """Allow only formatting tags from the template. Insert values as plain text."""
    lines = []
    for line in balanced_lines(text):
        if PLACEHOLDER.search(line):
            line = optional_fields(line, values)
            if not line:
                continue
        # A partial optional segment can leave an unmatched style tag.
        try:
            validate_format(line)
        except ValueError:
            line = FORMAT_TAG.sub("", line)
        pieces = re.split(r"(</?(?:b|i|blockquote|quote)>)", line, flags=re.I)
        for i, part in enumerate(pieces):
            if i % 2:
                pieces[i] = part.lower().replace("<quote>", "<blockquote>").replace("</quote>", "</blockquote>")
            else:
                pieces[i] = html.escape(part)
        line = "".join(pieces)
        # Keep templates saved with the old shortcuts working.
        line = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", line)
        line = re.sub(r"__(.+?)__", r"<i>\1</i>", line)
        line = PLACEHOLDER.sub(lambda match: html.escape(values.get(match[1], "")), line)
        if not line or FORMAT_TAG.sub("", line).strip():
            lines.append(line)
    return "\n".join(lines).strip()


def section_text(style, key, values):
    section = format_template(style[key], values)
    return styled(style, key, section) if section else ""


def tag_lines(style, values):
    lines = []
    moved = set(PLACEHOLDER.findall(style["header"] + "\n" + style["footer"]))
    for key in style["order"]:
        if not values.get(key) or key in moved:
            continue
        template = style[key]
        token = "{" + key + "}"
        if token not in template:
            sep = style["legacy_separator"]
            joiner = f" {sep} " if sep and not template.endswith((":", "•", "·", "-", "→")) else " "
            template = (template + joiner if template else "") + token
        lines.append(styled(style, key, format_template(template, values)))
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
    label = style["download"].replace("{quality}", "720p").replace("{count}", "5")
    example = (html.escape(label) if style["output"] == "buttons"
               else link_line(style, label, "https://example.com"))
    result = compose(style, values, tag_lines(style, values), [example])
    # A settings panel can be a photo caption. Never cut through HTML tags.
    plain = html.unescape(re.sub(r"<[^>]+>", "", result))
    if len(plain.encode("utf-16-le")) > 1400:
        return html.escape(plain[:340]) + "…"
    return result


def font_menu(style, prefix, back):
    rows = []
    for key, label in TEXT_FIELDS.items():
        current = style[key + "_font"]
        rows.append([Button(f"{label} · {current}", callback_data=prefix + "font:" + key)])
    rows.append([Button("⬅️ Back", callback_data=back)])
    text = (
        "🎨 <b>Text style</b>\n"
        "<i>Tap a line to switch between Regular, <b>Bold</b>, <i>Italic</i>, "
        "<b><i>Bold italic</i></b>, Quote, Bold quote, and Italic quote.</i>\n\n"
        "<blockquote>Use HTML tags to style individual words in tags, headers, or footers.</blockquote>"
    )
    return text, Keyboard(rows)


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
    rows.append([btn("↕️ Arrange tags", "order"),
                 btn("🎨 Text style", "fonts")])
    tags = []
    for key in style["order"]:
        name = FIELD_NAMES[key]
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


def move_field(order, action):
    if action == "order:reset":
        return list(FIELDS)
    parts = action.split(":")
    if len(parts) != 3 or parts[1] not in FIELDS or parts[2] not in ("up", "down"):
        return None
    result = list(order)
    i = result.index(parts[1])
    j = i + (-1 if parts[2] == "up" else 1)
    if not 0 <= j < len(result):
        return None
    result[i], result[j] = result[j], result[i]
    return result


def order_menu(style, prefix, back, draft=False):
    scope = "this post only" if draft else "new posts"
    text = (
        "↕️ <b>Arrange tags</b>\n"
        "<i>Use the arrows to move a field up or down.</i>\n\n"
        f"<blockquote>Changes apply to {scope}.</blockquote>\n"
        "<i>Missing fields are skipped. Tags in the header or footer stay there.</i>"
    )
    rows = []
    order = style["order"]
    for i, key in enumerate(order):
        row = [Button(f"{i+1}. {FIELD_NAMES[key]}", callback_data=prefix + "order")]
        if i:
            row.append(Button("↑", callback_data=prefix + "order:" + key + ":up"))
        if i + 1 < len(order):
            row.append(Button("↓", callback_data=prefix + "order:" + key + ":down"))
        rows.append(row)
    rows.append([Button("Reset order", callback_data=prefix + "order:reset"),
                 Button("⬅️ Back", callback_data=back)])
    return text, Keyboard(rows)


def settings_menu():
    style = style_defaults()
    auto = db.get_settings().get("automatic_mode", False)
    sample = short_example(style, {
        "title": "Blue Sky", "year": "2025", "language": "Tamil + English",
        "season": "01", "total_episodes": "5", "episodes": "01–05",
    })
    hint = ("Send files for one title. Check the preview before posting." if auto else
            "Turn this on to sort files automatically. Use /post for manual posts while it is off.")
    text = ("🎬 <b>Auto Post Mode</b>\n<blockquote>" + hint + "</blockquote>\n\n"
            "<b>Example post</b>\n" + sample
            + "\n\n<i>New posts use this style. Missing details stay hidden.</i>")
    rows = [[Button("🟢 Automatic · ON" if auto else "⚪ Automatic · OFF",
                    callback_data="set:ap:disable" if auto else "set:ap:enable")]]
    rows += style_rows(style, "set:ap:", "edit:ap_")
    rows.append([Button("⬅️ Back", callback_data="set:home")])
    return text, Keyboard(rows)


async def update_defaults(cb, action):
    if action == "order" or action.startswith("order:"):
        style = style_defaults()
        if action != "order":
            order = move_field(style["order"], action)
            if order is not None:
                await db.update_setting("ap_order", order)
                style["order"] = order
        await safe_edit(cb, *order_menu(style, "set:ap:", "set:automatic"))
        return await cb.answer()
    if action == "fonts" or action.startswith("font:"):
        if action != "fonts":
            key = action.split(":", 1)[1]
            if key not in TEXT_FIELDS:
                return await cb.answer("Unknown field.")
            await db.update_setting("ap_" + key + "_font", next_font(style_defaults(), key))
        await safe_edit(cb, *font_menu(style_defaults(), "set:ap:", "set:automatic"))
        return await cb.answer()
    if action not in ("disable", "enable", "column", *OUTPUTS):
        return await cb.answer("Open /settings again for the new controls.")
    if action in ("disable", "enable"):
        await db.update_setting("automatic_mode", action == "enable")
    else:
        key, value = change_style(style_defaults(), action)
        await db.update_setting("ap_" + key, value)
    await safe_edit(cb, *settings_menu())
    await cb.answer()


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
        text = (
            "🎬 <b>Auto Post Mode</b>\n"
            "<blockquote>Send files for one movie, series, or anime in any order. "
            "The bot sorts them automatically and shows a preview after a short pause.</blockquote>\n\n"
            "<b>Examples</b>\n"
            "<code>Blue Sky (2025) S01E04 Tamil 720p.mkv</code>\n"
            "<code>Blue Sky 1080p Part 2.mkv</code>\n\n"
            f"<i>Up to {LIMIT} files. Use /post to preview or /cancel to close.</i>"
        )
    elif unknown:
        text = (
            f"⚠️ <b>Unknown quality ({unknown} of {len(files)} files)</b>\n"
            "<blockquote>Open <b>Files</b> below and choose a quality for each file marked ⚠️.</blockquote>"
        )
    else:
        try:
            text, rows = await build_output(data, uid, values)
        except PostTooLong as exc:
            text = f"⚠️ <b>Post too long</b>\n<blockquote>{html.escape(str(exc))}</blockquote>"
            if poster:
                text += "\n<i>Removing the image increases the text limit.</i>"
        except Exception:
            log.exception("Cannot build automatic links")
            text = "❌ <b>Could not create links.</b>\n<i>Check your storage channel and try /post again.</i>"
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
        await panel(
            client, uid, data,
            "⚠️ <b>Could not show preview.</b>\n<i>Check the image and post length, then try again.</i>",
            rows, fresh=True,
        )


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
    status_line = (
        "⚠️ <b>Missing:</b> " + ", ".join(FIELD_NAMES[key] for key in missing) + "\n<i>You can leave these blank.</i>"
        if missing else "✅ <i>All visible fields have values.</i>"
    )
    text = (
        "✏️ <b>Edit details</b>\n"
        "<i>Tap a field to add or correct it for this post only.</i>\n\n"
        f"<blockquote>{status_line}</blockquote>"
    )
    if (values.get("total_episodes") and "total_episodes" not in data["values"]
            and not any(f.total for f in data["files"])):
        text += ("\n\n<i>I counted the episodes you sent. "
                 "Tap Total episodes to enter the full season total.</i>")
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
    text = (
        "🎨 <b>Customize this post</b>\n\n"
        f"{sample}\n\n"
        "<i>Edit a value or tag, or tap Text style. "
        "Use Settings → Auto Post Mode to save defaults for new posts.</i>"
    )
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
    text = (
        "📂 <b>Uploaded files</b>\n"
        "<blockquote>Select a file to fix its quality, edit tags, or remove it.</blockquote>"
    )
    await panel(client, uid, data, text, rows)


async def show_file(client, uid, data, index):
    invalidate(data)
    entry = data["files"][index]
    tag_info = summary([entry]) or "No season or part tags"
    text = (
        f"📄 <b>{html.escape(entry.name)}</b>\n"
        f"<blockquote>{html.escape(tag_info)}</blockquote>\n"
        "<i>Choose a quality or tap Edit filename to fix tags for this draft.</i>"
    )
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
        text = (
            f"✏️ <b>{FIELD_NAMES[arg]}</b>\n"
            f"<blockquote>Current · {status}</blockquote>\n\n"
            f"Send a new value, e.g. <code>{VALUE_EXAMPLES[arg]}</code>.\n"
            "<i>Use Auto to detect from files again, or Hide to leave this field out.</i>"
        )
        back = data["value_back"]
        rows = [[button(data, "↻ Auto", "restore:" + arg), button(data, "Hide", "hide:" + arg)],
                [button(data, "⬅️ Back", back), button(data, "👁 Preview", "preview")]]
        data["edit"] = action
        return await panel(client, uid, data, text, rows, data["panel_photo"])
    elif key == "rename":
        text = (
            "✏️ <b>Edit filename</b>\n"
            "<blockquote>Send the new filename with tags, e.g. "
            "<code>Sky S01E03 720p Part 2.mkv</code>.</blockquote>"
        )
    elif key == "channel":
        text = (
            "📢 <b>Set My Channel</b>\n"
            "<blockquote>Send the channel ID (e.g. <code>-1001234567890</code>) or forward a channel post.</blockquote>\n"
            "<i>This saves My Channel for all admins. Tap My Channel again to publish.</i>"
        )
    else:
        text = (
            "🖼 <b>Post image</b>\n"
            "<blockquote>Send a Telegram photo or a direct HTTPS image URL.</blockquote>"
        )
    data["edit"] = action
    row = [button(data, "⬅️ Preview", "preview")]
    if key == "label" and arg in ("header", "footer"):
        row.insert(0, button(data, "Clear " + arg, "clear:" + arg))
    await panel(client, uid, data, text, [row], fresh=key == "channel")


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
    # Silently clean up the admin's input message; keep photo only if Telegram rejected it.
    if msg.chat.id == uid and (key != "image" or data["panel_photo"] == data["poster"]):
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
            await reply_input_error(client, msg, f"❌ {html.escape(str(exc))}")
        except Exception:
            log.exception("Automatic draft edit failed")
            await reply_input_error(client, msg, "❌ Could not save that edit. Use /post to review your draft.")
        return
    media = msg.video or msg.document
    if not media or (getattr(media, "mime_type", "") or "").startswith("image/"):
        return await reply_input_error(
            client, msg, "❌ Send videos or documents. Use <b>Add image</b> for a poster, or /post to preview."
        )
    if len(data["files"]) >= LIMIT:
        return await reply_input_error(
            client, msg, f"⚠️ Limit reached ({LIMIT}). Finish this draft before starting another."
        )
    if not data.get("prompt_id"):
        try:
            status = await client.send_message(uid, "⏳ <i>Processing...</i>")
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
        notice = await msg.reply_text(
            "⚠️ <b>Could not save this file.</b> Check storage channel permissions and try again.",
            quote=True,
        )
        schedule_delete_msgs(client, notice.chat.id, [notice.id], 6)
        return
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
        notice = await client.send_message(
            uid, "❌ <b>Send failed.</b> Check the image and bot permissions. Your draft is still open."
        )
        schedule_delete_msgs(client, notice.chat.id, [notice.id], 6)
        return
    await clear_input_prompts(client, uid, uid)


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
        if key == "clear" and args[0] in ("header", "footer"):
            data["style"][args[0]] = ""
            return await preview(client, uid, data)
        if key in ("restore", "hide"):
            if key == "restore":
                data["values"].pop(args[0], None)
            else:
                data["values"][args[0]] = ""
            return await preview(client, uid, data)
        if key == "order":
            invalidate(data)
            style = data["style"]
            if args:
                order = move_field(style["order"], action)
                if order is not None:
                    style["order"] = order
            prefix = f"ap:{data['rev']}:"
            text, kb = order_menu(style, prefix, prefix + "style", draft=True)
            return await panel(client, uid, data, text, kb.inline_keyboard)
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
