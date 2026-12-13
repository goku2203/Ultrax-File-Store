"""Movie post defaults. Existing installations keep their custom header and links."""

DEFAULTS = {
    "template_header": "🎬 <b>{title}</b>",
    "template_audio_line": "<b>🔊 Audio : {audio}</b>",
    "template_audio": "auto",
    "template_qualities": ["480p", "720p", "1080p"],
    "template_row": "<b>{quality} - {link}</b>",
    "template_footer": "",
    "template_button_mode": False,
    "template_button_layout": "row",
    "auto_shorten_template": True,
}


def settings(saved):
    values = {key: saved.get(key, default) for key, default in DEFAULTS.items()}
    # Old installs have a blank header by default. An explicit clear still wins.
    values["template_header"] = saved.get(
        "movie_template_header", values["template_header"] or DEFAULTS["template_header"]
    )
    return values
