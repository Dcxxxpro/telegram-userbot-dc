"""AFK auto-reply and PM permit (approve / warn / block strangers)."""
from __future__ import annotations

import time

from ..core_logic import is_authorized
from ..utils import ago_text, already_handled, command_pattern, display_name, get_target, respond

_afk_cooldown: dict[int, float] = {}


def register(ctx) -> None:
    from telethon import events, functions

    p = ctx.prefix

    def guard(event) -> bool:
        if already_handled(event.id, event.chat_id):
            return False
        return is_authorized(outgoing=bool(event.out),
                             sender_id=event.sender_id,
                             sudo_ids=ctx.config.sudo_ids)

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "afk")))
    async def afk(event):
        if not guard(event):
            return
        reason = (event.pattern_match.group(2) or "Busy right now").strip()
        ctx.db.set_afk(reason)
        await respond(event, f"🌙 **AFK set.** Reason: {reason}")

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "unafk|back")))
    async def unafk(event):
        if not guard(event):
            return
        was = ctx.db.clear_afk()
        await respond(event, "✅ **Back online.** AFK removed." if was
                      else "You were not AFK.")

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "approve|disapprove|block|unblock")))
    async def pm_commands(event):
        if not guard(event):
            return
        action = event.pattern_match.group(1).lower()
        user = await get_target(event, event.pattern_match.group(2) or "")
        if user is None:
            await respond(event, "Reply to a user, use this in their PM, or give @username.")
            return
        name = display_name(user)
        try:
            if action == "approve":
                ctx.db.approve(user.id)
                await respond(event, f"✅ **{name}** approved for PMs.")
            elif action == "disapprove":
                ctx.db.disapprove(user.id)
                await respond(event, f"🚫 **{name}** removed from approved PMs.")
            elif action == "block":
                await ctx.client(functions.contacts.BlockRequest(id=user.id))
                ctx.db.disapprove(user.id)
                await respond(event, f"⛔ **{name}** blocked.")
            elif action == "unblock":
                await ctx.client(functions.contacts.UnblockRequest(id=user.id))
                await respond(event, f"✅ **{name}** unblocked.")
        except Exception as exc:
            await respond(event, f"Could not {action}: `{type(exc).__name__}`")

    # --- Automatic behaviour (incoming messages only) -----------------------
    @ctx.client.on(events.NewMessage(incoming=True))
    async def auto_reply(event):
        sender_id = event.sender_id
        if sender_id is None or sender_id in ctx.config.sudo_ids:
            return
        if ctx.me is not None and sender_id == ctx.me.id:
            return
        sender = await event.get_sender()
        if sender is None or getattr(sender, "bot", False):
            return

        # AFK reply in PMs and when mentioned in groups (60s cooldown/chat).
        afk_state = ctx.db.get_afk()
        if afk_state and (event.is_private or event.mentioned):
            last = _afk_cooldown.get(event.chat_id, 0)
            if time.time() - last >= 60:
                _afk_cooldown[event.chat_id] = time.time()
                reason, since = afk_state
                await event.reply(
                    f"🌙 {ctx.config.owner_name} is AFK ({ago_text(since)}).\n"
                    f"Reason: {reason}"
                )
            return

        # PM permit: warn unapproved strangers, block after the limit.
        if not (ctx.config.pm_permit_enabled and event.is_private):
            return
        if ctx.db.is_approved(sender_id):
            return
        warns = ctx.db.add_warn(sender_id)
        limit = ctx.config.pm_warn_limit
        if warns >= limit:
            try:
                await ctx.client(functions.contacts.BlockRequest(id=sender_id))
            except Exception:
                pass
            await event.reply("⛔ You have been blocked for repeated unapproved PMs.")
        else:
            await event.reply(
                f"👋 Hi, this account uses PM permit. Please wait for "
                f"{ctx.config.owner_name} to approve you.\n"
                f"Warning {warns}/{limit} — repeated messages will block you."
            )

    # If the ALT account starts a PM, that person is auto-approved.
    @ctx.client.on(events.NewMessage(outgoing=True))
    async def auto_approve(event):
        if event.is_private and event.chat_id and event.chat_id > 0:
            # Outgoing command replies also land here; approving is harmless.
            ctx.db.approve(event.chat_id)
