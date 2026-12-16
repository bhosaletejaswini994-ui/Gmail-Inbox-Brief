import subprocess
import unittest

from inbox_brief.credentials import (
    CREDENTIAL_SERVICE,
    KEYCHAIN_SERVICE,
    InMemoryCredentialStore,
    KeychainCredentialStore,
    WindowsCredentialStore,
    default_credential_store,
    secure_store_name,
)
from inbox_brief.errors import CredentialStorageError


def result(returncode=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(
        args=["security"], returncode=returncode, stdout=stdout, stderr=stderr
    )


class FakeRunner:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, args, **kwargs):
        self.calls.append((args, kwargs))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class KeychainCredentialStoreTests(unittest.TestCase):
    def store(self, responses, password="abcdefghijklmnop"):
        runner = FakeRunner(responses)
        return (
            KeychainCredentialStore(
                "test.service", security_bin="/usr/bin/security", runner=runner, platform="darwin"
            ),
            runner,
        )

    def test_default_service_name(self):
        self.assertEqual(KEYCHAIN_SERVICE, "com.tejaswini.inboxbrief.gmail")

    def test_get_reads_password(self):
        store, runner = self.store([result(stdout="abcdefghijklmnop\n")])
        self.assertEqual(store.get("reader@example.com"), "abcdefghijklmnop")
        args, kwargs = runner.calls[0]
        self.assertEqual(
            args,
            [
                "/usr/bin/security",
                "find-generic-password",
                "-a",
                "reader@example.com",
                "-s",
                "test.service",
                "-w",
            ],
        )
        self.assertTrue(kwargs["capture_output"])
        self.assertTrue(kwargs["text"])
        self.assertFalse(kwargs["check"])

    def test_get_empty_secret_returns_none(self):
        store, _ = self.store([result(stdout="\n")])
        self.assertIsNone(store.get("reader@example.com"))

    def test_get_missing_item_returns_none(self):
        for response in (
            result(returncode=44, stderr="The specified item could not be found in the keychain."),
            result(returncode=44, stderr=""),
            result(returncode=1, stderr="security: unable to find item"),
        ):
            with self.subTest(response=response):
                store, _ = self.store([response])
                self.assertIsNone(store.get("reader@example.com"))

    def test_get_other_failure_raises(self):
        store, _ = self.store([result(returncode=51, stderr="User interaction is not allowed.")])
        with self.assertRaises(CredentialStorageError):
            store.get("reader@example.com")

    def test_get_subprocess_error_raises(self):
        store, _ = self.store([OSError("security missing")])
        with self.assertRaises(CredentialStorageError):
            store.get("reader@example.com")

    def test_set_adds_password(self):
        store, runner = self.store([result()])
        store.set("reader@example.com", "abcdefghijklmnop")
        self.assertEqual(
            runner.calls[0][0],
            [
                "/usr/bin/security",
                "add-generic-password",
                "-U",
                "-a",
                "reader@example.com",
                "-s",
                "test.service",
                "-w",
                "abcdefghijklmnop",
            ],
        )

    def test_set_failure_raises(self):
        for response in (result(returncode=1, stderr="denied"), OSError("no binary")):
            with self.subTest(response=response):
                store, _ = self.store([response])
                with self.assertRaises(CredentialStorageError):
                    store.set("reader@example.com", "secret")

    def test_delete_removes_password(self):
        store, runner = self.store([result()])
        store.delete("reader@example.com")
        self.assertEqual(
            runner.calls[0][0],
            [
                "/usr/bin/security",
                "delete-generic-password",
                "-a",
                "reader@example.com",
                "-s",
                "test.service",
            ],
        )

    def test_delete_missing_item_is_ok(self):
        store, _ = self.store([result(returncode=44, stderr="could not be found")])
        store.delete("reader@example.com")

    def test_delete_failure_raises(self):
        for response in (result(returncode=1, stderr="denied"), OSError("no binary")):
            with self.subTest(response=response):
                store, _ = self.store([response])
                with self.assertRaises(CredentialStorageError):
                    store.delete("reader@example.com")

    def test_non_macos_platform_is_rejected(self):
        for platform in ("linux", "win32"):
            with self.subTest(platform=platform):
                runner = FakeRunner([])
                store = KeychainCredentialStore(
                    "test.service", runner=runner, platform=platform
                )
                for operation in (
                    lambda: store.get("reader@example.com"),
                    lambda: store.set("reader@example.com", "secret"),
                    lambda: store.delete("reader@example.com"),
                ):
                    with self.assertRaises(CredentialStorageError):
                        operation()
                self.assertEqual(runner.calls, [])


class FakeWindowsApi:
    def __init__(self):
        self.items: dict[str, str] = {}
        self.calls = []

    def read(self, target):
        self.calls.append(("read", target))
        return self.items.get(target)

    def write(self, target, username, secret):
        self.calls.append(("write", target, username, secret))
        self.items[target] = secret

    def delete(self, target):
        self.calls.append(("delete", target))
        self.items.pop(target, None)


class WindowsCredentialStoreTests(unittest.TestCase):
    def store(self, api=None, platform="win32"):
        return WindowsCredentialStore(
            "test.service", api=api or FakeWindowsApi(), platform=platform
        )

    def test_service_name_matches_keychain_alias(self):
        self.assertEqual(CREDENTIAL_SERVICE, KEYCHAIN_SERVICE)
        self.assertEqual(CREDENTIAL_SERVICE, "com.tejaswini.inboxbrief.gmail")

    def test_round_trip_and_target_name(self):
        api = FakeWindowsApi()
        store = self.store(api)
        self.assertIsNone(store.get("reader@example.com"))
        store.set("reader@example.com", "abcdefghijklmnop")
        self.assertEqual(store.get("reader@example.com"), "abcdefghijklmnop")
        self.assertEqual(
            api.calls,
            [
                ("read", "test.service/reader@example.com"),
                ("write", "test.service/reader@example.com", "reader@example.com", "abcdefghijklmnop"),
                ("read", "test.service/reader@example.com"),
            ],
        )
        store.delete("reader@example.com")
        self.assertEqual(api.calls[-1], ("delete", "test.service/reader@example.com"))
        self.assertIsNone(store.get("reader@example.com"))

    def test_delete_missing_is_idempotent(self):
        api = FakeWindowsApi()
        store = self.store(api)
        store.delete("never@example.com")
        store.delete("never@example.com")
        self.assertEqual(api.calls, [
            ("delete", "test.service/never@example.com"),
            ("delete", "test.service/never@example.com"),
        ])

    def test_api_failures_map_to_friendly_errors(self):
        class BrokenApi:
            def read(self, target):
                raise OSError(5, "Access denied")

            def write(self, target, username, secret):
                raise OSError(5, "Access denied")

            def delete(self, target):
                raise OSError(5, "Access denied")

        store = self.store(BrokenApi())
        for operation in (
            lambda: store.get("reader@example.com"),
            lambda: store.set("reader@example.com", "secret"),
            lambda: store.delete("reader@example.com"),
        ):
            with self.subTest(operation=operation):
                with self.assertRaises(CredentialStorageError):
                    operation()

    def test_requires_windows(self):
        api = FakeWindowsApi()
        store = self.store(api, platform="darwin")
        for operation in (
            lambda: store.get("reader@example.com"),
            lambda: store.set("reader@example.com", "secret"),
            lambda: store.delete("reader@example.com"),
        ):
            with self.subTest(operation=operation):
                with self.assertRaises(CredentialStorageError):
                    operation()
        self.assertEqual(api.calls, [])

    def test_default_store_selection_and_labels(self):
        self.assertIsInstance(default_credential_store("darwin"), KeychainCredentialStore)
        self.assertIsInstance(default_credential_store("win32"), WindowsCredentialStore)
        self.assertEqual(secure_store_name("darwin"), "macOS Keychain")
        self.assertEqual(secure_store_name("win32"), "Windows Credential Manager")
        self.assertEqual(
            default_credential_store("win32").service, "com.tejaswini.inboxbrief.gmail"
        )


class InMemoryCredentialStoreTests(unittest.TestCase):
    def test_round_trip(self):
        store = InMemoryCredentialStore()
        self.assertIsNone(store.get("a@example.com"))
        store.set("a@example.com", "one")
        store.set("a@example.com", "two")
        self.assertEqual(store.get("a@example.com"), "two")
        store.delete("a@example.com")
        self.assertIsNone(store.get("a@example.com"))
        store.delete("never-there@example.com")


if __name__ == "__main__":
    unittest.main()
