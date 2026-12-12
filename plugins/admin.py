# Admin Utilities: /stats, /broadcast, /pbroadcast (Pin), /ban, /unban, /banlist

import asyncio
import os
import time
from pathlib import Path

from pyrogram import Client, filters
from pyrogram.errors import FloodWait, InputUserDeactivated, UserIsBlocked
from pyrogram.types import Message

from helper.database import db
from helper.utils import (
    format_bytes,
    format_duration,
    is_admin,
    reply_input_error,
    reply_temp,
    runtime,
    schedule_confirmation_cleanup,
    send_log,
)


def _size(value):
    if value is None:
        return "N/A"
    return format_bytes(value) if value else "0 B"


async def _storage_line() -> str:
    if not db.use_mongo:
        return "🗄 <b>Database:</b> SQLite"
    try:
        info = await asyncio.wait_for(db.mongo_db.command("dbStats"), timeout=3)
    except Exception:
        return "🗄 <b>MongoDB:</b> Storage unavailable"
    used = info.get("totalSize")
    if used is None and "storageSize" in info:
        used = info["storageSize"] + info.get("indexSize", 0)
    available = None
    label = "available"
    # Atlas may omit disk metrics. Only treat a configured DB limit as a quota.
    limit = os.getenv("MONGO_STORAGE_LIMIT_MB", "").strip()
    if limit.isdecimal() and int(limit) > 0 and used is not None:
        available = max(0, int(limit) * 1024**2 - used)
    elif info.get("fsTotalSize") and info.get("fsUsedSize") is not None:
        available = max(0, info["fsTotalSize"] - info["fsUsedSize"])
        label = "disk free"
    return f"🗄 <b>MongoDB:</b> {_size(used)} used · {_size(available)} {label}"


async def _resource_line() -> str:
    # Prefer the service's cgroup limits over the underlying machine's totals.
    root = Path("/sys/fs/cgroup")
    try:
        memory = int((root / "memory.current").read_text())
        quota, period = (root / "cpu.max").read_text().split()
        cores = int(quota) / int(period) if quota != "max" else 1
        def cpu_seconds():
            stats = dict(line.split() for line in (root / "cpu.stat").read_text().splitlines())
            return int(stats["usage_usec"]) / 1_000_000
        before = cpu_seconds()
        label = "Render" if os.getenv("RENDER") else "Service"
    except (OSError, ValueError, KeyError, ZeroDivisionError):
        label = "Bot"
        cores = 1
        cpu_seconds = time.process_time
        before = cpu_seconds()
        try:
            memory = int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
        except (OSError, IndexError, ValueError, AttributeError):
            memory = None
    start = time.monotonic()
    await asyncio.sleep(0.25)
    try:
        percent = (cpu_seconds() - before) * 100 / ((time.monotonic() - start) * cores)
        cpu = f"{percent:.1f}%"
    except (OSError, ValueError, KeyError, ZeroDivisionError):
        cpu = "N/A"
    return f"🖥 <b>{label} RAM:</b> {_size(memory)} · <b>CPU:</b> {cpu}"


async def render_stats() -> str:
    s, storage, resources = await asyncio.gather(db.get_stats(), _storage_line(), _resource_line())
    uptime = format_duration(int(time.time() - runtime.bot_start_time))
    return (
        "📊 <b>Live Statistics</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"📁 <b>Total Files:</b> {s['files']:,} · <b>Total Users:</b> {s['users']:,}\n"
        f"💎 <b>VIP Pro:</b> {s['pro']:,} · <b>Banned:</b> {s['banned']:,}\n"
        f"🔗 <b>Links:</b> {s['links']:,} · <b>Deliveries:</b> {s['downloads']:,}\n\n"
        f"{storage}\n{resources}\n"
        f"⏱️ <b>Bot Uptime:</b> {uptime}"
    )


@Client.on_message(filters.command("stats") & filters.private)
async def cmd_stats(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    await msg.reply_text(await render_stats())


@Client.on_message(filters.command(["broadcast", "pbroadcast"]) & filters.private)
async def cmd_broadcast(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    if not msg.reply_to_message:
        await reply_input_error(
            client,
            msg,
            "📢 Reply to any message with <code>/broadcast</code> (or <code>/pbroadcast</code> to auto-pin).",
        )
        return

    pin_msg = msg.command[0].lower() == "pbroadcast"
    user_ids = await db.get_all_user_ids()
    total = len(user_ids)
    status = await msg.reply_text(
        f"🚀 <b>{'Pin ' if pin_msg else ''}Broadcasting to {total} users...</b>"
    )

    sent = blocked = deleted = failed = 0
    t0 = time.time()

    for idx, uid in enumerate(user_ids, start=1):
        try:
            m = await msg.reply_to_message.copy(chat_id=uid)
            if pin_msg:
                try:
                    await m.pin(both_sides=True, disable_notification=True)
                except Exception:
                    pass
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

    elapsed = format_duration(int(time.time() - t0))
    await status.edit_text(
        f"✅ <b>Broadcast Completed in {elapsed}!</b>\n"
        f"👥 Total: <code>{total}</code> | ✅ Delivered: <code>{sent}</code>\n"
        f"🚫 Blocked: <code>{blocked}</code> | 💀 Deleted: <code>{deleted}</code> | ⚠️ Failed: <code>{failed}</code>"
    )


@Client.on_message(filters.command("ban") & filters.private)
async def cmd_ban(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    parts = (msg.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await reply_input_error(client, msg, "Usage: <code>/ban &lt;user_id&gt;</code>")
        return
    uid = int(parts[1])
    if is_admin(uid):
        await reply_input_error(client, msg, "❌ Cannot ban an admin!")
        return
    await db.set_ban(uid, True)
    confirmation = await msg.reply_text(f"🚫 User <code>{uid}</code> has been banned.")
    schedule_confirmation_cleanup(client, confirmation)
    await send_log(client, f"🚫 <b>User Banned:</b> <code>{uid}</code>")


@Client.on_message(filters.command("unban") & filters.private)
async def cmd_unban(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    parts = (msg.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await reply_input_error(client, msg, "Usage: <code>/unban &lt;user_id&gt;</code>")
        return
    uid = int(parts[1])
    await db.set_ban(uid, False)
    confirmation = await msg.reply_text(f"✅ User <code>{uid}</code> has been unbanned.")
    schedule_confirmation_cleanup(client, confirmation)
    await send_log(client, f"✅ <b>User Unbanned:</b> <code>{uid}</code>")


@Client.on_message(filters.command("banlist") & filters.private)
async def cmd_banlist(client: Client, msg: Message) -> None:
    if not is_admin(msg.from_user.id):
        return
    banned = await db.get_banned_users()
    if not banned:
        await reply_temp(client, msg, "ℹ️ No banned users.")
        return
    lines = ["🚫 <b>Banned Users:</b>"] + [f"• <code>{u}</code>" for u in banned[:50]]
    await msg.reply_text("\n".join(lines))
