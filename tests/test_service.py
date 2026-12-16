import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from inbox_brief.credentials import InMemoryCredentialStore, secure_store_name
from inbox_brief.errors import (
    AuthenticationError,
    ConnectionFailure,
    CredentialStorageError,
    InboxBriefError,
    SendError,
    StorageError,
    ValidationError,
)
from inbox_brief.sample_data import sample_digest, sample_emails
from inbox_brief.service import (
    InboxBriefService,
    validate_app_password,
    validate_connect_email,
    validate_send_to,
)
from inbox_brief.storage import DigestCache, Settings, SettingsStore

NOW = datetime(2026, 12, 15, 11, 0, tzinfo=timezone.utc)
EMAIL = "reader@example.com"
PASSWORD = "abcdefghijklmnop"


class ClientScript:
    """Fake Gmail client factory with scripted outcomes."""

    def __init__(self, messages=None, verify_error=None, fetch_error=None):
        self.messages = messages or []
        self.verify_error = verify_error
        self.fetch_error = fetch_error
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
    def __init__(self, error=None):
        self.error = error
        self.created = []
        self.sent = []

    def factory(self, email, password):
        script = self
        script.created.append((email, password))

        class _Sender:
            def send_digest(self, digest, to_email=None):
                script.sent.append((digest, to_email, email, password))
                if script.error is not None:
                    raise script.error
                return to_email or email

        return _Sender()


class ToggleSettingsStore(SettingsStore):
    """Settings store whose ``save`` can be made to fail on demand."""

    def __init__(self, path):
        super().__init__(path)
        self.fail_saves = False

    def save(self, settings):
        if self.fail_saves:
            raise StorageError("disk full")
        super().save(settings)


class FlakyCredentialStore(InMemoryCredentialStore):
    def __init__(self):
        super().__init__()
        self.fail_delete_for = set()

    def delete(self, email):
        if email in self.fail_delete_for:
            raise CredentialStorageError("keychain unavailable")
        super().delete(email)


class ServiceTestBase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="inboxbrief-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.store = ToggleSettingsStore(self.base / "settings.json")
        self.cache = DigestCache(self.base / "digest.json")
        self.credentials = FlakyCredentialStore()
        self.client_script = ClientScript()
        self.sender_script = SenderScript()
        self.current_now = NOW
        self.service = InboxBriefService(
            settings_store=self.store,
            digest_cache=self.cache,
            credential_store=self.credentials,
            client_factory=self.client_script.factory,
            sender_factory=self.sender_script.factory,
            now_fn=lambda: self.current_now,
        )

    def connect(self, email=EMAIL, password=PASSWORD, send_to=None):
        self.client_script.verify_error = None
        return self.service.connect(email, password, send_to)

    def reset_client_calls(self):
        self.client_script.created.clear()
        self.client_script.verified.clear()
        self.client_script.fetched.clear()


class ValidationHelperTests(unittest.TestCase):
    def test_validate_connect_email(self):
        self.assertEqual(validate_connect_email("  Reader@Example.com "), "reader@example.com")
        with self.assertRaises(ValidationError) as ctx:
            validate_connect_email("   ")
        self.assertEqual(ctx.exception.message, "Enter your Gmail address.")
        with self.assertRaises(ValidationError):
            validate_connect_email("not-an-email")

    def test_validate_send_to(self):
        self.assertEqual(validate_send_to(" Digest@Example.com "), "digest@example.com")
        with self.assertRaises(ValidationError) as ctx:
            validate_send_to("")
        self.assertIn("where digests should be sent", ctx.exception.message)
        with self.assertRaises(ValidationError):
            validate_send_to("bad")

    def test_validate_app_password(self):
        self.assertEqual(validate_app_password("abcd efgh ijkl mnop"), PASSWORD)
        for value in ("", "   ", "short", "x" * 11, "x" * 65, "abcdefghijklmnopé"):
            with self.subTest(value=value[:20]):
                with self.assertRaises(ValidationError):
                    validate_app_password(value)


class ConnectTests(ServiceTestBase):
    def test_initially_disconnected(self):
        self.assertFalse(self.service.is_connected())
        self.assertIsNone(self.service.get_settings())
        self.assertIsNone(self.service.get_cached_digest())

    def test_connect_validation_failures_do_not_touch_gmail_or_storage(self):
        cases = [
            ("", PASSWORD, None, "Enter your Gmail address."),
            ("bad-email", PASSWORD, None, "valid email address"),
            (EMAIL, "short", None, "doesn't look like a Google App Password"),
            (EMAIL, PASSWORD, "bad-send-to", "valid email address for digests"),
        ]
        for email, password, send_to, snippet in cases:
            with self.subTest(email=email, password=password, send_to=send_to):
                with self.assertRaises(ValidationError) as ctx:
                    self.service.connect(email, password, send_to)
                self.assertIn(snippet, ctx.exception.message)
        self.assertEqual(self.client_script.created, [])
        self.assertIsNone(self.credentials.get(EMAIL))
        self.assertFalse(self.service.is_connected())

    def test_connect_verifies_before_saving_anything(self):
        self.client_script.verify_error = AuthenticationError("Gmail rejected that sign-in.")
        with self.assertRaises(AuthenticationError):
            self.service.connect(" Reader@Example.com ", "abcd efgh ijkl mnop")
        self.assertEqual(
            self.client_script.created, [(EMAIL, PASSWORD)]
        )
        self.assertEqual(self.client_script.verified, [(EMAIL, PASSWORD)])
        self.assertIsNone(self.credentials.get(EMAIL))
        self.assertFalse(self.service.is_connected())
        self.assertFalse((self.base / "settings.json").exists())

    def test_connect_success_saves_password_and_settings(self):
        settings = self.service.connect(
            " Reader@Example.com ", "abcd efgh ijkl mnop", None
        )
        self.assertEqual(settings.email, EMAIL)
        self.assertEqual(settings.send_to, EMAIL)
        self.assertEqual(settings.connected_at, NOW.isoformat(timespec="seconds"))
        self.assertIsNone(settings.last_synced_at)
        self.assertEqual(self.credentials.get(EMAIL), PASSWORD)
        self.assertTrue(self.service.is_connected())
        self.assertEqual(self.service.get_settings(), settings)
        raw = (self.base / "settings.json").read_text(encoding="utf-8")
        self.assertNotIn(PASSWORD, raw)

    def test_connect_with_explicit_send_to(self):
        settings = self.connect(send_to=" Briefs@Example.com ")
        self.assertEqual(settings.send_to, "briefs@example.com")

    def test_connect_rolls_back_new_credential_when_settings_save_fails(self):
        self.store.fail_saves = True
        with self.assertRaises(StorageError):
            self.connect()
        self.assertIsNone(self.credentials.get(EMAIL))
        self.assertFalse(self.service.is_connected())

    def test_connect_rolls_back_to_previous_secret_when_settings_save_fails(self):
        self.connect()
        previous = self.credentials.get(EMAIL)
        new_password = "qrstuvwxyzabcdef"
        self.store.fail_saves = True
        with self.assertRaises(StorageError):
            self.service.connect(EMAIL, new_password)
        self.assertEqual(self.credentials.get(EMAIL), previous)
        self.assertEqual(self.service.get_settings().email, EMAIL)

    def test_connect_switching_accounts_removes_old_credential(self):
        self.connect()
        self.connect(email="second@example.com", password="qrstuvwxyzabcdef")
        self.assertIsNone(self.credentials.get(EMAIL))
        self.assertEqual(
            self.credentials.get("second@example.com"), "qrstuvwxyzabcdef"
        )
        self.assertEqual(self.service.get_settings().email, "second@example.com")

    def test_connect_switching_accounts_tolerates_old_credential_delete_failure(self):
        self.connect()
        self.credentials.fail_delete_for.add(EMAIL)
        settings = self.connect(email="second@example.com", password="qrstuvwxyzabcdef")
        self.assertEqual(settings.email, "second@example.com")
        self.assertEqual(self.credentials.get(EMAIL), PASSWORD)

    def test_connect_credential_storage_failure_prevents_settings(self):
        self.credentials.set = lambda email, pw: (_ for _ in ()).throw(
            CredentialStorageError("keychain locked")
        )
        with self.assertRaises(CredentialStorageError):
            self.connect()
        self.assertFalse(self.service.is_connected())


class RefreshTests(ServiceTestBase):
    def test_refresh_without_settings_asks_to_connect(self):
        with self.assertRaises(InboxBriefError) as ctx:
            self.service.refresh_digest()
        self.assertEqual(ctx.exception.message, "Connect your Gmail account first.")
        self.assertEqual(self.client_script.created, [])

    def test_refresh_without_stored_password_explains_keychain(self):
        self.connect()
        self.reset_client_calls()
        self.credentials.delete(EMAIL)
        with self.assertRaises(InboxBriefError) as ctx:
            self.service.refresh_digest()
        self.assertIn(f"missing from the {secure_store_name()}", ctx.exception.message)
        self.assertEqual(self.client_script.created, [])
        self.assertEqual(self.client_script.fetched, [])

    def test_refresh_success_summarizes_caches_and_stamps_settings(self):
        self.connect()
        self.client_script.verify_error = None
        self.client_script.messages = sample_emails(NOW)
        digest = self.service.refresh_digest()
        self.assertEqual(digest.email_count, 10)
        self.assertEqual(digest.action_count, 4)
        self.assertEqual(digest.date, "2026-12-15")
        self.assertEqual(self.client_script.created[-1], (EMAIL, PASSWORD))
        self.assertEqual(self.client_script.fetched[-1][0:2], (EMAIL, PASSWORD))
        self.assertEqual(self.client_script.fetched[-1][2], NOW)
        self.assertEqual(self.cache.load().to_dict(), digest.to_dict())
        self.assertEqual(
            self.service.get_settings().last_synced_at,
            NOW.isoformat(timespec="seconds"),
        )
        self.assertEqual(self.service.get_cached_digest(), digest)
        self.assertEqual(self.service.get_cached_digest(now=NOW), digest)

    def test_refresh_uses_injected_now_when_given(self):
        self.connect()
        explicit = NOW + timedelta(hours=2)
        self.service.refresh_digest(now=explicit)
        self.assertEqual(self.client_script.fetched[-1][2], explicit)
        self.assertEqual(self.cache.load().date, "2026-12-15")

    def test_cached_digest_is_only_returned_for_today(self):
        self.connect()
        self.cache.save(sample_digest(NOW))
        self.assertIsNotNone(self.service.get_cached_digest(now=NOW))
        self.assertIsNone(
            self.service.get_cached_digest(now=NOW + timedelta(days=1))
        )
        self.current_now = NOW - timedelta(days=1)
        self.assertIsNone(self.service.get_cached_digest())

    def test_refresh_fetch_failure_propagates_and_keeps_previous_cache(self):
        self.connect()
        previous = sample_digest(NOW)
        self.cache.save(previous)
        self.client_script.fetch_error = ConnectionFailure("Couldn't reach Gmail.")
        with self.assertRaises(ConnectionFailure):
            self.service.refresh_digest()
        self.assertEqual(self.cache.load().to_dict(), previous.to_dict())
        self.assertIsNone(self.service.get_settings().last_synced_at)

    def test_refresh_survives_cache_write_failure(self):
        self.connect()
        self.cache.path = self.base / "file-not-dir"
        self.cache.path.write_text("blocker", encoding="utf-8")
        # Make the cache path a directory so saving raises StorageError.
        self.cache.path.unlink()
        self.cache.path.mkdir()
        (self.cache.path / "child").write_text("x", encoding="utf-8")
        self.client_script.messages = sample_emails(NOW)
        digest = self.service.refresh_digest()
        self.assertEqual(digest.email_count, 10)

    def test_refresh_survives_settings_write_failure(self):
        self.connect()
        self.client_script.messages = sample_emails(NOW)
        self.store.fail_saves = True
        digest = self.service.refresh_digest()
        self.assertEqual(digest.email_count, 10)
        self.assertEqual(self.cache.load().to_dict(), digest.to_dict())


class SendDigestTests(ServiceTestBase):
    def test_send_without_settings(self):
        digest = sample_digest(NOW)
        with self.assertRaises(InboxBriefError) as ctx:
            self.service.send_digest(digest)
        self.assertEqual(
            ctx.exception.message, "Connect Gmail in Settings before emailing a digest."
        )
        self.assertEqual(self.sender_script.created, [])

    def test_send_without_stored_password(self):
        self.connect()
        self.credentials.delete(EMAIL)
        with self.assertRaises(InboxBriefError) as ctx:
            self.service.send_digest(sample_digest(NOW))
        self.assertIn(f"missing from the {secure_store_name()}", ctx.exception.message)
        self.assertEqual(self.sender_script.created, [])

    def test_send_success(self):
        self.connect(send_to="briefs@example.com")
        digest = sample_digest(NOW)
        recipient = self.service.send_digest(digest)
        self.assertEqual(recipient, "briefs@example.com")
        self.assertEqual(self.sender_script.created, [(EMAIL, PASSWORD)])
        sent_digest, to_email, from_email, password = self.sender_script.sent[0]
        self.assertEqual(sent_digest.to_dict(), digest.to_dict())
        self.assertEqual(to_email, "briefs@example.com")
        self.assertEqual(from_email, EMAIL)
        self.assertEqual(password, PASSWORD)

    def test_send_failure_propagates(self):
        self.connect()
        self.sender_script.error = SendError("The digest couldn't be sent.")
        with self.assertRaises(SendError):
            self.service.send_digest(sample_digest(NOW))


class UpdateSettingsTests(ServiceTestBase):
    def test_update_without_settings(self):
        with self.assertRaises(InboxBriefError):
            self.service.update_settings(EMAIL, EMAIL, None)

    def test_validation_errors(self):
        self.connect()
        self.reset_client_calls()
        with self.assertRaises(ValidationError):
            self.service.update_settings("bad-email", EMAIL, None)
        with self.assertRaises(ValidationError):
            self.service.update_settings(EMAIL, "bad-send-to", None)
        with self.assertRaises(ValidationError) as ctx:
            self.service.update_settings(EMAIL, EMAIL, "short")
        self.assertIn("doesn't look like a Google App Password", ctx.exception.message)
        self.assertEqual(self.client_script.verified, [])
        self.assertEqual(self.credentials.get(EMAIL), PASSWORD)

    def test_changing_email_requires_new_password(self):
        self.connect()
        self.reset_client_calls()
        for password in (None, "", "   "):
            with self.subTest(password=password):
                with self.assertRaises(ValidationError) as ctx:
                    self.service.update_settings("second@example.com", "second@example.com", password)
                self.assertEqual(
                    ctx.exception.message, "Enter the App Password for the new Gmail address."
                )
        self.assertEqual(self.client_script.verified, [])
        self.assertEqual(self.service.get_settings().email, EMAIL)

    def test_update_send_to_only_does_not_reverify(self):
        self.connect()
        self.reset_client_calls()
        self.store.save(self.service.get_settings().__class__(
            email=EMAIL,
            send_to=EMAIL,
            connected_at="2026-12-01T09:00:00+00:00",
            last_synced_at="2026-12-14T09:00:00+00:00",
        ))
        settings = self.service.update_settings(EMAIL, "Briefs@Example.com")
        self.assertEqual(settings.send_to, "briefs@example.com")
        self.assertEqual(settings.email, EMAIL)
        self.assertEqual(settings.connected_at, "2026-12-01T09:00:00+00:00")
        self.assertEqual(settings.last_synced_at, "2026-12-14T09:00:00+00:00")
        self.assertEqual(self.client_script.verified, [])
        self.assertEqual(self.credentials.get(EMAIL), PASSWORD)

    def test_update_password_same_email_verifies_and_keeps_metadata(self):
        self.connect()
        self.reset_client_calls()
        self.store.save(Settings(
            email=EMAIL,
            send_to=EMAIL,
            connected_at="2026-12-01T09:00:00+00:00",
            last_synced_at="2026-12-14T09:00:00+00:00",
        ))
        self.cache.save(sample_digest(NOW))
        new_password = "qrstuvwxyzabcdef"
        settings = self.service.update_settings(EMAIL, EMAIL, new_password)
        self.assertEqual(self.client_script.verified, [(EMAIL, new_password)])
        self.assertEqual(self.credentials.get(EMAIL), new_password)
        self.assertEqual(settings.connected_at, "2026-12-01T09:00:00+00:00")
        self.assertEqual(settings.last_synced_at, "2026-12-14T09:00:00+00:00")
        self.assertIsNotNone(self.cache.load())

    def test_update_password_verification_failure_changes_nothing(self):
        self.connect()
        before = self.service.get_settings().to_dict()
        self.client_script.verify_error = AuthenticationError("Gmail rejected that sign-in.")
        with self.assertRaises(AuthenticationError):
            self.service.update_settings(EMAIL, EMAIL, "qrstuvwxyzabcdef")
        self.assertEqual(self.credentials.get(EMAIL), PASSWORD)
        self.assertEqual(self.service.get_settings().to_dict(), before)

    def test_update_email_with_new_password_switches_everything(self):
        self.connect()
        self.reset_client_calls()
        self.store.save(Settings(
            email=EMAIL,
            send_to=EMAIL,
            connected_at="2026-12-01T09:00:00+00:00",
            last_synced_at="2026-12-14T09:00:00+00:00",
        ))
        self.cache.save(sample_digest(NOW))
        new_email = "second@example.com"
        new_password = "qrstuvwxyzabcdef"
        settings = self.service.update_settings(new_email, "briefs@example.com", new_password)
        self.assertEqual(self.client_script.verified, [(new_email, new_password)])
        self.assertEqual(settings.email, new_email)
        self.assertEqual(settings.send_to, "briefs@example.com")
        self.assertEqual(settings.connected_at, NOW.isoformat(timespec="seconds"))
        self.assertIsNone(settings.last_synced_at)
        self.assertEqual(self.credentials.get(new_email), new_password)
        self.assertIsNone(self.credentials.get(EMAIL))
        self.assertIsNone(self.cache.load())

    def test_update_email_verification_failure_changes_nothing(self):
        self.connect()
        self.cache.save(sample_digest(NOW))
        self.client_script.verify_error = AuthenticationError("Gmail rejected that sign-in.")
        with self.assertRaises(AuthenticationError):
            self.service.update_settings("second@example.com", "second@example.com", "qrstuvwxyzabcdef")
        self.assertEqual(self.service.get_settings().email, EMAIL)
        self.assertEqual(self.credentials.get(EMAIL), PASSWORD)
        self.assertIsNone(self.credentials.get("second@example.com"))
        self.assertIsNotNone(self.cache.load())

    def test_update_email_save_failure_rolls_back_new_credential(self):
        self.connect()
        self.store.fail_saves = True
        with self.assertRaises(StorageError):
            self.service.update_settings("second@example.com", "second@example.com", "qrstuvwxyzabcdef")
        self.assertIsNone(self.credentials.get("second@example.com"))
        self.assertEqual(self.credentials.get(EMAIL), PASSWORD)
        self.assertEqual(self.service.get_settings().email, EMAIL)

    def test_update_password_save_failure_restores_previous_secret(self):
        self.connect()
        self.store.fail_saves = True
        with self.assertRaises(StorageError):
            self.service.update_settings(EMAIL, EMAIL, "qrstuvwxyzabcdef")
        self.assertEqual(self.credentials.get(EMAIL), PASSWORD)

    def test_update_blank_password_when_keychain_item_missing(self):
        self.connect()
        self.credentials.delete(EMAIL)
        with self.assertRaises(ValidationError) as ctx:
            self.service.update_settings(EMAIL, "briefs@example.com", None)
        self.assertIn("Enter your Google App Password", ctx.exception.message)

    def test_update_email_tolerates_old_credential_delete_failure(self):
        self.connect()
        self.credentials.fail_delete_for.add(EMAIL)
        settings = self.service.update_settings("second@example.com", "second@example.com", "qrstuvwxyzabcdef")
        self.assertEqual(settings.email, "second@example.com")
        self.assertEqual(self.credentials.get("second@example.com"), "qrstuvwxyzabcdef")


class DisconnectTests(ServiceTestBase):
    def test_disconnect_removes_credentials_settings_and_cache(self):
        self.connect()
        self.client_script.messages = sample_emails(NOW)
        self.service.refresh_digest()
        self.service.disconnect()
        self.assertIsNone(self.credentials.get(EMAIL))
        self.assertIsNone(self.service.get_settings())
        self.assertIsNone(self.cache.load())
        self.assertFalse(self.service.is_connected())
        self.assertFalse((self.base / "settings.json").exists())
        self.assertFalse((self.base / "digest.json").exists())

    def test_disconnect_without_settings_still_clears_cache(self):
        self.cache.save(sample_digest(NOW))
        self.service.disconnect()
        self.assertIsNone(self.cache.load())

    def test_disconnect_keeps_state_when_keychain_delete_fails(self):
        self.connect()
        self.cache.save(sample_digest(NOW))
        self.credentials.fail_delete_for.add(EMAIL)
        with self.assertRaises(CredentialStorageError):
            self.service.disconnect()
        self.assertIsNotNone(self.service.get_settings())
        self.assertIsNotNone(self.cache.load())
        self.assertEqual(self.credentials.get(EMAIL), PASSWORD)


if __name__ == "__main__":
    unittest.main()
