"""Small reusable CustomTkinter helpers shared by the views."""

from __future__ import annotations

import customtkinter as ctk

from ..paths import resource_path
from .theme import (
    FIELD_BG,
    FOREST,
    LINE,
    SCROLL_THUMB,
    SCROLL_THUMB_HOVER,
    sans,
)


def autowrap(
    label: ctk.CTkLabel,
    container,
    *,
    margin: int = 0,
    min_width: int = 120,
    initial: int = 420,
) -> None:
    """Keep ``label``'s wraplength in sync with its container's width.

    Bind on the *container*, not the label, so resizing the label's own height
    never feeds back into the wrap calculation.
    """

    label.configure(wraplength=initial, justify="left", anchor="w")
    state = {"width": initial}

    def _on_configure(event) -> None:
        width = max(min_width, int(event.width) - margin)
        if abs(width - state["width"]) > 2:
            state["width"] = width
            try:
                label.configure(wraplength=width)
            except Exception:
                pass

    container.bind("<Configure>", _on_configure, add="+")


def make_pill(
    parent,
    text: str,
    *,
    bg: str,
    fg: str,
    size: int = 9,
    weight: str = "bold",
    padx: int = 8,
    pady: int = 3,
) -> ctk.CTkFrame:
    """A small rounded label such as ``ACTION NEEDED`` or ``DUE FRIDAY``."""

    frame = ctk.CTkFrame(parent, fg_color=bg, corner_radius=9)
    label = ctk.CTkLabel(
        frame,
        text=text.upper(),
        font=sans(size, weight),
        text_color=fg,
        height=16,
        fg_color="transparent",
    )
    label.pack(padx=padx, pady=pady)
    return frame


def bind_entry_focus(
    entry: ctk.CTkEntry,
    *,
    normal_border: str = LINE,
    focus_border: str = FOREST,
    normal_bg: str = FIELD_BG,
    focus_bg: str = "#FFFFFF",
) -> None:
    def _focus_in(_event=None) -> None:
        try:
            entry.configure(border_color=focus_border, fg_color=focus_bg)
        except Exception:
            pass

    def _focus_out(_event=None) -> None:
        try:
            entry.configure(border_color=normal_border, fg_color=normal_bg)
        except Exception:
            pass

    entry.bind("<FocusIn>", _focus_in, add="+")
    entry.bind("<FocusOut>", _focus_out, add="+")


def style_scroll(scroll: ctk.CTkScrollableFrame) -> None:
    """Quiet scrollbar colours (the frame's fg_color is set by the caller)."""

    try:
        scroll.configure(
            scrollbar_button_color=SCROLL_THUMB,
            scrollbar_button_hover_color=SCROLL_THUMB_HOVER,
        )
    except Exception:
        pass


def ellipsize_middle(text: str, max_len: int = 26) -> str:
    text = (text or "").strip()
    if len(text) <= max_len:
        return text
    if "@" in text:
        local, domain = text.split("@", 1)
        keep = max_len - len(domain) - 2
        if keep >= 2:
            return f"{local[:keep]}…@{domain}"
    return text[: max_len - 1] + "…"


def ellipsize_end(text: str, max_len: int = 30) -> str:
    text = (text or "").strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def load_ctk_image(*parts: str, size: tuple[int, int]) -> ctk.CTkImage | None:
    """Load a PNG as a CTkImage, returning ``None`` if assets are unavailable."""

    try:
        from PIL import Image

        path = resource_path(*parts)
        image = Image.open(path).convert("RGBA")
        return ctk.CTkImage(light_image=image, dark_image=image, size=size)
    except Exception:
        return None


def load_window_icon(*parts: str, size: int = 64):
    """Return an ImageTk.PhotoImage for the window icon, or ``None``."""

    try:
        from PIL import Image, ImageTk

        path = resource_path(*parts)
        image = Image.open(path).convert("RGBA").resize((size, size))
        return ImageTk.PhotoImage(image)
    except Exception:
        return None
