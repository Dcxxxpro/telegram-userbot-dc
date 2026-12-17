"""Safe self-update from Dc's OWN GitHub repo only.

Rules (never weakened):
- Only the repo URL in UPDATE_REPO_URL (.env) is ever pulled.
- The git 'origin' remote must match that URL, else we refuse.
- Fast-forward only. No force, no other branches/remotes, no curl|bash.
- Tests + compileall must pass BEFORE restart.
- On any failure we roll back to the previous commit and keep running.
- Nothing auto-installs unless Dc explicitly sets AUTO_UPDATE_INSTALL=true.
"""
from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _git(*args: str, timeout: int = 120) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        capture_output=True, text=True, timeout=timeout,
    )
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def _normalize(url: str) -> str:
    return url.strip().rstrip("/").removesuffix(".git").lower()


def check_remote_allowed(config) -> tuple[bool, str]:
    if not config.update_repo_url:
        return False, "UPDATE_REPO_URL is empty in .env — updates are disabled."
    if not (ROOT / ".git").exists():
        return False, "This folder is not a git repo yet. See DEPLOY.md (git clone step)."
    code, origin = _git("remote", "get-url", "origin")
    if code != 0 or not origin:
        return False, "No git 'origin' remote found."
    if _normalize(origin) != _normalize(config.update_repo_url):
        return False, (
            "Refusing: git origin does not match UPDATE_REPO_URL in .env.\n"
            f"origin: {origin}\nallowed: {config.update_repo_url}"
        )
    return True, origin


def current_commit() -> str:
    code, out = _git("rev-parse", "--short", "HEAD")
    return out if code == 0 else "unknown"


async def check_for_update(config) -> tuple[bool, str]:
    """Fetch and compare. Returns (update_available, human message)."""
    ok, info = await asyncio.to_thread(check_remote_allowed, config)
    if not ok:
        return False, info
    branch = config.update_branch
    code, out = await asyncio.to_thread(_git, "fetch", "origin", branch)
    if code != 0:
        return False, f"git fetch failed: {out[-300:]}"
    _, local = await asyncio.to_thread(_git, "rev-parse", "HEAD")
    _, remote = await asyncio.to_thread(_git, "rev-parse", f"origin/{branch}")
    if local == remote:
        return False, f"Already up to date ({current_commit()})."
    _, log = await asyncio.to_thread(
        _git, "log", "--oneline", f"HEAD..origin/{branch}")
    return True, f"Update available:\n{log[:800]}"


def _run_tests_sync() -> tuple[bool, str]:
    compile_proc = subprocess.run(
        [sys.executable, "-m", "compileall", "-q", "userbot", "run.py"],
        cwd=ROOT, capture_output=True, text=True, timeout=300,
    )
    if compile_proc.returncode != 0:
        return False, "compileall failed:\n" + (compile_proc.stdout + compile_proc.stderr)[-800:]
    test_proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"],
        cwd=ROOT, capture_output=True, text=True, timeout=300,
    )
    if test_proc.returncode != 0:
        return False, "tests failed:\n" + (test_proc.stdout + test_proc.stderr)[-800:]
    return True, "compileall + tests passed"


async def perform_update(config) -> tuple[bool, str]:
    """Pull (ff-only), test, roll back on failure.
    Returns (success, message). Caller restarts the process on success."""
    from .core_logic import get_version
    before_version, before_commit = get_version(), current_commit()

    available, message = await check_for_update(config)
    if not available:
        return False, message

    branch = config.update_branch
    code, out = await asyncio.to_thread(
        _git, "merge", "--ff-only", f"origin/{branch}")
    if code != 0:
        return False, f"Update refused (not fast-forward?): {out[-300:]}"

    passed, test_info = await asyncio.to_thread(_run_tests_sync)
    if not passed:
        # Roll back to exactly where we were; keep running old code.
        await asyncio.to_thread(_git, "reset", "--hard", before_commit)
        return False, (
            f"❌ Update rolled back to {before_commit} (v{before_version}).\n{test_info}"
        )

    # New dependencies, if any, from our own repo's requirements only.
    pip = subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"],
        cwd=ROOT, capture_output=True, text=True, timeout=600,
    )
    if pip.returncode != 0:
        await asyncio.to_thread(_git, "reset", "--hard", before_commit)
        return False, "❌ pip install failed, rolled back.\n" + (
            pip.stdout + pip.stderr)[-500:]

    return True, (
        f"✅ Updated v{before_version} ({before_commit}) → "
        f"v{get_version()} ({current_commit()}). {test_info}. Restarting…"
    )
