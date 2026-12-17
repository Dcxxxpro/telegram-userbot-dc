"""Shared helpers for plugins."""
from __future__ import annotations

import os
import re
import shutil
import time
from collections import deque

START_TIME = time.time()
_seen_ids: deque[int] = deque(maxlen=500)


def already_handled(message_id: int, chat_id: int | None) -> bool:
    """Loop/duplicate guard: the same message is never processed twice."""
    key = hash((chat_id, message_id))
    if key in _seen_ids:
        return True
    _seen_ids.append(key)
    return False


def uptime_text() -> str:
    seconds = int(time.time() - START_TIME)
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    parts.append(f"{seconds}s")
    return " ".join(parts)


def _cpu_times() -> tuple[int, int] | None:
    """(idle, total) jiffies from /proc/stat, Linux only."""
    try:
        with open("/proc/stat", encoding="utf-8") as fh:
            parts = fh.readline().split()
        values = [int(x) for x in parts[1:]]
        idle = values[3] + (values[4] if len(values) > 4 else 0)
        return idle, sum(values)
    except Exception:
        return None


def _meminfo() -> tuple[float, float] | None:
    """(used_gb, total_gb) from /proc/meminfo, Linux only."""
    try:
        info = {}
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                key, _, rest = line.partition(":")
                info[key] = int(rest.split()[0])  # kB
        total = info["MemTotal"] / 1024 / 1024
        available = info.get("MemAvailable", info.get("MemFree", 0)) / 1024 / 1024
        return total - available, total
    except Exception:
        return None


def sysinfo_text(sample_seconds: float = 0.25) -> str:
    """CPU load, RAM, disk and uptime. Stdlib only, reads local /proc.

    CPU % is sampled over a short window; load average is the kernel's
    1/5/15-minute figure. No external calls, nothing leaves the VM.
    """
    lines = ["**System monitor** 🖥️"]
    first = _cpu_times()
    if first is not None:
        time.sleep(sample_seconds)
        second = _cpu_times()
        if second is not None and second[1] > first[1]:
            busy = 1 - (second[0] - first[0]) / (second[1] - first[1])
            lines.append(f"CPU usage: `{busy * 100:.1f}%`  •  Cores: `{os.cpu_count() or '?'}`")
    try:
        load1, load5, load15 = os.getloadavg()
        lines.append(f"Load average: `{load1:.2f} / {load5:.2f} / {load15:.2f}` (1/5/15 min)")
    except (AttributeError, OSError):
        pass
    mem = _meminfo()
    if mem is not None:
        used, total = mem
        pct = (used / total * 100) if total else 0
        lines.append(f"RAM: `{used:.2f} / {total:.2f} GB` (`{pct:.0f}%` used)")
    try:
        disk = shutil.disk_usage("/")
        used_gb = disk.used / 1024**3
        total_gb = disk.total / 1024**3
        pct = disk.used / disk.total * 100 if disk.total else 0
        lines.append(f"Disk: `{used_gb:.1f} / {total_gb:.1f} GB` (`{pct:.0f}%` used)")
    except OSError:
        pass
    lines.append(f"Bot uptime: `{uptime_text()}`")
    return "\n".join(lines)


def ago_text(since_epoch: int) -> str:
    seconds = max(0, int(time.time()) - since_epoch)
    if seconds < 60:
        return f"{seconds}s ago"
    if seconds < 3600:
        return f"{seconds // 60}m ago"
    if seconds < 86400:
        return f"{seconds // 3600}h {(seconds % 3600) // 60}m ago"
    return f"{seconds // 86400}d ago"


def display_name(user) -> str:
    if user is None:
        return "unknown"
    name = " ".join(x for x in [getattr(user, "first_name", None),
                                getattr(user, "last_name", None)] if x)
    return name or getattr(user, "username", None) or str(getattr(user, "id", "unknown"))


async def respond(event, text: str, **kwargs):
    """Edit the command if the ALT account sent it, otherwise reply to sudo.
    Replies never start with the command prefix, so they cannot loop."""
    if getattr(event, "out", False):
        try:
            return await event.edit(text, **kwargs)
        except Exception:
            return await event.respond(text, **kwargs)
    return await event.reply(text, **kwargs)


async def get_target(event, arg: str):
    """Target user from: replied message, @username, numeric id, or current PM."""
    arg = (arg or "").strip()
    if arg:
        token = arg.split()[0]
        try:
            entity_id = int(token)
            return await event.client.get_entity(entity_id)
        except (ValueError, Exception):
            try:
                return await event.client.get_entity(token)
            except Exception:
                return None
    reply = await event.get_reply_message()
    if reply is not None:
        return await reply.get_sender()
    if event.is_private:
        return await event.get_chat()
    return None


_COMMAND_RE_CACHE: dict[str, re.Pattern] = {}


def command_pattern(prefix: str, names: str) -> re.Pattern:
    """Regex for e.g. prefix='.', names='alive|ping' -> ^\\.(alive|ping)(?:\\s+(.*))?$"""
    key = f"{prefix}|{names}"
    if key not in _COMMAND_RE_CACHE:
        _COMMAND_RE_CACHE[key] = re.compile(
            rf"^{re.escape(prefix)}({names})(?:\s+(.*))?$",
            re.IGNORECASE | re.DOTALL,
        )
    return _COMMAND_RE_CACHE[key]
