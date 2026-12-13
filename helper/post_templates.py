"""Shared Post Builder metadata, settings keys and safe placeholder substitution."""

import html
import re

from helper import post_movie, post_series

PROFILES = {"movie": post_movie, "series": post_series}
LANGUAGES = {
    "Tamil": "tamil tam ta தமிழ்", "Hin": "hindi hin hi हिन्दी हिंदी",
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


def profile(kind, saved):
    values = PROFILES[kind].settings(saved)
    values["template_audio_full"] = saved.get(setting_key(kind, "template_audio_full"), False)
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


def metadata(data):
    languages = detect_audio(data.get("title", "")) | data.get("languages", set())
    values = {"audio": " | ".join(label for label in LANGUAGES if label in languages)}
    if data["kind"] == "series":
        values.update(post_series.detected(data))
        episode = data.get("episode", "auto")
        if episode not in ("auto", "none") and not values["total_episodes"]:
            limits = re.split(r"[-–]", episode)
            values["total_episodes"] = str(int(limits[-1]) - int(limits[0]) + 1)
    for name in values:
        choice = data.get(name, "auto")
        if choice != "auto":
            values[name] = "" if choice == "none" else choice
    values["audio"] = audio_labels(values["audio"], data.get("audio_full", False))
    return values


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
    # Only replace supported fields. Never evaluate attribute or index expressions.
    return re.sub(r"\{(\w+)\}", lambda m: html.escape(values[m[1]]) if m[1] in values
                  else m[0], template).strip()


DETAIL_LINES = {
    "audio": "template_audio_line", "season": "template_season_line",
    "episode": "template_episode_line", "total_episodes": "template_episodes_line",
}


def has_placeholder(field, settings):
    templates = [settings["template_header"], settings["template_footer"]]
    if not settings["template_button_mode"]:
        templates.append(settings["template_row"])
    return any("{" + field + "}" in tpl for tpl in templates)
