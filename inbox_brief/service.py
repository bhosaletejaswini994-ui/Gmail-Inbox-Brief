"""Application service layer: connection, refresh, send, settings, disconnect.

The UI talks only to this class, and tests can swap Gmail, SMTP, Keychain and
file storage for fakes without touching the widgets.
"""

from __future__ import annotations

from datetime import datetime

from .credentials import default_credential_store, secure_store_name
from .errors import (
    CredentialStorageError,
    InboxBriefError,
    StorageError,
    ValidationError,
)
from .gmail import GmailClient
from .models import Digest
from .smtp_sender import GmailSMTPSender
from .storage import DigestCache, Settings, SettingsStore
from .summarizer import summarize_emails
from .text import is_valid_email, normalize_app_password, normalize_email


def validate_connect_email(value: str) -> str:
    email = normalize_email(value)
    if not email:
        raise ValidationError("Enter your Gmail address.")
    if not is_valid_email(email):
        raise ValidationError(
            "Enter a valid email address, like you@gmail.com or you@company.com."
        )
    return email


def validate_send_to(value: str) -> str:
    email = normalize_email(value)
    if not email:
        raise ValidationError("Enter the address where digests should be sent.")
    if not is_valid_email(email):
        raise ValidationError("Enter a valid email address for digests.")
    return email


def validate_app_password(value: str) -> str:
    password = normalize_app_password(value)
    if not password:
        raise ValidationError("Enter your Google App Password.")
    if not password.isascii() or not (12 <= len(password) <= 64):
        raise ValidationError(
            "That doesn't look like a Google App Password. It is usually 16 "
            "characters — spaces are fine."
        )
    return password


class InboxBriefService:
    """High-level operations behind the Inbox Brief window."""

    def __init__(
        self,
        *,
        settings_store: SettingsStore | None = None,
        digest_cache: DigestCache | None = None,
        credential_store=None,
        client_factory=None,
        sender_factory=None,
        now_fn=None,
    ):
        self.settings_store = settings_store or SettingsStore()
        self.digest_cache = digest_cache or DigestCache()
        self.credentials = credential_store or default_credential_store()
        self._client_factory = client_factory or GmailClient
        self._sender_factory = sender_factory or GmailSMTPSender
        self._now_fn = now_fn or (lambda: datetime.now().astimezone())

    # -- time / state ------------------------------------------------------

    def _now(self, now: datetime | None = None) -> datetime:
        value = now or self._now_fn()
        if value.tzinfo is None:
            value = value.astimezone()
        return value

    def is_connected(self) -> bool:
        return self.settings_store.load() is not None

    def get_settings(self) -> Settings | None:
        return self.settings_store.load()

    def get_cached_digest(self, now: datetime | None = None) -> Digest | None:
        """Return the cached digest only if it belongs to today's local date."""

        digest = self.digest_cache.load()
        if digest is None:
            return None
        today = self._now(now).date().isoformat()
        if digest.date != today:
            return None
        return digest

    # -- connect / disconnect ---------------------------------------------

    def connect(
        self, email_address: str, app_password: str, send_to: str | None = None
    ) -> Settings:
        """Verify the Gmail credentials, then save them (Keychain + settings)."""

        email = validate_connect_email(email_address)
        password = validate_app_password(app_password)
        recipient = validate_send_to(send_to or email)

        # Never save credentials that Gmail rejects.
        self._client_factory(email, password).verify_credentials()

        previous = self.settings_store.load()
        now = self._now()
        settings = Settings(
            email=email,
            send_to=recipient,
            connected_at=now.isoformat(timespec="seconds"),
            last_synced_at=None,
        )
        saved_previous = (
            self.credentials.get(previous.email) if previous is not None else None
        )
        self.credentials.set(email, password)
        try:
            self.settings_store.save(settings)
        except Exception:
            # Roll back the Keychain entry so a failed save leaves no orphan.
            try:
                if email != (previous.email if previous else None):
                    self.credentials.delete(email)
                elif saved_previous is not None:
                    self.credentials.set(email, saved_previous)
            except Exception:
                pass
            raise
        if previous is not None and previous.email != email:
            try:
                self.credentials.delete(previous.email)
            except CredentialStorageError:
                pass
        return settings

    def disconnect(self) -> None:
        """Remove the saved credential, local settings and cached digest."""

        settings = self.settings_store.load()
        if settings is not None:
            self.credentials.delete(settings.email)
        self.digest_cache.clear()
        self.settings_store.clear()

    # -- refresh -----------------------------------------------------------

    def refresh_digest(self, now: datetime | None = None) -> Digest:
        """Fetch today's INBOX over IMAP, summarize locally, cache the result."""

        now = self._now(now)
        settings = self.settings_store.load()
        if settings is None:
            raise InboxBriefError("Connect your Gmail account first.")
        password = self.credentials.get(settings.email)
        if not password:
            raise InboxBriefError(
                f"Your App Password is missing from the {secure_store_name()}. "
                "Reconnect Gmail in Settings to refresh your brief."
            )

        messages = self._client_factory(settings.email, password).fetch_today(now)
        digest = summarize_emails(messages, user_email=settings.email, now=now)

        # Caching is a convenience (offline fallback); never lose the brief if
        # the cache or settings file cannot be written.
        try:
            self.digest_cache.save(digest)
            settings.last_synced_at = now.isoformat(timespec="seconds")
            self.settings_store.save(settings)
        except StorageError:
            pass
        return digest

    # -- send --------------------------------------------------------------

    def send_digest(self, digest: Digest) -> str:
        """Email ``digest`` via Gmail SMTP; returns the recipient address."""

        settings = self.settings_store.load()
        if settings is None:
            raise InboxBriefError("Connect Gmail in Settings before emailing a digest.")
        password = self.credentials.get(settings.email)
        if not password:
            raise InboxBriefError(
                f"Your App Password is missing from the {secure_store_name()}. "
                "Reconnect Gmail in Settings and try again."
            )
        return self._sender_factory(settings.email, password).send_digest(
            digest, settings.send_to
        )

    # -- settings ----------------------------------------------------------

    def update_settings(
        self, email_address: str, send_to: str, new_password: str | None = None
    ) -> Settings:
        """Update the connected account, delivery address or App Password."""

        current = self.settings_store.load()
        if current is None:
            raise InboxBriefError("Connect your Gmail account first.")
        email = validate_connect_email(email_address)
        recipient = validate_send_to(send_to)
        candidate_password = (
            validate_app_password(new_password)
            if new_password is not None and new_password.strip()
            else None
        )
        email_changed = email != current.email
        if email_changed and candidate_password is None:
            raise ValidationError(
                "Enter the App Password for the new Gmail address."
            )

        if candidate_password is not None:
            password = candidate_password
        else:
            password = self.credentials.get(current.email)
            if not password:
                raise ValidationError(
                    "Enter your Google App Password to reconnect this account."
                )

        # Verify with Gmail before changing anything when credentials change.
        if email_changed or candidate_password is not None:
            self._client_factory(email, password).verify_credentials()

        previous_secret = (
            self.credentials.get(current.email)
            if candidate_password is not None
            else None
        )
        if candidate_password is not None:
            self.credentials.set(email, candidate_password)
        try:
            settings = Settings(
                email=email,
                send_to=recipient,
                connected_at=(
                    current.connected_at
                    if not email_changed
                    else self._now().isoformat(timespec="seconds")
                ),
                last_synced_at=None if email_changed else current.last_synced_at,
            )
            self.settings_store.save(settings)
        except Exception:
            if candidate_password is not None:
                try:
                    if email_changed:
                        self.credentials.delete(email)
                    elif previous_secret is not None:
                        self.credentials.set(current.email, previous_secret)
                    else:
                        self.credentials.delete(email)
                except Exception:
                    pass
            raise
        if email_changed:
            try:
                self.credentials.delete(current.email)
            except CredentialStorageError:
                pass
            try:
                self.digest_cache.clear()
            except StorageError:
                pass
        return settings


__all__ = [
    "InboxBriefService",
    "validate_app_password",
    "validate_connect_email",
    "validate_send_to",
]
