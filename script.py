# UltraFileStoreBot v2.3 Pro — Customizable Text & Button Script
# HTML tags supported: <b>, <i>, <blockquote>, <code>


class Script:
    START_TXT = (
        "👋 <b>Hello {mention}!</b>\n\n"
        "<blockquote><i>Welcome to our fast File Store Bot. "
        "Open any shared link to receive your files instantly.</i></blockquote>"
    )

    ABOUT_TXT = (
        "ℹ️ <b>About This Bot</b>\n\n"
        "<blockquote>"
        "🤖 <b>Bot:</b> @{bot_username}\n"
        "⚡ <b>Version:</b> <code>v2.3 Pro</code>\n"
        "💻 <b>Language:</b> <code>Python 3</code>\n"
        "🛡️ <b>Status:</b> <code>Online 24x7</code>"
        "</blockquote>"
    )

    HELP_TXT = (
        "📚 <b>How to Use</b>\n\n"
        "<blockquote>"
        "1️⃣ Open any shared file or batch link.\n"
        "2️⃣ Join the required channel(s) if prompted.\n"
        "3️⃣ Forward your files to <b>Saved Messages</b> before auto-delete."
        "</blockquote>"
    )

    ADMIN_TXT = (
        "👨‍💻 <b>Admin &amp; Support</b>\n\n"
        "<blockquote><i>Need help, VIP access, or facing an issue? "
        "Reach out to the bot admin directly.</i></blockquote>"
    )

    FORCE_SUB_TXT = (
        "🔒 <b>Join Required</b>\n\n"
        "<blockquote><i>Join or request access to the channel(s) below, "
        "then tap <b>🔄 Try Again</b> to get your files.</i></blockquote>"
    )

    AUTO_DELETE_MSG_TXT = (
        "⏳ <b>Auto-Delete Notice</b>\n"
        "<blockquote><i>These files will be deleted in <b>{time}</b>. "
        "Forward them to your Saved Messages now.</i></blockquote>"
    )

    AFTER_DELETE_MSG_TXT = (
        "🗑️ <b>Files Removed</b>\n"
        "<blockquote><i>Your files were auto-deleted. Tap below to get them again.</i></blockquote>"
    )

    CUSTOM_CAPTION_TXT = (
        "📁 <b>{filename}</b>\n"
        "💾 <i>Size:</i> <code>{filesize}</code>"
    )

    CANCEL_MSG_TXT = "🚫 <i>Action cancelled.</i>"

    MAINTENANCE_MSG_TXT = (
        "🔧 <b>Under Maintenance</b>\n"
        "<blockquote><i>The bot is currently being updated. Please try again shortly.</i></blockquote>"
    )

    VERIFY_REQ_TXT = (
        "🔐 <b>Verification Required</b>\n\n"
        "<blockquote><i>Complete a quick verification to unlock unlimited fast downloads "
        "for <b>{expire}</b>.</i></blockquote>"
    )

    VERIFY_PER_LINK_REQ_TXT = (
        "🔐 <b>Quick Verification</b>\n\n"
        "<blockquote><i>Tap below to verify and unlock your files instantly.</i></blockquote>"
    )

    VERIFY_SUCCESS_TXT = (
        "✅ <b>Verified</b>\n"
        "<blockquote><i>Unlimited fast access unlocked for <b>{expire}</b>.</i></blockquote>"
    )

    VERIFY_PER_LINK_SUCCESS_TXT = "✅ <b>Verified!</b> <i>Sending your files now...</i>"

    BOT_STARTED_LOG_TXT = "✅ <b>Bot Started Successfully</b>"

    NEW_USER_LOG_TXT = (
        "🆕 <b>New User Joined</b>\n"
        "<blockquote>"
        "👤 {mention} (<code>{user_id}</code>)\n"
        "🔖 Username: {username}"
        "</blockquote>"
    )

    BTN_MY_PLAN = "🪪 My Plan"
    BTN_ABOUT = "ℹ️ About"
    BTN_HELP = "📚 Help"
    BTN_ADMIN = "👨‍💻 Admin"
    BTN_BACK = "⬅️ Back"
    BTN_CLOSE = "❌ Close"
