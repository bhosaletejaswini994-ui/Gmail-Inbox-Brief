"""Today's brief: header, hero TL;DR, action items, highlights and the rest of the inbox."""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from ..formatting import (
    category_style,
    format_clock,
    format_eyebrow_date,
    format_long_date,
    format_updated,
)
from ..models import Digest, EmailSummary, split_digest_emails
from ..paths import device_name
from ..text import initials
from .theme import (
    ACTION,
    ACTION_SOFT,
    ACTION_TEXT,
    AMBER,
    AMBER_HOVER,
    AMBER_SOFT,
    AMBER_TEXT,
    BG,
    DANGER_SOFT,
    DANGER_TEXT,
    FAINT,
    FOREST,
    FOREST_2,
    FOREST_DARK,
    FOREST_MUTED,
    FOREST_TEXT,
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
    avatar_colors,
    sans,
    serif,
)
from .widgets import autowrap, ellipsize_end, make_pill


class BriefView(ctk.CTkFrame):
    """Renders loading, error, empty and full-digest states for today's brief."""

    def __init__(
        self,
        master,
        *,
        on_refresh: Callable[[], None],
        on_copy: Callable[[], None],
        on_send: Callable[[], None],
        on_settings: Callable[[], None],
    ):
        super().__init__(master, fg_color=BG, corner_radius=0)
        self._on_refresh = on_refresh
        self._on_copy = on_copy
        self._on_send = on_send
        self._on_settings = on_settings

        self.digest: Digest | None = None
        self._progress: ctk.CTkProgressBar | None = None
        self._copy_btn: ctk.CTkButton | None = None
        self._send_btn: ctk.CTkButton | None = None
        self._feedback_label: ctk.CTkLabel | None = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self._build_header()
        self._build_banner()
        self._body = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self._body.grid(row=2, column=0, sticky="nsew")

    # ----------------------------------------------------------------- header

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        header.grid(row=0, column=0, sticky="ew", padx=(32, 32), pady=(24, 12))
        header.grid_columnconfigure(0, weight=1)

        left = ctk.CTkFrame(header, fg_color="transparent")
        left.grid(row=0, column=0, sticky="w")
        self._eyebrow = ctk.CTkLabel(
            left,
            text="",
            font=sans(10, "bold"),
            text_color=MUTED,
            height=18,
            anchor="w",
        )
        self._eyebrow.pack(anchor="w")
        self._title = ctk.CTkLabel(
            left,
            text="Today's brief",
            font=serif(30, "bold"),
            text_color=INK,
            anchor="w",
        )
        self._title.pack(anchor="w", pady=(1, 0))

        right = ctk.CTkFrame(header, fg_color="transparent")
        right.grid(row=0, column=1, sticky="e")
        self._updated = ctk.CTkLabel(
            right,
            text="",
            font=sans(11),
            text_color=MUTED,
            anchor="e",
        )
        self._updated.pack(side="left", padx=(0, 12))
        self.refresh_btn = ctk.CTkButton(
            right,
            text="↻  Refresh",
            command=self._handle_refresh,
            width=122,
            height=36,
            corner_radius=10,
            border_width=1,
            border_color="#D4CEC2",
            fg_color="transparent",
            hover_color="#E9E4DA",
            text_color=INK,
            text_color_disabled=MUTED,
            font=sans(12, "bold"),
        )
        self.refresh_btn.pack(side="left")

    def _build_banner(self) -> None:
        self._banner = ctk.CTkFrame(self, fg_color=AMBER_SOFT, corner_radius=12)
        self._banner.grid(row=1, column=0, sticky="ew", padx=(32, 32), pady=(0, 10))
        self._banner_label = ctk.CTkLabel(
            self._banner,
            text="",
            font=sans(11),
            text_color=AMBER_TEXT,
            justify="left",
            anchor="w",
            wraplength=700,
        )
        self._banner_label.pack(fill="x", padx=14, pady=9)
        autowrap(self._banner_label, self._banner, margin=32, initial=700, min_width=280)
        self._banner.grid_remove()

    # ----------------------------------------------------------- state helpers

    def _handle_refresh(self) -> None:
        if self.refresh_btn.cget("state") == "disabled":
            return
        self._on_refresh()

    def _clear_progress(self) -> None:
        if self._progress is not None:
            try:
                self._progress.stop()
            except Exception:
                pass
            self._progress = None

    def _clear_body(self) -> None:
        self._clear_progress()
        for child in self._body.winfo_children():
            child.destroy()
        self._copy_btn = None
        self._send_btn = None
        self._feedback_label = None

    def show_banner(self, message: str, kind: str = "warning") -> None:
        if kind == "error":
            bg, fg = DANGER_SOFT, DANGER_TEXT
        else:
            bg, fg = AMBER_SOFT, AMBER_TEXT
        self._banner.configure(fg_color=bg)
        self._banner_label.configure(text=message, text_color=fg)
        self._banner.grid()

    def _clear_banner(self) -> None:
        self._banner.grid_remove()

    def set_refreshing(self, refreshing: bool) -> None:
        try:
            self.refresh_btn.configure(
                state="disabled" if refreshing else "normal",
                text="Refreshing…" if refreshing else "↻  Refresh",
            )
        except Exception:
            pass

    def set_sending(self, sending: bool) -> None:
        if self._send_btn is None:
            return
        try:
            self._send_btn.configure(
                state="disabled" if sending else "normal",
                text="Sending…" if sending else "Email digest",
            )
        except Exception:
            pass

    def set_feedback(self, message: str, kind: str = "ok") -> None:
        if self._feedback_label is None:
            return
        colors = {"ok": "#C9E6D6", "error": "#FFD1C2", "info": "#F3D6A5"}
        try:
            self._feedback_label.configure(
                text=message, text_color=colors.get(kind, colors["ok"])
            )
            self._feedback_label.pack(fill="x", pady=(10, 0))
        except Exception:
            pass

    # ------------------------------------------------------------- public states

    def show_loading(self, today_iso: str | None = None) -> None:
        self.digest = None
        self._eyebrow.configure(text=format_eyebrow_date(today_iso) if today_iso else "TODAY")
        self._title.configure(text="Today's brief")
        self._updated.configure(text="")
        self.set_refreshing(True)
        self._clear_banner()
        self._clear_body()

        outer = ctk.CTkFrame(self._body, fg_color="transparent")
        outer.pack(fill="both", expand=True)
        card = ctk.CTkFrame(
            outer, fg_color=SURFACE, corner_radius=20, border_width=1, border_color=LINE
        )
        card.pack(expand=True, fill="x", padx=8, pady=8)
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=36, pady=(36, 32))

        spark = ctk.CTkLabel(
            inner, text="✦", font=serif(26), text_color=AMBER, height=38
        )
        spark.pack()
        headline = ctk.CTkLabel(
            inner,
            text="Reading today's inbox…",
            font=serif(24, "bold"),
            text_color=INK,
        )
        headline.pack(pady=(6, 6))
        sub = ctk.CTkLabel(
            inner,
            text=(
                "Fetching today's messages and finding what matters. "
                "This usually takes a few seconds."
            ),
            font=sans(12),
            text_color=MUTED,
            justify="center",
            wraplength=460,
        )
        sub.pack()
        autowrap(sub, inner, initial=460, min_width=240)

        progress = ctk.CTkProgressBar(
            inner,
            mode="indeterminate",
            width=220,
            height=6,
            corner_radius=3,
            fg_color=LINE,
            progress_color=FOREST,
            indeterminate_speed=1.2,
        )
        progress.pack(pady=(22, 16))
        progress.start()
        self._progress = progress

        foot = ctk.CTkLabel(
            inner,
            text=f"Reading over Gmail IMAP  ·  Summarizing on this {device_name()}",
            font=sans(10),
            text_color=FAINT,
        )
        foot.pack()

    def show_error(self, message: str, today_iso: str | None = None) -> None:
        self.digest = None
        if today_iso:
            self._eyebrow.configure(text=format_eyebrow_date(today_iso))
        self._title.configure(text="Today's brief")
        self._updated.configure(text="")
        self.set_refreshing(False)
        self._clear_banner()
        self._clear_body()

        outer = ctk.CTkFrame(self._body, fg_color="transparent")
        outer.pack(fill="both", expand=True)
        card = ctk.CTkFrame(
            outer, fg_color=SURFACE, corner_radius=20, border_width=1, border_color=LINE
        )
        card.pack(expand=True, fill="x", padx=8, pady=8)
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=36, pady=(36, 34))

        badge = ctk.CTkLabel(
            inner,
            text="!",
            width=46,
            height=46,
            corner_radius=23,
            fg_color=DANGER_SOFT,
            text_color=ACTION_TEXT,
            font=sans(20, "bold"),
        )
        badge.pack()
        title = ctk.CTkLabel(
            inner,
            text="We couldn't load today's inbox",
            font=serif(24, "bold"),
            text_color=INK,
        )
        title.pack(pady=(14, 8))
        msg = ctk.CTkLabel(
            inner,
            text=message,
            font=sans(12),
            text_color=MUTED,
            justify="center",
            wraplength=500,
        )
        msg.pack()
        autowrap(msg, inner, initial=500, min_width=240)

        buttons = ctk.CTkFrame(inner, fg_color="transparent")
        buttons.pack(pady=(20, 0))
        retry = ctk.CTkButton(
            buttons,
            text="Try again",
            command=self._handle_refresh,
            width=130,
            height=40,
            corner_radius=10,
            border_width=0,
            fg_color=FOREST,
            hover_color=FOREST_2,
            text_color="#FFFFFF",
            font=sans(12, "bold"),
        )
        retry.pack(side="left", padx=(0, 10))
        settings_btn = ctk.CTkButton(
            buttons,
            text="Open settings",
            command=self._on_settings,
            width=132,
            height=40,
            corner_radius=10,
            border_width=1,
            border_color="#D4CEC2",
            fg_color="transparent",
            hover_color="#E9E4DA",
            text_color=INK,
            font=sans(12, "bold"),
        )
        settings_btn.pack(side="left")

    def show_digest(
        self,
        digest: Digest,
        *,
        banner: str | None = None,
        banner_kind: str = "warning",
    ) -> None:
        self.digest = digest
        self.set_refreshing(False)
        self._eyebrow.configure(text=format_eyebrow_date(digest.date) or "TODAY")
        self._title.configure(text="Today's brief")
        self._updated.configure(text=format_updated(digest.generated_at))
        if banner:
            self.show_banner(banner, banner_kind)
        else:
            self._clear_banner()
        self._clear_body()

        if digest.email_count == 0:
            self._build_empty(digest)
        else:
            self._build_content(digest)

    # --------------------------------------------------------------- empty state

    def _build_empty(self, digest: Digest) -> None:
        outer = ctk.CTkFrame(self._body, fg_color="transparent")
        outer.pack(fill="both", expand=True)
        card = ctk.CTkFrame(
            outer, fg_color=SURFACE, corner_radius=22, border_width=1, border_color=LINE
        )
        card.pack(expand=True, fill="x", padx=8, pady=8)
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=40, pady=(42, 36))

        badge = ctk.CTkLabel(
            inner,
            text="✦",
            width=58,
            height=58,
            corner_radius=29,
            fg_color=FOREST,
            text_color=AMBER,
            font=serif(24),
        )
        badge.pack()
        title = ctk.CTkLabel(
            inner, text="A quiet inbox today.", font=serif(27, "bold"), text_color=INK
        )
        title.pack(pady=(16, 8))
        body = ctk.CTkLabel(
            inner,
            text=(
                "No emails have arrived today. Nothing to catch up on — "
                "enjoy the pause."
            ),
            font=sans(12),
            text_color=MUTED,
            justify="center",
            wraplength=440,
        )
        body.pack()
        autowrap(body, inner, initial=440, min_width=240)
        meta = ctk.CTkLabel(
            inner,
            text=f"{format_long_date(digest.date)}  ·  0 emails  ·  0 need action",
            font=sans(11),
            text_color=FAINT,
        )
        meta.pack(pady=(12, 20))
        again = ctk.CTkButton(
            inner,
            text="Check again",
            command=self._handle_refresh,
            width=142,
            height=40,
            corner_radius=10,
            border_width=0,
            fg_color=FOREST,
            hover_color=FOREST_2,
            text_color="#FFFFFF",
            font=sans(12, "bold"),
        )
        again.pack()

    # ------------------------------------------------------------ digest content

    def _build_content(self, digest: Digest) -> None:
        scroll = ctk.CTkScrollableFrame(
            self._body,
            fg_color=BG,
            corner_radius=0,
            border_width=0,
            scrollbar_fg_color=BG,
            scrollbar_button_color=SCROLL_THUMB,
            scrollbar_button_hover_color=SCROLL_THUMB_HOVER,
        )
        scroll.pack(fill="both", expand=True)

        inner = ctk.CTkFrame(scroll, fg_color="transparent")
        inner.pack(fill="x", expand=True, padx=(32, 24), pady=(2, 22))

        self._build_hero(inner, digest)
        self._build_actions(inner, digest)
        primary, secondary = split_digest_emails(digest)
        if primary:
            self._build_highlights(inner, primary)
        if secondary:
            self._build_secondary(inner, secondary)
        elif not primary and digest.email_count:
            # Extremely defensive fallback; split_digest_emails always returns
            # every email in one of the two lists.
            self._build_secondary(inner, digest.emails)

        footer = ctk.CTkLabel(
            inner,
            text=f"Generated locally on your {device_name()}  ·  No third-party AI service saw this email.",
            font=sans(10),
            text_color=FAINT,
            justify="center",
        )
        footer.pack(fill="x", pady=(4, 4))

    def _build_hero(self, parent, digest: Digest) -> None:
        hero = ctk.CTkFrame(parent, fg_color=FOREST, corner_radius=22)
        hero.pack(fill="x", pady=(0, 18))
        pad = ctk.CTkFrame(hero, fg_color="transparent")
        pad.pack(fill="x", padx=26, pady=(20, 18))

        top = ctk.CTkFrame(pad, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(
            top,
            text="TODAY AT A GLANCE",
            font=sans(10, "bold"),
            text_color=FOREST_MUTED,
            height=18,
            anchor="w",
        ).pack(side="left")
        ctk.CTkLabel(
            top, text="✦", font=serif(16), text_color=AMBER, height=18, anchor="e"
        ).pack(side="right")

        tldr = ctk.CTkLabel(
            pad,
            text=digest.tldr,
            font=serif(22),
            text_color=FOREST_TEXT,
            justify="left",
            anchor="w",
            wraplength=620,
        )
        tldr.pack(fill="x", pady=(8, 16))
        autowrap(tldr, pad, initial=620, min_width=260)

        divider = ctk.CTkFrame(pad, height=1, fg_color="#2D5747")
        divider.pack(fill="x", pady=(0, 14))
        divider.pack_propagate(False)

        bottom = ctk.CTkFrame(pad, fg_color="transparent")
        bottom.pack(fill="x")

        stats = ctk.CTkFrame(bottom, fg_color="transparent")
        stats.pack(side="left")
        blocks = [
            (str(digest.email_count), "EMAILS", FOREST_TEXT),
            (
                str(digest.action_count),
                "NEED ACTION",
                AMBER if digest.action_count else FOREST_TEXT,
            ),
            (f"{digest.reading_minutes} min", "READ TIME", FOREST_TEXT),
        ]
        for index, (value, label, color) in enumerate(blocks):
            block = ctk.CTkFrame(stats, fg_color="transparent")
            block.pack(side="left", padx=(0, 22 if index < len(blocks) - 1 else 0))
            ctk.CTkLabel(
                block,
                text=value,
                font=sans(22, "bold"),
                text_color=color,
                height=28,
                anchor="w",
            ).pack(anchor="w")
            ctk.CTkLabel(
                block,
                text=label,
                font=sans(9, "bold"),
                text_color=FOREST_MUTED,
                height=15,
                anchor="w",
            ).pack(anchor="w", pady=(1, 0))

        actions = ctk.CTkFrame(bottom, fg_color="transparent")
        actions.pack(side="right")
        self._copy_btn = ctk.CTkButton(
            actions,
            text="Copy brief",
            command=self._on_copy,
            width=102,
            height=36,
            corner_radius=10,
            border_width=0,
            fg_color="#2B5847",
            hover_color="#386A58",
            text_color="#F3EFE6",
            font=sans(12, "bold"),
        )
        self._copy_btn.pack(side="left", padx=(0, 8))
        self._send_btn = ctk.CTkButton(
            actions,
            text="Email digest",
            command=self._on_send,
            width=114,
            height=36,
            corner_radius=10,
            border_width=0,
            fg_color=AMBER,
            hover_color=AMBER_HOVER,
            text_color=FOREST_DARK,
            text_color_disabled="#6B5735",
            font=sans(12, "bold"),
        )
        self._send_btn.pack(side="left")

        self._feedback_label = ctk.CTkLabel(
            pad,
            text="",
            font=sans(11),
            text_color="#C9E6D6",
            justify="left",
            anchor="w",
            wraplength=620,
        )
        autowrap(self._feedback_label, pad, initial=620, min_width=260)

    def _build_actions(self, parent, digest: Digest) -> None:
        header = ctk.CTkFrame(parent, fg_color="transparent")
        header.pack(fill="x", pady=(2, 10))
        ctk.CTkLabel(
            header,
            text="Needs your attention",
            font=serif(20, "bold"),
            text_color=INK,
            anchor="w",
        ).pack(side="left")
        if digest.action_items:
            count = len(digest.action_items)
            pill = make_pill(
                header,
                f"{count} {'action' if count == 1 else 'actions'}",
                bg=ACTION_SOFT,
                fg=ACTION_TEXT,
                size=10,
            )
            pill.pack(side="left", padx=(10, 0), pady=(3, 0))
        ctk.CTkLabel(
            header,
            text="Replies, approvals & deadlines",
            font=sans(11),
            text_color=MUTED,
            anchor="e",
        ).pack(side="right")

        if not digest.action_items:
            clear = ctk.CTkFrame(parent, fg_color=SUCCESS_SOFT, corner_radius=16)
            clear.pack(fill="x", pady=(0, 18))
            clear_inner = ctk.CTkFrame(clear, fg_color="transparent")
            clear_inner.pack(fill="x", padx=20, pady=(15, 15))
            ctk.CTkLabel(
                clear_inner,
                text="You're all clear",
                font=serif(18, "bold"),
                text_color=SUCCESS_TEXT,
                anchor="w",
            ).pack(fill="x")
            note = ctk.CTkLabel(
                clear_inner,
                text="No replies, approvals or deadlines are waiting on you today.",
                font=sans(12),
                text_color="#3D5A4C",
                justify="left",
                anchor="w",
                wraplength=600,
            )
            note.pack(fill="x", pady=(4, 0))
            autowrap(note, clear_inner, initial=600, min_width=240)
            return

        card = ctk.CTkFrame(
            parent, fg_color=SURFACE, corner_radius=18, border_width=1, border_color=LINE
        )
        card.pack(fill="x", pady=(0, 18))

        for index, item in enumerate(digest.action_items):
            if index > 0:
                separator = ctk.CTkFrame(card, height=1, fg_color=LINE_SOFT)
                separator.pack(fill="x", padx=20)
                separator.pack_propagate(False)
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=20, pady=(13, 13))
            row.grid_columnconfigure(1, weight=1)

            circle = ctk.CTkFrame(
                row,
                width=16,
                height=16,
                corner_radius=8,
                border_width=2,
                border_color="#C1704F",
                fg_color=SURFACE,
            )
            circle.grid(row=0, column=0, sticky="n", padx=(1, 13), pady=(3, 0))
            circle.grid_propagate(False)

            text_col = ctk.CTkFrame(row, fg_color="transparent")
            text_col.grid(row=0, column=1, sticky="ew")
            action_label = ctk.CTkLabel(
                text_col,
                text=item.text,
                font=sans(13, "bold"),
                text_color=INK,
                justify="left",
                anchor="w",
                wraplength=440,
            )
            action_label.pack(fill="x")
            autowrap(action_label, text_col, initial=440, min_width=200)

            detail = item.sender
            if item.subject and item.subject.lower() not in item.text.lower():
                detail += f" · {item.subject}"
            detail_label = ctk.CTkLabel(
                text_col,
                text=detail,
                font=sans(11),
                text_color=MUTED,
                justify="left",
                anchor="w",
                wraplength=440,
            )
            detail_label.pack(fill="x", pady=(4, 0))
            autowrap(detail_label, text_col, initial=440, min_width=200)

            if item.due:
                due_pill = make_pill(
                    row,
                    f"Due {item.due}",
                    bg=ACTION_SOFT,
                    fg=ACTION_TEXT,
                    size=9,
                )
                due_pill.grid(row=0, column=2, sticky="ne", padx=(12, 0), pady=(2, 0))

    def _build_section_header(self, parent, title: str, subtitle: str) -> None:
        header = ctk.CTkFrame(parent, fg_color="transparent")
        header.pack(fill="x", pady=(2, 10))
        ctk.CTkLabel(
            header,
            text=title,
            font=serif(20, "bold"),
            text_color=INK,
            anchor="w",
        ).pack(side="left")
        ctk.CTkLabel(
            header,
            text=subtitle,
            font=sans(11),
            text_color=MUTED,
            anchor="e",
        ).pack(side="right")

    def _build_highlights(self, parent, emails: list[EmailSummary]) -> None:
        self._build_section_header(parent, "Top of the day", "The messages worth a closer look")
        for email in emails:
            self._build_email_card(parent, email)

    def _build_email_card(self, parent, email: EmailSummary) -> None:
        card = ctk.CTkFrame(
            parent, fg_color=SURFACE, corner_radius=16, border_width=1, border_color=LINE
        )
        card.pack(fill="x", pady=(0, 10))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=18, pady=(13, 13))
        inner.grid_columnconfigure(1, weight=1)

        avatar_fg, avatar_bg = avatar_colors(email.sender_email or email.sender_name)
        avatar = ctk.CTkLabel(
            inner,
            text=initials(email.sender_name),
            width=38,
            height=38,
            corner_radius=19,
            fg_color=avatar_bg,
            text_color=avatar_fg,
            font=sans(12, "bold"),
        )
        avatar.grid(row=0, column=0, sticky="n", padx=(0, 12))

        content = ctk.CTkFrame(inner, fg_color="transparent")
        content.grid(row=0, column=1, sticky="ew")

        top = ctk.CTkFrame(content, fg_color="transparent")
        top.pack(fill="x")
        if email.unread:
            ctk.CTkLabel(
                top,
                text="●",
                font=sans(7),
                text_color="#D9943B",
                width=12,
                height=22,
                anchor="w",
            ).pack(side="left", padx=(0, 2))
        ctk.CTkLabel(
            top,
            text=ellipsize_end(email.sender_name, 32),
            font=sans(13, "bold"),
            text_color=INK,
            height=22,
            anchor="w",
        ).pack(side="left")
        label, color, bg = category_style(email.category, email.needs_action)
        make_pill(top, label, bg=bg, fg=color, size=9).pack(
            side="left", padx=(8, 0), pady=(1, 0)
        )
        clock = format_clock(email.received_at)
        if clock:
            ctk.CTkLabel(
                top,
                text=clock,
                font=sans(11),
                text_color=MUTED,
                height=22,
                anchor="e",
            ).pack(side="right", padx=(8, 0))

        subject = ctk.CTkLabel(
            content,
            text=email.subject,
            font=sans(14, "bold"),
            text_color=INK,
            justify="left",
            anchor="w",
            wraplength=520,
        )
        subject.pack(fill="x", pady=(6, 4))
        autowrap(subject, content, initial=520, min_width=190)

        gist = ctk.CTkLabel(
            content,
            text=email.gist,
            font=sans(12),
            text_color=INK_SOFT,
            justify="left",
            anchor="w",
            wraplength=520,
        )
        gist.pack(fill="x")
        autowrap(gist, content, initial=520, min_width=190)

    def _build_secondary(self, parent, emails: list[EmailSummary]) -> None:
        count = len(emails)
        subtitle = f"{count} {'email' if count == 1 else 'emails'}, summarized"
        self._build_section_header(parent, "Also in your inbox", subtitle)

        card = ctk.CTkFrame(
            parent, fg_color=SURFACE, corner_radius=16, border_width=1, border_color=LINE
        )
        card.pack(fill="x", pady=(0, 16))

        for index, email in enumerate(emails):
            if index > 0:
                separator = ctk.CTkFrame(card, height=1, fg_color=LINE_SOFT)
                separator.pack(fill="x", padx=18)
                separator.pack_propagate(False)
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=18, pady=(11, 11))
            row.grid_columnconfigure(0, weight=1)

            text_col = ctk.CTkFrame(row, fg_color="transparent")
            text_col.grid(row=0, column=0, sticky="ew")

            top = ctk.CTkFrame(text_col, fg_color="transparent")
            top.pack(fill="x")
            ctk.CTkLabel(
                top,
                text=ellipsize_end(email.sender_name, 30),
                font=sans(12, "bold"),
                text_color=INK,
                height=20,
                anchor="w",
            ).pack(side="left")
            clock = format_clock(email.received_at)
            if clock:
                ctk.CTkLabel(
                    top,
                    text=f"·  {clock}",
                    font=sans(10),
                    text_color=FAINT,
                    height=20,
                    anchor="w",
                ).pack(side="left", padx=(7, 0))

            subject = ctk.CTkLabel(
                text_col,
                text=email.subject,
                font=sans(12, "bold"),
                text_color="#22332B",
                justify="left",
                anchor="w",
                wraplength=470,
            )
            subject.pack(fill="x", pady=(3, 3))
            autowrap(subject, text_col, initial=470, min_width=170)

            gist = ctk.CTkLabel(
                text_col,
                text=email.gist,
                font=sans(12),
                text_color=MUTED,
                justify="left",
                anchor="w",
                wraplength=470,
            )
            gist.pack(fill="x")
            autowrap(gist, text_col, initial=470, min_width=170)

            label, color, bg = category_style(email.category, email.needs_action)
            make_pill(row, label, bg=bg, fg=color, size=9).grid(
                row=0, column=1, sticky="ne", padx=(12, 0), pady=(1, 0)
            )
