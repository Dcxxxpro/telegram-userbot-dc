# Deploy on Google Cloud (Debian VM)

For Dc: e2-medium in us-central1, Debian, free-trial credit, no payment
method. **A userbot must run 24/7 to answer commands** — if you stop the
VM to save credit, the bot is offline until you start it again. Stopping
the VM stops compute cost; the disk still costs a tiny amount.

## 1. Create the VM

Google Cloud Console → Compute Engine → Create instance:
- Region `us-central1`, machine `e2-medium`, provisioning **Standard**
- Boot disk: Debian 12/13, 10–30 GB standard disk
- No static IP needed. Create, then click **SSH** to open a terminal.

## 2. Install system packages

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git ffmpeg unzip
```

(`ffmpeg` is for voice-chat music / audio conversion.)

## 3. Get the code onto the VM

Best (enables `.update`): push this project to **your own** GitHub repo
first, then on the VM:

```bash
git clone https://github.com/YOUR_USERNAME/telegram-userbot-dc.git
cd telegram-userbot-dc
```

Or upload `telegram-userbot-dc.zip` with the SSH window's upload button
(gear icon → Upload file), then `unzip telegram-userbot-dc.zip`. Note:
`.update` needs the git-clone route.

## 4. Python environment

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-vc.txt   # optional: voice-chat music
python -m unittest discover -s tests # should say OK
```

## 5. Get API_ID / API_HASH

Go to https://my.telegram.org → log in (alt or main account) →
**API development tools** → create an app → copy `api_id` and `api_hash`.
These identify the app, not your login. Still keep the hash private.

## 6. Assistant bot (optional, for inline help buttons)

In Telegram, talk to **@BotFather**:
1. `/newbot` → name it e.g. "Dc Assistant" → copy the **bot token**.
2. `/setinline` → select the bot → placeholder text: `help`
   (without this, `.help` falls back to plain text — fine too).

## 7. Find your MAIN account id (sudo)

No third-party id bots needed: after the bot first runs (step 9), open
the PM between your main and alt accounts and send `.id` **from the alt
account** — "Chat ID" there is your main account's id. Or: any group
where both accounts are, reply to a main-account message from alt with
`.id`. Put that number in `SUDO_IDS`, then restart. Until then, only the
alt account itself can command the bot.

## 8. Configure .env

```bash
cp .env.example .env
nano .env        # fill API_ID, API_HASH, SUDO_IDS, BOT_TOKEN, etc.
chmod 600 .env   # only you can read it
```

Set `UPDATE_REPO_URL` to your repo URL (must match `git remote -v`).
Recommended: `AUTO_UPDATE_CHECK_HOURS=24`, leave `AUTO_UPDATE_INSTALL=false`.

**Log chat (optional):** create a private Telegram channel, add the alt
account as admin, send `.id` in it from alt, put that id (like
`-1001234567890`) in `LOG_CHAT_ID`. Sanitized error reports go there.
Empty = reports DM your main account instead.

## 9. Generate the ALT session — only on this VM

```bash
source venv/bin/activate
python session_gen.py
```

Log in with the **alt account** (phone → code → 2FA if set). Copy the
printed session string into `SESSION_STRING` in `.env`. Never send it
to anyone, never generate it on a website.

## 10. First run (test in terminal)

```bash
python run.py
```

From your main account, message the alt account: `.alive`, `.help`,
`.love`. If good, stop with Ctrl+C and set up systemd.

## 11. Run forever with systemd

```bash
# Edit User= and paths in the service file if your username/folder differ
sudo cp systemd/telegram-userbot-dc.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now telegram-userbot-dc
systemctl status telegram-userbot-dc
journalctl -u telegram-userbot-dc -f   # live logs
```

`Restart=on-failure` revives it after crashes. After `.update`, the bot
restarts itself with the new code.

## 12. Updates later

Sarah pushes a fix to your repo → bot notifies "update available"
(if check is on) → you send `.update` from main → bot pulls, tests,
restarts, reports version before/after, or rolls back on failure.
`.update check` only checks. `.logs` shows recent sanitized errors.

## Cost reminder

e2-medium running 24/7 ≈ $24/month of credit — your ~₹27,732 trial
credit covers the 89 days easily, but the VM must keep running for the
bot to work. When credit ends, resources stop automatically (no payment
method = no charge). Before day 90, back up `.env` + `userbot.db`
privately if you want to move the bot elsewhere.
