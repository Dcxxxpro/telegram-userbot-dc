"""YouTube download (.yta/.ytv) and voice-chat music (.play etc.).

External contact: YouTube only, via yt-dlp, only when these commands are used.
Voice chat needs optional deps (requirements-vc.txt: py-tgcalls + ffmpeg).
If they are missing, VC commands explain that instead of crashing.
NOTE: VC playback is UNVERIFIED without a live Telegram test by Dc.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import sys
from collections import defaultdict, deque
from pathlib import Path

from ..core_logic import is_authorized
from ..utils import already_handled, command_pattern, respond


async def _ytdlp_download(ctx, query: str, audio_only: bool) -> Path:
    """Download with yt-dlp as a subprocess (no shell). Size-guarded."""
    if shutil.which("yt-dlp") is None:
        # yt-dlp may be installed as a Python module in the venv instead.
        cmd_prefix = [sys.executable, "-m", "yt_dlp"]
    else:
        cmd_prefix = ["yt-dlp"]
    out_dir = Path(ctx.config.download_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = query if query.startswith(("http://", "https://")) else f"ytsearch1:{query}"
    fmt = "bestaudio/best" if audio_only else "best[height<=720]/best"
    cmd = cmd_prefix + [
        "--no-playlist",
        "--max-filesize", f"{ctx.config.max_download_mb}M",
        "-f", fmt,
        "-o", str(out_dir / "%(title).60s.%(ext)s"),
        "--print", "after_move:filepath",
        target,
    ]
    if audio_only and shutil.which("ffmpeg"):
        cmd[2:2] = ["-x", "--audio-format", "mp3"]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=300)
    except asyncio.TimeoutError:
        proc.kill()
        raise RuntimeError("download timed out (5 min)")
    if proc.returncode != 0:
        tail = stderr.decode(errors="ignore").strip().splitlines()[-1:] or ["unknown error"]
        raise RuntimeError(f"yt-dlp failed: {tail[0][:200]}")
    lines = [ln.strip() for ln in stdout.decode(errors="ignore").splitlines() if ln.strip()]
    if not lines:
        raise RuntimeError("yt-dlp produced no file (maybe over the size limit)")
    path = Path(lines[-1])
    if not path.exists():
        raise RuntimeError("downloaded file not found")
    if path.stat().st_size > ctx.config.max_download_mb * 1024 * 1024:
        path.unlink(missing_ok=True)
        raise RuntimeError(f"file over {ctx.config.max_download_mb} MB limit, deleted")
    return path


async def _stream_url(query: str) -> tuple[str, str]:
    """Resolve a direct stream URL + title via yt-dlp (no download)."""
    target = query if query.startswith(("http://", "https://")) else f"ytsearch1:{query}"
    cmd = [sys.executable, "-m", "yt_dlp", "--no-playlist", "-f", "bestaudio/best",
           "--print", "%(title)s", "--print", "urls", target]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=60)
    lines = [ln.strip() for ln in stdout.decode(errors="ignore").splitlines() if ln.strip()]
    if len(lines) < 2:
        raise RuntimeError("could not resolve stream")
    return lines[0], lines[1]


class VoiceChat:
    """Thin wrapper around PyTgCalls 2.x with our own per-chat queue."""

    def __init__(self, client):
        from pytgcalls import PyTgCalls  # optional dependency
        self.calls = PyTgCalls(client)
        self.queues: dict[int, deque] = defaultdict(deque)
        self.now_playing: dict[int, str] = {}

    async def start(self):
        await self.calls.start()

    async def play(self, chat_id: int, title: str, url: str) -> str:
        from pytgcalls.types import MediaStream
        if chat_id in self.now_playing:
            self.queues[chat_id].append((title, url))
            return f"Queued #{len(self.queues[chat_id])}: **{title}**"
        await self.calls.play(chat_id, MediaStream(url))
        self.now_playing[chat_id] = title
        return f"▶️ Playing: **{title}**"

    async def skip(self, chat_id: int) -> str:
        from pytgcalls.types import MediaStream
        if self.queues[chat_id]:
            title, url = self.queues[chat_id].popleft()
            await self.calls.play(chat_id, MediaStream(url))
            self.now_playing[chat_id] = title
            return f"⏭️ Now playing: **{title}**"
        await self.stop(chat_id)
        return "⏹️ Queue empty, stopped."

    async def stop(self, chat_id: int) -> None:
        self.queues[chat_id].clear()
        self.now_playing.pop(chat_id, None)
        try:
            await self.calls.leave_call(chat_id)
        except Exception:
            pass


def register(ctx) -> None:
    from telethon import events

    p = ctx.prefix

    def guard(event) -> bool:
        if already_handled(event.id, event.chat_id):
            return False
        return is_authorized(outgoing=bool(event.out),
                             sender_id=event.sender_id,
                             sudo_ids=ctx.config.sudo_ids)

    @ctx.client.on(events.NewMessage(pattern=command_pattern(p, "yta|ytv")))
    async def yt_download(event):
        if not guard(event):
            return
        audio = event.pattern_match.group(1).lower() == "yta"
        query = (event.pattern_match.group(2) or "").strip()
        if not query:
            await respond(event, f"Usage: `{p}{'yta' if audio else 'ytv'} <song name or link>`")
            return
        msg = await respond(event, "Downloading from YouTube…")
        path = None
        try:
            path = await _ytdlp_download(ctx, query, audio)
            await event.respond(file=str(path))
            await msg.delete()
        except Exception as exc:
            try:
                await msg.edit(f"Download failed: {exc}")
            except Exception:
                await event.reply(f"Download failed: {exc}")
        finally:
            if path is not None:
                path.unlink(missing_ok=True)

    @ctx.client.on(events.NewMessage(
        pattern=command_pattern(p, "play|pause|resume|skip|stop|queue")))
    async def vc_commands(event):
        if not guard(event):
            return
        action = event.pattern_match.group(1).lower()
        if ctx.vc is None:
            await respond(
                event,
                "Voice-chat music is not installed on this VM.\n"
                "Install optional deps: `pip install -r requirements-vc.txt` "
                "and `sudo apt install ffmpeg`, then restart the bot.",
            )
            return
        chat_id = event.chat_id
        try:
            if action == "play":
                query = (event.pattern_match.group(2) or "").strip()
                if not query:
                    await respond(event, f"Usage: `{p}play <song name or link>`")
                    return
                msg = await respond(event, "Finding track…")
                title, url = await _stream_url(query)
                result = await ctx.vc.play(chat_id, title, url)
                try:
                    await msg.edit(result)
                except Exception:
                    await event.reply(result)
            elif action == "pause":
                await ctx.vc.calls.pause(chat_id)
                await respond(event, "⏸️ Paused.")
            elif action == "resume":
                await ctx.vc.calls.resume(chat_id)
                await respond(event, "▶️ Resumed.")
            elif action == "skip":
                await respond(event, await ctx.vc.skip(chat_id))
            elif action == "stop":
                await ctx.vc.stop(chat_id)
                await respond(event, "⏹️ Stopped and left voice chat.")
            elif action == "queue":
                now = ctx.vc.now_playing.get(chat_id)
                lines = [f"▶️ Now: **{now}**"] if now else ["Nothing playing."]
                for i, (title, _url) in enumerate(ctx.vc.queues[chat_id], 1):
                    lines.append(f"{i}. {title}")
                await respond(event, "\n".join(lines))
        except Exception as exc:
            await respond(
                event,
                f"Voice chat error: `{type(exc).__name__}` — is a voice chat "
                "active in this group, and can the alt account join it?",
            )
