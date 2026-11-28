"""
Join-Request Force-Sub Handler.
When a user clicks 'Request to Join' on a configured Request-Mode channel,
their request is logged instantly so they can download without waiting for approval!
"""

import logging

from pyrogram import Client, enums
from pyrogram.types import ChatJoinRequest, ChatMemberUpdated

from helper.database import db
from helper.utils import normalize_fsub_channels

logger = logging.getLogger("FileStoreBot.JoinReq")


@Client.on_chat_join_request()
async def on_join_request(client: Client, req: ChatJoinRequest) -> None:
    chat_id = req.chat.id
    user_id = req.from_user.id
    channels = normalize_fsub_channels(db.get_settings().get("force_sub_channels", []))
    fsub_ids = {c["id"] for c in channels}

    if chat_id in fsub_ids:
        await db.add_join_request(chat_id, user_id)
        logger.debug("Recorded join request: user=%s chat=%s", user_id, chat_id)


@Client.on_chat_member_updated()
async def on_member_left(client: Client, update: ChatMemberUpdated) -> None:
    """Clears stored join request if a user leaves or gets kicked from an FSub channel."""
    if not update.old_chat_member or not update.new_chat_member:
        return
    if update.new_chat_member.status in (
        enums.ChatMemberStatus.LEFT,
        enums.ChatMemberStatus.BANNED,
    ):
        user = update.new_chat_member.user
        if user:
            await db.remove_join_request(update.chat.id, user.id)
