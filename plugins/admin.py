"""
Admin Utilities: /stats and /broadcast
"""

import asyncio
import time

from pyrogram import Client, filters
from pyrogram.errors import FloodWait, InputUserDeactivated, UserIsBlocked
from pyrogram.types import Message

from database import db
from utils import format_duration, is_admin, runtime


@Client.on_message(filters.command("stats") & filters.private)
async def cmd_stats(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    stats = await db.get_stats()
    uptime = format_duration(int(time.time() - runtime.start_time))
    await msg.reply_text(
        "📊 <b>Bot Live Statistics</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 <b>Total Users:</b> <code>{stats['users']}</code>\n"
        f"🔗 <b>Stored Links:</b> <code>{stats['links']}</code>\n"
        f"📥 <b>Total Deliveries:</b> <code>{stats['downloads']}</code>\n"
        f"⏱️ <b>Uptime:</b> <code>{uptime}</code>\n"
        f"🗄️ <b>Database:</b> <code>{'MongoDB' if db.use_mongo else 'SQLite'}</code>"
    )


@Client.on_message(filters.command("broadcast") & filters.private)
async def cmd_broadcast(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    if not msg.reply_to_message:
        await msg.reply_text("📢 Reply to any message with <code>/broadcast</code>.")
        return

    user_ids = await db.get_all_user_ids()
    total = len(user_ids)
    status = await msg.reply_text(f"🚀 <b>Broadcasting to {total} users...</b>")

    sent = blocked = deleted = failed = 0
    t_start = time.time()

    for idx, uid in enumerate(user_ids, start=1):
        try:
            await msg.reply_to_message.copy(chat_id=uid)
            sent += 1
        except FloodWait as fw:
            await asyncio.sleep(fw.value + 1)
            try:
                await msg.reply_to_message.copy(chat_id=uid)
                sent += 1
            except Exception:
                failed += 1
        except UserIsBlocked:
            blocked += 1
            await db.remove_user(uid)
        except InputUserDeactivated:
            deleted += 1
            await db.remove_user(uid)
        except Exception:
            failed += 1

        if idx % 25 == 0 or idx == total:
            try:
                await status.edit_text(
                    f"📢 <b>Progress:</b> <code>{idx}/{total}</code>\n"
                    f"✅ Sent: <code>{sent}</code> | 🚫 Blocked: <code>{blocked}</code>\n"
                    f"💀 Deleted: <code>{deleted}</code> | ⚠️ Failed: <code>{failed}</code>"
                )
            except Exception:
                pass
            await asyncio.sleep(0.5)

    elapsed = format_duration(int(time.time() - t_start))
    await status.edit_text(
        f"✅ <b>Broadcast Finished in {elapsed}!</b>\n"
        f"👥 Total: <code>{total}</code> | ✅ Sent: <code>{sent}</code>\n"
        f"🚫 Blocked: <code>{blocked}</code> | 💀 Deleted: <code>{deleted}</code> | ⚠️ Failed: <code>{failed}</code>"
    )
