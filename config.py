"""
Configuration & Default Settings Schema.
All values inside DEFAULT_SETTINGS pull defaults from script.py
and can be changed live anytime via /settings without restart!
"""

import logging
import os
import sys
from typing import Any, Dict

from script import Script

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
    LOG_CHANNEL_ID: int = int(os.environ.get("LOG_CHANNEL_ID", "0"))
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
    # Welcome, Info, Cancel & Force-Sub Messages (Editable in script.py AND /settings)
    "start_text": Script.START_TXT,
    "start_pic": "",
    "about_text": Script.ABOUT_TXT,
    "help_text": Script.HELP_TXT,
    "admin_text": Script.ADMIN_TXT,
    "admin_contact_url": Script.ADMIN_CONTACT_URL,
    "cancel_msg_enabled": True,            # ON/OFF for 'Active action cancelled.'
    "cancel_msg": Script.CANCEL_TXT,       # Custom text for /cancel confirmation
    "force_sub_text": Script.FORCE_SUB_TXT,
    "force_sub_pic": "",
    "force_sub_channels": [],

    # Comprehensive Auto-Delete Controls
    "auto_delete": True,
    "auto_delete_time": 600,
    "auto_delete_msg": Script.AUTO_DELETE_TXT,
    "after_delete_msg_enabled": False,     # OFF by default: silent delete (NO 'Files Deleted' msg/btn!)
    "after_delete_msg": Script.AFTER_DELETE_TXT,
    "verify_success_auto_delete": True,    # Auto-deletes '✅ Verification Successful!'
    "verify_success_delete_time": 15,
    "fsub_auto_delete": True,              # Auto-deletes Force-Sub prompt when user joins
    "settings_auto_delete": True,          # Auto-deletes settings prompts + admin sent input/ID
    "settings_delete_time": 5,
    "temp_msg_auto_delete": True,          # Auto-deletes temp notices, template uploads & batch progress

    # File Delivery, Caption, Silent Mode & Automation
    "protect_content": False,
    "use_custom_caption": False,
    "custom_caption": Script.CUSTOM_CAPTION_TXT,
    "public_mode": False,
    "user_reply_enabled": False,           # OFF by default: users get ZERO reaction/msg except /start
    "auto_channel_button": False,
    "pro_bypass_fsub": False,
    "log_channel_id": Config.LOG_CHANNEL_ID,

    # URL Shortener Controls (3 Modes: "direct" | "per_link" | "verify")
    "shortener_enabled": False,
    "shortener_mode": "direct",
    "shortener_domain": "",
    "shortener_api": "",
    "verify_expire": 43200,
    "tutorial_url": "",

    # Movie / File Quality Template Settings
    "template_qualities": ["480p", "720p", "1080p"],
    "template_header": Script.TEMPLATE_HEADER_TXT,
    "template_row": Script.TEMPLATE_ROW_TXT,
    "template_footer": Script.TEMPLATE_FOOTER_TXT,
    "template_button_mode": False,
    "auto_shorten_template": True,

    # Extra Admins (OWNER_ID is always super-admin)
    "admins": [],
}
