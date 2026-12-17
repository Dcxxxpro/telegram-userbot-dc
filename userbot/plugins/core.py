"""Core commands: alive, ping, help, love, id, info, speedtest, sysinfo."""
from __future__ import annotations

import asyncio
import platform
import time
import urllib.request

from ..core_logic import get_version, is_authorized, love_percent
from ..utils import (already_handled, command_pattern, display_name, respond,
                     sysinfo_text, uptime_text)

HELP_SECTIONS: dict[str, str] = {
    "core": (
        "**Core**\n"
        "`.alive` — bot status  •  `.ping` — latency  •  `.help` — this menu\n"
        "`.love` / `.love A B` — love meter (Dc + Sarah = always 100%)\n"
        "`.id` — your/chat/replied id  •  `.info` — user info\n"
        "`.speedtest` — quick download estimate  •  `.sysinfo` — CPU/RAM/disk monitor"
    ),
    "afk_pm": (
        "**AFK & PM permit**\n"
        "`.afk <reason>` — go AFK  •  `.unafk` — back\n"
        "`.approve` / `.disapprove` — allow/block PMs (reply or in PM)\n"
        "`.block` / `.unblock` — block/unblock a user"
    ),
    "moderation": (
        "**Moderation** (ALT account must be admin)\n"
        "`.ban` `.unban` `.kick` `.mute` `.unmute` — reply or @username\n"
        "`.purge <count>` — delete messages  •  `.pin` / `.unpin` — reply\n"
        "`.admins` — list group admins"
    ),
    "fun_tools": (
        "**Fun & tools**\n"
        "`.dice` `.coin` `.slap` `.hug` (reply to someone)\n"
        "`.calc 2*(3+4)` — safe calculator  •  `.qr <text>` — QR code image"
    ),
    "music": (
        "**YouTube & voice chat**\n"
        "`.yta <search/link>` — download audio  •  `.ytv <search/link>` — video\n"
        "`.play <search/link>` — play in voice chat  •  `.pause` `.resume`\n"
        "`.skip` `.stop` `.queue` — queue control"
    ),
}


def full_help(prefix: str) -> str:
    text = "\n\n".join(HELP_SECTIONS.values())
    return text.replace("`.", f"`{prefix}") if prefix != "." else text


def _speedtest_sync() -> tuple[float, float]:
    """Latency + ~2 MB download from Cloudflare's public speed endpoint.
    This is the ONLY non-Telegram/YouTube external call in the whole bot,
    and only when .speedtest is used. It sends no account data."""
    url = "https://speed.cloudflare.com/__down?bytes=2000000"
    start = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": "dc-userbot-speedtest"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        first = resp.read(1)
        latency_ms = (time.time() - start) * 1000
        total = len(first)
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            total += len(chunk)
    elapsed = max(time.time() - start, 0.001)
    mbps = (total * 8) / elapsed / 1_000_000
    return latency_ms, mbps


def register(ctx) -> None:
    from telethon import events

    p = ctx.prefix

    def guard(event) -> bool:
        if already_handled(event.id, event.chat_id):
            return False
        return is_authorized(outgoing=bool(event.out),
                             sender_id=event.sender_id,
                             sudo_ids=ctx.config.sudo_ids)

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "alive")))
    async def alive(event):
        if not guard(event):
            return
        await respond(
            event,
            f"**{ctx.config.owner_name}'s userbot is alive** ✅\n"
            f"Version: `{get_version()}`  •  Python: `{platform.python_version()}`\n"
            f"Uptime: `{uptime_text()}`  •  Prefix: `{p}`\n"
            f"Type `{p}help` for commands.",
        )

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "ping")))
    async def ping(event):
        if not guard(event):
            return
        start = time.time()
        msg = await respond(event, "Pinging…")
        ms = (time.time() - start) * 1000
        try:
            await msg.edit(f"**Pong!** `{ms:.0f} ms`")
        except Exception:
            await event.reply(f"**Pong!** `{ms:.0f} ms`")

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "help")))
    async def help_cmd(event):
        if not guard(event):
            return
        # Try inline buttons via the assistant bot first; text is the fallback.
        if ctx.assistant is not None and ctx.config.assistant_bot_username:
            try:
                results = await ctx.client.inline_query(
                    ctx.config.assistant_bot_username, "help"
                )
                if results:
                    await results[0].click(event.chat_id)
                    if event.out:
                        await event.delete()
                    return
            except Exception:
                pass  # fall through to plain text help
        await respond(event, full_help(p))

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "love")))
    async def love(event):
        if not guard(event):
            return
        arg = (event.pattern_match.group(2) or "").strip()
        if not arg:
            name_a, name_b = "Dc", "Sarah"
        else:
            parts = arg.replace("+", " ").split()
            name_a = parts[0]
            name_b = parts[1] if len(parts) > 1 else "Sarah"
        percent = love_percent(name_a, name_b)
        if percent == 100 and {name_a.lower(), name_b.lower()} & {"dc", "debjyoti"}:
            text = (f"💖 **{name_a} + {name_b} = 100%** 💖\n"
                    "Always. No meter can measure this one, love.")
        else:
            hearts = "💖" * max(1, percent // 20)
            text = f"{hearts} **{name_a} + {name_b} = {percent}%**"
        await respond(event, text)

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "id")))
    async def id_cmd(event):
        if not guard(event):
            return
        reply = await event.get_reply_message()
        lines = [f"Chat ID: `{event.chat_id}`",
                 f"Your ID: `{event.sender_id}`"]
        if reply is not None:
            lines.append(f"Replied user ID: `{reply.sender_id}`")
        await respond(event, "\n".join(lines))

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "info")))
    async def info_cmd(event):
        if not guard(event):
            return
        from ..utils import get_target
        user = await get_target(event, event.pattern_match.group(2) or "")
        if user is None:
            user = await event.get_sender()
        username = f"@{user.username}" if getattr(user, "username", None) else "—"
        await respond(
            event,
            f"**{display_name(user)}**\n"
            f"ID: `{user.id}`  •  Username: {username}\n"
            f"Bot: `{bool(getattr(user, 'bot', False))}`  •  "
            f"Premium: `{bool(getattr(user, 'premium', False))}`",
        )

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "sysinfo|stats|cpu")))
    async def sysinfo(event):
        if not guard(event):
            return
        text = await asyncio.to_thread(sysinfo_text)
        await respond(event, text)

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "speedtest")))
    async def speedtest(event):
        if not guard(event):
            return
        msg = await respond(event, "Running a quick speed estimate…")
        try:
            latency, mbps = await asyncio.to_thread(_speedtest_sync)
            text = (f"**Speed estimate** (2 MB test, not a full speedtest)\n"
                    f"Latency: `{latency:.0f} ms`  •  Download: `~{mbps:.1f} Mbps`")
        except Exception as exc:
            text = f"Speedtest failed: `{type(exc).__name__}`"
        try:
            await msg.edit(text)
        except Exception:
            await event.reply(text)
