#!/usr/bin/env python3
"""Generate a Telethon session string LOCALLY on Dc's own VM.

⚠️ The session string is a full login to the ALT account — like a
password that bypasses everything. Generate it only here, on your
own VM. Never use a website/Repl/bot to generate it, never send it
to Sarah or anyone, never commit it to GitHub.
"""
from __future__ import annotations

import asyncio
import getpass


async def main() -> None:
    print(__doc__)
    api_id = int(input("API_ID (from my.telegram.org): ").strip())
    api_hash = getpass.getpass("API_HASH (hidden while typing): ").strip()
    print("\nLog in with the ALT account (not your main account).")
    print("Telegram will send a login code to that account.\n")

    from telethon import TelegramClient
    from telethon.sessions import StringSession

    client = TelegramClient(StringSession(), api_id, api_hash)
    await client.start()  # asks phone, code, and 2FA password if set
    me = await client.get_me()
    session_string = client.session.save()
    print(f"\n✅ Logged in as {me.first_name} (id={me.id})")
    print("\nYour SESSION_STRING (copy it into .env on THIS VM only):\n")
    print(session_string)
    print("\nThen run:  chmod 600 .env")
    print("Never share the string above. Anyone with it owns the account.")
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
