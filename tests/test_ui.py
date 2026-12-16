import tempfile
import time
import tkinter
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

try:
    from inbox_brief.ui.app import InboxBriefApp
except Exception as exc:  # pragma: no cover - e.g. customtkinter not installed
    InboxBriefApp = None
    _IMPORT_ERROR = exc
else:
    _IMPORT_ERROR = None

from inbox_brief.credentials import InMemoryCredentialStore
from inbox_brief.errors import (
    AuthenticationError,
    ConnectionFailure,
    SendError,
)
from inbox_brief.sample_data import sample_digest, sample_emails
from inbox_brief.service import InboxBriefService
from inbox_brief.storage import DigestCache, SettingsStore

NOW = datetime(2026, 12, 15, 11, 0, tzinfo=timezone.utc)
EMAIL = "reader@example.com"
PASSWORD = "abcdefghijklmnop"


class ClientScript:
    def __init__(self):
        self.messages = []
        self.verify_error = None
        self.fetch_error = None
        self.created = []
        self.verified = []
        self.fetched = []

    def factory(self, email, password):
        script = self
        script.created.append((email, password))

        class _Client:
            def verify_credentials(self):
                script.verified.append((email, password))
                if script.verify_error is not None:
                    raise script.verify_error

            def fetch_today(self, now):
                script.fetched.append((email, password, now))
                if script.fetch_error is not None:
                    raise script.fetch_error
                return list(script.messages)

        return _Client()


class SenderScript:
    def __init__(self):
        self.error = None
        self.sent = []

    def factory(self, email, password):
        script = self

        class _Sender:
            def send_digest(self, digest, to_email=None):
                script.sent.append((digest, to_email, email, password))
                if script.error is not None:
                    raise script.error
                return to_email or email

        return _Sender()


def walk_text(widget):
    """Collect the text of every label/widget under ``widget``."""
    found = []
    try:
        text = widget.cget("text")
        if text:
            found.append(str(text))
    except Exception:
        pass
    for child in widget.winfo_children():
        found.extend(walk_text(child))
    return found


class UITestBase(unittest.TestCase):
    def setUp(self):
        if InboxBriefApp is None:
            self.skipTest(f"UI dependencies unavailable: {_IMPORT_ERROR}")
        try:
            probe = tkinter.Tk()
        except Exception as exc:  # pragma: no cover - headless CI without Tk
            self.skipTest(f"Tk display unavailable: {exc}")
        else:
            probe.destroy()
        self.temp = tempfile.TemporaryDirectory(prefix="inboxbrief-ui-")
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.store = SettingsStore(base / "settings.json")
        self.cache = DigestCache(base / "digest.json")
        self.credentials = InMemoryCredentialStore()
        self.client = ClientScript()
        self.client.messages = sample_emails(NOW)
        self.sender = SenderScript()
        self.service = InboxBriefService(
            settings_store=self.store,
            digest_cache=self.cache,
            credential_store=self.credentials,
            client_factory=self.client.factory,
            sender_factory=self.sender.factory,
            now_fn=lambda: NOW,
        )
        self.app = None

    def tearDown(self):
        if self.app is not None:
            try:
                self.app._on_close()
            except Exception:
                pass

    def make_app(self, *, demo=False):
        self.app = InboxBriefApp(self.service, demo=demo, now_fn=lambda: NOW)
        return self.app

    def pump(self, predicate, *, timeout=8.0, label="condition"):
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.app.update()
            if predicate():
                return
            time.sleep(0.01)
        self.fail(f"Timed out waiting for {label}")


class DemoModeTests(UITestBase):
    def test_demo_mode_shows_sample_brief_and_supports_copy_send_refresh(self):
        app = self.make_app(demo=True)
        self.pump(
            lambda: app._view_name == "brief" and app._digest is not None,
            label="demo brief",
        )
        self.assertTrue(app.demo)
        self.assertEqual(app._digest.email_count, 10)
        self.assertEqual(app._digest.action_count, 4)
        self.assertIn("Preview", app.title())
        self.assertFalse(self.service.is_connected())

        view = app._brief_view
        labels = walk_text(view)
        self.assertIn("10 emails arrived today, and 4 need your attention.", " ".join(labels))
        self.assertTrue(any("Priya Sharma" in text for text in labels))
        self.assertTrue(any("Preview mode" in text for text in walk_text(app.sidebar)))

        # Copy
        app._handle_copy()
        self.pump(lambda: "copied" in view._feedback_label.cget("text").lower(), label="copy feedback")
        clipboard = app.clipboard_get()
        self.assertIn("INBOX BRIEF", clipboard)
        self.assertIn("Priya Sharma", clipboard)
        self.assertIn("NEEDS YOUR ATTENTION", clipboard)

        # Send in preview only explains how to connect
        app._handle_send()
        self.pump(
            lambda: "Preview only" in view._feedback_label.cget("text"),
            label="preview send hint",
        )
        self.assertEqual(self.sender.sent, [])

        # Refresh regenerates the sample digest in place
        app._handle_refresh_clicked()
        self.pump(lambda: app._active_task is None, label="demo refresh idle")
        self.assertEqual(app._digest.email_count, 10)
        self.assertEqual(app._view_name, "brief")

    def test_preview_navigation_goes_to_connect_screen_then_back(self):
        app = self.make_app(demo=True)
        self.pump(lambda: app._view_name == "brief", label="demo brief")
        app._on_nav("settings")
        self.pump(lambda: app._view_name == "onboarding", label="onboarding from preview")
        self.assertIsNotNone(app._onboarding_view)
        app._on_nav("brief")
        self.pump(lambda: app._view_name == "brief", label="brief again")
        self.assertEqual(app._digest.email_count, 10)


class OnboardingFlowTests(UITestBase):
    def test_first_launch_shows_onboarding(self):
        app = self.make_app()
        self.pump(lambda: app._view_name == "onboarding", label="onboarding")
        view = app._onboarding_view
        self.assertIsNotNone(view)
        self.assertEqual(view.connect_btn.cget("text"), "Connect Gmail")
        self.assertIn("Connect your Gmail", " ".join(walk_text(view)))
        # Nav buttons are disabled until connected.
        self.assertEqual(app._nav_buttons["brief"].cget("state"), "disabled")
        self.assertEqual(app._nav_buttons["settings"].cget("state"), "disabled")

    def test_connect_validation_error_shows_inline_message(self):
        app = self.make_app()
        self.pump(lambda: app._view_name == "onboarding", label="onboarding")
        view = app._onboarding_view
        view.email_entry.insert(0, "not-an-email")
        view.password_entry.insert(0, PASSWORD)
        view._submit()
        self.pump(
            lambda: "valid email" in view._error_label.cget("text"),
            label="validation error",
        )
        self.assertEqual(app._view_name, "onboarding")
        self.assertEqual(self.client.verified, [])
        self.assertFalse(self.service.is_connected())

    def test_connect_error_then_retry_success_loads_brief(self):
        self.client.verify_error = AuthenticationError(
            "Gmail rejected that sign-in. Use a 16-character Google App Password."
        )
        app = self.make_app()
        self.pump(lambda: app._view_name == "onboarding", label="onboarding")
        view = app._onboarding_view
        view.email_entry.insert(0, " Reader@Example.com ")
        view.password_entry.insert(0, "abcd efgh ijkl mnop")
        view._submit()
        self.pump(
            lambda: "Gmail rejected" in view._error_label.cget("text")
            and view.connect_btn.cget("state") == "normal",
            label="auth error shown",
        )
        self.assertFalse(self.service.is_connected())
        self.assertEqual(app._view_name, "onboarding")

        self.client.verify_error = None
        view._submit()
        self.pump(
            lambda: app._view_name == "brief"
            and app._active_task is None
            and app._digest is not None,
            label="brief after connect",
        )
        self.assertTrue(self.service.is_connected())
        self.assertEqual(self.credentials.get(EMAIL), PASSWORD)
        self.assertEqual(app._digest.email_count, 10)
        self.assertEqual(self.app.title(), "Inbox Brief")
        brief = app._brief_view
        self.assertEqual(brief._banner.winfo_manager(), "")
        self.assertEqual(brief._updated.cget("text")[:8], "Updated ")
        labels = walk_text(brief)
        self.assertIn("Today's brief", labels)
        self.assertTrue(any("10" == text for text in labels))
        self.assertTrue(any("Priya Sharma" in text for text in labels))
        self.assertEqual(app._nav_buttons["settings"].cget("state"), "normal")

    def test_link_button_opens_app_passwords(self):
        app = self.make_app()
        self.pump(lambda: app._view_name == "onboarding", label="onboarding")
        with mock.patch("inbox_brief.ui.app.webbrowser.open") as open_mock:
            app._open_app_passwords()
        open_mock.assert_called_once()
        self.assertIn("myaccount.google.com/apppasswords", open_mock.call_args[0][0])


class BriefStateTests(UITestBase):
    def _connect_service(self):
        self.client.verify_error = None
        self.service.connect(EMAIL, PASSWORD)

    def test_launch_refresh_failure_with_cached_digest_shows_banner(self):
        self._connect_service()
        self.cache.save(sample_digest(NOW))
        self.client.fetch_error = ConnectionFailure(
            "Couldn't reach Gmail. Check your internet connection and try again."
        )
        app = self.make_app()
        self.pump(
            lambda: app._view_name == "brief"
            and app._digest is not None
            and app._active_task is None,
            label="cached digest shown",
        )
        brief = app._brief_view
        self.assertEqual(app._digest.email_count, 10)
        self.assertEqual(brief._banner.winfo_manager(), "grid")
        banner = brief._banner_label.cget("text")
        self.assertIn("Couldn't reach Gmail.", banner)
        self.assertIn("Showing your saved brief", banner)
        labels = walk_text(brief)
        self.assertTrue(any("10 emails arrived today" in text for text in labels))

    def test_launch_refresh_failure_without_cache_shows_error_state(self):
        self._connect_service()
        self.client.fetch_error = ConnectionFailure(
            "Couldn't reach Gmail. Check your internet connection and try again."
        )
        app = self.make_app()
        self.pump(
            lambda: app._view_name == "brief"
            and app._active_task is None
            and app._brief_view is not None
            and walk_text(app._brief_view),
            label="error state",
        )
        brief = app._brief_view
        self.assertIsNone(brief.digest)
        self.assertEqual(brief._banner.winfo_manager(), "")
        labels = " ".join(walk_text(brief))
        self.assertIn("We couldn't load today's inbox", labels)
        self.assertIn("Couldn't reach Gmail.", labels)
        self.assertIn("Try again", labels)
        self.assertEqual(brief.refresh_btn.cget("state"), "normal")

        # Recover with a manual retry.
        self.client.fetch_error = None
        brief.refresh_btn.invoke()
        self.pump(
            lambda: app._active_task is None and brief.digest is not None,
            label="recovered digest",
        )
        self.assertEqual(brief.digest.email_count, 10)
        self.assertEqual(brief._banner.winfo_manager(), "")

    def test_empty_inbox_state(self):
        self._connect_service()
        self.client.messages = []
        app = self.make_app()
        self.pump(
            lambda: app._view_name == "brief"
            and app._active_task is None
            and app._brief_view is not None
            and walk_text(app._brief_view),
            label="empty state",
        )
        brief = app._brief_view
        self.assertEqual(brief.digest.email_count, 0)
        labels = " ".join(walk_text(brief))
        self.assertIn("A quiet inbox today.", labels)
        self.assertIn("0 emails", labels)

    def test_refresh_failure_on_manual_refresh_keeps_existing_digest(self):
        self._connect_service()
        app = self.make_app()
        self.pump(
            lambda: app._view_name == "brief"
            and app._active_task is None
            and app._digest is not None,
            label="initial digest",
        )
        brief = app._brief_view
        original_generated = app._digest.generated_at
        self.client.fetch_error = ConnectionFailure(
            "Couldn't reach Gmail. Check your internet connection and try again."
        )
        brief.refresh_btn.invoke()
        self.pump(
            lambda: app._active_task is None
            and brief._banner.winfo_manager() == "grid",
            label="banner after manual refresh failure",
        )
        self.assertIs(brief.digest, app._digest)
        self.assertEqual(app._digest.generated_at, original_generated)
        self.assertIn("Showing your saved brief", brief._banner_label.cget("text"))
        # A later successful refresh clears the banner.
        self.client.fetch_error = None
        brief.refresh_btn.invoke()
        self.pump(
            lambda: app._active_task is None and brief._banner.winfo_manager() == "",
            label="banner cleared",
        )

    def test_send_digest_success_and_failure_feedback(self):
        self._connect_service()
        app = self.make_app()
        self.pump(
            lambda: app._view_name == "brief"
            and app._active_task is None
            and app._digest is not None,
            label="digest",
        )
        brief = app._brief_view
        app._handle_send()
        self.pump(
            lambda: app._active_task is None
            and "Digest sent to reader@example.com." in brief._feedback_label.cget("text"),
            label="send success",
        )
        self.assertEqual(len(self.sender.sent), 1)
        self.assertEqual(self.sender.sent[0][1], EMAIL)
        self.assertEqual(brief._send_btn.cget("text"), "Email digest")
        self.assertEqual(brief._send_btn.cget("state"), "normal")

        self.sender.error = SendError(
            "The digest couldn't be sent. Check your internet connection and try again."
        )
        app._handle_send()
        self.pump(
            lambda: "couldn't be sent" in brief._feedback_label.cget("text"),
            label="send error feedback",
        )
        self.assertEqual(brief._send_btn.cget("state"), "normal")


class SettingsFlowTests(UITestBase):
    def _launch_connected(self):
        self.client.verify_error = None
        self.service.connect(EMAIL, PASSWORD)
        app = self.make_app()
        self.pump(
            lambda: app._view_name == "brief"
            and app._active_task is None
            and app._digest is not None,
            label="connected launch",
        )
        return app

    def _open_settings(self, app):
        app._on_nav("settings")
        self.pump(lambda: app._view_name == "settings", label="settings view")
        return app._settings_view

    def test_settings_view_shows_account_and_sections(self):
        app = self._launch_connected()
        view = self._open_settings(app)
        self.assertEqual(view.email_entry.get(), EMAIL)
        self.assertEqual(view.send_to_entry.get(), EMAIL)
        self.assertEqual(view.password_entry.get(), "")
        labels = " ".join(walk_text(view))
        self.assertIn("Gmail connection", labels)
        self.assertIn("On launch", labels)
        self.assertIn("Privacy & security", labels)
        self.assertIn("App Password, never your Google password", labels)

    def test_update_send_to_and_save_returns_to_refreshed_brief(self):
        app = self._launch_connected()
        fetches_before = len(self.client.fetched)
        view = self._open_settings(app)
        view.send_to_entry.delete(0, "end")
        view.send_to_entry.insert(0, "Briefs@Example.com")
        view._save_clicked()
        self.pump(
            lambda: app._view_name == "brief"
            and app._active_task is None
            and app._digest is not None,
            label="brief after settings save",
        )
        self.assertEqual(self.service.get_settings().send_to, "briefs@example.com")
        self.assertEqual(len(self.client.fetched), fetches_before + 1)
        self.assertEqual(self.client.verified, [(EMAIL, PASSWORD)])
        self.assertEqual(app._digest.email_count, 10)

    def test_settings_validation_error_stays_on_settings(self):
        app = self._launch_connected()
        view = self._open_settings(app)
        view.email_entry.delete(0, "end")
        view.email_entry.insert(0, "bad-email")
        view._save_clicked()
        self.pump(
            lambda: "valid email" in view._message_label.cget("text"),
            label="settings validation error",
        )
        self.assertEqual(app._view_name, "settings")
        self.assertEqual(view.save_btn.cget("state"), "normal")
        self.assertEqual(view.disconnect_btn.cget("state"), "normal")
        self.assertIn("Enter a valid email address", view._message_label.cget("text"))
        self.assertEqual(self.service.get_settings().email, EMAIL)

    def test_settings_verification_failure_shows_error_and_keeps_state(self):
        app = self._launch_connected()
        view = self._open_settings(app)
        self.client.verify_error = AuthenticationError(
            "Gmail rejected that sign-in. Use a 16-character Google App Password."
        )
        view.password_entry.delete(0, "end")
        view.password_entry.insert(0, "qrstuvwxyzabcdef")
        view._save_clicked()
        self.pump(
            lambda: "Gmail rejected" in view._message_label.cget("text"),
            label="settings auth error",
        )
        self.assertEqual(app._view_name, "settings")
        self.assertEqual(self.credentials.get(EMAIL), PASSWORD)
        self.assertEqual(view.save_btn.cget("state"), "normal")

    def test_disconnect_returns_to_onboarding_and_clears_data(self):
        app = self._launch_connected()
        self.assertIsNotNone(self.cache.load())
        view = self._open_settings(app)
        with mock.patch(
            "inbox_brief.ui.settings_view.messagebox.askyesno", return_value=True
        ) as confirm:
            view._disconnect_clicked()
        self.pump(lambda: app._view_name == "onboarding", label="onboarding after disconnect")
        self.assertTrue(confirm.called)
        self.assertFalse(self.service.is_connected())
        self.assertIsNone(self.credentials.get(EMAIL))
        self.assertIsNone(self.store.load())
        self.assertIsNone(self.cache.load())
        self.assertEqual(app._nav_buttons["brief"].cget("state"), "disabled")

    def test_disconnect_cancelled_keeps_account(self):
        app = self._launch_connected()
        view = self._open_settings(app)
        with mock.patch(
            "inbox_brief.ui.settings_view.messagebox.askyesno", return_value=False
        ):
            view._disconnect_clicked()
        self.app.update()
        self.assertEqual(app._view_name, "settings")
        self.assertTrue(self.service.is_connected())
        self.assertEqual(view.disconnect_btn.cget("state"), "normal")

    def test_preview_send_feedback_does_not_call_smtp(self):
        app = self.make_app(demo=True)
        self.pump(lambda: app._view_name == "brief", label="demo brief")
        app._handle_send()
        self.pump(
            lambda: "Preview only" in app._brief_view._feedback_label.cget("text"),
            label="preview hint",
        )
        self.assertEqual(self.sender.sent, [])


if __name__ == "__main__":
    unittest.main()
