"""System commands (sudo only in practice): .version .logs .update"""
from __future__ import annotations

import os
import sys
import time

from ..core_logic import get_version, is_authorized
from ..errors import redact
from ..updater import check_for_update, current_commit, perform_update
from ..utils import ago_text, already_handled, command_pattern, respond, uptime_text


def register(ctx) -> None:
    from telethon import events

    p = ctx.prefix

    def guard(event) -> bool:
        if already_handled(event.id, event.chat_id):
            return False
        return is_authorized(outgoing=bool(event.out),
                             sender_id=event.sender_id,
                             sudo_ids=ctx.config.sudo_ids)

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "version")))
    async def version(event):
        if not guard(event):
            return
        await respond(event, f"**Userbot v{get_version()}** "
                             f"commit `{current_commit()}` • uptime `{uptime_text()}`")

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "logs")))
    async def logs(event):
        if not guard(event):
            return
        rows = ctx.db.recent_errors(10)
        if not rows:
            await respond(event, "No errors recorded. Clean run ✨")
            return
        lines = ["**Recent errors** (sanitized, no message contents)"]
        for fingerprint, command, summary, count, last_seen in rows:
            lines.append(f"• `{fingerprint}` {command} ×{count} "
                         f"({ago_text(last_seen)})\n  `{summary[:160]}`")
        await respond(event, redact("\n".join(lines),
                                    [ctx.config.session_string,
                                     ctx.config.bot_token,
                                     ctx.config.api_hash]))

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "update")))
    async def update(event):
        if not guard(event):
            return
        arg = (event.pattern_match.group(2) or "").strip().lower()
        if arg == "check":
            available, message = await check_for_update(ctx.config)
            await respond(event, ("🔔 " if available else "✅ ") + message)
            return
        msg = await respond(event, "Checking your repo for updates…")
        success, message = await perform_update(ctx.config)
        try:
            await msg.edit(message)
        except Exception:
            await event.reply(message)
        if success:
            # Give Telegram a moment to deliver, then replace this process.
            # Under systemd this is a clean restart with the new code;
            # if the new code crashes, systemd Restart=on-failure retries
            # and the error reporter notifies the log chat.
            import asyncio
            await asyncio.sleep(2)
            os.execv(sys.executable, [sys.executable, "run.py"])
