"""
Join-Request Force-Sub & Auto-Delete Force-Sub Prompt Handler.
Automatically deletes the user's Force-Sub message the instant they join or request!
"""

import logging

from pyrogram import Client, enums
from pyrogram.types import ChatJoinRequest, ChatMemberUpdated

from helper.database import db
from helper.utils import (
    FSUB_PROMPT_MSGS,
    check_force_sub,
    clear_tracked_prompts,
    normalize_fsub_channels,
)

logger = logging.getLogger("FileStoreBot.JoinReq")


async def _maybe_clear_fsub_prompt(client: Client, user_id: int) -> None:
    """Deletes Force-Sub prompt message if user has now satisfied all required channels."""
    if not db.get_settings().get("fsub_auto_delete", True):
        return
    if user_id not in FSUB_PROMPT_MSGS:
        return
    missing = await check_force_sub(client, user_id)
    if not missing:
        await clear_tracked_prompts(client, FSUB_PROMPT_MSGS, user_id)


@Client.on_chat_join_request()
async def on_join_request(client: Client, req: ChatJoinRequest) -> None:
    chat_id = req.chat.id
    user_id = req.from_user.id
    channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
    fsub_ids = {c["id"] for c in channels}

    if chat_id in fsub_ids:
        await db.add_join_request(chat_id, user_id)
        logger.debug("Recorded join request: user=%s chat=%s", user_id, chat_id)
        await _maybe_clear_fsub_prompt(client, user_id)


@Client.on_chat_member_updated()
async def on_member_updated(client: Client, update: ChatMemberUpdated) -> None:
    """
    1) When user JOINS an FSub channel -> auto-delete their old Force-Sub prompt!
    2) When user LEAVES/BANNED -> clear stored join request record.
    """
    if not update.new_chat_member or not update.new_chat_member.user:
        return

    user_id = update.new_chat_member.user.id
    new_status = update.new_chat_member.status
    channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
    fsub_ids = {c["id"] for c in channels}

    if update.chat.id not in fsub_ids:
        return

    if new_status in (
        enums.ChatMemberStatus.MEMBER,
        enums.ChatMemberStatus.ADMINISTRATOR,
        enums.ChatMemberStatus.OWNER,
    ):
        await _maybe_clear_fsub_prompt(client, user_id)
    elif new_status in (
        enums.ChatMemberStatus.LEFT,
        enums.ChatMemberStatus.BANNED,
    ):
        await db.remove_join_request(update.chat.id, user_id)
