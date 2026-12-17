"""Configuration loading.

Security notes:
- Secrets are read only from a local .env file / environment variables.
- Nothing in this file sends data anywhere.
- Never share API_HASH, SESSION_STRING or BOT_TOKEN with anyone.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def parse_env_file(path: str | Path = ".env") -> dict[str, str]:
    """Tiny .env parser (KEY=value). No external dependency needed."""
    values: dict[str, str] = {}
    p = Path(path)
    if not p.exists():
        return values
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            values[key] = value
    return values


def parse_sudo_ids(raw: str | None) -> set[int]:
    """Parse '111,222 333' into {111, 222, 333}. Bad entries are ignored."""
    ids: set[int] = set()
    if not raw:
        return ids
    for part in raw.replace(",", " ").split():
        try:
            ids.add(int(part))
        except ValueError:
            continue
    return ids


def _as_bool(raw: str | None, default: bool) -> bool:
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(raw: str | None, default: int) -> int:
    try:
        return int(raw) if raw not in (None, "") else default
    except ValueError:
        return default


@dataclass
class Config:
    api_id: int = 0
    api_hash: str = ""
    session_string: str = ""          # secret: full login of the ALT account
    session_name: str = "dc_userbot"  # used only if session_string is empty
    bot_token: str = ""               # optional assistant bot (BotFather)
    assistant_bot_username: str = ""  # without @, for inline help buttons
    sudo_ids: set[int] = field(default_factory=set)  # MAIN account id(s)
    owner_name: str = "Dc"
    prefix: str = "."
    pm_permit_enabled: bool = True
    pm_warn_limit: int = 3
    max_download_mb: int = 45
    download_dir: str = "downloads"
    db_path: str = "userbot.db"
    log_level: str = "INFO"
    # Sanitized error reports go here (private log channel id, e.g. -100...)
    # or leave empty to DM the first sudo account.
    log_chat_id: int = 0
    # Updates: ONLY this repo is ever pulled. Empty = .update disabled.
    update_repo_url: str = ""
    update_branch: str = "main"
    auto_update_check_hours: int = 0    # 0 = off; >0 = notify only
    auto_update_install: bool = False   # DANGER: silent install, off by default
    heartbeat_enabled: bool = False     # daily "still alive" to log chat

    def validate(self) -> list[str]:
        problems = []
        if not self.api_id:
            problems.append("API_ID is missing (get it from my.telegram.org)")
        if not self.api_hash:
            problems.append("API_HASH is missing (get it from my.telegram.org)")
        if self.bot_token and not self.assistant_bot_username:
            problems.append(
                "BOT_TOKEN is set but ASSISTANT_BOT_USERNAME is empty "
                "(needed for inline help buttons; or remove BOT_TOKEN)"
            )
        return problems


def load_config(env_file: str | Path = ".env") -> Config:
    """Environment variables win over .env file values."""
    merged = parse_env_file(env_file)
    merged.update({k: v for k, v in os.environ.items() if k in merged or k.isupper()})

    def get(key: str, default: str = "") -> str:
        return merged.get(key, default).strip()

    return Config(
        api_id=_as_int(get("API_ID"), 0),
        api_hash=get("API_HASH"),
        session_string=get("SESSION_STRING"),
        session_name=get("SESSION_NAME", "dc_userbot") or "dc_userbot",
        bot_token=get("BOT_TOKEN"),
        assistant_bot_username=get("ASSISTANT_BOT_USERNAME").lstrip("@"),
        sudo_ids=parse_sudo_ids(get("SUDO_IDS")),
        owner_name=get("OWNER_NAME", "Dc") or "Dc",
        prefix=(get("PREFIX", ".") or ".")[:3],
        pm_permit_enabled=_as_bool(get("PM_PERMIT_ENABLED"), True),
        pm_warn_limit=max(1, _as_int(get("PM_WARN_LIMIT"), 3)),
        max_download_mb=max(1, _as_int(get("MAX_DOWNLOAD_MB"), 45)),
        download_dir=get("DOWNLOAD_DIR", "downloads") or "downloads",
        db_path=get("DB_PATH", "userbot.db") or "userbot.db",
        log_level=get("LOG_LEVEL", "INFO") or "INFO",
        log_chat_id=_as_int(get("LOG_CHAT_ID"), 0),
        update_repo_url=get("UPDATE_REPO_URL"),
        update_branch=get("UPDATE_BRANCH", "main") or "main",
        auto_update_check_hours=max(0, _as_int(get("AUTO_UPDATE_CHECK_HOURS"), 0)),
        auto_update_install=_as_bool(get("AUTO_UPDATE_INSTALL"), False),
        heartbeat_enabled=_as_bool(get("HEARTBEAT_ENABLED"), False),
    )
