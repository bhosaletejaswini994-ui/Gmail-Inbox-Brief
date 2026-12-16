"""Main Inbox Brief window.

Architecture: CustomTkinter widgets on the main thread, network/keychain work on
a daemon worker thread, and a thread-safe queue that hands results back to the
Tk event loop.  The UI talks only to :class:`InboxBriefService`.
"""

from __future__ import annotations

import queue
import sys
import threading
import traceback
import webbrowser
from datetime import datetime

import customtkinter as ctk

from .. import APP_NAME
from ..credentials import secure_store_name
from ..errors import InboxBriefError
from ..formatting import format_clock, format_plain_text
from ..models import Digest
from ..paths import device_name
from ..sample_data import SAMPLE_USER_EMAIL, sample_digest
from ..service import InboxBriefService
from ..storage import Settings
from ..text import initials
from .brief_view import BriefView
from .onboarding_view import OnboardingView
from .settings_view import SettingsView
from .theme import (
    AMBER,
    AMBER_SOFT,
    BG,
    DANGER_SOFT,
    DANGER_TEXT,
    FAINT,
    FOREST_DARK,
    FOREST_MUTED,
    FOREST_TEXT,
    INK,
    INK_SOFT,
    LINE,
    MUTED,
    SIDEBAR,
    SIDEBAR_ACTIVE,
    SIDEBAR_CARD,
    SIDEBAR_HOVER,
    SIDEBAR_MUTED,
    SIDEBAR_TEXT,
    SIDEBAR_WIDTH,
    SURFACE,
    sans,
    serif,
)
from .widgets import ellipsize_middle, load_ctk_image, load_window_icon

APP_PASSWORDS_URL = "https://myaccount.google.com/apppasswords"
GENERIC_ERROR = "Something unexpected went wrong. Please try again."


class InboxBriefApp(ctk.CTk):
    """The Inbox Brief desktop application."""

    def __init__(
        self,
        service: InboxBriefService | None = None,
        *,
        demo: bool = False,
        now_fn=None,
    ):
        ctk.set_appearance_mode("light")
        super().__init__()
        self.service = service or InboxBriefService()
        self._now_fn = now_fn or (lambda: datetime.now().astimezone())
        self._startup_demo = bool(demo)

        self.demo = False
        self._account_email: str | None = None
        self._digest: Digest | None = None
        self._last_refresh_warning: str | None = None

        self._active_task: str | None = None
        self._closing = False
        self._queue: "queue.Queue[tuple]" = queue.Queue()
        self._poll_id: str | None = None
        self._bootstrap_id: str | None = None
        self._focus_id: str | None = None

        self._current_view = None
        self._view_name: str | None = None
        self._brief_view: BriefView | None = None
        self._onboarding_view: OnboardingView | None = None
        self._settings_view: SettingsView | None = None

        self._logo = load_ctk_image("assets", "app_icon.png", size=(40, 40))
        self._window_icon = load_window_icon("assets", "app_icon.png", size=64)

        self._configure_window()
        self._build_shell()
        self._refresh_sidebar()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll_id = self.after(40, self._poll_queue)
        self._bootstrap_id = self.after(140, self._bootstrap)

    # ------------------------------------------------------------- window setup

    def _now(self) -> datetime:
        value = self._now_fn()
        if value.tzinfo is None:
            value = value.astimezone()
        return value

    def _configure_window(self) -> None:
        self.title(APP_NAME)
        self.configure(fg_color=BG)
        self.minsize(1040, 720)
        try:
            screen_w = self.winfo_screenwidth()
            screen_h = self.winfo_screenheight()
            width = max(1080, min(1240, screen_w - 100))
            height = max(740, min(850, screen_h - 140))
            x = max(20, (screen_w - width) // 2)
            y = max(20, (screen_h - height) // 2 - 10)
            self.geometry(f"{width}x{height}+{x}+{y}")
        except Exception:
            self.geometry("1220x800")
        if self._window_icon is not None:
            try:
                self.iconphoto(True, self._window_icon)
            except Exception:
                pass

    def _build_shell(self) -> None:
        self.grid_columnconfigure(0, minsize=SIDEBAR_WIDTH)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.sidebar = ctk.CTkFrame(
            self, width=SIDEBAR_WIDTH, corner_radius=0, fg_color=SIDEBAR
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_columnconfigure(0, weight=1)

        # Brand lockup
        brand = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=18, pady=(22, 4))
        if self._logo is not None:
            ctk.CTkLabel(brand, image=self._logo, text="", width=40, height=40).pack(
                side="left", padx=(0, 10)
            )
        else:
            ctk.CTkLabel(
                brand,
                text="IB",
                width=40,
                height=40,
                corner_radius=12,
                fg_color=AMBER,
                text_color=FOREST_DARK,
                font=serif(15, "bold"),
            ).pack(side="left", padx=(0, 10))
        brand_text = ctk.CTkFrame(brand, fg_color="transparent")
        brand_text.pack(side="left")
        ctk.CTkLabel(
            brand_text,
            text="Inbox Brief",
            font=serif(21, "bold"),
            text_color="#FFFFFF",
            height=26,
            anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            brand_text,
            text="Your day in email",
            font=sans(10),
            text_color=SIDEBAR_MUTED,
            height=16,
            anchor="w",
        ).pack(anchor="w")

        ctk.CTkLabel(
            self.sidebar,
            text="WORKSPACE",
            font=sans(9, "bold"),
            text_color=SIDEBAR_MUTED,
            height=16,
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", padx=28, pady=(30, 8))

        nav = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        nav.grid(row=2, column=0, sticky="ew", padx=14)
        nav.grid_columnconfigure(0, weight=1)
        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        for name, label in (("brief", "Today's brief"), ("settings", "Settings")):
            button = ctk.CTkButton(
                nav,
                text=label,
                anchor="w",
                height=42,
                corner_radius=10,
                border_width=0,
                border_spacing=12,
                fg_color="transparent",
                hover_color=SIDEBAR_HOVER,
                text_color=SIDEBAR_TEXT,
                bg_color=SIDEBAR,
                font=sans(13),
                command=lambda n=name: self._on_nav(n),
            )
            button.pack(fill="x", pady=(0, 4))
            self._nav_buttons[name] = button

        self.sidebar.grid_rowconfigure(3, weight=1)

        self._account_slot = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self._account_slot.grid(row=4, column=0, sticky="ew", padx=14, pady=(8, 6))

        self._sidebar_note = ctk.CTkLabel(
            self.sidebar,
            text=f"Private by design.\nSummaries are generated on your {device_name()}.",
            font=sans(10),
            text_color="#7E9F90",
            justify="left",
            anchor="w",
            wraplength=196,
        )
        self._sidebar_note.grid(row=5, column=0, sticky="ew", padx=24, pady=(2, 20))

        self._view_container = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self._view_container.grid(row=0, column=1, sticky="nsew")

    # ------------------------------------------------------------------ sidebar

    def _refresh_sidebar(self) -> None:
        if self._closing or not hasattr(self, "_account_slot"):
            return
        has_real_account = self._account_email is not None
        preview = self.demo and not has_real_account
        can_navigate = (has_real_account or preview) and self._active_task is None

        for name, button in self._nav_buttons.items():
            active = self._view_name == name
            state = "normal" if can_navigate else "disabled"
            if active:
                fg, hover, text_color = SIDEBAR_ACTIVE, SIDEBAR_ACTIVE, "#FFFFFF"
                disabled_color = "#FFFFFF"
                font = sans(13, "bold")
            else:
                fg, hover, text_color = "transparent", SIDEBAR_HOVER, SIDEBAR_TEXT
                disabled_color = "#5E7C6E" if not can_navigate else SIDEBAR_TEXT
                font = sans(13)
            try:
                button.configure(
                    state=state,
                    fg_color=fg,
                    hover_color=hover,
                    text_color=text_color,
                    text_color_disabled=disabled_color,
                    font=font,
                )
            except Exception:
                pass

        for child in self._account_slot.winfo_children():
            child.destroy()

        card = ctk.CTkFrame(
            self._account_slot, fg_color=SIDEBAR_CARD, corner_radius=14, bg_color=SIDEBAR
        )
        card.pack(fill="x")
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=12, pady=(12, 8))
        inner.grid_columnconfigure(1, weight=1)

        if preview:
            account = SAMPLE_USER_EMAIL
            status = "● Preview mode"
            status_color = AMBER
            avatar_text = "P"
            avatar_bg, avatar_fg = AMBER, FOREST_DARK
            note = "Sample inbox. Connect Gmail in Settings for your real brief."
        elif has_real_account:
            account = self._account_email or ""
            status = "● Connected"
            status_color = "#9ED4B7"
            avatar_text = initials(account)
            avatar_bg, avatar_fg = AMBER, FOREST_DARK
            note = f"App Password kept in the {secure_store_name()}."
        else:
            account = "Not connected"
            status = "○ Not connected"
            status_color = SIDEBAR_MUTED
            avatar_text = "?"
            avatar_bg, avatar_fg = "#274C3E", SIDEBAR_TEXT
            note = "Connect Gmail to prepare your first brief."

        ctk.CTkLabel(
            inner,
            text=avatar_text,
            width=34,
            height=34,
            corner_radius=17,
            fg_color=avatar_bg,
            text_color=avatar_fg,
            font=sans(12, "bold"),
        ).grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 10))
        ctk.CTkLabel(
            inner,
            text=ellipsize_middle(account, 21),
            font=sans(11, "bold"),
            text_color="#FFFFFF",
            height=18,
            anchor="w",
        ).grid(row=0, column=1, sticky="ew")
        ctk.CTkLabel(
            inner,
            text=status,
            font=sans(10),
            text_color=status_color,
            height=16,
            anchor="w",
        ).grid(row=1, column=1, sticky="ew")

        footnote = ctk.CTkLabel(
            card,
            text=note,
            font=sans(10),
            text_color=SIDEBAR_MUTED,
            justify="left",
            anchor="w",
            wraplength=170,
            height=30,
        )
        footnote.pack(fill="x", padx=12, pady=(0, 10))

    # --------------------------------------------------------------- view swaps

    def _set_view(self, name: str, view) -> None:
        old = self._current_view
        self._current_view = view
        self._view_name = name
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
        view.pack(in_=self._view_container, fill="both", expand=True)
        self._refresh_sidebar()

    def _new_brief_view(self) -> BriefView:
        view = BriefView(
            self._view_container,
            on_refresh=self._handle_refresh_clicked,
            on_copy=self._handle_copy,
            on_send=self._handle_send,
            on_settings=self._handle_open_settings,
        )
        self._brief_view = view
        return view

    def _show_onboarding(self, error: str | None = None) -> None:
        view = OnboardingView(
            self._view_container,
            on_connect=self._handle_connect,
            on_open_app_passwords=self._open_app_passwords,
        )
        self._onboarding_view = view
        self._set_view("onboarding", view)
        if error:
            view.show_error(error)
        if not self._closing:
            if self._focus_id is not None:
                try:
                    self.after_cancel(self._focus_id)
                except Exception:
                    pass
            self._focus_id = self.after(
                120,
                lambda v=view: (
                    v.focus_email()
                    if not self._closing and v.winfo_exists()
                    else None
                ),
            )

    def _show_settings(self) -> None:
        try:
            settings = self.service.get_settings()
        except InboxBriefError as exc:
            self._show_onboarding(error=exc.message)
            return
        if settings is None:
            self._show_onboarding()
            return
        view = SettingsView(
            self._view_container,
            settings=settings,
            on_save=self._handle_settings_save,
            on_disconnect=self._handle_disconnect,
            on_open_app_passwords=self._open_app_passwords,
        )
        self._settings_view = view
        self._set_view("settings", view)

    def _show_brief_digest(
        self, digest: Digest, *, banner: str | None = None, banner_kind: str = "warning"
    ) -> None:
        view = self._new_brief_view()
        self._set_view("brief", view)
        view.show_digest(digest, banner=banner, banner_kind=banner_kind)

    def _show_brief_loading_and_refresh(self) -> None:
        view = self._new_brief_view()
        self._set_view("brief", view)
        today = self._now().date().isoformat()
        view.show_loading(today_iso=today)
        self._start_refresh(view)

    # ---------------------------------------------------------------- bootstrap

    def _bootstrap(self) -> None:
        if self._closing:
            return
        if self._startup_demo:
            self._start_preview()
            return
        try:
            settings = self.service.get_settings()
        except InboxBriefError as exc:
            self._show_onboarding(error=exc.message)
            return
        if settings is not None:
            self._account_email = settings.email
            self._show_brief_loading_and_refresh()
        else:
            self._show_onboarding()

    def _start_preview(self) -> None:
        self.demo = True
        self._account_email = None
        self._digest = sample_digest(self._now())
        self._last_refresh_warning = None
        self.title(f"{APP_NAME} — Preview")
        self._show_brief_digest(self._digest)

    # ------------------------------------------------------------- navigation

    def _on_nav(self, name: str) -> None:
        if self._active_task is not None or self._closing:
            return
        preview = self.demo and self._account_email is None
        if name == "brief":
            if self._view_name == "brief":
                return
            if preview:
                if self._digest is None:
                    self._digest = sample_digest(self._now())
                self._show_brief_digest(self._digest, banner=self._last_refresh_warning)
            elif self._account_email is not None:
                if self._digest is not None:
                    self._show_brief_digest(
                        self._digest, banner=self._last_refresh_warning
                    )
                else:
                    self._show_brief_loading_and_refresh()
        elif name == "settings":
            if preview:
                # In preview mode, Settings is where a real Gmail account is connected.
                self._show_onboarding()
            elif self._account_email is not None:
                if self._view_name != "settings":
                    self._show_settings()

    def _handle_open_settings(self) -> None:
        if self._active_task is not None:
            return
        if self._account_email is not None:
            self._show_settings()
        else:
            self._show_onboarding()

    # ------------------------------------------------------------------- tasks

    def _start_task(self, label: str, work, on_success, on_error) -> bool:
        if self._active_task is not None:
            return False
        self._active_task = label

        def runner() -> None:
            try:
                result = work()
            except InboxBriefError as exc:
                self._queue.put((on_error, exc))
            except Exception:
                traceback.print_exc(file=sys.stderr)
                self._queue.put((on_error, InboxBriefError(GENERIC_ERROR)))
            else:
                self._queue.put((on_success, result))

        threading.Thread(
            target=runner, name=f"inboxbrief-{label}", daemon=True
        ).start()
        return True

    def _poll_queue(self) -> None:
        if self._closing:
            return
        try:
            while True:
                callback, payload = self._queue.get_nowait()
                self._active_task = None
                try:
                    callback(payload)
                except Exception:
                    traceback.print_exc(file=sys.stderr)
                finally:
                    if not self._closing:
                        self._refresh_sidebar()
        except queue.Empty:
            pass
        if not self._closing:
            try:
                self._poll_id = self.after(40, self._poll_queue)
            except Exception:
                pass

    # ----------------------------------------------------------------- connect

    def _handle_connect(self, email: str, password: str) -> None:
        if self._active_task is not None:
            return
        view = self._current_view
        if not isinstance(view, OnboardingView):
            return
        view.set_loading(True)

        def work() -> Settings:
            return self.service.connect(email, password)

        def done(settings: Settings) -> None:
            self.demo = False
            self._startup_demo = False
            self._account_email = settings.email
            self._digest = None
            self._last_refresh_warning = None
            self.title(APP_NAME)
            if self._current_view is view and view.winfo_exists():
                view.set_loading(False)
            self._show_brief_loading_and_refresh()

        def fail(exc: InboxBriefError) -> None:
            if self._current_view is view and view.winfo_exists():
                view.set_loading(False)
                view.show_error(exc.message)

        if not self._start_task("connect", work, done, fail):
            view.set_loading(False)
        else:
            self._refresh_sidebar()

    # ---------------------------------------------------------------- settings

    def _handle_settings_save(
        self, email: str, new_password: str | None, send_to: str
    ) -> None:
        if self._active_task is not None:
            return
        view = self._current_view
        if not isinstance(view, SettingsView):
            return
        view.set_loading(True)

        def work() -> Settings:
            return self.service.update_settings(email, send_to, new_password)

        def done(settings: Settings) -> None:
            self.demo = False
            self._startup_demo = False
            self._account_email = settings.email
            self._digest = None
            self._last_refresh_warning = None
            self.title(APP_NAME)
            self._show_brief_loading_and_refresh()

        def fail(exc: InboxBriefError) -> None:
            if self._current_view is view and view.winfo_exists():
                view.set_loading(False)
                view.show_message(exc.message, "error")

        if not self._start_task("settings", work, done, fail):
            view.set_loading(False)
        else:
            self._refresh_sidebar()

    def _handle_disconnect(self) -> None:
        view = self._current_view
        if not isinstance(view, SettingsView):
            return
        if self._active_task is not None:
            view.set_loading(False)
            view.show_message(
                "Still finishing an earlier request. Try again in a moment.", "info"
            )
            return
        try:
            self.service.disconnect()
        except InboxBriefError as exc:
            view.set_loading(False)
            view.show_message(exc.message, "error")
            return
        self.demo = False
        self._startup_demo = False
        self._account_email = None
        self._digest = None
        self._last_refresh_warning = None
        self.title(APP_NAME)
        self._show_onboarding()

    # ----------------------------------------------------------------- refresh

    def _handle_refresh_clicked(self) -> None:
        if self._active_task is not None or self._closing:
            return
        view = self._current_view
        if not isinstance(view, BriefView):
            return
        if self.demo and self._account_email is None:
            self._digest = sample_digest(self._now())
            self._last_refresh_warning = None
            view.show_digest(self._digest)
            return
        if self._account_email is None:
            self._show_onboarding()
            return
        view.set_refreshing(True)
        self._start_refresh(view)

    def _start_refresh(self, view: BriefView) -> None:
        def work() -> Digest:
            return self.service.refresh_digest(now=self._now())

        def done(digest: Digest) -> None:
            self._on_refresh_success(view, digest)

        def fail(exc: InboxBriefError) -> None:
            self._on_refresh_error(view, exc)

        if not self._start_task("refresh", work, done, fail):
            try:
                view.set_refreshing(False)
            except Exception:
                pass
            return
        try:
            view.set_refreshing(True)
        except Exception:
            pass
        self._refresh_sidebar()

    def _on_refresh_success(self, view: BriefView, digest: Digest) -> None:
        self._digest = digest
        self._last_refresh_warning = None
        if self._current_view is view and view.winfo_exists():
            view.show_digest(digest)

    def _on_refresh_error(self, view: BriefView, exc: InboxBriefError) -> None:
        if self._current_view is not view or not view.winfo_exists():
            self._last_refresh_warning = exc.message
            return
        cached: Digest | None = None
        try:
            cached = self.service.get_cached_digest(now=self._now())
        except InboxBriefError:
            cached = None
        today = self._now().date().isoformat()

        chosen: Digest | None = None
        if cached is not None and cached.date == today:
            chosen = cached
        elif self._digest is not None and self._digest.date == today:
            chosen = self._digest

        if chosen is not None:
            stamp = format_clock(chosen.generated_at)
            suffix = f" Showing your saved brief from {stamp}." if stamp else " Showing your saved brief."
            warning = f"{exc.message}{suffix}"
            self._digest = chosen
            self._last_refresh_warning = warning
            view.show_digest(chosen, banner=warning, banner_kind="warning")
        else:
            self._last_refresh_warning = None
            view.show_error(exc.message, today_iso=today)

    # ------------------------------------------------------------ copy / send

    def _handle_copy(self) -> None:
        view = self._current_view
        if self._digest is None or not isinstance(view, BriefView):
            return
        text = format_plain_text(self._digest)
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update_idletasks()
        except Exception:
            view.set_feedback("Couldn't access the clipboard. Please try again.", "error")
            return
        view.set_feedback("Brief copied to clipboard.", "ok")

    def _handle_send(self) -> None:
        if self._active_task is not None or self._closing:
            return
        view = self._current_view
        if self._digest is None or not isinstance(view, BriefView):
            return
        if self.demo and self._account_email is None:
            view.set_feedback(
                "Preview only — connect Gmail in Settings to email a real digest.",
                "info",
            )
            return
        if self._account_email is None:
            view.set_feedback("Connect Gmail in Settings first.", "error")
            return
        view.set_sending(True)
        digest = self._digest

        def work() -> str:
            return self.service.send_digest(digest)

        def done(recipient: str) -> None:
            if self._current_view is view and view.winfo_exists():
                view.set_sending(False)
                view.set_feedback(f"Digest sent to {recipient}.", "ok")

        def fail(exc: InboxBriefError) -> None:
            if self._current_view is view and view.winfo_exists():
                view.set_sending(False)
                view.set_feedback(exc.message, "error")

        if not self._start_task("send", work, done, fail):
            view.set_sending(False)
        else:
            self._refresh_sidebar()

    # -------------------------------------------------------------------- misc

    def _open_app_passwords(self) -> None:
        try:
            webbrowser.open(APP_PASSWORDS_URL, new=2)
        except Exception:
            pass

    def _on_close(self) -> None:
        self._closing = True
        for after_id in (self._poll_id, self._bootstrap_id, self._focus_id):
            if after_id is not None:
                try:
                    self.after_cancel(after_id)
                except Exception:
                    pass
        self._poll_id = None
        self._bootstrap_id = None
        self._focus_id = None
        try:
            self.destroy()
        except Exception:
            pass
