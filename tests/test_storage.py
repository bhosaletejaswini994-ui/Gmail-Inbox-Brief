import json
import os
import stat
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from inbox_brief.errors import StorageError
from inbox_brief.paths import (
    DATA_DIR_ENV,
    app_data_dir,
    device_name,
    platform_name,
    resource_path,
)
from inbox_brief.sample_data import sample_digest
from inbox_brief.storage import DigestCache, Settings, SettingsStore

NOW = datetime(2026, 12, 15, 11, 0, tzinfo=timezone.utc)


class SettingsStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.path = self.base / "nested" / "settings.json"

    def test_missing_file_returns_none(self):
        self.assertIsNone(SettingsStore(self.path).load())

    def test_save_and_load_round_trip(self):
        store = SettingsStore(self.path)
        settings = Settings(
            email="reader@example.com",
            send_to="digest@example.com",
            connected_at="2026-12-15T10:00:00+00:00",
            last_synced_at="2026-12-15T11:00:00+00:00",
        )
        store.save(settings)
        self.assertEqual(store.load(), settings)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(data["version"], 1)
        self.assertEqual(data["email"], "reader@example.com")
        self.assertNotIn("password", json.dumps(data).lower())
        self.assertNotIn("secret", json.dumps(data).lower())

    @unittest.skipUnless(os.name == "posix", "POSIX file permissions")
    def test_permissions_are_owner_only(self):
        store = SettingsStore(self.path)
        store.save(Settings("reader@example.com", "reader@example.com", "2026-12-15T10:00:00+00:00"))
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.path.parent).st_mode), 0o700)

    def test_corrupt_json_returns_none(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{not-json", encoding="utf-8")
        self.assertIsNone(SettingsStore(self.path).load())

    def test_wrong_shape_or_missing_email_returns_none(self):
        self.path.parent.mkdir(parents=True)
        for payload in (
            [],
            {"version": 1},
            {"email": ""},
            {"email": "not-an-email"},
            {"email": 42},
        ):
            with self.subTest(payload=payload):
                self.path.write_text(json.dumps(payload), encoding="utf-8")
                self.assertIsNone(SettingsStore(self.path).load())

    def test_send_to_defaults_to_email(self):
        settings = Settings.from_dict({"email": "Reader@Example.com", "connected_at": "x"})
        self.assertEqual(settings.email, "reader@example.com")
        self.assertEqual(settings.send_to, "reader@example.com")

    def test_update_last_synced(self):
        store = SettingsStore(self.path)
        store.save(Settings("reader@example.com", "reader@example.com", "2026-12-15T10:00:00+00:00"))
        updated = store.update_last_synced("2026-12-15T11:30:00+00:00")
        self.assertEqual(updated.last_synced_at, "2026-12-15T11:30:00+00:00")
        self.assertEqual(store.load().last_synced_at, "2026-12-15T11:30:00+00:00")
        store.clear()
        self.assertIsNone(store.update_last_synced("2026-12-15T11:30:00+00:00"))

    def test_clear_is_idempotent(self):
        store = SettingsStore(self.path)
        store.save(Settings("reader@example.com", "reader@example.com", "x"))
        store.clear()
        self.assertFalse(self.path.exists())
        store.clear()

    def test_save_error_raises_storage_error_and_leaves_no_temp_file(self):
        blocker = self.base / "blocker"
        blocker.write_text("I am a file", encoding="utf-8")
        store = SettingsStore(blocker / "settings.json")
        with self.assertRaises(StorageError):
            store.save(Settings("reader@example.com", "reader@example.com", "x"))
        self.assertEqual([p.name for p in self.base.iterdir()], ["blocker"])

    def test_read_error_raises_storage_error(self):
        directory_as_file = self.base / "as_dir"
        directory_as_file.mkdir()
        store = SettingsStore(directory_as_file)
        with self.assertRaises(StorageError):
            store.load()

    def test_clear_error_raises_storage_error(self):
        directory_as_file = self.base / "as_dir"
        directory_as_file.mkdir()
        store = SettingsStore(directory_as_file)
        (directory_as_file / "child.txt").write_text("x", encoding="utf-8")
        with self.assertRaises(StorageError):
            store.clear()


class DigestCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "digest.json"
        self.digest = sample_digest(NOW)

    def test_missing_and_corrupt_cache_return_none(self):
        cache = DigestCache(self.path)
        self.assertIsNone(cache.load())
        self.path.write_text("[]", encoding="utf-8")
        self.assertIsNone(cache.load())
        self.path.write_text('{"version": 1}', encoding="utf-8")
        self.assertIsNone(cache.load())
        self.path.write_text('{"digest": {"date": "2026-12-15"}}', encoding="utf-8")
        self.assertIsNone(cache.load())

    def test_save_and_load_round_trip(self):
        cache = DigestCache(self.path)
        cache.save(self.digest)
        loaded = cache.load()
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.to_dict(), self.digest.to_dict())
        self.assertEqual(loaded.tldr, self.digest.tldr)
        self.assertEqual(len(loaded.emails), 10)
        self.assertEqual(len(loaded.action_items), 4)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        raw = self.path.read_text(encoding="utf-8")
        self.assertNotIn("password", raw.lower())

    def test_corrupt_digest_body_returns_none(self):
        self.path.write_text(
            json.dumps({"version": 1, "digest": {"date": "2026-12-15", "generated_at": "", "tldr": "x", "emails": "oops"}}),
            encoding="utf-8",
        )
        self.assertIsNone(DigestCache(self.path).load())

    def test_clear(self):
        cache = DigestCache(self.path)
        cache.save(self.digest)
        cache.clear()
        self.assertIsNone(cache.load())
        cache.clear()


class PathsTests(unittest.TestCase):
    def test_data_dir_env_override(self):
        with mock.patch.dict(os.environ, {DATA_DIR_ENV: "~/custom-inbox-dir"}):
            self.assertEqual(app_data_dir(), Path.home() / "custom-inbox-dir")
        with mock.patch.dict(os.environ, {DATA_DIR_ENV: "/tmp/inbox-brief-test"}):
            self.assertEqual(app_data_dir(), Path("/tmp/inbox-brief-test"))

    @unittest.skipUnless(sys.platform == "darwin", "macOS default data folder")
    def test_data_dir_default_is_macos_application_support(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(DATA_DIR_ENV, None)
            self.assertEqual(
                app_data_dir(), Path.home() / "Library" / "Application Support" / "Inbox Brief"
            )

    def test_resource_path_finds_development_icon(self):
        icon = resource_path("assets", "app_icon.png")
        self.assertTrue(icon.exists())
        self.assertEqual(icon.name, "app_icon.png")


class CrossPlatformPathTests(unittest.TestCase):
    def test_windows_data_dir_uses_appdata(self):
        with mock.patch("inbox_brief.paths.sys.platform", "win32"):
            with mock.patch.dict(
                os.environ,
                {"APPDATA": "C:/Users/Reader/AppData/Roaming"},
                clear=False,
            ):
                self.assertEqual(
                    app_data_dir(), Path("C:/Users/Reader/AppData/Roaming/Inbox Brief")
                )

    def test_windows_data_dir_falls_back_to_home(self):
        with mock.patch("inbox_brief.paths.sys.platform", "win32"):
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("APPDATA", None)
                self.assertEqual(
                    app_data_dir(),
                    Path.home() / "AppData" / "Roaming" / "Inbox Brief",
                )

    def test_linux_data_dir_uses_xdg(self):
        with mock.patch("inbox_brief.paths.sys.platform", "linux"):
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": "/tmp/xdg"}, clear=False):
                self.assertEqual(app_data_dir(), Path("/tmp/xdg/Inbox Brief"))
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("XDG_DATA_HOME", None)
                self.assertEqual(
                    app_data_dir(), Path.home() / ".local" / "share" / "Inbox Brief"
                )

    def test_device_and_platform_labels(self):
        self.assertEqual(device_name("darwin"), "Mac")
        self.assertEqual(device_name("win32"), "PC")
        self.assertEqual(platform_name("darwin"), "macOS")
        self.assertEqual(platform_name("win32"), "Windows")
        self.assertEqual(platform_name("linux"), "desktop")


if __name__ == "__main__":
    unittest.main()
