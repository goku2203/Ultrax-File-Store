"""Series-specific defaults and episode tracking across quality slots."""

import re

DEFAULTS = {
    "template_header": "📺 <b>{title}</b>",
    "template_audio_line": "<b>🔊 Audio : {audio}</b>",
    "template_season_line": "<b>📅 Season : {season}</b>",
    "template_episode_line": "<b>▶️ Episode : {episode}</b>",
    "template_episodes_line": "<b>🎞 Total Episodes : {total_episodes}</b>",
    "template_audio": "auto",
    "template_season": "auto",
    "template_episode": "auto",
    "template_total_episodes": "auto",
    "template_qualities": ["480p", "720p", "1080p"],
    "template_row": "<b>{quality} - {link}</b>",
    "template_footer": "",
    "template_button_mode": False,
    "template_button_layout": "row",
    "auto_shorten_template": True,
}

_SEASON = re.compile(r"(?i)(?<![a-z0-9])s(?:eason)?[ ._-]*(\d{1,3})(?!\d)")
_EPISODE = re.compile(
    r"(?i)(?<![a-z])e(?:p(?:isodes?)?)?[ ._-]*(\d{1,4})(?!\d|p\b)"
    r"(?:\s*(?:[-–]|to)\s*(?:e(?:p(?:isode)?)?\s*)?(\d{1,4})(?!\d|p\b))?"
)
_PAIR = re.compile(r"(?i)(?<!\d)(\d{1,2})x(\d{1,3})(?!\d)")


def settings(saved):
    return {key: saved.get("series_" + key, default) for key, default in DEFAULTS.items()}


def numbers(text):
    pair = _PAIR.search(text)
    season = _SEASON.search(text)
    if pair:
        return int(pair[1]), {int(pair[2])}
    episodes = set()
    for start, end in _EPISODE.findall(text):
        first, last = int(start), int(end or start)
        episodes.add(first)
        if first < last <= first + 500:
            episodes.update(range(first + 1, last + 1))
    return int(season[1]) if season else None, episodes


def track(data, text):
    season, episodes = numbers(text)
    if season is not None:
        data.setdefault("seasons", set()).add(season)
    # The same S01E02 at 480p, 720p and 1080p is one episode.
    data.setdefault("episode_ids", set()).update((season, ep) for ep in episodes)


def episode_label(numbers):
    ranges = []
    for number in sorted(numbers):
        if ranges and number == ranges[-1][1] + 1:
            ranges[-1][1] = number
        else:
            ranges.append([number, number])
    labels = [f"{a:02}–{b:02}" if a != b else f"{a:02}" for a, b in ranges]
    return ", ".join(labels) if len(labels) <= 12 else ""


def detected(data):
    title_season, title_eps = numbers(data.get("title", ""))
    seasons = data.get("seasons") or ({title_season} if title_season is not None else set())
    fallback = next(iter(seasons)) if len(seasons) == 1 else title_season
    pairs = {(s if s is not None else fallback, e) for s, e in data.get("episode_ids", ())}
    count = len(pairs) or len(title_eps)
    episodes = {e for _, e in pairs} or title_eps
    return {
        "season": " | ".join(f"{s:02}" for s in sorted(seasons)),
        "episode": episode_label(episodes) if len(seasons) <= 1 else "",
        "total_episodes": str(count) if count else "",
    }
