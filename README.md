# Dc's Telegram Userbot

Dc's **own clean-room userbot**, written from scratch (Ultroid-*like*
features, zero Ultroid code). Built because third-party userbot code can
hide session stealers — every line here is short, commented, and auditable.

- Runs on an **ALT Telegram account**; commanded from Dc's **MAIN account**
  (sudo) or from the alt account itself. Everyone else is ignored.
- **Local SQLite only.** No Redis/Mongo/external database.
- **No telemetry.** External contact is only:
  - Telegram (obviously),
  - YouTube via `yt-dlp`, only when `.yta/.ytv/.play` is used,
  - Cloudflare's public speed endpoint, only when `.speedtest` is used
    (sends no account data; it is a ~2 MB download estimate),
  - GitHub, only when `.update` / update-check runs, and only Dc's own repo.
- Secrets live only in a local `.env` (`chmod 600`). Session generation
  happens only on Dc's VM (`session_gen.py`). Never share them.

## Commands (prefix `.`, configurable)

| Area | Commands |
|---|---|
| Core | `.alive` `.ping` `.help` (inline buttons via assistant bot, text fallback) `.love` `.id` `.info` `.speedtest` `.sysinfo` (CPU load/RAM/disk monitor) `.version` |
| AFK / PM | `.afk <reason>` `.unafk` `.approve` `.disapprove` `.block` `.unblock` |
| Moderation | `.ban` `.unban` `.kick` `.mute` `.unmute` `.purge` `.pin` `.unpin` `.admins` (alt must be admin) |
| Fun / tools | `.dice` `.coin` `.slap` `.hug` `.calc` (safe parser, no `eval`) `.qr` |
| Music | `.yta` `.ytv` downloads; `.play` `.pause` `.resume` `.skip` `.stop` `.queue` voice chat (optional deps) |
| System | `.logs` recent sanitized errors, `.update check`, `.update` |

`.love` with no arguments is always **Dc + Sarah = 100%**. 💖

## How Sarah fixes errors (the update loop)

Sarah **cannot see Dc's VM or Telegram directly**. She can only see this
GitHub repo, plus any sanitized error report Dc forwards or files as an
issue. The loop is:

1. Something breaks → bot sends a **sanitized** report (error fingerprint,
   command name, version — no message contents, no secrets) to the log
   chat / sudo DM. Repeated errors are deduped.
2. Dc forwards it to Sarah, or files a GitHub issue (template included,
   with a redaction warning).
3. Sarah pushes a fix to **Dc's own GitHub repo**. CI runs tests/compile.
4. If `AUTO_UPDATE_CHECK_HOURS=24`, the bot **notifies** "update available"
   (it does *not* install silently).
5. Dc sends `.update` from his main sudo account → bot verifies the git
   origin matches `UPDATE_REPO_URL`, pulls fast-forward only, runs
   compile + tests, installs requirements, restarts, and reports
   version/commit before → after. **On any failure it rolls back** to the
   previous commit and keeps running the old code.
6. `.logs` shows recent errors locally anytime.

### Auto-install (off by default — read before enabling)

`AUTO_UPDATE_INSTALL=false` is the safe setting: Dc always approves with
`.update`. If Dc insists on hands-free updates, set
`AUTO_UPDATE_CHECK_HOURS=24` and `AUTO_UPDATE_INSTALL=true` in `.env`.
Even then, only Dc's own repo is pulled, tests must pass, and failures
roll back — but a bad-but-test-passing push would go live without Dc
seeing it first. Not recommended.

### Heartbeat

`HEARTBEAT_ENABLED=true` sends a daily "still alive" (version + uptime)
to the log chat. Off by default. `.alive` always shows version/uptime,
and systemd `Restart=on-failure` revives the bot after crashes.

## Security notes

- **Session string = full account login.** Generate only on the VM with
  `session_gen.py`. Never use a website/Repl/bot, never send it to Sarah
  or anyone, never commit it (`.gitignore` excludes `.env`, `*.session`,
  `*.db`, logs). If leaked: Telegram → Settings → Devices → terminate
  that session immediately, then generate a new one.
- Use an **alt account**, not the main one. Userbots can be limited/banned
  by Telegram; the main account stays safe as sudo.
- The assistant BotFather bot only answers inline help queries. It has no
  access to the alt account's chats.
- `.update` never executes code from anywhere except Dc's configured repo,
  fast-forward only, tests first, rollback on failure.
- Error reports are redacted twice: secrets are never included, and a
  redaction pass strips anything token/hash/phone-shaped before sending.

## Layout

```
run.py                  start here
session_gen.py          local-only session generator
userbot/config.py       .env parsing (no external deps)
userbot/core_logic.py   sudo check, love meter, safe calculator
userbot/db.py           SQLite: AFK, PM permit, error log
userbot/errors.py       sanitized error reporting + redaction
userbot/updater.py      safe git update with rollback
userbot/plugins/        core, system, afk_pm, moderation, fun_tools,
                        youtube_vc, assistant (inline help)
tests/                  unit tests (no Telegram, no network)
systemd/                service file (Restart=on-failure, hardened)
DEPLOY.md               Google Cloud VM step-by-step
```

Deploy: see **DEPLOY.md**.
