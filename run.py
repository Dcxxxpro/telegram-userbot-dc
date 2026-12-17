#!/usr/bin/env python3
"""Start Dc's userbot.

Secrets come only from the local .env file. This program contacts:
Telegram, and (only on command) YouTube via yt-dlp / Cloudflare speed
endpoint for .speedtest. No telemetry, nothing else.
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys

# Always run from the project folder so .env / db / VERSION are found.
os.chdir(os.path.dirname(os.path.abspath(__file__)))

from userbot.config import load_config          # noqa: E402
from userbot.context import Context             # noqa: E402
from userbot.core_logic import get_version      # noqa: E402
from userbot.db import Database                 # noqa: E402
from userbot.errors import install_error_reporting, report_error  # noqa: E402
from userbot.plugins import register_all        # noqa: E402
from userbot.updater import check_for_update, perform_update  # noqa: E402
from userbot.utils import uptime_text           # noqa: E402


async def _notify(ctx: Context, text: str) -> None:
    target = ctx.config.log_chat_id or next(iter(ctx.config.sudo_ids), None)
    if target:
        try:
            await ctx.client.send_message(target, text)
        except Exception:
            logging.exception("notify failed")


async def _background_tasks(ctx: Context) -> None:
    """Optional update-check notifications + daily heartbeat. Both off
    by default; auto-install only if Dc explicitly enabled it in .env."""
    check_hours = ctx.config.auto_update_check_hours
    heartbeat = ctx.config.heartbeat_enabled
    if not check_hours and not heartbeat:
        return
    elapsed = 0
    while True:
        await asyncio.sleep(3600)
        elapsed += 1
        try:
            if check_hours and elapsed % check_hours == 0:
                available, message = await check_for_update(ctx.config)
                if available:
                    if ctx.config.auto_update_install:
                        success, result = await perform_update(ctx.config)
                        await _notify(ctx, "🤖 Auto-update: " + result)
                        if success:
                            os.execv(sys.executable, [sys.executable, "run.py"])
                    else:
                        await _notify(
                            ctx,
                            "🔔 **Update available** for your userbot.\n"
                            + message
                            + f"\nSend `{ctx.prefix}update` from your main "
                              "account to install it safely.",
                        )
            if heartbeat and elapsed % 24 == 0:
                await _notify(ctx, f"💓 Userbot v{get_version()} alive, "
                                   f"uptime {uptime_text()}.")
        except Exception as exc:  # noqa: BLE001
            await report_error(ctx, exc, "(background)")


async def main() -> None:
    config = load_config(".env")
    logging.basicConfig(
        level=getattr(logging, config.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    problems = config.validate()
    if problems:
        for problem in problems:
            print("CONFIG PROBLEM:", problem)
        print("Fix .env (see .env.example / DEPLOY.md) and run again.")
        raise SystemExit(2)
    if not config.sudo_ids:
        print("WARNING: SUDO_IDS is empty — only the alt account itself can "
              "command the bot. See DEPLOY.md to find your main account id.")

    from telethon import TelegramClient
    from telethon.sessions import StringSession

    if config.session_string:
        session = StringSession(config.session_string)
    else:
        session = config.session_name  # local .session file, also secret
    client = TelegramClient(session, config.api_id, config.api_hash)

    assistant = None
    if config.bot_token:
        assistant = TelegramClient(
            "assistant_bot", config.api_id, config.api_hash
        )

    ctx = Context(config=config, db=Database(config.db_path),
                  client=client, assistant=assistant)

    # Optional voice-chat support; absence must never crash the bot.
    try:
        from userbot.plugins.youtube_vc import VoiceChat
        ctx.vc = VoiceChat(client)
    except Exception:
        ctx.vc = None
        logging.info("Voice-chat deps not installed; .play will explain how.")

    install_error_reporting(ctx)   # wrap handlers before registering them
    register_all(ctx)

    if assistant is not None:
        await assistant.start(bot_token=config.bot_token)
        logging.info("Assistant bot started (inline help).")

    await client.start()  # interactive login only on first run in terminal
    ctx.me = await client.get_me()
    logging.info("Userbot v%s started as alt account id=%s",
                 get_version(), ctx.me.id)

    if ctx.vc is not None:
        try:
            await ctx.vc.start()
        except Exception:
            logging.exception("Voice chat failed to start; continuing without it")
            ctx.vc = None

    asyncio.create_task(_background_tasks(ctx))
    await client.run_until_disconnected()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopped.")
