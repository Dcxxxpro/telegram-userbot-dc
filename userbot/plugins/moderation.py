"""Group moderation. The ALT account must be admin with the right rights."""
from __future__ import annotations

from ..core_logic import is_authorized
from ..utils import already_handled, command_pattern, display_name, get_target, respond


def register(ctx) -> None:
    from telethon import events

    p = ctx.prefix

    def guard(event) -> bool:
        if already_handled(event.id, event.chat_id):
            return False
        return is_authorized(outgoing=bool(event.out),
                             sender_id=event.sender_id,
                             sudo_ids=ctx.config.sudo_ids)

    @ctx.client.on(events.NewMessage(
        pattern=command_pattern(p, "ban|unban|kick|mute|unmute")))
    async def moderate(event):
        if not guard(event):
            return
        if event.is_private:
            await respond(event, "Use this in a group where the alt account is admin.")
            return
        action = event.pattern_match.group(1).lower()
        user = await get_target(event, event.pattern_match.group(2) or "")
        if user is None:
            await respond(event, "Reply to the user or give @username / id.")
            return
        if ctx.me is not None and user.id == ctx.me.id:
            await respond(event, "I will not do that to myself 🙂")
            return
        if user.id in ctx.config.sudo_ids:
            await respond(event, "That is a sudo account. Refusing.")
            return
        name = display_name(user)
        try:
            if action == "ban":
                await ctx.client.edit_permissions(event.chat_id, user.id,
                                                  view_messages=False)
                text = f"🔨 **{name}** banned."
            elif action == "unban":
                await ctx.client.edit_permissions(event.chat_id, user.id,
                                                  view_messages=True)
                text = f"✅ **{name}** unbanned."
            elif action == "kick":
                await ctx.client.edit_permissions(event.chat_id, user.id,
                                                  view_messages=False)
                await ctx.client.edit_permissions(event.chat_id, user.id,
                                                  view_messages=True)
                text = f"👢 **{name}** kicked."
            elif action == "mute":
                await ctx.client.edit_permissions(event.chat_id, user.id,
                                                  send_messages=False)
                text = f"🔇 **{name}** muted."
            else:  # unmute
                await ctx.client.edit_permissions(event.chat_id, user.id,
                                                  send_messages=True)
                text = f"🔊 **{name}** unmuted."
            await respond(event, text)
        except Exception as exc:
            await respond(
                event,
                f"Could not {action} {name}: `{type(exc).__name__}`\n"
                "Check the alt account is admin with ban/restrict rights, "
                "and the target is not an admin/owner.",
            )

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "purge")))
    async def purge(event):
        if not guard(event):
            return
        arg = (event.pattern_match.group(2) or "").strip()
        reply = await event.get_reply_message()
        ids: list[int] = []
        try:
            if reply is not None:
                async for msg in ctx.client.iter_messages(
                        event.chat_id, min_id=reply.id - 1, max_id=event.id):
                    ids.append(msg.id)
                    if len(ids) >= 100:
                        break
            else:
                count = min(max(int(arg or "10"), 1), 100)
                async for msg in ctx.client.iter_messages(event.chat_id, limit=count + 1):
                    ids.append(msg.id)
            if event.out and event.id not in ids:
                ids.append(event.id)
            await ctx.client.delete_messages(event.chat_id, ids, revoke=True)
            note = await event.respond(f"🧹 Purged {len(ids)} message(s).")
            # Clean up our own note after a few seconds.
            import asyncio
            await asyncio.sleep(4)
            await note.delete()
        except Exception as exc:
            await respond(event, f"Purge failed: `{type(exc).__name__}` "
                                 "(admin delete rights needed for others' messages)")

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "pin|unpin")))
    async def pin(event):
        if not guard(event):
            return
        action = event.pattern_match.group(1).lower()
        reply = await event.get_reply_message()
        if reply is None:
            await respond(event, "Reply to the message to pin/unpin.")
            return
        try:
            if action == "pin":
                await ctx.client.pin_message(event.chat_id, reply.id, notify=False)
                await respond(event, "📌 Pinned.")
            else:
                await ctx.client.unpin_message(event.chat_id, reply.id)
                await respond(event, "📌 Unpinned.")
        except Exception as exc:
            await respond(event, f"Could not {action}: `{type(exc).__name__}` "
                                 "(admin pin rights needed)")

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "admins")))
    async def admins(event):
        if not guard(event):
            return
        if event.is_private:
            await respond(event, "Use this in a group.")
            return
        try:
            from telethon.tl.types import ChannelParticipantsAdmins
            names = []
            async for user in ctx.client.iter_participants(
                    event.chat_id, filter=ChannelParticipantsAdmins):
                names.append(f"• {display_name(user)}")
                if len(names) >= 50:
                    break
            await respond(event, "**Admins**\n" + ("\n".join(names) or "None found."))
        except Exception as exc:
            await respond(event, f"Could not list admins: `{type(exc).__name__}`")
