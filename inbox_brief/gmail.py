"""Gmail IMAP client.

Gmail's SMTP server only *sends* mail, so reading the inbox uses Gmail's IMAP
server (imap.gmail.com:993) with the same Gmail address and App Password that
SMTP uses for outgoing digests.  Messages are fetched read-only with
``BODY.PEEK[]`` so opening Inbox Brief never marks anything as read.
"""

from __future__ import annotations

import email
import imaplib
import re
import ssl
from datetime import date, datetime, timedelta, timezone
from email import policy
from email.utils import getaddresses, parseaddr, parsedate_to_datetime

from .errors import (
    AuthenticationError,
    ConnectionFailure,
    FetchError,
    InboxBriefError,
)
from .models import EmailMessage
from .text import clean_email_body, one_line, strip_html

IMAP_HOST = "imap.gmail.com"
IMAP_PORT = 993

# Gmail can return large literals for emails with long single lines.  The
# default 1 MB line cap in imaplib is too small for some newsletters; raise it
# once at import time (a documented imaplib workaround).
if imaplib._MAXLINE < 50_000_000:  # type: ignore[attr-defined]
    imaplib._MAXLINE = 50_000_000  # type: ignore[attr-defined]

AUTH_ERROR_MESSAGE = (
    "Gmail rejected that sign-in. Use a 16-character Google App Password — "
    "not your regular Gmail password — and make sure 2-Step Verification is "
    "turned on for this account."
)
CONNECTION_ERROR_MESSAGE = (
    "Couldn't reach Gmail. Check your internet connection and try again."
)
INBOX_ERROR_MESSAGE = (
    "Gmail connected, but the inbox couldn't be opened. Please try again in a moment."
)
FETCH_ERROR_MESSAGE = (
    "Gmail connected, but today's emails couldn't be fetched. Please try again in a moment."
)

_UID_RE = re.compile(r"\bUID\s+(\d+)", re.I)
_FLAGS_RE = re.compile(r"\bFLAGS\s+\(([^)]*)\)", re.I)
_INTERNALDATE_RE = re.compile(r'\bINTERNALDATE\s+"([^"]+)"', re.I)


def _chunks(items: list[int], size: int):
    for index in range(0, len(items), size):
        yield items[index : index + size]


def _decode(value: bytes | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _header(msg, name: str) -> str:
    try:
        value = msg.get(name)
    except Exception:
        return ""
    if value is None:
        return ""
    return one_line(_decode(value) if isinstance(value, bytes) else str(value))


# ---------------------------------------------------------------------------
# MIME parsing
# ---------------------------------------------------------------------------


def _part_text(part) -> str:
    try:
        content = part.get_content()
        if isinstance(content, str):
            return content
    except Exception:
        pass
    try:
        payload = part.get_payload(decode=True)
    except Exception:
        return ""
    if isinstance(payload, bytes):
        charset = ""
        try:
            charset = part.get_content_charset() or ""
        except Exception:
            charset = ""
        try:
            return payload.decode(charset or "utf-8", errors="replace")
        except LookupError:
            return payload.decode("utf-8", errors="replace")
    if isinstance(payload, str):
        return payload
    return ""


def extract_body(msg) -> str:
    """Extract readable plain text from a MIME message, ignoring attachments."""

    max_chars = 60_000
    if not msg.is_multipart():
        content_type = msg.get_content_type()
        raw = _part_text(msg)
        if content_type == "text/html":
            return strip_html(raw)[:max_chars]
        return raw[:max_chars]

    plain_parts: list[str] = []
    html_parts: list[str] = []
    for part in msg.walk():
        if part.is_multipart():
            continue
        try:
            if part.get_content_disposition() == "attachment" or part.get_filename():
                continue
            content_type = part.get_content_type()
        except Exception:
            continue
        if content_type == "text/plain":
            plain_parts.append(_part_text(part))
        elif content_type == "text/html":
            html_parts.append(_part_text(part))

    plain = "\n\n".join(part for part in plain_parts if part.strip())
    html_text = strip_html("\n\n".join(part for part in html_parts if part.strip())) if html_parts else ""
    if plain.strip():
        # Some bulk mail has a stub plain-text part ("View in browser") and the
        # real content in HTML.  Prefer HTML when plain text is much thinner.
        if html_text and len(one_line(plain)) < 0.4 * len(one_line(html_text)):
            return html_text[:max_chars]
        return plain[:max_chars]
    return html_text[:max_chars]


def parse_email_message(
    raw: bytes,
    *,
    uid: str,
    flags: str = "",
    internal_date: str | None = None,
    tz=None,
    fallback_now: datetime | None = None,
) -> EmailMessage:
    """Turn raw RFC 822 bytes plus IMAP metadata into an :class:`EmailMessage`."""

    local_tz = tz or datetime.now().astimezone().tzinfo
    msg = email.message_from_bytes(raw, policy=policy.default)

    subject = _header(msg, "Subject") or "(No subject)"
    from_header = _header(msg, "From")
    sender_name, sender_email = parseaddr(from_header)
    sender_name = sender_name.strip().strip('"').strip()
    sender_email = sender_email.strip().lower()
    if not sender_email and "@" in from_header:
        sender_email = from_header.strip().lower()
    if not sender_name:
        sender_name = sender_email or "Unknown sender"

    recipients: list[str] = []
    address_headers = [h for h in (_header(msg, "To"), _header(msg, "Cc")) if h]
    for _, address in getaddresses(address_headers):
        address = (address or "").strip().lower()
        if "@" in address and address not in recipients:
            recipients.append(address)

    received: datetime | None = None
    date_header = _header(msg, "Date")
    if date_header:
        try:
            received = parsedate_to_datetime(date_header)
        except (TypeError, ValueError, IndexError, OverflowError):
            received = None
    if received is None and internal_date:
        for fmt in ("%d-%b-%Y %H:%M:%S %z", "%d-%b-%Y %H:%M:%S"):
            try:
                received = datetime.strptime(internal_date.strip(), fmt)
                break
            except ValueError:
                continue
    if received is None:
        received = fallback_now or datetime.now(timezone.utc)
    if received.tzinfo is None:
        received = received.replace(tzinfo=timezone.utc)
    received = received.astimezone(local_tz)

    try:
        body = extract_body(msg)
    except Exception:
        body = ""

    return EmailMessage(
        uid=str(uid),
        sender_name=one_line(sender_name) or "Unknown sender",
        sender_email=sender_email,
        recipients=recipients,
        subject=subject,
        received_at=received,
        body=body,
        is_unread="\\seen" not in (flags or "").lower(),
        has_list_unsubscribe=bool(_header(msg, "List-Unsubscribe")),
        message_id=_header(msg, "Message-ID"),
    )


def parse_fetch_meta(meta: str) -> tuple[str, str, str | None] | None:
    """Extract ``(uid, flags, internal_date)`` from an IMAP FETCH response line."""

    uid_match = _UID_RE.search(meta or "")
    if not uid_match:
        return None
    flags_match = _FLAGS_RE.search(meta)
    internal_match = _INTERNALDATE_RE.search(meta)
    return (
        uid_match.group(1),
        flags_match.group(1) if flags_match else "",
        internal_match.group(1) if internal_match else None,
    )


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class GmailClient:
    """Read-only Gmail IMAP client used to fetch one local day's inbox."""

    def __init__(
        self,
        email_address: str,
        app_password: str,
        *,
        host: str = IMAP_HOST,
        port: int = IMAP_PORT,
        timeout: int = 30,
        imap_factory=None,
        local_tz=None,
        max_messages: int = 200,
    ):
        self.email_address = email_address
        self.app_password = app_password
        self.host = host
        self.port = port
        self.timeout = timeout
        self.max_messages = max_messages
        self._imap_factory = imap_factory or self._default_imap
        self._local_tz = local_tz

    @property
    def tz(self):
        return self._local_tz or datetime.now().astimezone().tzinfo

    def _default_imap(self):
        return imaplib.IMAP4_SSL(
            self.host,
            self.port,
            ssl_context=ssl.create_default_context(),
            timeout=self.timeout,
        )

    def _open(self):
        try:
            connection = self._imap_factory()
        except (OSError, ssl.SSLError, imaplib.IMAP4.error) as exc:
            raise ConnectionFailure(CONNECTION_ERROR_MESSAGE) from exc
        try:
            status, _ = connection.login(self.email_address, self.app_password)
        except imaplib.IMAP4.error as exc:
            self._safe_close(connection)
            raise AuthenticationError(AUTH_ERROR_MESSAGE) from exc
        except (OSError, ssl.SSLError) as exc:
            self._safe_close(connection)
            raise ConnectionFailure(CONNECTION_ERROR_MESSAGE) from exc
        if status != "OK":
            self._safe_close(connection)
            raise AuthenticationError(AUTH_ERROR_MESSAGE)
        return connection

    @staticmethod
    def _safe_close(connection) -> None:
        if connection is None:
            return
        try:
            connection.logout()
        except Exception:
            try:
                connection.shutdown()
            except Exception:
                pass

    def verify_credentials(self) -> None:
        """Log in and open the inbox without fetching anything."""

        connection = self._open()
        try:
            status, _ = connection.select("INBOX", readonly=True)
            if status != "OK":
                raise FetchError(INBOX_ERROR_MESSAGE)
        except InboxBriefError:
            raise
        except imaplib.IMAP4.abort as exc:
            raise ConnectionFailure(CONNECTION_ERROR_MESSAGE) from exc
        except imaplib.IMAP4.error as exc:
            raise FetchError(INBOX_ERROR_MESSAGE) from exc
        except (OSError, ssl.SSLError) as exc:
            raise ConnectionFailure(CONNECTION_ERROR_MESSAGE) from exc
        finally:
            self._safe_close(connection)

    def fetch_for_day(self, day: date) -> list[EmailMessage]:
        """Fetch INBOX messages whose received time falls on ``day`` locally."""

        connection = self._open()
        try:
            status, _ = connection.select("INBOX", readonly=True)
            if status != "OK":
                raise FetchError(INBOX_ERROR_MESSAGE)

            # IMAP SEARCH SINCE is date-only and uses the server's calendar, so
            # start one day early and filter precisely by local date below.
            since = (day - timedelta(days=1)).strftime("%d-%b-%Y")
            status, data = connection.uid("search", None, f"SINCE {since}")
            if status != "OK":
                raise FetchError(FETCH_ERROR_MESSAGE)

            uid_values: set[int] = set()
            for part in data or []:
                if isinstance(part, bytes):
                    part = part.decode("ascii", errors="ignore")
                for token in str(part or "").split():
                    if token.isdigit():
                        uid_values.add(int(token))
            ordered_uids = sorted(uid_values)
            if self.max_messages and len(ordered_uids) > self.max_messages:
                ordered_uids = ordered_uids[-self.max_messages :]
            if not ordered_uids:
                return []

            by_uid: dict[int, EmailMessage] = {}
            for chunk in _chunks(ordered_uids, 15):
                uid_arg = ",".join(str(uid) for uid in chunk).encode("ascii")
                status, fetch_data = connection.uid(
                    "fetch", uid_arg, "(UID FLAGS INTERNALDATE BODY.PEEK[])"
                )
                if status != "OK":
                    raise FetchError(FETCH_ERROR_MESSAGE)
                for item in fetch_data or []:
                    if not isinstance(item, tuple) or len(item) < 2:
                        continue
                    meta = _decode(item[0])
                    raw = item[1]
                    if not isinstance(raw, (bytes, bytearray)):
                        continue
                    parsed_meta = parse_fetch_meta(meta)
                    if parsed_meta is None:
                        continue
                    uid, flags, internal_date = parsed_meta
                    try:
                        message = parse_email_message(
                            bytes(raw),
                            uid=uid,
                            flags=flags,
                            internal_date=internal_date,
                            tz=self.tz,
                            fallback_now=datetime.now(self.tz),
                        )
                    except Exception:
                        # A single malformed message should never sink the brief.
                        continue
                    if message.received_at and message.received_at.date() == day:
                        by_uid[int(uid)] = message

            messages = list(by_uid.values())
            messages.sort(
                key=lambda item: item.received_at
                or datetime.min.replace(tzinfo=timezone.utc),
                reverse=True,
            )
            return messages
        except InboxBriefError:
            raise
        except imaplib.IMAP4.abort as exc:
            raise ConnectionFailure(CONNECTION_ERROR_MESSAGE) from exc
        except imaplib.IMAP4.error as exc:
            raise FetchError(FETCH_ERROR_MESSAGE) from exc
        except (OSError, ssl.SSLError) as exc:
            raise ConnectionFailure(CONNECTION_ERROR_MESSAGE) from exc
        finally:
            self._safe_close(connection)

    def fetch_today(self, now: datetime | None = None) -> list[EmailMessage]:
        now = now or datetime.now().astimezone()
        if now.tzinfo is None:
            now = now.astimezone()
        local_today = now.astimezone(self.tz).date()
        return self.fetch_for_day(local_today)


__all__ = [
    "AUTH_ERROR_MESSAGE",
    "GmailClient",
    "IMAP_HOST",
    "IMAP_PORT",
    "extract_body",
    "parse_email_message",
    "parse_fetch_meta",
]
