"""
================================================================================
📝 CUSTOM SCRIPT & MESSAGES FILE (script.py)
================================================================================
Edit any text, emoji, font style, or button label right here!
HTML formatting supported: <b>bold</b>, <i>italic</i>, <code>copyable</code>,
<blockquote>quote</blockquote>, <a href="https://...">link</a>.

Note: Settings updated live inside Telegram (/settings) override these defaults
automatically in the database.
================================================================================
"""


class Script:
    # ------------------------------------------------------------------
    # 1. START & USER INFO PAGES (My Plan / About / Help / Admin)
    # ------------------------------------------------------------------
    START_TXT = (
        "👋 <b>Hello {mention}!</b>\n\n"
        "⚡ I am an <b>Ultra-Fast File Store Bot</b>.\n"
        "Click any shared file link to receive your files instantly!"
    )

    ABOUT_TXT = (
        "ℹ️ <b>About This Bot</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🤖 <b>Bot:</b> @{bot_username}\n"
        "⚡ <b>Version:</b> <code>v2.2 Pro</code>\n"
        "🚀 <b>Server:</b> <code>High-Speed Cloud</code>\n"
        "🌐 <b>Language:</b> <code>Tamil &amp; English</code>\n"
        "🛡️ <b>Status:</b> <code>24/7 Active &amp; Secure</code>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "<i>Fast, secure &amp; automated file delivery.</i>"
    )

    HELP_TXT = (
        "📚 <b>How to Use This Bot</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "1️⃣ Click any file or batch link shared in our channel.\n"
        "2️⃣ Join / Request any required Force-Sub channel(s).\n"
        "3️⃣ Forward your received files to <b>Saved Messages</b> before auto-delete!\n"
        "4️⃣ Tap <b>🪪 My Plan</b> to check your VIP or Verify status."
    )

    ADMIN_TXT = (
        "👨‍💻 <b>Admin &amp; Support</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Need help, broken links, or want <b>💎 VIP Pro Access</b> (No Ads / Direct Files)?\n\n"
        "📩 Contact Admin using the button below or message the bot owner."
    )

    # Optional: put your Telegram username URL (e.g. "https://t.me/YourUsername")
    ADMIN_CONTACT_URL = ""

    # ------------------------------------------------------------------
    # 2. USER START BUTTON LABELS (4 Clean Buttons Only!)
    # ------------------------------------------------------------------
    BTN_MY_PLAN = "🪪 My Plan"
    BTN_ABOUT = "ℹ️ About"
    BTN_HELP = "📚 Help"
    BTN_ADMIN = "👨‍💻 Admin"
    BTN_BACK = "⬅️ Back"
    BTN_CLOSE = "❌ Close"

    # ------------------------------------------------------------------
    # 3. FORCE-SUBSCRIBE & VERIFICATION MESSAGES
    # ------------------------------------------------------------------
    FORCE_SUB_TXT = (
        "🔒 <b>Access Restricted!</b>\n\n"
        "Join / Request our required channel(s) below to unlock your files, "
        "then click <b>🔄 Try Again</b>."
    )

    # Mode: UNLIMITED PASS VERIFY (Verify once -> unlimited files for X hours)
    VERIFY_REQ_TXT = (
        "🔐 <b>Verification Required!</b>\n\n"
        "Complete a quick 1-step verification to unlock "
        "<b>unlimited fast downloads for {expire}</b>!\n"
        "💎 <i>Tip: Upgrade to VIP Pro to skip verification forever.</i>"
    )

    # Mode: PER-LINK VERIFY (Verify for each clicked link)
    VERIFY_PER_LINK_REQ_TXT = (
        "🔐 <b>Quick Link Verification!</b>\n\n"
        "Click the button below to verify and unlock your file(s) instantly!\n"
        "💎 <i>Tip: Upgrade to VIP Pro for instant ad-free downloads.</i>"
    )

    VERIFY_SUCCESS_TXT = (
        "✅ <b>Verification Successful!</b>\n"
        "Unlimited fast access unlocked for <b>{expire}</b>."
    )

    VERIFY_PER_LINK_SUCCESS_TXT = (
        "✅ <b>Verification Successful!</b>\n"
        "⚡ Sending your file(s) now..."
    )

    # ------------------------------------------------------------------
    # 4. AUTO-DELETE, CANCEL & CUSTOM CAPTION TEMPLATES
    # ------------------------------------------------------------------
    AUTO_DELETE_TXT = (
        "⏳ <b>Important Notice:</b>\n"
        "These file(s) will be automatically deleted in <b>{time}</b>.\n"
        "📌 <i>Forward them to your Saved Messages now!</i>"
    )

    AFTER_DELETE_TXT = (
        "🗑️ <b>Files Deleted!</b>\n\n"
        "Your files were removed automatically. Click below to get them again."
    )

    CANCEL_TXT = "🚫 <b>Active action cancelled.</b>"

    CUSTOM_CAPTION_TXT = (
        "📁 <b>{filename}</b>\n"
        "💾 <b>Size:</b> <code>{filesize}</code>\n\n"
        "⚡ <i>Powered by UltraFileStoreBot</i>"
    )

    # ------------------------------------------------------------------
    # 5. QUALITY POST TEMPLATE BUILDER DEFAULTS (/post)
    # ------------------------------------------------------------------
    TEMPLATE_HEADER_TXT = "🎬 <b>{title}</b>\n━━━━━━━━━━━━━━━━━━━━"
    TEMPLATE_ROW_TXT = "📀 <b>{quality}:</b> <a href='{link}'>📥 Click Here to Download</a>"
    TEMPLATE_FOOTER_TXT = "━━━━━━━━━━━━━━━━━━━━\n⚡ <b>Fast Direct Telegram Files!</b>"

    # ------------------------------------------------------------------
    # 6. USER SILENT-MODE OPTIONAL REPLY (Only used if User Replies = ON)
    # ------------------------------------------------------------------
    USER_DEFAULT_REPLY_TXT = (
        "👋 Send me a valid file link to download files!\n"
        "<i>(Direct file upload is currently Admins-only.)</i>"
    )

    # ------------------------------------------------------------------
    # 7. LOG CHANNEL MESSAGES (Simple 1-Line Startup Message!)
    # ------------------------------------------------------------------
    BOT_STARTED_LOG_TXT = "✅ <b>Bot Started Successfully!</b>"

    NEW_USER_LOG_TXT = (
        "🆕 <b>New User Started Bot</b>\n"
        "👤 <b>Name:</b> {mention}\n"
        "🆔 <b>ID:</b> <code>{user_id}</code>\n"
        "🔗 <b>Username:</b> {username}"
    )
