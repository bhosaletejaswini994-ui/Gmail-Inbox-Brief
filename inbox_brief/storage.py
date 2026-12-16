"""Local JSON storage for non-secret settings and the cached daily digest.

Passwords are never written here — they live in the OS credential store.  Files are
written atomically with owner-only permissions.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .errors import StorageError
from .models import Digest
from .paths import app_data_dir


@dataclass
class Settings:
    email: str
    send_to: str
    connected_at: str
    last_synced_at: str | None = None

    def to_dict(self) -> dict:
        return {
            "version": 1,
            "email": self.email,
            "send_to": self.send_to,
            "connected_at": self.connected_at,
            "last_synced_at": self.last_synced_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Settings | None":
        try:
            email = str(data["email"]).strip().lower()
            send_to = str(data.get("send_to") or email).strip().lower()
            connected_at = str(data.get("connected_at") or "")
        except (KeyError, TypeError, ValueError):
            return None
        if not email or "@" not in email:
            return None
        return cls(
            email=email,
            send_to=send_to,
            connected_at=connected_at,
            last_synced_at=data.get("last_synced_at"),
        )


class _JsonFile:
    def __init__(self, path: Path):
        self.path = Path(path)

    def _read(self) -> dict | None:
        try:
            with self.path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError:
            return None
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
            return None
        except OSError as exc:
            raise StorageError(
                "Inbox Brief couldn't read its saved data. Check your disk permissions and try again."
            ) from exc
        return data if isinstance(data, dict) else None

    def _write(self, data: dict) -> None:
        temp_name: str | None = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(self.path.parent, 0o700)
            except OSError:
                pass
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temp_name = handle.name
                json.dump(data, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temp_name, 0o600)
            os.replace(temp_name, self.path)
            temp_name = None
        except OSError as exc:
            raise StorageError(
                "Inbox Brief couldn't save its data. Check that your disk isn't full and try again."
            ) from exc
        finally:
            if temp_name:
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass

    def clear(self) -> None:
        try:
            self.path.unlink(missing_ok=True)
        except OSError as exc:
            raise StorageError("Inbox Brief couldn't remove its saved data.") from exc


class SettingsStore(_JsonFile):
    """Stores which Gmail account is connected and where digests are sent."""

    def __init__(self, path: Path | None = None):
        super().__init__(Path(path) if path else app_data_dir() / "settings.json")

    def load(self) -> Settings | None:
        data = self._read()
        if not data:
            return None
        return Settings.from_dict(data)

    def save(self, settings: Settings) -> None:
        self._write(settings.to_dict())

    def update_last_synced(self, timestamp: str) -> Settings | None:
        settings = self.load()
        if settings is None:
            return None
        settings.last_synced_at = timestamp
        self.save(settings)
        return settings


class DigestCache(_JsonFile):
    """Caches the most recent digest so an offline launch is not empty."""

    def __init__(self, path: Path | None = None):
        super().__init__(Path(path) if path else app_data_dir() / "digest.json")

    def load(self) -> Digest | None:
        data = self._read()
        if not data or not isinstance(data.get("digest"), dict):
            return None
        try:
            digest = Digest.from_dict(data["digest"])
        except (TypeError, ValueError, KeyError, AttributeError):
            # A hand-edited or partially written cache must never block launch.
            return None
        if not digest.date or not digest.generated_at:
            return None
        return digest

    def save(self, digest: Digest) -> None:
        self._write({"version": 1, "digest": digest.to_dict()})
