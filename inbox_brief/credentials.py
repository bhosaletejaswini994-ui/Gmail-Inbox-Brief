"""Secure credential storage for the Gmail App Password.

macOS uses the login Keychain through the built-in ``security`` command.
Windows uses the Windows Credential Manager through ``advapi32`` (ctypes), so
no third-party dependency is needed and the secret is never written to disk by
Inbox Brief.  ``InMemoryCredentialStore`` exists for tests and local demos.
"""

from __future__ import annotations

import subprocess
import sys
from typing import Callable

from . import BUNDLE_ID
from .errors import CredentialStorageError
from .paths import is_windows

CREDENTIAL_SERVICE = f"{BUNDLE_ID}.gmail"
# Kept as an alias so existing settings/tests keep the same service name.
KEYCHAIN_SERVICE = CREDENTIAL_SERVICE

CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2
ERROR_NOT_FOUND = 1168

_KEYCHAIN_READ_ERROR = (
    "Inbox Brief couldn't read your App Password from the macOS Keychain. "
    "Make sure Keychain Access is unlocked, then reconnect Gmail in Settings."
)
_KEYCHAIN_WRITE_ERROR = (
    "Inbox Brief couldn't save your App Password to the macOS Keychain. "
    "Make sure Keychain Access is unlocked and try again."
)
_WINDOWS_READ_ERROR = (
    "Inbox Brief couldn't read your App Password from Windows Credential "
    "Manager. Try reconnecting Gmail in Settings."
)
_WINDOWS_WRITE_ERROR = (
    "Inbox Brief couldn't save your App Password to Windows Credential "
    "Manager. Try again, or reconnect Gmail in Settings."
)
_WINDOWS_DELETE_ERROR = (
    "Inbox Brief couldn't remove your App Password from Windows Credential "
    "Manager. You can delete the 'Inbox Brief' entry manually in Credential "
    "Manager."
)


def secure_store_name(platform: str | None = None) -> str:
    """Human-readable name of the OS credential store for UI copy."""

    value = platform if platform is not None else sys.platform
    if value == "win32":
        return "Windows Credential Manager"
    if value == "darwin":
        return "macOS Keychain"
    return "operating system credential store"


def default_credential_store(platform: str | None = None):
    """Pick the native credential store for this operating system."""

    value = platform if platform is not None else sys.platform
    if value == "win32":
        return WindowsCredentialStore(platform=value)
    return KeychainCredentialStore(platform=value)


class KeychainCredentialStore:
    """Read, write and delete Gmail App Passwords in the macOS login Keychain."""

    def __init__(
        self,
        service: str = KEYCHAIN_SERVICE,
        *,
        security_bin: str = "/usr/bin/security",
        runner: Callable[..., subprocess.CompletedProcess] = subprocess.run,
        platform: str | None = None,
    ):
        self.service = service
        self.security_bin = security_bin
        self._runner = runner
        self._platform = platform if platform is not None else sys.platform

    def _run(self, args: list[str]) -> subprocess.CompletedProcess:
        return self._runner(
            [self.security_bin, *args],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )

    def _require_macos(self) -> None:
        if self._platform != "darwin":
            raise CredentialStorageError(
                "Secure credential storage is available in the packaged macOS "
                "and Windows apps."
            )

    @staticmethod
    def _is_missing(returncode: int, stderr: str) -> bool:
        text = (stderr or "").lower()
        return returncode == 44 or "could not be found" in text or "unable to find" in text

    def get(self, email: str) -> str | None:
        self._require_macos()
        try:
            result = self._run(
                ["find-generic-password", "-a", email, "-s", self.service, "-w"]
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise CredentialStorageError(_KEYCHAIN_READ_ERROR) from exc
        if result.returncode == 0:
            secret = (result.stdout or "").rstrip("\r\n")
            return secret or None
        if self._is_missing(result.returncode, result.stderr or ""):
            return None
        raise CredentialStorageError(_KEYCHAIN_READ_ERROR)

    def set(self, email: str, password: str) -> None:
        self._require_macos()
        try:
            result = self._run(
                [
                    "add-generic-password",
                    "-U",
                    "-a",
                    email,
                    "-s",
                    self.service,
                    "-w",
                    password,
                ]
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise CredentialStorageError(_KEYCHAIN_WRITE_ERROR) from exc
        if result.returncode != 0:
            raise CredentialStorageError(_KEYCHAIN_WRITE_ERROR)

    def delete(self, email: str) -> None:
        self._require_macos()
        try:
            result = self._run(
                ["delete-generic-password", "-a", email, "-s", self.service]
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise CredentialStorageError(
                "Inbox Brief couldn't remove your App Password from the macOS Keychain. "
                "You can delete the 'Inbox Brief' item manually in Keychain Access."
            ) from exc
        if result.returncode == 0 or self._is_missing(result.returncode, result.stderr or ""):
            return
        raise CredentialStorageError(
            "Inbox Brief couldn't remove your App Password from the macOS Keychain. "
            "You can delete the 'Inbox Brief' item manually in Keychain Access."
        )


class WindowsCredentialApi:
    """Small ctypes wrapper around the Windows Credential Manager.

    Generic credentials are stored under a target name and read back as a
    UTF-16-LE blob.  The class is only instantiated on Windows (or with an
    injected fake in tests).
    """

    def __init__(self) -> None:
        if not is_windows():
            raise CredentialStorageError(
                "Windows Credential Manager is only available in the Windows build."
            )

        import ctypes
        from ctypes import wintypes

        class FILETIME(ctypes.Structure):
            _fields_ = [
                ("dwLowDateTime", wintypes.DWORD),
                ("dwHighDateTime", wintypes.DWORD),
            ]

        class CREDENTIAL(ctypes.Structure):
            _fields_ = [
                ("Flags", wintypes.DWORD),
                ("Type", wintypes.DWORD),
                ("TargetName", wintypes.LPWSTR),
                ("Comment", wintypes.LPWSTR),
                ("LastWritten", FILETIME),
                ("CredentialBlobSize", wintypes.DWORD),
                ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                ("Persist", wintypes.DWORD),
                ("AttributeCount", wintypes.DWORD),
                ("Attributes", ctypes.c_void_p),
                ("TargetAlias", wintypes.LPWSTR),
                ("UserName", wintypes.LPWSTR),
            ]

        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        advapi32.CredReadW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
            ctypes.POINTER(ctypes.POINTER(CREDENTIAL)),
        ]
        advapi32.CredReadW.restype = wintypes.BOOL
        advapi32.CredWriteW.argtypes = [
            ctypes.POINTER(CREDENTIAL),
            wintypes.DWORD,
        ]
        advapi32.CredWriteW.restype = wintypes.BOOL
        advapi32.CredDeleteW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            wintypes.DWORD,
        ]
        advapi32.CredDeleteW.restype = wintypes.BOOL
        advapi32.CredFree.argtypes = [ctypes.c_void_p]
        advapi32.CredFree.restype = None

        self._ctypes = ctypes
        self._wintypes = wintypes
        self._credential = CREDENTIAL
        self._advapi32 = advapi32

    def read(self, target: str) -> str | None:
        ctypes = self._ctypes
        pointer = ctypes.POINTER(self._credential)()
        if not self._advapi32.CredReadW(
            target, CRED_TYPE_GENERIC, 0, ctypes.byref(pointer)
        ):
            error = ctypes.get_last_error()
            if error == ERROR_NOT_FOUND:
                return None
            raise OSError(error, ctypes.FormatError(error))
        try:
            credential = pointer.contents
            size = int(credential.CredentialBlobSize)
            if size <= 0:
                return None
            raw = ctypes.string_at(credential.CredentialBlob, size)
            return raw.decode("utf-16-le").rstrip("\x00") or None
        finally:
            self._advapi32.CredFree(ctypes.cast(pointer, ctypes.c_void_p))

    def write(self, target: str, username: str, secret: str) -> None:
        ctypes = self._ctypes
        blob = secret.encode("utf-16-le")
        buffer = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)

        credential = self._credential()
        credential.Flags = 0
        credential.Type = CRED_TYPE_GENERIC
        credential.TargetName = target
        credential.Comment = None
        credential.CredentialBlobSize = len(blob)
        credential.CredentialBlob = ctypes.cast(
            buffer, ctypes.POINTER(ctypes.c_ubyte)
        )
        credential.Persist = CRED_PERSIST_LOCAL_MACHINE
        credential.AttributeCount = 0
        credential.Attributes = None
        credential.TargetAlias = None
        credential.UserName = username

        if not self._advapi32.CredWriteW(ctypes.byref(credential), 0):
            error = ctypes.get_last_error()
            raise OSError(error, ctypes.FormatError(error))

    def delete(self, target: str) -> None:
        ctypes = self._ctypes
        if not self._advapi32.CredDeleteW(target, CRED_TYPE_GENERIC, 0):
            error = ctypes.get_last_error()
            if error == ERROR_NOT_FOUND:
                return
            raise OSError(error, ctypes.FormatError(error))


class WindowsCredentialStore:
    """Read, write and delete Gmail App Passwords in Windows Credential Manager."""

    def __init__(
        self,
        service: str = CREDENTIAL_SERVICE,
        *,
        api: WindowsCredentialApi | None = None,
        platform: str | None = None,
    ):
        self.service = service
        self._api = api
        self._platform = platform if platform is not None else sys.platform

    def _require_windows(self) -> None:
        if not is_windows(self._platform):
            raise CredentialStorageError(
                "Windows Credential Manager is only available in the packaged "
                "Windows app."
            )

    def _get_api(self) -> WindowsCredentialApi:
        if self._api is None:
            self._api = WindowsCredentialApi()
        return self._api

    def _target(self, email: str) -> str:
        return f"{self.service}/{email}"

    def get(self, email: str) -> str | None:
        self._require_windows()
        try:
            return self._get_api().read(self._target(email))
        except CredentialStorageError:
            raise
        except Exception as exc:
            raise CredentialStorageError(_WINDOWS_READ_ERROR) from exc

    def set(self, email: str, password: str) -> None:
        self._require_windows()
        try:
            self._get_api().write(self._target(email), email, password)
        except CredentialStorageError:
            raise
        except Exception as exc:
            raise CredentialStorageError(_WINDOWS_WRITE_ERROR) from exc

    def delete(self, email: str) -> None:
        self._require_windows()
        try:
            self._get_api().delete(self._target(email))
        except CredentialStorageError:
            raise
        except Exception as exc:
            raise CredentialStorageError(_WINDOWS_DELETE_ERROR) from exc


class InMemoryCredentialStore:
    """A tiny in-memory store with the same interface, used by tests/demos."""

    def __init__(self) -> None:
        self._items: dict[str, str] = {}

    def get(self, email: str) -> str | None:
        return self._items.get(email)

    def set(self, email: str, password: str) -> None:
        self._items[email] = password

    def delete(self, email: str) -> None:
        self._items.pop(email, None)
