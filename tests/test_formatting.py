import unittest
from datetime import datetime, timezone

from inbox_brief.formatting import (
    build_digest_html,
    build_digest_message,
    category_style,
    format_clock,
    format_eyebrow_date,
    format_long_date,
    format_plain_text,
    format_short_date,
    format_updated,
)
from inbox_brief.models import EmailMessage
from inbox_brief.paths import device_name
from inbox_brief.sample_data import sample_digest
from inbox_brief.summarizer import summarize_emails

NOW = datetime(2026, 12, 15, 11, 0, tzinfo=timezone.utc)


class DateFormattingTests(unittest.TestCase):
    def test_date_formats(self):
        self.assertEqual(format_long_date("2026-12-15"), "Tuesday, 15 December 2026")
        self.assertEqual(format_short_date("2026-12-15"), "Tue, 15 Dec 2026")
        self.assertEqual(format_eyebrow_date("2026-12-15"), "TUESDAY · 15 DECEMBER 2026")
        self.assertEqual(format_long_date(None), "")
        self.assertEqual(format_long_date("not-a-date"), "not-a-date")

    def _expected_clock(self, hour, minute, second=0):
        local = datetime(2026, 12, 15, hour, minute, second, tzinfo=timezone.utc).astimezone()
        display_hour = local.hour % 12 or 12
        suffix = "AM" if local.hour < 12 else "PM"
        return f"{display_hour}:{local.minute:02d} {suffix}"

    def test_clock_formats_to_local_12_hour_time(self):
        self.assertEqual(
            format_clock("2026-12-15T09:05:00+00:00"), self._expected_clock(9, 5)
        )
        self.assertEqual(
            format_clock("2026-12-15T00:00:00+00:00"), self._expected_clock(0, 0)
        )
        self.assertEqual(
            format_clock("2026-12-15T13:30:00+00:00"), self._expected_clock(13, 30)
        )
        self.assertEqual(format_clock(""), "")
        self.assertEqual(format_clock(None), "")
        self.assertEqual(format_clock("garbage"), "")

    def test_updated_label(self):
        self.assertEqual(
            format_updated("2026-12-15T11:00:00+00:00"),
            f"Updated {self._expected_clock(11, 0)}",
        )
        self.assertEqual(format_updated(None), "")

    def test_category_style(self):
        self.assertEqual(category_style("finance")[0], "Finance")
        self.assertEqual(category_style("newsletters")[0], "Newsletters")
        self.assertEqual(category_style("work", needs_action=True)[0], "Action needed")
        self.assertEqual(category_style("unknown")[0], "Unknown")


class PlainTextTests(unittest.TestCase):
    def setUp(self):
        self.digest = sample_digest(NOW)
        self.text = format_plain_text(self.digest)

    def test_sections_present(self):
        self.assertIn("INBOX BRIEF", self.text)
        self.assertIn("Tuesday, 15 December 2026", self.text)
        self.assertIn("10 emails · 4 need action", self.text)
        self.assertIn("TODAY AT A GLANCE", self.text)
        self.assertIn(self.digest.tldr, " ".join(self.text.split()))
        self.assertIn("NEEDS YOUR ATTENTION", self.text)
        self.assertIn("[ ] Please review and approve it by Friday", self.text)
        self.assertIn("Due Friday", self.text)
        self.assertIn("TOP OF THE DAY", self.text)
        self.assertIn("ALSO IN YOUR INBOX", self.text)
        self.assertIn("Priya Sharma", self.text)
        self.assertIn("The Product Brew", self.text)
        self.assertTrue(self.text.endswith("\n"))
        self.assertNotIn("<", self.text)

    def test_every_email_is_represented(self):
        for email in self.digest.emails:
            self.assertIn(email.sender_name, self.text)
            self.assertIn(email.subject, " ".join(self.text.split()))

    def test_empty_inbox_text(self):
        digest = summarize_emails([], now=NOW)
        text = format_plain_text(digest)
        self.assertIn("No emails arrived today.", text)
        self.assertNotIn("NEEDS YOUR ATTENTION", text)
        self.assertNotIn("TOP OF THE DAY", text)
        self.assertIn("0 emails", text)

    def test_digest_with_only_low_priority_messages(self):
        digest = summarize_emails(
            [
                EmailMessage(
                    uid="n1",
                    sender_name="The Product Brew",
                    sender_email="newsletter@productbrew.example",
                    subject="Issue #42: The quiet launch playbook",
                    body="This week's edition explores quiet launches and useful checklists.",
                    received_at=NOW,
                    has_list_unsubscribe=True,
                )
            ],
            now=NOW,
        )
        text = format_plain_text(digest)
        self.assertNotIn("TOP OF THE DAY", text)
        self.assertIn("ALSO IN YOUR INBOX", text)
        self.assertIn("This week's edition", " ".join(text.split()))

    def test_no_action_digest_has_no_action_section(self):
        digest = summarize_emails(
            [
                EmailMessage(
                    uid="u1",
                    sender_name="GitHub",
                    sender_email="notifications@github.com",
                    subject="Your weekly project digest",
                    body="The project release went smoothly and the team shipped the roadmap update.",
                    received_at=NOW,
                )
            ],
            now=NOW,
        )
        self.assertEqual(digest.action_count, 0)
        self.assertNotIn("NEEDS YOUR ATTENTION", format_plain_text(digest))


class HtmlTests(unittest.TestCase):
    def setUp(self):
        self.digest = sample_digest(NOW)
        self.html = build_digest_html(self.digest)

    def test_html_contains_expected_sections(self):
        self.assertIn("<!DOCTYPE html>", self.html)
        self.assertIn("TODAY AT A GLANCE", self.html)
        self.assertIn("Needs your attention", self.html)
        self.assertIn("Top of the day", self.html)
        self.assertIn("Also in your inbox", self.html)
        self.assertIn("Priya Sharma", self.html)
        self.assertIn(f"Summarized locally on your {device_name()}", self.html)

    def test_html_escapes_untrusted_content(self):
        digest = summarize_emails(
            [
                EmailMessage(
                    uid="x1",
                    sender_name="<script>alert('name')</script>",
                    sender_email="evil@example.com",
                    subject="<img src=x onerror=alert(1)> Project update",
                    body="The project update is ready for the team review this week.",
                    received_at=NOW,
                )
            ],
            now=NOW,
        )
        html = build_digest_html(digest)
        self.assertNotIn("<script>alert('name')</script>", html)
        self.assertNotIn("<img src=x onerror=alert(1)>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&lt;img src=x", html)

    def test_empty_digest_html(self):
        digest = summarize_emails([], now=NOW)
        html = build_digest_html(digest)
        self.assertIn("A quiet inbox today", html)
        self.assertNotIn("Top of the day", html)

    def test_html_handles_no_actions_state(self):
        digest = summarize_emails(
            [
                EmailMessage(
                    uid="u1",
                    sender_name="GitHub",
                    sender_email="notifications@github.com",
                    subject="Your weekly project digest",
                    body="The project release went smoothly and the team shipped the roadmap update.",
                    received_at=NOW,
                )
            ],
            now=NOW,
        )
        html = build_digest_html(digest)
        self.assertIn("You're all clear", html)


class MessageTests(unittest.TestCase):
    def test_build_digest_message_is_valid_multipart(self):
        digest = sample_digest(NOW)
        message = build_digest_message(digest, "you@gmail.com", "you@gmail.com")
        self.assertIn("Your Inbox Brief", message["Subject"])
        self.assertIn("Tue, 15 Dec 2026", message["Subject"])
        self.assertEqual(message["To"], "you@gmail.com")
        self.assertIn("you@gmail.com", message["From"])
        self.assertTrue(message["Message-ID"])
        self.assertTrue(message["Date"])
        self.assertTrue(message.is_multipart())
        plain = message.get_body(preferencelist=("plain",))
        html = message.get_body(preferencelist=("html",))
        self.assertIsNotNone(plain)
        self.assertIsNotNone(html)
        self.assertIn("TODAY AT A GLANCE", plain.get_content())
        self.assertIn("<!DOCTYPE html>", html.get_content())
        self.assertEqual(message.get_content_type(), "multipart/alternative")

    def test_message_round_trips_unicode(self):
        digest = sample_digest(NOW)
        message = build_digest_message(digest, "you@gmail.com", "reader@example.com")
        serialized = message.as_bytes()
        import email
        from email import policy

        parsed = email.message_from_bytes(serialized, policy=policy.default)
        self.assertIn("₹18,500", parsed.get_body(preferencelist=("plain",)).get_content())


if __name__ == "__main__":
    unittest.main()
