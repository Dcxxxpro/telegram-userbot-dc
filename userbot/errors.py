"""Sanitized error reporting.

What is reported: error type, command name, bot version, a short
fingerprint, and file/line/function of the last traceback frames.
What is NEVER reported: message contents, session string, bot token,
api_hash, phone numbers, or any .env value. Everything is redacted
again before sending, even though we never put secrets in on purpose.
"""
from __future__ import annotations

import hashlib
import logging
import re
import traceback

from .core_logic import get_version

log = logging.getLogger("userbot.errors")

_BOT_TOKEN_RE = re.compile(r"\b\d{6,}:[A-Za-z0-9_-]{30,}\b")
_HEX32_RE = re.compile(r"\b[a-fA-F0-9]{32}\b")               # api_hash shape
_LONG_B64_RE = re.compile(r"\b[A-Za-z0-9+/=_-]{80,}\b")       # session-string shape
_PHONE_RE = re.compile(r"(?<!\d)\+?\d[\d\s-]{8,}\d(?!\d)")   # phone-like


def redact(text: str, secrets: list[str] | None = None) -> str:
    """Remove known secret values and anything that looks like one."""
    out = text or ""
    for secret in secrets or []:
        if secret and len(secret) >= 6:
            out = out.replace(secret, "[REDACTED]")
    out = _BOT_TOKEN_RE.sub("[REDACTED-TOKEN]", out)
    out = _LONG_B64_RE.sub("[REDACTED-LONG-STRING]", out)
    out = _HEX32_RE.sub("[REDACTED-HASH]", out)
    out = _PHONE_RE.sub("[REDACTED-PHONE]", out)
    return out


def _secrets(ctx) -> list[str]:
    c = ctx.config
    return [c.session_string, c.bot_token, c.api_hash]


def summarize(exc: BaseException, ctx) -> tuple[str, str]:
    """Return (fingerprint, one-line sanitized summary)."""
    frames = traceback.extract_tb(exc.__traceback__)
    last = frames[-1] if frames else None
    where = f"{last.filename.rsplit('/', 1)[-1]}:{last.lineno} in {last.name}" if last else "?"
    raw = f"{type(exc).__name__}: {exc} @ {where}"
    summary = redact(raw, _secrets(ctx))[:300]
    fingerprint = hashlib.sha256(
        f"{type(exc).__name__}|{where}".encode()
    ).hexdigest()[:12]
    return fingerprint, summary


def command_name(event, prefix: str) -> str:
    """Only the command word (e.g. '.ban'), never the message contents."""
    text = getattr(event, "raw_text", "") or ""
    if text.startswith(prefix):
        word = text[len(prefix):].split(None, 1)[0] if len(text) > len(prefix) else ""
        if word.isalnum():
            return prefix + word.lower()
    return "(no command)"


async def report_error(ctx, exc: BaseException, command: str = "(background)") -> None:
    fingerprint, summary = summarize(exc, ctx)
    count = ctx.db.record_error(fingerprint, command, summary)
    log.error("error %s cmd=%s count=%s %s", fingerprint, command, count, summary)
    # Dedupe: only notify on 1st, then every 10th repeat.
    if count != 1 and count % 10 != 0:
        return
    target = ctx.config.log_chat_id or next(iter(ctx.config.sudo_ids), None)
    if not target:
        return
    text = (
        f"⚠️ **Userbot error** v{get_version()}\n"
        f"Command: `{command}`  •  Fingerprint: `{fingerprint}`  •  Seen: {count}x\n"
        f"`{summary}`\n"
        "Forward this to Sarah / file it as a GitHub issue for a fix. "
        "It contains no message contents and no secrets."
    )
    try:
        await ctx.client.send_message(target, redact(text, _secrets(ctx)))
    except Exception:
        log.exception("could not send error report to log chat")


def install_error_reporting(ctx) -> None:
    """Wrap every handler registered AFTER this call with error reporting.
    Call before registering plugins."""
    original_on = ctx.client.on

    def patched_on(event_builder):
        decorator = original_on(event_builder)

        def wrap(fn):
            async def safe(event):
                try:
                    return await fn(event)
                except Exception as exc:  # noqa: BLE001 - report, don't crash
                    await report_error(ctx, exc, command_name(event, ctx.prefix))
            safe.__name__ = getattr(fn, "__name__", "handler")
            return decorator(safe)

        return wrap

    ctx.client.on = patched_on
