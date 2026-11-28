"""
Configuration & Default Settings Schema.
All values inside DEFAULT_SETTINGS can be changed live via /settings without restart!
"""

import logging
import os
import sys
from typing import Any, Dict

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logger = logging.getLogger("FileStoreBot.Config")


class Config:
    API_ID: int = int(os.environ.get("API_ID", "0"))
    API_HASH: str = os.environ.get("API_HASH", "").strip()
    BOT_TOKEN: str = os.environ.get("BOT_TOKEN", "").strip()
    OWNER_ID: int = int(os.environ.get("OWNER_ID", "0"))
    DB_CHANNEL_ID: int = int(os.environ.get("DB_CHANNEL_ID", "0"))
    MONGO_URI: str = os.environ.get("MONGO_URI", "").strip()
    DB_NAME: str = os.environ.get("DB_NAME", "UltraFileStoreBot").strip()
    PORT: int = int(os.environ.get("PORT", "8080"))
    WORKERS: int = int(os.environ.get("WORKERS", "32"))
    SQLITE_PATH: str = os.environ.get("SQLITE_PATH", "filestore.db")

    @classmethod
    def validate(cls) -> None:
        missing = [
            name
            for name, val in [
                ("API_ID", cls.API_ID),
                ("API_HASH", cls.API_HASH),
                ("BOT_TOKEN", cls.BOT_TOKEN),
                ("OWNER_ID", cls.OWNER_ID),
                ("DB_CHANNEL_ID", cls.DB_CHANNEL_ID),
            ]
            if not val
        ]
        if missing:
            logger.critical("Missing required env vars: %s", ", ".join(missing))
            sys.exit(1)


DEFAULT_SETTINGS: Dict[str, Any] = {
    # Welcome & Force-Sub Messages (HTML supported)
    "start_text": (
        "👋 <b>Hello {mention}!</b>\n\n"
        "⚡ I am an <b>Ultra-Fast File Store Bot</b>.\n"
        "Click any file link to receive your files instantly!"
    ),
    "start_pic": "",
    "force_sub_text": (
        "🔒 <b>Access Restricted!</b>\n\n"
        "Join / Request our required channel(s) below to unlock your files, "
        "then click <b>🔄 Try Again</b>."
    ),
    # List of {"id": -100..., "request": False} (request=True uses Join-Request FSub!)
    "force_sub_channels": [],

    # Auto-Delete Controls
    "auto_delete": True,
    "auto_delete_time": 600,
    "auto_delete_msg": (
        "⏳ <b>Important Notice:</b>\n"
        "These file(s) will be automatically deleted in <b>{time}</b>.\n"
        "📌 <i>Forward them to your Saved Messages now!</i>"
    ),
    "after_delete_msg": (
        "🗑️ <b>Files Deleted!</b>\n\n"
        "Your files were removed automatically. Click below to get them again."
    ),

    # File Delivery, Caption & Channel Automation
    "protect_content": False,
    "use_custom_caption": False,
    "custom_caption": (
        "📁 <b>{filename}</b>\n"
        "💾 <b>Size:</b> <code>{filesize}</code>\n\n"
        "⚡ <i>Powered by UltraFileStoreBot</i>"
    ),
    "public_mode": False,
    "auto_channel_button": False,  # Auto-adds Share/Download button on new DB Channel posts
    "pro_bypass_fsub": False,      # Premium users always bypass Shortener; toggle FSub bypass too

    # URL Shortener Controls
    "shortener_enabled": False,
    "shortener_mode": "direct",  # "direct" (every link) OR "verify" (1-time token pass)
    "shortener_domain": "",
    "shortener_api": "",
    "verify_expire": 43200,
    "tutorial_url": "",

    # Movie / File Quality Template Settings
    "template_qualities": ["480p", "720p", "1080p"],
    "template_header": "🎬 <b>{title}</b>\n━━━━━━━━━━━━━━━━━━━━",
    "template_row": "📀 <b>{quality}:</b> <a href='{link}'>📥 Click Here to Download</a>",
    "template_footer": "━━━━━━━━━━━━━━━━━━━━\n⚡ <b>Fast Direct Telegram Files!</b>",
    "template_button_mode": False,
    "auto_shorten_template": True,

    # Extra Admins (OWNER_ID is always super-admin)
    "admins": [],
}
