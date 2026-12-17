"""Fun commands and small tools. Calculator never uses eval()."""
from __future__ import annotations

import io
import random

from ..core_logic import is_authorized, safe_calc
from ..utils import already_handled, command_pattern, display_name, get_target, respond

_SLAPS = [
    "slapped {name} with a wet fish 🐟",
    "bonked {name} gently with a pillow 🛏️",
    "threw a soft snowball at {name} ❄️",
]
_HUGS = [
    "gave {name} a warm hug 🤗",
    "wrapped {name} in a blanket hug 🧣",
    "sent {name} a big squishy hug 💛",
]


def register(ctx) -> None:
    from telethon import events

    p = ctx.prefix

    def guard(event) -> bool:
        if already_handled(event.id, event.chat_id):
            return False
        return is_authorized(outgoing=bool(event.out),
                             sender_id=event.sender_id,
                             sudo_ids=ctx.config.sudo_ids)

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "dice|coin")))
    async def dice_coin(event):
        if not guard(event):
            return
        if event.pattern_match.group(1).lower() == "dice":
            await respond(event, f"🎲 You rolled **{random.randint(1, 6)}**")
        else:
            await respond(event, f"🪙 **{random.choice(['Heads', 'Tails'])}**")

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "slap|hug")))
    async def slap_hug(event):
        if not guard(event):
            return
        action = event.pattern_match.group(1).lower()
        user = await get_target(event, event.pattern_match.group(2) or "")
        name = display_name(user) if user else "the air"
        template = random.choice(_SLAPS if action == "slap" else _HUGS)
        await respond(event, template.format(name=f"**{name}**"))

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "calc")))
    async def calc(event):
        if not guard(event):
            return
        expr = (event.pattern_match.group(2) or "").strip()
        if not expr:
            await respond(event, f"Usage: `{p}calc 2*(3+4)`")
            return
        try:
            result = safe_calc(expr)
            shown = int(result) if float(result).is_integer() else round(result, 10)
            await respond(event, f"🧮 `{expr}` = **{shown}**")
        except ValueError as exc:
            await respond(event, f"Calculator error: {exc}")

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "qr")))
    async def qr(event):
        if not guard(event):
            return
        text = (event.pattern_match.group(2) or "").strip()
        if not text:
            await respond(event, f"Usage: `{p}qr https://example.com`")
            return
        try:
            import qrcode
        except ImportError:
            await respond(event, "QR library not installed. Run: `pip install qrcode[pil]`")
            return
        img = qrcode.make(text[:1000])
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        buf.name = "qr.png"
        await event.respond(file=buf)
        if event.out:
            await event.delete()
