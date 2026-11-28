"""
VIP / Premium User Management System.
Commands:
  • /addpro <user_id> <duration>  (e.g., /addpro 123456 30d, 12h, 1w, 1mo, lifetime)
  • /delpro <user_id>
  • /prolist
  • /myplan  (Users can check their own VIP & verification status)
"""

import time

from pyrogram import Client, filters
from pyrogram.types import Message

from helper.database import db
from helper.utils import format_duration, is_admin, parse_duration


@Client.on_message(filters.command("addpro") & filters.private)
async def cmd_addpro(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return

    parts = msg.text.split()
    if len(parts) < 3:
        await msg.reply_text(
            "💎 <b>Usage:</b> <code>/addpro &lt;user_id&gt; &lt;duration&gt;</code>\n\n"
            "<b>Examples:</b>\n"
            "• <code>/addpro 123456789 7d</code> (7 days)\n"
            "• <code>/addpro 123456789 1mo</code> (30 days)\n"
            "• <code>/addpro 123456789 12h</code> (12 hours)\n"
            "• <code>/addpro 123456789 lifetime</code>"
        )
        return

    try:
        target_id = int(parts[1])
    except ValueError:
        await msg.reply_text("❌ Invalid User ID. Must be numeric.")
        return

    seconds = parse_duration(parts[2])
    if not seconds:
        await msg.reply_text("❌ Invalid duration! Use <code>30m</code>, <code>12h</code>, <code>7d</code>, <code>1mo</code>, <code>1y</code>, or <code>lifetime</code>.")
        return

    await db.set_pro_user(target_id, seconds)
    dur_label = "Lifetime ♾️" if parts[2].lower() in ("lifetime", "permanent", "perm", "forever") else format_duration(seconds)

    await msg.reply_text(
        f"💎 <b>VIP Pro Activated!</b>\n"
        f"👤 <b>User:</b> <code>{target_id}</code>\n"
        f"⏳ <b>Duration:</b> <code>{dur_label}</code>"
    )
    try:
        await client.send_message(
            target_id,
            f"🎉 <b>Congratulations! You are now a VIP Pro User!</b>\n\n"
            f"⏳ <b>Plan Validity:</b> <code>{dur_label}</code>\n"
            f"⚡ Enjoy ad-free, instant direct file downloads!",
        )
    except Exception:
        pass


@Client.on_message(filters.command("delpro") & filters.private)
async def cmd_delpro(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    parts = msg.text.split()
    if len(parts) < 2 or not parts[1].lstrip("-").isdigit():
        await msg.reply_text("💎 <b>Usage:</b> <code>/delpro &lt;user_id&gt;</code>")
        return
    target_id = int(parts[1])
    await db.set_pro_user(target_id, 0)
    await msg.reply_text(f"✅ Removed VIP Pro access for <code>{target_id}</code>.")


@Client.on_message(filters.command("prolist") & filters.private)
async def cmd_prolist(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    pros = await db.get_pro_users()
    if not pros:
        await msg.reply_text("💎 <b>No active VIP Pro users right now.</b>")
        return

    now = time.time()
    lines = [f"💎 <b>Active VIP Pro Users ({len(pros)}):</b>", "━━━━━━━━━━━━━━━━━━━━"]
    for idx, doc in enumerate(pros[:50], start=1):
        rem = int(doc["pro_until"] - now)
        rem_txt = "Lifetime ♾️" if rem > 86400 * 365 * 10 else format_duration(rem)
        lines.append(f"{idx}. <code>{doc['user_id']}</code> — ⏳ {rem_txt}")

    await msg.reply_text("\n".join(lines))


@Client.on_message(filters.command("myplan") & filters.private)
async def cmd_myplan(client: Client, msg: Message) -> None:
    user_id = msg.from_user.id
    doc = await db.get_user(user_id)
    now = time.time()

    pro_until = float(doc.get("pro_until", 0))
    ver_until = float(doc.get("verified_until", 0))

    if is_admin(user_id):
        plan_status = "👑 <b>Bot Admin (Unlimited Access)</b>"
    elif pro_until > now:
        rem = int(pro_until - now)
        rem_txt = "Lifetime ♾️" if rem > 86400 * 365 * 10 else format_duration(rem)
        plan_status = f"💎 <b>VIP Pro Active</b> (Remaining: <code>{rem_txt}</code>)"
    else:
        plan_status = "🆓 <b>Free Plan</b>"

    ver_status = (
        f"✅ Verified (Remaining: <code>{format_duration(int(ver_until - now))}</code>)"
        if ver_until > now
        else "❌ Not Verified"
    )

    await msg.reply_text(
        f"🪪 <b>Your Account Plan</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>User ID:</b> <code>{user_id}</code>\n"
        f"📦 <b>Plan:</b> {plan_status}\n"
        f"🔓 <b>Verify Pass:</b> {ver_status}"
    )
