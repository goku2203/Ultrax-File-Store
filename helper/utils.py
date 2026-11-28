"""
Core Utilities: Runtime State, Log Channel Sender, Photo-Aware safe_edit,
Universal Auto-Delete, Force-Sub & Verify Prompt Cleanup, Shortener & 1-Tap Copy Cards.
"""

import asyncio
import base64
import html
import inspect
import json
import logging
import re
import secrets
import time
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

import aiohttp
from pyrogram import Client, enums
from pyrogram.errors import (
    ChannelInvalid,
    ChannelPrivate,
    ChatAdminRequired,
    FloodWait,
    MessageDeleteForbidden,
    MessageIdInvalid,
    MessageNotModified,
    PeerIdInvalid,
    UserNotParticipant,
)
from pyrogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from config import Config
from helper.database import db

logger = logging.getLogger("FileStoreBot.Utils")


class Runtime:
    bot_username: str = ""
    start_time: float = time.time()
    http_session: Optional[aiohttp.ClientSession] = None


runtime = Runtime()

# Fast In-Memory Caches, State Machine & Auto-Delete Trackers
SHORTLINK_CACHE: OrderedDict[str, str] = OrderedDict()
MAX_SHORTLINK_CACHE = 1000
INVITE_LINK_CACHE: Dict[Tuple[int, bool], Tuple[str, float]] = {}
USER_STATES: Dict[int, Dict[str, Any]] = {}
USER_LOCKS: Dict[int, asyncio.Lock] = {}
# Tracks Force-Sub & Verify prompt/success messages per user for instant auto-delete!
FSUB_PROMPT_MSGS: Dict[int, List[Tuple[int, int]]] = {}
VERIFY_PROMPT_MSGS: Dict[int, List[Tuple[int, int]]] = {}
VERIFY_SUCCESS_MSGS: Dict[int, List[Tuple[int, int]]] = {}


def get_user_lock(user_id: int) -> asyncio.Lock:
    if user_id not in USER_LOCKS:
        USER_LOCKS[user_id] = asyncio.Lock()
    return USER_LOCKS[user_id]


def is_admin(user_id: int) -> bool:
    if user_id == Config.OWNER_ID:
        return True
    return user_id in db.get_settings().get("admins", [])


def can_upload(user_id: int) -> bool:
    return is_admin(user_id) or bool(db.get_settings().get("public_mode", False))


def user_replies_allowed(user_id: int) -> bool:
    """Admins always get replies; normal users only if enabled in /settings."""
    return is_admin(user_id) or bool(db.get_settings().get("user_reply_enabled", False))


def get_log_channel_id() -> int:
    cid = db.get_settings().get("log_channel_id") or Config.LOG_CHANNEL_ID
    try:
        return int(cid)
    except Exception:
        return 0


async def send_log(client: Client, text: str) -> bool:
    """Sends an HTML log notification to LOG_CHANNEL_ID if configured."""
    log_cid = get_log_channel_id()
    if not log_cid:
        return False
    try:
        await client.send_message(
            chat_id=log_cid,
            text=text,
            parse_mode=enums.ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return True
    except Exception as exc:
        logger.warning("Failed sending log to %s: %s", log_cid, exc)
        return False


async def safe_delete_msg(msg: Optional[Message]) -> None:
    if not msg:
        return
    try:
        await msg.delete()
    except Exception:
        pass


async def delete_message_ids(client: Client, chat_id: int, msg_ids: List[int]) -> None:
    clean_ids = [mid for mid in msg_ids if mid]
    for i in range(0, len(clean_ids), 100):
        chunk = clean_ids[i : i + 100]
        try:
            await client.delete_messages(chat_id, chunk)
        except (MessageDeleteForbidden, MessageIdInvalid):
            pass
        except FloodWait as fw:
            await asyncio.sleep(fw.value + 1)
            try:
                await client.delete_messages(chat_id, chunk)
            except Exception:
                pass
        except Exception:
            pass


def schedule_delete_msgs(
    client: Client, chat_id: int, msg_ids: List[int], delay: int = 5
) -> None:
    """Schedules fire-and-forget auto-deletion of any list of message IDs."""
    async def _worker():
        try:
            await asyncio.sleep(max(1, int(delay)))
            await delete_message_ids(client, chat_id, msg_ids)
        except Exception:
            pass

    asyncio.create_task(_worker())


async def reply_temp(
    client: Client,
    msg: Message,
    text: str,
    delay: Optional[int] = None,
    delete_user_msg: bool = False,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
) -> Message:
    """Sends a temporary status/confirmation reply and auto-deletes it cleanly."""
    s = db.get_settings()
    sent = await msg.reply_text(
        text, reply_markup=reply_markup, disable_web_page_preview=True
    )
    if delete_user_msg:
        await safe_delete_msg(msg)
    if s.get("temp_msg_auto_delete", True) or delay is not None:
        sec = delay if delay is not None else int(s.get("settings_delete_time", 5))
        schedule_delete_msgs(client, sent.chat.id, [sent.id], sec)
    return sent


async def clear_tracked_prompts(
    client: Client, store: Dict[int, List[Tuple[int, int]]], user_id: int
) -> None:
    entries = store.pop(user_id, [])
    for chat_id, mid in entries:
        await delete_message_ids(client, chat_id, [mid])


def normalize_fsub_channels(raw_list: List[Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen = set()
    for item in raw_list or []:
        if isinstance(item, int):
            cid, req = item, False
        elif isinstance(item, dict) and "id" in item:
            cid, req = int(item["id"]), bool(item.get("request", False))
        else:
            continue
        if cid not in seen:
            seen.add(cid)
            out.append({"id": cid, "request": req})
    return out


def encode_b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


def decode_b64(encoded: str) -> str:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding).decode("utf-8")


def format_bytes(size: Optional[int]) -> str:
    if not size:
        return "Unknown"
    n = 0
    labels = {0: "B", 1: "KB", 2: "MB", 3: "GB", 4: "TB"}
    value = float(size)
    while value >= 1024 and n < 4:
        value /= 1024
        n += 1
    return f"{value:.2f} {labels[n]}"


def format_duration(seconds: int) -> str:
    seconds = max(0, int(seconds))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if secs or not parts:
        parts.append(f"{secs}s")
    return " ".join(parts)


def parse_duration(raw: str) -> Optional[int]:
    s = raw.strip().lower()
    if s in ("lifetime", "permanent", "perm", "forever"):
        return 86400 * 365 * 50
    m = re.fullmatch(r"(d+)(s|m|min|h|hr|d|w|mo|y)", s)
    if not m:
        return None
    val = int(m.group(1))
    unit = m.group(2)
    multipliers = {
        "s": 1,
        "m": 60,
        "min": 60,
        "h": 3600,
        "hr": 3600,
        "d": 86400,
        "w": 86400 * 7,
        "mo": 86400 * 30,
        "y": 86400 * 365,
    }
    return val * multipliers[unit]


def get_media_info(msg: Message) -> Tuple[str, str]:
    media = (
        msg.document
        or msg.video
        or msg.audio
        or msg.animation
        or msg.voice
        or msg.video_note
    )
    if media:
        fname = getattr(media, "file_name", None) or f"Media_{msg.id}"
        fsize = format_bytes(getattr(media, "file_size", 0))
        return html.escape(fname), fsize
    if msg.photo:
        return f"Photo_{msg.id}.jpg", format_bytes(msg.photo.file_size)
    return f"Message_{msg.id}", "N/A"


def build_caption(msg: Message, settings: Dict[str, Any]) -> Optional[str]:
    original = msg.caption.html if msg.caption else ""
    if not settings.get("use_custom_caption"):
        return original or None
    tpl = settings.get("custom_caption", "")
    if not tpl:
        return original or None
    filename, filesize = get_media_info(msg)
    try:
        return tpl.format(filename=filename, filesize=filesize, caption=original)
    except Exception:
        return original or None


async def safe_edit_message(
    client: Client,
    chat_id: int,
    message_id: int,
    is_media: bool,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    disable_web_page_preview: bool = True,
) -> bool:
    """Edits either caption (if message has photo/media) or text cleanly."""
    try:
        if is_media:
            await client.edit_message_caption(
                chat_id=chat_id,
                message_id=message_id,
                caption=text[:1024],
                reply_markup=reply_markup,
                parse_mode=enums.ParseMode.HTML,
            )
        else:
            await client.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                reply_markup=reply_markup,
                parse_mode=enums.ParseMode.HTML,
                disable_web_page_preview=disable_web_page_preview,
            )
        return True
    except MessageNotModified:
        return True
    except Exception as exc:
        logger.debug("safe_edit_message error: %s", exc)
        return False


async def safe_edit(
    cb: CallbackQuery,
    text: str,
    reply_markup: Optional[InlineKeyboardMarkup] = None,
    disable_web_page_preview: bool = True,
) -> None:
    """Photo-aware safe_edit: seamlessly edits /start photo captions AND text panels!"""
    is_media = bool(cb.message and cb.message.media)
    try:
        if is_media:
            await cb.message.edit_caption(
                caption=text[:1024],
                reply_markup=reply_markup,
                parse_mode=enums.ParseMode.HTML,
            )
        else:
            await cb.message.edit_text(
                text=text,
                reply_markup=reply_markup,
                parse_mode=enums.ParseMode.HTML,
                disable_web_page_preview=disable_web_page_preview,
            )
    except MessageNotModified:
        pass
    except Exception as exc:
        logger.debug("safe_edit fallback (%s)", exc)
        try:
            await cb.message.reply_text(
                text=text,
                reply_markup=reply_markup,
                parse_mode=enums.ParseMode.HTML,
                disable_web_page_preview=disable_web_page_preview,
            )
        except Exception:
            pass


async def shorten_url(long_url: str, force: bool = False) -> Tuple[str, bool]:
    settings = db.get_settings()
    if not force and not settings.get("shortener_enabled"):
        return long_url, False

    domain = (
        settings.get("shortener_domain", "")
        .strip()
        .replace("https://", "")
        .replace("http://", "")
        .rstrip("/")
    )
    api_key = settings.get("shortener_api", "").strip()
    if not domain or not api_key:
        return long_url, False

    cache_key = f"{domain}:{long_url}"
    if cache_key in SHORTLINK_CACHE:
        SHORTLINK_CACHE.move_to_end(cache_key)
        return SHORTLINK_CACHE[cache_key], True

    endpoint = f"https://{domain}/api?api={quote(api_key)}&url={quote(long_url)}"
    try:
        assert runtime.http_session is not None
        async with runtime.http_session.get(
            endpoint, timeout=aiohttp.ClientTimeout(total=10)
        ) as resp:
            if resp.status == 200:
                body = await resp.text()
                try:
                    data = json.loads(body)
                    short = (
                        data.get("shortenedUrl")
                        or data.get("short_url")
                        or data.get("shortlink")
                        or data.get("url")
                    )
                except json.JSONDecodeError:
                    short = body.strip() if body.strip().startswith("http") else None

                if short and str(short).startswith("http"):
                    SHORTLINK_CACHE[cache_key] = short
                    if len(SHORTLINK_CACHE) > MAX_SHORTLINK_CACHE:
                        SHORTLINK_CACHE.popitem(last=False)
                    return short, True
    except Exception as exc:
        logger.warning("Shortener error (%s): %s", domain, exc)

    return long_url, False


async def generate_bot_link(
    payload: str, allow_direct_shorten: bool = True
) -> Tuple[str, str, bool]:
    raw_link = f"https://t.me/{runtime.bot_username}?start={payload}"
    settings = db.get_settings()
    if (
        allow_direct_shorten
        and settings.get("shortener_enabled")
        and settings.get("shortener_mode") == "direct"
    ):
        short_url, ok = await shorten_url(raw_link)
        return short_url, raw_link, ok
    return raw_link, raw_link, False


async def store_message_in_db_channel(client: Client, msg: Message) -> int:
    while True:
        try:
            copied = await msg.copy(chat_id=Config.DB_CHANNEL_ID)
            return copied.id
        except FloodWait as fw:
            await asyncio.sleep(fw.value + 1)


async def create_single_link(
    client: Client, msg: Message, creator_id: int
) -> Tuple[str, str, str, bool]:
    db_msg_id = await store_message_in_db_channel(client, msg)
    payload = f"get_{encode_b64(str(db_msg_id))}"
    await db.save_link(payload, "single", [db_msg_id], creator_id)
    primary, raw, shortened = await generate_bot_link(payload)
    return payload, primary, raw, shortened


async def create_batch_link(
    msg_ids: List[int],
    creator_id: int,
    is_range: bool = False,
    link_type: Optional[str] = None,
) -> Tuple[str, str, str, bool]:
    code = f"bat_{secrets.token_urlsafe(7).replace('-', '').replace('_', '')[:10]}"
    resolved_type = link_type or ("batch_range" if is_range else "batch_list")
    await db.save_link(code, resolved_type, msg_ids, creator_id)
    primary, raw, shortened = await generate_bot_link(code)
    return code, primary, raw, shortened


def make_copy_button(label: str, text_to_copy: str) -> Optional[InlineKeyboardButton]:
    try:
        from pyrogram import types as pyro_types

        params = inspect.signature(InlineKeyboardButton.__init__).parameters
        if "copy_text" not in params:
            return None
        copy_cls = getattr(pyro_types, "CopyTextButton", None)
        if copy_cls is not None:
            return InlineKeyboardButton(label, copy_text=copy_cls(text=text_to_copy))
        return InlineKeyboardButton(label, copy_text=text_to_copy)
    except Exception:
        return None


async def send_link_card(
    msg: Message,
    primary_url: str,
    raw_url: str,
    shortened: bool,
    label: str = "Single File",
    count: int = 1,
) -> None:
    count_txt = f" ({count} files)" if count > 1 else ""
    lines = [f"✅ <b>{label} Link Ready{count_txt}!</b>", "━━━━━━━━━━━━━━━━━━━━"]
    if shortened:
        lines.append(f"🔗 <b>Shortened Link (Tap to Copy):</b>\n<code>{primary_url}</code>")
        lines.append(f"📎 <b>Direct Link (Tap to Copy):</b>\n<code>{raw_url}</code>")
    else:
        lines.append(f"🔗 <b>Shareable Link (Tap to Copy):</b>\n<code>{primary_url}</code>")

    action_row = [
        InlineKeyboardButton("🚀 Open Link", url=primary_url),
        InlineKeyboardButton("📤 Share", url=f"https://t.me/share/url?url={quote(primary_url)}"),
    ]
    copy_row = []
    primary_copy = make_copy_button(
        "📋 Copy Short Link" if shortened else "📋 Copy Link", primary_url
    )
    if primary_copy:
        copy_row.append(primary_copy)
    if shortened:
        raw_copy = make_copy_button("📋 Copy Direct Link", raw_url)
        if raw_copy:
            copy_row.append(raw_copy)

    rows = ([copy_row] if copy_row else []) + [action_row]
    text_body = "\n\n".join(lines)

    try:
        await msg.reply_text(
            text_body, reply_markup=InlineKeyboardMarkup(rows), disable_web_page_preview=True
        )
    except Exception:
        await msg.reply_text(
            text_body, reply_markup=InlineKeyboardMarkup([action_row]), disable_web_page_preview=True
        )


async def check_force_sub(client: Client, user_id: int) -> List[Tuple[str, str, bool]]:
    if is_admin(user_id):
        return []

    channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
    if not channels:
        return []

    async def _check_one(entry: Dict[str, Any]) -> Optional[Tuple[str, str, bool]]:
        chat_id = entry["id"]
        is_req = entry["request"]

        try:
            member = await client.get_chat_member(chat_id, user_id)
            if member.status in (
                enums.ChatMemberStatus.MEMBER,
                enums.ChatMemberStatus.ADMINISTRATOR,
                enums.ChatMemberStatus.OWNER,
            ):
                return None
        except UserNotParticipant:
            pass
        except (ChatAdminRequired, ChannelPrivate, PeerIdInvalid, ChannelInvalid) as exc:
            logger.warning("Force-Sub skipped for %s: %s", chat_id, exc)
            return None
        except Exception as exc:
            logger.warning("Force-Sub error for %s: %s", chat_id, exc)
            return None

        if is_req and await db.has_join_request(chat_id, user_id):
            return None

        now = time.time()
        cache_key = (chat_id, is_req)
        cached = INVITE_LINK_CACHE.get(cache_key)
        try:
            chat = await client.get_chat(chat_id)
            title = chat.title or "Required Channel"
            if cached and (now - cached[1]) < 600:
                return title, cached[0], is_req

            if is_req:
                inv = await client.create_chat_invite_link(chat_id, creates_join_request=True)
                url = inv.invite_link
            elif chat.username:
                url = f"https://t.me/{chat.username}"
            elif chat.invite_link:
                url = chat.invite_link
            else:
                url = await client.export_chat_invite_link(chat_id)

            INVITE_LINK_CACHE[cache_key] = (url, now)
            return title, url, is_req
        except Exception as exc:
            logger.warning("Invite link error for %s: %s", chat_id, exc)
            return None

    results = await asyncio.gather(*[_check_one(entry) for entry in channels])
    return [r for r in results if r is not None]


async def schedule_auto_delete(
    client: Client,
    chat_id: int,
    sent_msg_ids: List[int],
    notice_msg_id: Optional[int],
    delay: int,
    after_msg: str,
    retry_payload: str,
    show_after_msg: bool = False,
) -> None:
    try:
        await asyncio.sleep(delay)
        to_delete = list(sent_msg_ids)

        # Silent mode (Default): delete both files AND the notice message with NO 'Files Deleted' msg/btn!
        if not show_after_msg:
            if notice_msg_id:
                to_delete.append(notice_msg_id)
            await delete_message_ids(client, chat_id, to_delete)
            return

        await delete_message_ids(client, chat_id, to_delete)
        retry_markup = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "♻️ Get Files Again",
                        url=f"https://t.me/{runtime.bot_username}?start={retry_payload}",
                    )
                ]
            ]
        )

        if notice_msg_id:
            try:
                await client.edit_message_text(
                    chat_id=chat_id,
                    message_id=notice_msg_id,
                    text=after_msg,
                    reply_markup=retry_markup,
                    parse_mode=enums.ParseMode.HTML,
                    disable_web_page_preview=True,
                )
                return
            except Exception:
                pass

        await client.send_message(
            chat_id=chat_id,
            text=after_msg,
            reply_markup=retry_markup,
            parse_mode=enums.ParseMode.HTML,
            disable_web_page_preview=True,
        )
    except Exception as exc:
        logger.debug("Auto-delete error: %s", exc)
