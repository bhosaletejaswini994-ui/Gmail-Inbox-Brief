"""Settings: connection details, launch behavior, privacy and data location."""

from __future__ import annotations

from pathlib import Path
from tkinter import messagebox
from typing import Callable

import customtkinter as ctk

from .. import __version__
from ..credentials import secure_store_name
from ..paths import app_data_dir, device_name, platform_name
from ..storage import Settings
from .theme import (
    AMBER_SOFT,
    BG,
    DANGER_SOFT,
    DANGER_TEXT,
    FAINT,
    FIELD_BG,
    FOREST,
    FOREST_2,
    INK,
    INK_SOFT,
    LINE,
    LINE_SOFT,
    MUTED,
    SCROLL_THUMB,
    SCROLL_THUMB_HOVER,
    SUCCESS_SOFT,
    SUCCESS_TEXT,
    SURFACE,
    SURFACE_ALT,
    sans,
    serif,
)
from .widgets import autowrap, bind_entry_focus, make_pill


class SettingsView(ctk.CTkFrame):
    """Lets the reader update their account, delivery address or App Password."""

    def __init__(
        self,
        master,
        *,
        settings: Settings,
        on_save: Callable[[str, str | None, str], None],
        on_disconnect: Callable[[], None],
        on_open_app_passwords: Callable[[], None],
    ):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self._settings = settings
        self._on_save = on_save
        self._on_disconnect = on_disconnect
        self._on_open_app_passwords = on_open_app_passwords
        self._loading = False
        self._password_visible = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_header()
        self._build_body(settings)

    # ----------------------------------------------------------------- header

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew", padx=(32, 32), pady=(24, 12))
        ctk.CTkLabel(
            header,
            text="PREFERENCES",
            font=sans(10, "bold"),
            text_color=MUTED,
            height=18,
            anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text="Settings",
            font=serif(30, "bold"),
            text_color=INK,
            anchor="w",
        ).pack(anchor="w", pady=(1, 0))
        ctk.CTkLabel(
            header,
            text="Manage your Gmail connection and see exactly how your data is handled.",
            font=sans(12),
            text_color=MUTED,
            anchor="w",
        ).pack(anchor="w", pady=(3, 0))

    # ------------------------------------------------------------------- body

    def _build_body(self, settings: Settings) -> None:
        scroll = ctk.CTkScrollableFrame(
            self,
            fg_color=BG,
            corner_radius=0,
            border_width=0,
            scrollbar_fg_color=BG,
            scrollbar_button_color=SCROLL_THUMB,
            scrollbar_button_hover_color=SCROLL_THUMB_HOVER,
        )
        scroll.grid(row=1, column=0, sticky="nsew")
        inner = ctk.CTkFrame(scroll, fg_color="transparent")
        inner.pack(fill="x", expand=True, padx=(32, 24), pady=(2, 22))

        self._build_connection_card(inner, settings)
        self._build_launch_card(inner)
        self._build_privacy_card(inner)

        ctk.CTkLabel(
            inner,
            text=f"Inbox Brief {__version__}  ·  Built with Python & CustomTkinter  ·  Made for {platform_name()}",
            font=sans(10),
            text_color=FAINT,
            justify="center",
        ).pack(fill="x", pady=(4, 4))

    def _card(self, parent) -> tuple[ctk.CTkFrame, ctk.CTkFrame]:
        card = ctk.CTkFrame(
            parent, fg_color=SURFACE, corner_radius=18, border_width=1, border_color=LINE
        )
        card.pack(fill="x", pady=(0, 16))
        pad = ctk.CTkFrame(card, fg_color="transparent")
        pad.pack(fill="x", padx=24, pady=(19, 19))
        return card, pad

    def _label(self, parent, text: str) -> ctk.CTkLabel:
        label = ctk.CTkLabel(
            parent,
            text=text,
            font=sans(11, "bold"),
            text_color=INK_SOFT,
            anchor="w",
            height=18,
        )
        label.pack(fill="x")
        return label

    def _entry(self, parent, *, value: str = "", placeholder: str = "") -> ctk.CTkEntry:
        entry = ctk.CTkEntry(
            parent,
            placeholder_text=placeholder,
            height=42,
            corner_radius=10,
            border_width=1,
            border_color=LINE,
            fg_color=FIELD_BG,
            bg_color=SURFACE,
            text_color=INK,
            placeholder_text_color=FAINT,
            font=sans(13),
        )
        if value:
            entry.insert(0, value)
        bind_entry_focus(entry)
        return entry

    def _hint(self, parent, text: str) -> ctk.CTkLabel:
        label = ctk.CTkLabel(
            parent,
            text=text,
            font=sans(10),
            text_color=FAINT,
            justify="left",
            anchor="w",
            wraplength=600,
        )
        label.pack(fill="x", pady=(4, 0))
        autowrap(label, parent, initial=600, min_width=240)
        return label

    # ---------------------------------------------------------- connection card

    def _build_connection_card(self, parent, settings: Settings) -> None:
        _, pad = self._card(parent)

        head = ctk.CTkFrame(pad, fg_color="transparent")
        head.pack(fill="x")
        ctk.CTkLabel(
            head,
            text="Gmail connection",
            font=serif(19, "bold"),
            text_color=INK,
            anchor="w",
        ).pack(side="left")
        make_pill(head, "Connected", bg=SUCCESS_SOFT, fg=SUCCESS_TEXT, size=9).pack(
            side="left", padx=(10, 0), pady=(3, 0)
        )

        note = ctk.CTkLabel(
            pad,
            text=(
                "Inbox Brief reads today's inbox over Gmail IMAP and sends your digest "
                "over Gmail SMTP. Both use the Gmail address and App Password below."
            ),
            font=sans(12),
            text_color=MUTED,
            justify="left",
            anchor="w",
            wraplength=620,
        )
        note.pack(fill="x", pady=(6, 15))
        autowrap(note, pad, initial=620, min_width=240)

        self._label(pad, "Gmail address")
        self.email_entry = self._entry(pad, value=settings.email)
        self.email_entry.pack(fill="x", pady=(5, 12))

        self._label(pad, "App password")
        pw_row = ctk.CTkFrame(pad, fg_color="transparent")
        pw_row.pack(fill="x", pady=(5, 0))
        pw_row.grid_columnconfigure(0, weight=1)
        self.password_entry = self._entry(
            pw_row, placeholder="Leave blank to keep current App Password"
        )
        self.password_entry.configure(show="•")
        self.password_entry.grid(row=0, column=0, sticky="ew")
        self.show_pw_btn = ctk.CTkButton(
            pw_row,
            text="Show",
            command=self._toggle_password,
            width=56,
            height=42,
            corner_radius=10,
            border_width=0,
            fg_color="transparent",
            hover_color="#F1ECE2",
            text_color=FOREST,
            bg_color=SURFACE,
            font=sans(11, "bold"),
        )
        self.show_pw_btn.grid(row=0, column=1, sticky="e", padx=(6, 0))
        self._hint(
            pad,
            "Only needed if you change your Gmail address or want to replace the saved App Password. "
            "A new address needs its own 16-character App Password.",
        )

        self._send_label = self._label(pad, "Send digests to")
        self._send_label.pack_configure(pady=(13, 0))
        self.send_to_entry = self._entry(pad, value=settings.send_to)
        self.send_to_entry.pack(fill="x", pady=(5, 0))
        self._hint(pad, "Defaults to your Gmail address. Use any address where you'd like the digest delivered.")

        # Inline message (hidden until there is something to say)
        self._message_frame = ctk.CTkFrame(pad, fg_color=SUCCESS_SOFT, corner_radius=10)
        self._message_label = ctk.CTkLabel(
            self._message_frame,
            text="",
            font=sans(11),
            text_color=SUCCESS_TEXT,
            justify="left",
            anchor="w",
            wraplength=600,
        )
        self._message_label.pack(fill="x", padx=12, pady=8)
        autowrap(self._message_label, self._message_frame, margin=24, initial=600, min_width=240)

        self._buttons_row = ctk.CTkFrame(pad, fg_color="transparent")
        self._buttons_row.pack(fill="x", pady=(15, 0))
        self.save_btn = ctk.CTkButton(
            self._buttons_row,
            text="Save changes",
            command=self._save_clicked,
            width=150,
            height=42,
            corner_radius=11,
            border_width=0,
            fg_color=FOREST,
            hover_color=FOREST_2,
            text_color="#FFFFFF",
            text_color_disabled="#C9D6CF",
            font=sans(13, "bold"),
        )
        self.save_btn.pack(side="left")
        self.disconnect_btn = ctk.CTkButton(
            self._buttons_row,
            text="Disconnect Gmail",
            command=self._disconnect_clicked,
            width=158,
            height=42,
            corner_radius=11,
            border_width=1,
            border_color="#E4C5BA",
            fg_color="transparent",
            hover_color=DANGER_SOFT,
            text_color=DANGER_TEXT,
            text_color_disabled=FAINT,
            font=sans(12, "bold"),
        )
        self.disconnect_btn.pack(side="right")

        self._form_footer = ctk.CTkLabel(
            pad,
            text="We verify new credentials with Gmail before saving anything.",
            font=sans(10),
            text_color=FAINT,
            anchor="w",
        )
        self._form_footer.pack(fill="x", pady=(9, 0))

        self.password_entry.bind("<Return>", lambda _e: self._save_clicked())
        self.email_entry.bind("<Return>", lambda _e: self.password_entry.focus_set())
        self.send_to_entry.bind("<Return>", lambda _e: self._save_clicked())

    # -------------------------------------------------------------- launch card

    def _build_launch_card(self, parent) -> None:
        _, pad = self._card(parent)
        head = ctk.CTkFrame(pad, fg_color="transparent")
        head.pack(fill="x")
        ctk.CTkLabel(
            head,
            text="On launch",
            font=serif(19, "bold"),
            text_color=INK,
            anchor="w",
        ).pack(side="left")
        make_pill(head, "Always on", bg=AMBER_SOFT, fg="#8A5C19", size=9).pack(
            side="left", padx=(10, 0), pady=(3, 0)
        )

        row = ctk.CTkFrame(pad, fg_color="transparent")
        row.pack(fill="x", pady=(12, 0))
        row.grid_columnconfigure(1, weight=1)
        badge = ctk.CTkLabel(
            row,
            text="✓",
            width=28,
            height=28,
            corner_radius=14,
            fg_color="#F7E7C9",
            text_color="#7A4E12",
            font=sans(12, "bold"),
        )
        badge.grid(row=0, column=0, sticky="nw", padx=(0, 11), pady=(1, 0))
        text_col = ctk.CTkFrame(row, fg_color="transparent")
        text_col.grid(row=0, column=1, sticky="ew")
        ctk.CTkLabel(
            text_col,
            text="Summarize today's inbox automatically",
            font=sans(13, "bold"),
            text_color=INK,
            anchor="w",
        ).pack(fill="x")
        desc = ctk.CTkLabel(
            text_col,
            text=(
                "Every time Inbox Brief opens, it fetches today's emails and builds a "
                "fresh brief. You can also refresh whenever you like from the main screen."
            ),
            font=sans(12),
            text_color=MUTED,
            justify="left",
            anchor="w",
            wraplength=600,
        )
        desc.pack(fill="x", pady=(3, 0))
        autowrap(desc, text_col, initial=600, min_width=240)

    # ------------------------------------------------------------- privacy card

    def _build_privacy_card(self, parent) -> None:
        _, pad = self._card(parent)
        ctk.CTkLabel(
            pad,
            text="Privacy & security",
            font=serif(19, "bold"),
            text_color=INK,
            anchor="w",
        ).pack(fill="x")
        sub = ctk.CTkLabel(
            pad,
            text="A local-first design you can verify.",
            font=sans(12),
            text_color=MUTED,
            anchor="w",
        )
        sub.pack(fill="x", pady=(4, 10))

        points = [
            (
                "App Password, never your Google password",
                f"Your 16-character App Password is kept in the {secure_store_name()}. It is only sent to Google for authentication.",
            ),
            (
                "Read-only inbox access",
                "Inbox Brief opens INBOX read-only and uses BODY.PEEK[] so messages are never marked as read or changed.",
            ),
            (
                f"Summaries stay on your {device_name()}",
                "Gists, action items and deadlines are extracted locally by transparent rules. No email text is sent to a third-party AI service.",
            ),
            (
                "Email leaves only when you ask",
                "Clicking Email digest sends the brief through Gmail SMTP to your chosen address. Nothing is sent automatically.",
            ),
            (
                "Local cache",
                "Today's brief is saved in Application Support so an offline launch isn't empty. Disconnecting Gmail deletes it.",
            ),
        ]
        for title, description in points:
            row = ctk.CTkFrame(pad, fg_color="transparent")
            row.pack(fill="x", pady=(0, 10))
            row.grid_columnconfigure(1, weight=1)
            check = ctk.CTkLabel(
                row,
                text="✓",
                font=sans(11, "bold"),
                text_color=SUCCESS_TEXT,
                width=18,
                height=20,
                anchor="nw",
            )
            check.grid(row=0, column=0, sticky="nw", padx=(0, 7))
            text_col = ctk.CTkFrame(row, fg_color="transparent")
            text_col.grid(row=0, column=1, sticky="ew")
            ctk.CTkLabel(
                text_col,
                text=title,
                font=sans(12, "bold"),
                text_color=INK,
                anchor="w",
                justify="left",
            ).pack(fill="x")
            desc = ctk.CTkLabel(
                text_col,
                text=description,
                font=sans(11),
                text_color=MUTED,
                justify="left",
                anchor="w",
                wraplength=590,
            )
            desc.pack(fill="x", pady=(2, 0))
            autowrap(desc, text_col, initial=590, min_width=230)

        divider = ctk.CTkFrame(pad, height=1, fg_color=LINE_SOFT)
        divider.pack(fill="x", pady=(4, 10))
        divider.pack_propagate(False)

        link_btn = ctk.CTkButton(
            pad,
            text="Open Google App Passwords  ↗",
            command=self._on_open_app_passwords,
            height=28,
            width=230,
            corner_radius=8,
            border_width=0,
            fg_color="transparent",
            hover_color="#F1ECE2",
            text_color=FOREST,
            font=sans(11, "bold", underline=True),
            anchor="w",
        )
        link_btn.pack(anchor="w")

        data_dir = str(app_data_dir())
        try:
            home = str(Path.home())
            display_dir = "~" + data_dir[len(home):] if data_dir.startswith(home) else data_dir
        except Exception:
            display_dir = data_dir
        ctk.CTkLabel(
            pad,
            text=f"Data folder: {display_dir}",
            font=sans(10),
            text_color=FAINT,
            anchor="w",
            justify="left",
            wraplength=600,
        ).pack(fill="x", pady=(8, 0))

    # ----------------------------------------------------------------- actions

    def _toggle_password(self) -> None:
        self._password_visible = not self._password_visible
        self.password_entry.configure(show="" if self._password_visible else "•")
        self.show_pw_btn.configure(text="Hide" if self._password_visible else "Show")

    def clear_message(self) -> None:
        self._message_label.configure(text="")
        self._message_frame.pack_forget()

    def show_message(self, text: str, kind: str = "ok") -> None:
        if kind == "error":
            bg, fg = DANGER_SOFT, DANGER_TEXT
        elif kind == "info":
            bg, fg = AMBER_SOFT, "#7A4E12"
        else:
            bg, fg = SUCCESS_SOFT, SUCCESS_TEXT
        self._message_frame.configure(fg_color=bg)
        self._message_label.configure(text=text, text_color=fg)
        self._message_frame.pack(fill="x", pady=(13, 0), before=self._buttons_row)

    def set_loading(self, loading: bool) -> None:
        self._loading = loading
        if loading:
            self.save_btn.configure(text="Saving & checking…", state="disabled")
            self.disconnect_btn.configure(state="disabled")
        else:
            self.save_btn.configure(text="Save changes", state="normal")
            self.disconnect_btn.configure(state="normal")

    def _save_clicked(self) -> None:
        if self._loading:
            return
        self.clear_message()
        email = self.email_entry.get()
        raw_password = self.password_entry.get()
        new_password = raw_password if raw_password.strip() else None
        send_to = self.send_to_entry.get()
        self._on_save(email, new_password, send_to)

    def _disconnect_clicked(self) -> None:
        if self._loading:
            return
        confirmed = messagebox.askyesno(
            "Disconnect Gmail",
            "Disconnect this Gmail account?\n\n"
            f"This removes the saved App Password from the {secure_store_name()} and deletes "
            "your local settings and cached brief.",
            parent=self.winfo_toplevel(),
            icon="warning",
        )
        if not confirmed:
            return
        self.clear_message()
        self.set_loading(True)
        self._on_disconnect()
