"""Gmail SMTP delivery for the daily digest.

Reading the inbox happens over IMAP (see ``gmail.py``); this module is the
SMTP half of the Gmail connection: when the reader clicks "Email me digest",
Inbox Brief sends the finished brief to their chosen address through
smtp.gmail.com:465 using the same Gmail address and App Password.
"""

from __future__ import annotations

import smtplib
import ssl

from .errors import AuthenticationError, SendError, ValidationError
from .formatting import build_digest_message
from .models import Digest
from .text import is_valid_email, normalize_email

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465

SMTP_AUTH_ERROR_MESSAGE = (
    "Gmail rejected the sign-in while sending. Reconnect Gmail in Settings "
    "with a fresh 16-character App Password, then try again."
)
SMTP_SEND_ERROR_MESSAGE = (
    "The digest couldn't be sent. Check your internet connection and try again."
)


class GmailSMTPSender:
    """Send the digest to the reader's address via Gmail SSL SMTP."""

    def __init__(
        self,
        email_address: str,
        app_password: str,
        *,
        host: str = SMTP_HOST,
        port: int = SMTP_PORT,
        timeout: int = 30,
        smtp_factory=None,
    ):
        self.email_address = email_address
        self.app_password = app_password
        self.host = host
        self.port = port
        self.timeout = timeout
        self._smtp_factory = smtp_factory or self._default_smtp

    def _default_smtp(self):
        return smtplib.SMTP_SSL(
            self.host,
            self.port,
            context=ssl.create_default_context(),
            timeout=self.timeout,
        )

    def send_digest(self, digest: Digest, to_email: str | None = None) -> str:
        """Send ``digest``; returns the recipient address on success."""

        recipient = normalize_email(to_email or self.email_address)
        if not is_valid_email(recipient):
            raise ValidationError("Enter a valid email address to send the digest to.")

        message = build_digest_message(
            digest, from_email=self.email_address, to_email=recipient
        )
        connection = None
        try:
            connection = self._smtp_factory()
            connection.login(self.email_address, self.app_password)
            connection.send_message(message)
        except smtplib.SMTPAuthenticationError as exc:
            raise AuthenticationError(SMTP_AUTH_ERROR_MESSAGE) from exc
        except (smtplib.SMTPException, OSError, ssl.SSLError) as exc:
            raise SendError(SMTP_SEND_ERROR_MESSAGE) from exc
        finally:
            if connection is not None:
                try:
                    connection.quit()
                except Exception:
                    try:
                        connection.close()
                    except Exception:
                        pass
        return recipient


__all__ = ["GmailSMTPSender", "SMTP_HOST", "SMTP_PORT"]
