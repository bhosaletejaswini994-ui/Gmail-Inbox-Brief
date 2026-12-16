"""Filesystem locations for app data and bundled resources."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from . import APP_NAME

DATA_DIR_ENV = "INBOX_BRIEF_DATA_DIR"


def is_windows(platform: str | None = None) -> bool:
    return (platform if platform is not None else sys.platform) == "win32"


def device_name(platform: str | None = None) -> str:
    """A friendly name for the current computer, used in UI copy."""

    return "PC" if is_windows(platform) else "Mac"


def platform_name(platform: str | None = None) -> str:
    value = platform if platform is not None else sys.platform
    if value == "win32":
        return "Windows"
    if value == "darwin":
        return "macOS"
    return "desktop"


def project_root() -> Path:
    """The source checkout root when running from Python."""

    return Path(__file__).resolve().parent.parent


def app_data_dir() -> Path:
    """Writable folder for settings and the cached digest.

    macOS: ~/Library/Application Support/Inbox Brief
    Windows: %APPDATA%\\Inbox Brief
    Linux:   $XDG_DATA_HOME/Inbox Brief (development convenience)

    The env override makes isolated tests and demo runs easy.
    """

    override = os.environ.get(DATA_DIR_ENV)
    if override:
        return Path(override).expanduser()

    if is_windows():
        base = os.environ.get("APPDATA")
        return (Path(base) if base else Path.home() / "AppData" / "Roaming") / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME

    base = os.environ.get("XDG_DATA_HOME")
    return (Path(base) if base else Path.home() / ".local" / "share") / APP_NAME


def resource_path(*parts: str) -> Path:
    """Find a bundled resource in development and inside a PyInstaller .app."""

    relative = Path(*parts)
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / relative)
            candidates.append(Path(meipass).parent / "Resources" / relative)
        executable_dir = Path(sys.executable).resolve().parent
        candidates.append(executable_dir.parent / "Resources" / relative)
    candidates.append(project_root() / relative)
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[-1]
