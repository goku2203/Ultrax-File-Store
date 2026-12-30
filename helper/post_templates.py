"""Shared Post Builder metadata, settings keys and safe placeholder substitution."""

import html
import re

from helper import post_movie, post_series

PROFILES = {"movie": post_movie, "series": post_series}
LANGUAGES = {
    # Recognize the native spelling in filenames and display the English name.
    "Tamil": "tamil tam ta \u0ba4\u0bae\u0bbf\u0bb4\u0bcd",
    "Hin": "hindi hin hi हिन्दी हिंदी",
    "Tel": "telugu tel te తెలుగు", "Eng": "english eng en",
    "Jap": "japanese jap jpn ja 日本語", "Mal": "malayalam mal ml മലയാളം",
    "Kan": "kannada kan kn ಕನ್ನಡ", "Kor": "korean kor ko",
    "Chi": "chinese chi zho mandarin", "Ben": "bengali ben bangla",
    "Mar": "marathi mar", "Fre": "french fre fra", "Spa": "spanish spa",
}
ALIASES = {word: label for label, words in LANGUAGES.items() for word in words.split()}
FULL_NAMES = {label: words.split()[0].title() for label, words in LANGUAGES.items()}


def audio_labels(text, full):
    """Format recognized language names, retaining custom labels and order."""
    labels = []
    for item in re.split(r"\s*[,|]\s*", text):
        tag = ALIASES.get(item.strip().casefold())
        label = (FULL_NAMES[tag] if full else tag) if tag else item
        if label and label not in labels:
            labels.append(label)
    return " | ".join(labels)


def setting_key(kind, field):
    if kind == "series":
        return "series_" + field
    return "movie_template_header" if field == "template_header" else field


BUTTON_LABEL = "📥 {quality}"
DETAIL_LINES = {
    "audio": "template_audio_line", "season": "template_season_line",
    "episode": "template_episode_line", "total_episodes": "template_episodes_line",
}
FIELD_NAMES = {
    "audio": "🔊 Audio", "season": "📅 Season", "episode": "▶️ Episode",
    "total_episodes": "🎞 Total Episodes",
}


def button_label(text, quality):
    """Plain names keep the download icon. Templates can replace it and position the quality."""
    if "{quality}" not in text:
        text = "📥 " + text + " {quality}"
    return text.replace("{quality}", quality)


def enabled_fields(settings):
    return [name for name, line in DETAIL_LINES.items()
            if line in settings and settings.get(f"template_{name}_enabled", True)]


def profile(kind, saved):
    values = PROFILES[kind].settings(saved)
    values["template_audio_full"] = saved.get(setting_key(kind, "template_audio_full"), False)
    values["template_button_label"] = saved.get(setting_key(kind, "template_button_label"), BUTTON_LABEL)
    for field, line in DETAIL_LINES.items():
        if line not in values:
            continue
        key = f"template_{field}_enabled"
        # Preserve previously hidden fields. Per-post values now live only in the builder.
        visible = values.get("template_" + field) != "none" and (values[line] or has_placeholder(field, values))
        values[key] = saved.get(setting_key(kind, key), bool(visible))
        if values[key] and not values[line]:
            values[line] = PROFILES[kind].DEFAULTS[line]
    return values


def track_file(data, msg):
    names = [getattr(getattr(msg, attr, None), "file_name", "") or ""
             for attr in ("document", "video", "audio", "animation")]
    text = " ".join([*names, msg.caption or ""])
    data.setdefault("languages", set()).update(detect_audio(text))
    if data["kind"] == "series":
        post_series.track(data, text)


def detect_audio(text):
    # Match whole language tags, including Tamil script and underscore-separated names.
    return {ALIASES[word] for word in re.split(r"[\W_]+", text.casefold(), flags=re.ASCII)
            if word in ALIASES} | {ALIASES[word] for word in re.split(r"[\s|,./_+()\[\]-]+", text)
                                    if word in ALIASES and not word.isascii()}


def metadata(data, settings=None):
    active = enabled_fields(settings) if settings is not None else DETAIL_LINES
    languages = data.get("languages", set()) or detect_audio(data.get("title", ""))
    values = {"audio": " | ".join(label for label in LANGUAGES if label in languages)}
    if data["kind"] == "series":
        values.update(post_series.detected(data))
        episode = data.get("episode", "auto")
        if "episode" in active and episode not in ("auto", "none") and not values["total_episodes"]:
            limits = re.split(r"[-–]", episode)
            values["total_episodes"] = str(int(limits[-1]) - int(limits[0]) + 1)
    for name in values:
        choice = data.get(name, "auto")
        if choice != "auto":
            values[name] = "" if choice == "none" else choice
    values["audio"] = audio_labels(values["audio"], data.get("audio_full", False))
    return {key: value for key, value in values.items() if key in active}


def validate_default(name, text):
    if text.lower() in ("auto", "none"):
        return text.lower()
    if name == "episode":
        match = re.fullmatch(r"([0-9]{1,4})(?:\s*[-–]\s*([0-9]{1,4}))?", text)
        if match and (not match[2] or int(match[1]) <= int(match[2])):
            return text
        raise ValueError("Send an episode number or range, e.g. 03 or 01-08.")
    if name == "audio":
        if text and len(text) <= 150 and "\n" not in text:
            return re.sub(r"\s*[|,]\s*", " | ", text)
        raise ValueError("Send one line of audio languages (up to 150 characters).")
    if not re.fullmatch(r"[0-9]{1,4}", text) or (name == "total_episodes" and not int(text)):
        raise ValueError("Send a valid number, auto or none.")
    return text


def format_line(template, values):
    # Drop dedicated lines for hidden fields, even inside a custom header or footer.
    def replace(match):
        name = match[1]
        if name in DETAIL_LINES or name in values:
            return html.escape(values.get(name, ""))
        return match[0]

    lines = []
    for line in template.splitlines():
        tokens = re.findall(r"\{(\w+)\}", line)
        if tokens and all(t in DETAIL_LINES and not values.get(t) for t in tokens):
            continue
        lines.append(re.sub(r"\{(\w+)\}", replace, line))
    return "\n".join(lines).strip()


def has_placeholder(field, settings):
    templates = [settings["template_header"], settings["template_footer"]]
    if not settings["template_button_mode"]:
        templates.append(settings["template_row"])
    return any("{" + field + "}" in tpl for tpl in templates)
