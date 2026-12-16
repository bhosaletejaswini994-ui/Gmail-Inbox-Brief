"""Visual language for Inbox Brief: warm paper, deep forest, amber accents."""

from __future__ import annotations

import sys

import customtkinter as ctk

# Surfaces
BG = "#F4F1EA"
SURFACE = "#FFFFFF"
SURFACE_ALT = "#FAF8F3"
FIELD_BG = "#FAF8F3"
LINE = "#E5E0D5"
LINE_SOFT = "#EFEBE3"

# Text
INK = "#14231C"
INK_SOFT = "#39473F"
MUTED = "#66736B"
FAINT = "#8A958D"

# Brand
FOREST = "#143D2F"
FOREST_2 = "#1F5140"
FOREST_DARK = "#0F2C22"
FOREST_MUTED = "#A9C6B8"
FOREST_TEXT = "#FBF8F1"
AMBER = "#F2B45E"
AMBER_HOVER = "#F6C47A"
AMBER_SOFT = "#FBEFD9"
AMBER_TEXT = "#7A4E12"

# Semantic
ACTION = "#B24E2E"
ACTION_TEXT = "#A54426"
ACTION_SOFT = "#FAE7DE"
SUCCESS = "#2C7A58"
SUCCESS_TEXT = "#1F5C45"
SUCCESS_SOFT = "#E8F2EC"
DANGER_TEXT = "#8E3C24"
DANGER_SOFT = "#FBEAE5"

# Sidebar
SIDEBAR = "#102F24"
SIDEBAR_ACTIVE = "#1D4B3A"
SIDEBAR_HOVER = "#183E30"
SIDEBAR_TEXT = "#D7E5DE"
SIDEBAR_MUTED = "#8FAF9F"
SIDEBAR_CARD = "#173D2F"
SIDEBAR_BORDER = "#2A5545"

# Scrollbars
SCROLL_THUMB = "#D3CDC1"
SCROLL_THUMB_HOVER = "#B8B1A4"

FONT_SANS = "Segoe UI" if sys.platform == "win32" else "Avenir Next"
FONT_SERIF = "Georgia"

SIDEBAR_WIDTH = 252

AVATAR_PALETTE: list[tuple[str, str]] = [
    ("#1F5C45", "#DDEFE5"),
    ("#2D5B7A", "#E2EEF7"),
    ("#614B85", "#EEE8F7"),
    ("#8A5C19", "#F9ECD8"),
    ("#8F4869", "#F6E7EE"),
    ("#3E5A66", "#E6EEF1"),
]


def sans(size: int, weight: str = "normal", underline: bool = False) -> ctk.CTkFont:
    return ctk.CTkFont(family=FONT_SANS, size=size, weight=weight, underline=underline)


def serif(size: int, weight: str = "normal") -> ctk.CTkFont:
    return ctk.CTkFont(family=FONT_SERIF, size=size, weight=weight)


def avatar_colors(key: str) -> tuple[str, str]:
    index = sum(ord(ch) for ch in (key or "?")) % len(AVATAR_PALETTE)
    return AVATAR_PALETTE[index]
