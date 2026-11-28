"""
Admin Utilities: /stats, /broadcast, /pbroadcast (Pin), /ban, /unban, /banlist
"""

import asyncio
import time

from pyrogram import Client, filters
from pyrogram.errors import FloodWait, InputUserDeactivated, UserIsBlocked
from pyrogram.types import Message

from config import Config
from helper.database import db
from helper.utils import format_duration, is_admin, runtime, send_log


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
        f"💎 <b>Active VIP Pro:</b> <code>{stats['pro']}</code>\n"
        f"🚫 <b>Banned Users:</b> <code>{stats['banned']}</code>\n"
        f"🔗 <b>Stored Links:</b> <code>{stats['links']}</code>\n"
        f"📥 <b>Total Deliveries:</b> <code>{stats['downloads']}</code>\n"
        f"⏱️ <b>Uptime:</b> <code>{uptime}</code>\n"
        f"🗄️ <b>Database:</b> <code>{'MongoDB' if db.use_mongo else 'SQLite'}</code>"
    )


@Client.on_message(filters.command(["broadcast", "pbroadcast"]) & filters.private)
async def cmd_broadcast(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    if not msg.reply_to_message:
        await msg.reply_text(
            "📢 Reply to any message with <code>/broadcast</code> (normal) "
            "or <code>/pbroadcast</code> (send & pin)."
        )
        return

    pin_msg = msg.command[0].lower() == "pbroadcast"
    user_ids = await db.get_all_user_ids()
    total = len(user_ids)
    status = await msg.reply_text(
        f"🚀 <b>{'Pin ' if pin_msg else ''}Broadcasting to {total} users...</b>"
    )

    sent = blocked = deleted = failed = 0
    t_start = time.time()

    for idx, uid in enumerate(user_ids, start=1):
        try:
            copied = await msg.reply_to_message.copy(chat_id=uid)
            if pin_msg:
                try:
                    await copied.pin(both_sides=True, disable_notification=False)
                except Exception:
                    pass
            sent += 1
        except FloodWait as fw:
            await asyncio.sleep(fw.value + 1)
            try:
                copied = await msg.reply_to_message.copy(chat_id=uid)
                if pin_msg:
                    try:
                        await copied.pin(both_sides=True)
                    except Exception:
                        pass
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
    summary = (
        f"✅ <b>Broadcast Finished in {elapsed}!</b>\n"
        f"👥 Total: <code>{total}</code> | ✅ Sent: <code>{sent}</code>\n"
        f"🚫 Blocked: <code>{blocked}</code> | 💀 Deleted: <code>{deleted}</code> | ⚠️ Failed: <code>{failed}</code>"
    )
    await status.edit_text(summary)
    await send_log(client, summary)


@Client.on_message(filters.command(["ban", "unban"]) & filters.private)
async def cmd_ban_unban(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    action = msg.command[0].lower()
    parts = msg.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        await msg.reply_text(f"Usage: <code>/{action} &lt;user_id&gt;</code>")
        return

    target_id = int(parts[1])
    if target_id == Config.OWNER_ID or is_admin(target_id):
        await msg.reply_text("❌ Cannot ban an Admin or Owner!")
        return

    if action == "ban":
        await db.set_ban(target_id, True)
        txt = f"🚫 Banned user <code>{target_id}</code> (By <code>{msg.from_user.id}</code>)."
    else:
        await db.set_ban(target_id, False)
        txt = f"✅ Unbanned user <code>{target_id}</code> (By <code>{msg.from_user.id}</code>)."

    await msg.reply_text(txt)
    await send_log(client, txt)


@Client.on_message(filters.command("banlist") & filters.private)
async def cmd_banlist(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    banned = await db.get_banned_users()
    if not banned:
        await msg.reply_text("✅ <b>No banned users.</b>")
        return
    lines = [f"🚫 <b>Banned Users ({len(banned)}):</b>"] + [f"• <code>{uid}</code>" for uid in banned[:50]]
    await msg.reply_text("\n".join(lines))
