# Configuration & Default Settings Schema (100% live-editable via /settings)

import logging
import os
import sys
from typing import Any, Dict

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from script import Script

logger = logging.getLogger("FileStoreBot.Config")


class Config:
    API_ID: int = int(os.environ.get("API_ID", "0"))
    API_HASH: str = os.environ.get("API_HASH", "").strip()
    BOT_TOKEN: str = os.environ.get("BOT_TOKEN", "").strip()
    OWNER_ID: int = int(os.environ.get("OWNER_ID", "0"))
    DB_CHANNEL_ID: int = int(os.environ.get("DB_CHANNEL_ID", "0"))
    LOG_CHANNEL_ID: int = int(os.environ.get("LOG_CHANNEL_ID", "0") or "0")
    MONGO_URI: str = os.environ.get("MONGO_URI", "").strip()
    DB_NAME: str = os.environ.get("DB_NAME", "UltraFileStoreBot").strip()
    PORT: int = int(os.environ.get("PORT", "8080"))
    WORKERS: int = int(os.environ.get("WORKERS", "32"))
    SQLITE_PATH: str = os.environ.get("SQLITE_PATH", "filestore.db")

    @classmethod
    def validate(cls) -> None:
        missing = []
        if not cls.API_ID:
            missing.append("API_ID")
        if not cls.API_HASH:
            missing.append("API_HASH")
        if not cls.BOT_TOKEN:
            missing.append("BOT_TOKEN")
        if not cls.OWNER_ID:
            missing.append("OWNER_ID")
        if not cls.DB_CHANNEL_ID:
            missing.append("DB_CHANNEL_ID")
        if missing:
            logger.critical("Missing required env vars: %s", ", ".join(missing))
            sys.exit(1)


DEFAULT_SETTINGS: Dict[str, Any] = {
    # Welcome, Info & Force-Sub
    "start_text": Script.START_TXT,
    "start_pic": "",
    "about_text": Script.ABOUT_TXT,
    "help_text": Script.HELP_TXT,
    "admin_text": Script.ADMIN_TXT,
    "force_sub_text": Script.FORCE_SUB_TXT,
    "force_sub_pic": "",
    "force_sub_channels": [],
    "fsub_auto_delete": True,

    # Auto-Delete Suite
    "auto_delete": True,
    "auto_delete_time": 600,
    "auto_delete_msg": Script.AUTO_DELETE_MSG_TXT,
    "after_delete_enabled": False,
    "after_delete_msg": Script.AFTER_DELETE_MSG_TXT,
    "verify_success_auto_delete": True,
    "verify_success_delete_time": 15,
    "settings_auto_delete": True,
    "settings_delete_time": 5,
    "temp_msg_auto_delete": True,

    # Cancel Action Control
    "cancel_msg_enabled": True,
    "cancel_msg": Script.CANCEL_MSG_TXT,

    # File Delivery, Caption, Silent Mode & Automation
    "protect_content": False,
    "use_custom_caption": False,
    "custom_caption": Script.CUSTOM_CAPTION_TXT,
    "public_mode": False,
    "user_reply_enabled": False,
    "auto_channel_button": False,
    "pro_bypass_fsub": False,
    "log_channel_id": Config.LOG_CHANNEL_ID,

    # User Controls & Maintenance Mode
    "maintenance_mode": False,
    "maintenance_msg": Script.MAINTENANCE_MSG_TXT,
    "show_btn_myplan": True,
    "show_btn_about": True,
    "show_btn_help": True,
    "show_btn_admin": True,

    # URL Shortener Controls (3 Modes: direct | per_link | verify) + Turbo Verify Pool
    "shortener_enabled": False,
    "shortener_mode": "direct",
    "shortener_domain": "",
    "shortener_api": "",
    "fast_verify_pool": True,
    "verify_expire": 43200,
    "tutorial_url": "",

    # Quality Post Template Builder
    "template_qualities": ["480p", "720p", "1080p"],
    "template_header": "🎬 <b>{title}</b>\n━━━━━━━━━━━━━━━━━━━━",
    "template_row": "📀 <b>{quality}:</b> <a href='{link}'>📥 Download Now</a>",
    "template_footer": "━━━━━━━━━━━━━━━━━━━━\n⚡ <b>Fast Direct Telegram Files!</b>",
    "template_button_mode": False,
    "auto_shorten_template": True,

    # Extra Admins
    "admins": [],
}
