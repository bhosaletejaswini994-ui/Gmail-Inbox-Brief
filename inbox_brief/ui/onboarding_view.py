"""First-run connection screen: editorial intro on the left, Gmail form on the right."""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from ..credentials import secure_store_name
from ..paths import device_name
from .theme import (
    ACTION_TEXT,
    AMBER,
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
    MUTED,
    SUCCESS_TEXT,
    SURFACE,
    SURFACE_ALT,
    sans,
    serif,
)
from .widgets import autowrap, bind_entry_focus


class OnboardingView(ctk.CTkFrame):
    """Collects the Gmail address and Google App Password."""

    def __init__(
        self,
        master,
        *,
        on_connect: Callable[[str, str], None],
        on_open_app_passwords: Callable[[], None],
    ):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self._on_connect = on_connect
        self._on_open_app_passwords = on_open_app_passwords
        self._loading = False
        self._password_visible = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        outer = ctk.CTkFrame(self, fg_color="transparent")
        outer.grid(row=0, column=0, sticky="nsew", padx=(42, 42), pady=(24, 24))
        outer.grid_columnconfigure(0, weight=5, uniform="onboard")
        outer.grid_columnconfigure(1, weight=7, uniform="onboard")
        outer.grid_rowconfigure(0, weight=1)

        self._build_intro(outer)
        self._build_form(outer)

    # ------------------------------------------------------------------ intro

    def _build_intro(self, parent) -> None:
        left = ctk.CTkFrame(parent, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w", padx=(0, 30))

        eyebrow = ctk.CTkLabel(
            left,
            text="YOUR DAILY EMAIL DIGEST",
            font=sans(10, "bold"),
            text_color=ACTION_TEXT,
            anchor="w",
        )
        eyebrow.pack(fill="x", pady=(0, 12))

        heading = ctk.CTkLabel(
            left,
            text="Your inbox, distilled into one calm daily read.",
            font=serif(34),
            text_color=INK,
            justify="left",
            anchor="w",
            wraplength=320,
        )
        heading.pack(fill="x")
        autowrap(heading, left, initial=320, min_width=250)

        intro = ctk.CTkLabel(
            left,
            text=(
                "Inbox Brief connects to your Gmail, reads today's messages the "
                "moment you open it, and hands you a short brief you can finish "
                "with your morning coffee."
            ),
            font=sans(13),
            text_color=MUTED,
            justify="left",
            anchor="w",
            wraplength=320,
        )
        intro.pack(fill="x", pady=(14, 26))
        autowrap(intro, left, initial=320, min_width=250)

        features = [
            (
                "01",
                "Connect securely",
                f"Sign in with a Google App Password. It stays in the {secure_store_name()} — never in a file.",
            ),
            (
                "02",
                "Open, and it's done",
                "Every launch reads today's inbox and pulls out what actually matters.",
            ),
            (
                "03",
                "Act with clarity",
                "See the gist, action items and deadlines in under a minute.",
            ),
        ]
        for number, title, description in features:
            row = ctk.CTkFrame(left, fg_color="transparent")
            row.pack(fill="x", pady=(0, 15))
            row.grid_columnconfigure(1, weight=1)
            num = ctk.CTkLabel(
                row,
                text=number,
                font=sans(10, "bold"),
                text_color="#B07A34",
                width=28,
                height=22,
                anchor="nw",
            )
            num.grid(row=0, column=0, sticky="nw", padx=(0, 4))
            text_col = ctk.CTkFrame(row, fg_color="transparent")
            text_col.grid(row=0, column=1, sticky="ew")
            title_label = ctk.CTkLabel(
                text_col,
                text=title,
                font=sans(13, "bold"),
                text_color=INK,
                anchor="w",
                justify="left",
            )
            title_label.pack(fill="x")
            desc_label = ctk.CTkLabel(
                text_col,
                text=description,
                font=sans(12),
                text_color=MUTED,
                anchor="w",
                justify="left",
                wraplength=270,
            )
            desc_label.pack(fill="x", pady=(2, 0))
            autowrap(desc_label, text_col, initial=270, min_width=190)

        divider = ctk.CTkFrame(left, height=1, fg_color=LINE)
        divider.pack(fill="x", pady=(4, 14))
        divider.pack_propagate(False)

        privacy_row = ctk.CTkFrame(left, fg_color="transparent")
        privacy_row.pack(fill="x")
        privacy_row.grid_columnconfigure(1, weight=1)
        dot = ctk.CTkLabel(
            privacy_row,
            text="●",
            font=sans(9),
            text_color=SUCCESS_TEXT,
            width=16,
            height=20,
            anchor="nw",
        )
        dot.grid(row=0, column=0, sticky="nw", pady=(2, 0))
        private_label = ctk.CTkLabel(
            privacy_row,
            text=(
                f"Private by design. Summaries are generated on your {device_name()} — no "
                "third-party AI service ever sees your email."
            ),
            font=sans(11),
            text_color=MUTED,
            justify="left",
            anchor="w",
            wraplength=280,
        )
        private_label.grid(row=0, column=1, sticky="ew")
        autowrap(private_label, privacy_row, margin=20, initial=280, min_width=190)

    # ------------------------------------------------------------------- form

    def _build_form(self, parent) -> None:
        card = ctk.CTkFrame(
            parent,
            fg_color=SURFACE,
            corner_radius=22,
            border_width=1,
            border_color=LINE,
        )
        card.grid(row=0, column=1, sticky="ew")

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=30, pady=(24, 20))

        title = ctk.CTkLabel(
            inner,
            text="Connect your Gmail",
            font=serif(25, "bold"),
            text_color=INK,
            anchor="w",
            justify="left",
        )
        title.pack(fill="x")

        subtitle = ctk.CTkLabel(
            inner,
            text="Use a Google App Password. Your regular Gmail password is never shared with Inbox Brief.",
            font=sans(12),
            text_color=MUTED,
            justify="left",
            anchor="w",
            wraplength=380,
        )
        subtitle.pack(fill="x", pady=(5, 16))
        autowrap(subtitle, inner, initial=380, min_width=250)

        # Gmail address
        email_label = ctk.CTkLabel(
            inner,
            text="Gmail address",
            font=sans(11, "bold"),
            text_color=INK_SOFT,
            anchor="w",
            height=18,
        )
        email_label.pack(fill="x")
        self.email_entry = ctk.CTkEntry(
            inner,
            placeholder_text="you@gmail.com",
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
        self.email_entry.pack(fill="x", pady=(5, 12))
        bind_entry_focus(self.email_entry)

        # App password
        password_label = ctk.CTkLabel(
            inner,
            text="Google App Password",
            font=sans(11, "bold"),
            text_color=INK_SOFT,
            anchor="w",
            height=18,
        )
        password_label.pack(fill="x")
        password_row = ctk.CTkFrame(inner, fg_color="transparent")
        password_row.pack(fill="x", pady=(5, 4))
        password_row.grid_columnconfigure(0, weight=1)
        self.password_entry = ctk.CTkEntry(
            password_row,
            placeholder_text="16-character App Password",
            show="•",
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
        self.password_entry.grid(row=0, column=0, sticky="ew")
        bind_entry_focus(self.password_entry)
        self.show_pw_btn = ctk.CTkButton(
            password_row,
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

        password_hint = ctk.CTkLabel(
            inner,
            text="Usually 16 letters. Spaces are removed automatically.",
            font=sans(10),
            text_color=FAINT,
            anchor="w",
            height=16,
        )
        password_hint.pack(fill="x", pady=(0, 11))

        # Help box
        info = ctk.CTkFrame(inner, fg_color=SURFACE_ALT, corner_radius=12)
        info.pack(fill="x")
        info_inner = ctk.CTkFrame(info, fg_color="transparent")
        info_inner.pack(fill="x", padx=14, pady=(10, 8))
        info_title = ctk.CTkLabel(
            info_inner,
            text="Where do I get an App Password?",
            font=sans(11, "bold"),
            text_color=INK,
            anchor="w",
            justify="left",
        )
        info_title.pack(fill="x")
        steps = ctk.CTkLabel(
            info_inner,
            text=(
                "1. Turn on 2-Step Verification for your Google Account.\n"
                "2. Create an App Password at myaccount.google.com/apppasswords.\n"
                "3. Paste the 16-character password above."
            ),
            font=sans(11),
            text_color=MUTED,
            justify="left",
            anchor="w",
            wraplength=360,
        )
        steps.pack(fill="x", pady=(5, 4))
        autowrap(steps, info_inner, initial=360, min_width=230)
        link_btn = ctk.CTkButton(
            info_inner,
            text="Open Google App Passwords  ↗",
            command=self._on_open_app_passwords,
            height=26,
            width=220,
            corner_radius=8,
            border_width=0,
            fg_color="transparent",
            hover_color="#ECE6DA",
            text_color=FOREST,
            font=sans(11, "bold", underline=True),
            anchor="w",
        )
        link_btn.pack(anchor="w", pady=(0, 0))

        # Inline error (hidden until needed)
        self._error_frame = ctk.CTkFrame(inner, fg_color=DANGER_SOFT, corner_radius=10)
        self._error_label = ctk.CTkLabel(
            self._error_frame,
            text="",
            font=sans(11),
            text_color=DANGER_TEXT,
            justify="left",
            anchor="w",
            wraplength=350,
        )
        self._error_label.pack(fill="x", padx=12, pady=8)
        autowrap(self._error_label, self._error_frame, margin=24, initial=350, min_width=220)

        self.connect_btn = ctk.CTkButton(
            inner,
            text="Connect Gmail",
            command=self._submit,
            height=44,
            corner_radius=12,
            border_width=0,
            fg_color=FOREST,
            hover_color=FOREST_2,
            text_color="#FFFFFF",
            text_color_disabled="#C9D6CF",
            font=sans(14, "bold"),
        )
        self.connect_btn.pack(fill="x", pady=(14, 9))

        caption = ctk.CTkLabel(
            inner,
            text=f"Reads with Gmail IMAP · Sends with Gmail SMTP\nApp Password stored in the {secure_store_name()}",
            font=sans(10),
            text_color=FAINT,
            justify="center",
            anchor="center",
        )
        caption.pack(fill="x")

        self.email_entry.bind("<Return>", lambda _e: self.password_entry.focus_set())
        self.password_entry.bind("<Return>", lambda _e: self._submit())

    # ---------------------------------------------------------------- actions

    def focus_email(self) -> None:
        try:
            self.email_entry.focus_set()
        except Exception:
            pass

    def _toggle_password(self) -> None:
        self._password_visible = not self._password_visible
        self.password_entry.configure(show="" if self._password_visible else "•")
        self.show_pw_btn.configure(text="Hide" if self._password_visible else "Show")

    def _submit(self) -> None:
        if self._loading:
            return
        email = self.email_entry.get()
        password = self.password_entry.get()
        self.clear_error()
        self._on_connect(email, password)

    def clear_error(self) -> None:
        self._error_label.configure(text="")
        self._error_frame.pack_forget()

    def show_error(self, message: str) -> None:
        self._error_label.configure(text=message)
        self._error_frame.pack(fill="x", pady=(12, 0), before=self.connect_btn)

    def set_loading(self, loading: bool) -> None:
        self._loading = loading
        if loading:
            self.connect_btn.configure(text="Connecting to Gmail…", state="disabled")
            self.show_pw_btn.configure(state="disabled")
        else:
            self.connect_btn.configure(text="Connect Gmail", state="normal")
            self.show_pw_btn.configure(state="normal")
