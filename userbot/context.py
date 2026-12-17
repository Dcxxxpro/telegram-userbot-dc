"""One shared context object passed to every plugin."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .config import Config
from .db import Database


@dataclass
class Context:
    config: Config
    db: Database
    client: Any = None          # Telethon user client (ALT account)
    assistant: Any = None       # Telethon bot client (optional)
    me: Any = None              # ALT account's own user object
    vc: Any = None              # Voice-chat manager (optional, may be None)

    @property
    def prefix(self) -> str:
        return self.config.prefix
