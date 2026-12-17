"""Assistant BotFather bot: inline help buttons only.

The assistant bot has no access to the ALT account's chats. It only
answers inline queries with help text + buttons. Enable inline mode
for it in BotFather (/setinline) or .help falls back to plain text.
"""
from __future__ import annotations

from .core import HELP_SECTIONS, full_help

_LABELS = {
    "core": "Core",
    "afk_pm": "AFK & PM",
    "moderation": "Moderation",
    "fun_tools": "Fun & Tools",
    "music": "Music",
}


def register_assistant(ctx) -> None:
    if ctx.assistant is None:
        return
    from telethon import Button, events

    def buttons():
        row = [Button.inline(label, data=f"help:{key}")
               for key, label in _LABELS.items()]
        return [row[:3], row[3:]]

    @ctx.assistant.on(events.InlineQuery)
    async def inline_help(event):
        builder = event.builder
        result = builder.article(
            title=f"{ctx.config.owner_name}'s userbot — help",
            text=full_help(ctx.prefix),
            buttons=buttons(),
        )
        await event.answer([result], cache_time=0)

    @ctx.assistant.on(events.CallbackQuery(pattern=rb"help:(\w+)"))
    async def help_callback(event):
        key = event.pattern_match.group(1).decode()
        text = HELP_SECTIONS.get(key, full_help(ctx.prefix))
        if ctx.prefix != ".":
            text = text.replace("`.", f"`{ctx.prefix}")
        try:
            await event.edit(text, buttons=buttons())
        except Exception:
            await event.answer("Open the help menu again with .help", alert=False)
