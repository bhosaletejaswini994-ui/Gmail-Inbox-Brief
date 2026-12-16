import smtplib
import ssl
import unittest
from datetime import datetime, timezone

from inbox_brief.errors import AuthenticationError, SendError, ValidationError
from inbox_brief.sample_data import sample_digest
from inbox_brief.smtp_sender import (
    SMTP_AUTH_ERROR_MESSAGE,
    SMTP_SEND_ERROR_MESSAGE,
    GmailSMTPSender,
)

NOW = datetime(2026, 12, 15, 11, 0, tzinfo=timezone.utc)


class FakeSMTP:
    def __init__(self, *, login_error=None, send_error=None, quit_error=None, close_error=None):
        self.login_error = login_error
        self.send_error = send_error
        self.quit_error = quit_error
        self.close_error = close_error
        self.calls = []
        self.message = None

    def login(self, user, password):
        self.calls.append(("login", user, password))
        if self.login_error is not None:
            raise self.login_error
        return (235, b"2.7.0 Accepted")

    def send_message(self, message):
        self.calls.append(("send", message))
        self.message = message
        if self.send_error is not None:
            raise self.send_error
        return {}

    def quit(self):
        self.calls.append(("quit",))
        if self.quit_error is not None:
            raise self.quit_error
        return (221, b"Bye")

    def close(self):
        self.calls.append(("close",))
        if self.close_error is not None:
            raise self.close_error


class SMTPFactory:
    def __init__(self, connection=None, error=None):
        self.connection = connection
        self.error = error
        self.calls = 0

    def __call__(self):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.connection


class GmailSMTPSenderTests(unittest.TestCase):
    def setUp(self):
        self.digest = sample_digest(NOW)

    def test_send_digest_success(self):
        smtp = FakeSMTP()
        factory = SMTPFactory(smtp)
        sender = GmailSMTPSender(
            "Reader@Gmail.com", "abcdefghijklmnop", smtp_factory=factory
        )
        recipient = sender.send_digest(self.digest, "Friend@Example.com")
        self.assertEqual(recipient, "friend@example.com")
        self.assertEqual(factory.calls, 1)
        self.assertEqual(
            smtp.calls[0], ("login", "Reader@Gmail.com", "abcdefghijklmnop")
        )
        self.assertEqual(smtp.calls[1][0], "send")
        self.assertEqual(smtp.calls[2], ("quit",))

        message = smtp.message
        self.assertEqual(message["To"], "friend@example.com")
        self.assertIn("Reader@Gmail.com", message["From"])
        self.assertIn("Inbox Brief", message["From"])
        self.assertIn("Your Inbox Brief", message["Subject"])
        self.assertTrue(message.is_multipart())
        self.assertIn("TODAY AT A GLANCE", message.get_body(("plain",)).get_content())
        self.assertIn("<!DOCTYPE html>", message.get_body(("html",)).get_content())

    def test_default_recipient_is_the_gmail_address(self):
        smtp = FakeSMTP()
        sender = GmailSMTPSender(
            "reader@example.com", "pw", smtp_factory=SMTPFactory(smtp)
        )
        self.assertEqual(sender.send_digest(self.digest), "reader@example.com")
        self.assertEqual(smtp.message["To"], "reader@example.com")

    def test_invalid_recipient_never_opens_smtp(self):
        factory = SMTPFactory(FakeSMTP())
        sender = GmailSMTPSender("reader@example.com", "pw", smtp_factory=factory)
        with self.assertRaises(ValidationError):
            sender.send_digest(self.digest, "not-an-email")
        self.assertEqual(factory.calls, 0)

    def test_authentication_failure_maps_to_friendly_error(self):
        smtp = FakeSMTP(
            login_error=smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted")
        )
        sender = GmailSMTPSender(
            "reader@example.com", "wrong", smtp_factory=SMTPFactory(smtp)
        )
        with self.assertRaises(AuthenticationError) as ctx:
            sender.send_digest(self.digest)
        self.assertEqual(ctx.exception.message, SMTP_AUTH_ERROR_MESSAGE)
        self.assertEqual(smtp.calls[-1], ("quit",))

    def test_send_exception_maps_to_send_error(self):
        smtp = FakeSMTP(send_error=smtplib.SMTPRecipientsRefused({}))
        sender = GmailSMTPSender(
            "reader@example.com", "pw", smtp_factory=SMTPFactory(smtp)
        )
        with self.assertRaises(SendError) as ctx:
            sender.send_digest(self.digest)
        self.assertEqual(ctx.exception.message, SMTP_SEND_ERROR_MESSAGE)
        self.assertIn(("quit",), smtp.calls)

    def test_connection_error_on_factory_maps_to_send_error(self):
        sender = GmailSMTPSender(
            "reader@example.com", "pw", smtp_factory=SMTPFactory(error=OSError("offline"))
        )
        with self.assertRaises(SendError):
            sender.send_digest(self.digest)

    def test_ssl_error_on_login_maps_to_send_error(self):
        smtp = FakeSMTP(login_error=ssl.SSLError("handshake failed"))
        sender = GmailSMTPSender(
            "reader@example.com", "pw", smtp_factory=SMTPFactory(smtp)
        )
        with self.assertRaises(SendError):
            sender.send_digest(self.digest)
        self.assertIn(("quit",), smtp.calls)

    def test_quit_failure_falls_back_to_close(self):
        smtp = FakeSMTP(quit_error=OSError("already closed"))
        sender = GmailSMTPSender(
            "reader@example.com", "pw", smtp_factory=SMTPFactory(smtp)
        )
        self.assertEqual(sender.send_digest(self.digest), "reader@example.com")
        self.assertEqual(smtp.calls[-2:], [("quit",), ("close",)])

    def test_quit_and_close_failures_do_not_mask_success(self):
        smtp = FakeSMTP(quit_error=OSError("quit"), close_error=OSError("close"))
        sender = GmailSMTPSender(
            "reader@example.com", "pw", smtp_factory=SMTPFactory(smtp)
        )
        self.assertEqual(sender.send_digest(self.digest), "reader@example.com")


if __name__ == "__main__":
    unittest.main()
