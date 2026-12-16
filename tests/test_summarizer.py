import unittest
from datetime import datetime, timedelta, timezone

from inbox_brief.models import EmailMessage, split_digest_emails
from inbox_brief.sample_data import sample_digest, sample_emails
from inbox_brief.summarizer import (
    extract_deadline,
    summarize_email,
    summarize_emails,
)

NOW = datetime(2026, 12, 15, 11, 0, tzinfo=timezone.utc)


def make_message(
    uid="1",
    sender_name="Sender",
    sender_email="sender@example.com",
    subject="Subject",
    body="Body text.",
    *,
    received_at=None,
    is_unread=False,
    has_list_unsubscribe=False,
):
    return EmailMessage(
        uid=str(uid),
        sender_name=sender_name,
        sender_email=sender_email,
        recipients=["reader@example.com"],
        subject=subject,
        received_at=received_at or NOW,
        body=body,
        is_unread=is_unread,
        has_list_unsubscribe=has_list_unsubscribe,
    )


class SampleDigestTests(unittest.TestCase):
    def setUp(self):
        self.digest = sample_digest(NOW)
        self.by_uid = {email.uid: email for email in self.digest.emails}

    def test_counts_and_metadata(self):
        self.assertEqual(self.digest.email_count, 10)
        self.assertEqual(self.digest.action_count, 4)
        self.assertEqual(self.digest.senders_count, 10)
        self.assertEqual(self.digest.date, "2026-12-15")
        self.assertEqual(self.digest.generated_at, NOW.isoformat(timespec="seconds"))
        self.assertGreater(self.digest.total_words, 100)
        self.assertGreaterEqual(self.digest.reading_minutes, 1)
        self.assertTrue(self.digest.tldr.startswith("10 emails arrived today, and 4 need your attention."))
        self.assertIn("Priya Sharma", self.digest.tldr)
        self.assertLessEqual(len(self.digest.tldr), 320)

    def test_sample_categories_and_priorities(self):
        expected = {
            "demo-1": ("high", "work", True, "Friday"),
            "demo-2": ("high", "meetings", True, "Wednesday"),
            "demo-3": ("high", "work", True, "Thursday"),
            "demo-4": ("high", "personal", True, "This Saturday"),
            "demo-5": ("normal", "finance", False, None),
            "demo-6": ("normal", "finance", False, None),
            "demo-7": ("normal", "work", False, None),
            "demo-8": ("low", "newsletters", False, None),
            "demo-9": ("low", "social", False, None),
            "demo-10": ("low", "newsletters", False, None),
        }
        for uid, (priority, category, needs_action, due) in expected.items():
            email = self.by_uid[uid]
            with self.subTest(uid=uid):
                self.assertEqual(email.priority, priority)
                self.assertEqual(email.category, category)
                self.assertEqual(email.needs_action, needs_action)
                self.assertEqual(email.due, due)
                self.assertTrue(email.gist)
                self.assertLessEqual(len(email.gist), 206)

    def test_paid_social_is_not_finance(self):
        priya = self.by_uid["demo-1"]
        self.assertEqual(priya.category, "work")
        self.assertIn("paid social", next(m.body for m in sample_emails(NOW) if m.uid == "demo-1"))
        gist = summarize_email(
            make_message(
                subject="Q4 budget approval needed by Friday",
                body=(
                    "Please review and approve it by Friday so we can lock in the "
                    "campaign spend. The plan includes a small increase in paid social."
                ),
            )
        )
        self.assertEqual(gist.category, "work")
        self.assertTrue(gist.needs_action)

    def test_ordering_and_split(self):
        priorities = [email.priority for email in self.digest.emails]
        self.assertEqual(priorities, sorted(priorities, key={"high": 0, "normal": 1, "low": 2}.get))
        primary, secondary = split_digest_emails(self.digest)
        self.assertEqual(len(primary), 7)
        self.assertEqual(len(secondary), 3)
        self.assertTrue(all(e.priority == "low" for e in secondary))
        self.assertEqual({e.uid for e in primary} | {e.uid for e in secondary}, set(self.by_uid))
        primary, secondary = split_digest_emails(self.digest, max_primary=2)
        self.assertEqual(len(primary), 2)
        self.assertEqual(len(secondary), 8)

    def test_action_items(self):
        actions = self.digest.action_items
        self.assertEqual(actions[0].sender, "Priya Sharma")
        self.assertEqual(actions[0].due, "Friday")
        self.assertIn("review and approve", actions[0].text)
        self.assertEqual(actions[1].sender, "Arjun Verma")
        self.assertEqual(actions[1].due, "Wednesday")
        self.assertEqual(actions[2].sender, "Meera Nair")
        self.assertEqual(actions[2].due, "Thursday")
        self.assertEqual(actions[3].sender, "Rahul Deshmukh")
        self.assertEqual(actions[3].due, "This Saturday")
        for action in actions:
            self.assertTrue(action.text[0].isupper())
            self.assertTrue(action.text.endswith((".", "?")))

    def test_three_sample_messages_are_unread(self):
        self.assertEqual(
            [email.uid for email in self.digest.emails if email.unread],
            ["demo-1", "demo-2", "demo-3"],
        )


class ClassificationTests(unittest.TestCase):
    def test_newsletter_is_low_priority_and_never_an_action(self):
        result = summarize_email(
            make_message(
                sender_name="The Product Brew",
                sender_email="newsletter@productbrew.example",
                subject="Issue #42: The quiet launch playbook",
                body=(
                    "Hi there,\n\nThis week's edition is packed with tips. "
                    "Please review the attached guide and let me know what you think.\n\n"
                    "Unsubscribe anytime."
                ),
                has_list_unsubscribe=True,
            ),
            now=NOW,
        )
        self.assertEqual(result.category, "newsletters")
        self.assertEqual(result.priority, "low")
        self.assertFalse(result.needs_action)
        self.assertIsNone(result.action)

    def test_social_notification_is_low_priority(self):
        result = summarize_email(
            make_message(
                sender_name="LinkedIn",
                sender_email="notifications@linkedin.com",
                subject="You have 3 new connection requests",
                body="People you may know are waiting. Accept them to grow your network.",
            ),
            now=NOW,
        )
        self.assertEqual(result.category, "social")
        self.assertEqual(result.priority, "low")
        self.assertFalse(result.needs_action)

    def test_receipt_with_no_action_marker_is_not_an_action(self):
        result = summarize_email(
            make_message(
                sender_name="Bluewave Hosting",
                sender_email="billing@bluewave.example",
                subject="Receipt for your November invoice",
                body=(
                    "Hi,\n\nThanks for your payment of ₹18,500 for invoice #INV-2048. "
                    "This receipt confirms your account is paid up to 30 November 2026.\n\n"
                    "No action is needed. You can download the invoice whenever you need it."
                ),
            ),
            now=NOW,
        )
        self.assertEqual(result.category, "finance")
        self.assertFalse(result.needs_action)
        self.assertEqual(result.priority, "normal")

    def test_personal_question_becomes_high_priority_action_with_weekday(self):
        result = summarize_email(
            make_message(
                sender_name="Rahul Deshmukh",
                sender_email="rahul@example.com",
                subject="Dinner this Saturday?",
                body=(
                    "Hey!\n\nAre you free for dinner this Saturday around 8 PM at the new "
                    "place on Lane 7?"
                ),
            ),
            now=NOW,
        )
        self.assertTrue(result.needs_action)
        self.assertEqual(result.category, "personal")
        self.assertEqual(result.due, "This Saturday")
        self.assertEqual(result.priority, "high")
        self.assertIn("dinner", result.action.lower())

    def test_urgent_automated_notice_becomes_action(self):
        result = summarize_email(
            make_message(
                sender_name="Secure Bank",
                sender_email="no-reply@bank.example",
                subject="Action required: verify your account",
                body=(
                    "We noticed a new sign-in. Please verify your account within 24 hours "
                    "to keep your account active."
                ),
            ),
            now=NOW,
        )
        self.assertTrue(result.needs_action)
        self.assertEqual(result.priority, "high")
        self.assertEqual(result.due, "Within 24 hours")
        self.assertIsNotNone(result.action)

    def test_newsletter_heuristics_do_not_override_real_urgency(self):
        result = summarize_email(
            make_message(
                sender_name="Cloud Hosting",
                sender_email="billing@cloudhost.example",
                subject="Final notice: payment failed for your subscription",
                body=(
                    "Your payment failed and the invoice is now overdue. "
                    "Please update your payment method today to avoid suspension."
                ),
                has_list_unsubscribe=True,
            ),
            now=NOW,
        )
        self.assertTrue(result.needs_action)
        self.assertEqual(result.priority, "high")
        self.assertNotEqual(result.category, "newsletters")

    def test_subject_only_action(self):
        result = summarize_email(
            make_message(
                sender_name="Accounts Payable",
                sender_email="ap@vendor.example",
                subject="Action required: Renew your plan",
                body="Hello, this note is about your annual plan for the coming year.",
            ),
            now=NOW,
        )
        self.assertTrue(result.needs_action)
        self.assertIn("Renew your plan", result.action)

    def test_plain_update_has_no_action(self):
        result = summarize_email(
            make_message(
                sender_name="GitHub",
                sender_email="notifications@github.com",
                subject="[northstar/web] Security alert: dependency update available",
                body=(
                    "A new Dependabot alert was found in northstar/web. One of your "
                    "dependencies has a known vulnerability."
                ),
            ),
            now=NOW,
        )
        self.assertFalse(result.needs_action)
        self.assertIn(result.category, ("work", "updates"))
        self.assertTrue(result.gist)

    def test_gist_falls_back_to_subject_when_body_is_empty(self):
        result = summarize_email(
            make_message(subject="Quarterly planning notes", body=""), now=NOW
        )
        self.assertIn("Quarterly planning notes", result.gist)

    def test_gist_falls_back_without_subject_or_body(self):
        result = summarize_email(
            make_message(subject="", body=""), now=NOW
        )
        self.assertEqual(result.subject, "(No subject)")
        self.assertTrue(result.gist)
        self.assertIsNone(result.action)

    def test_greeting_is_stripped_from_action_and_gist(self):
        result = summarize_email(
            make_message(
                sender_name="Priya Sharma",
                sender_email="priya@northstar.example",
                subject="Budget approval",
                body=(
                    "Hi Tejaswini,\n\nPlease review and approve the Q4 budget by Friday. "
                    "The numbers are largely unchanged from last month."
                ),
            ),
            now=NOW,
        )
        self.assertTrue(result.needs_action)
        self.assertTrue(result.action.startswith("Please review and approve"))
        self.assertEqual(result.due, "Friday")
        self.assertEqual(result.priority, "high")

    def test_action_on_same_line_as_greeting_is_detected(self):
        result = summarize_email(
            make_message(
                sender_name="Priya Sharma",
                sender_email="priya@northstar.example",
                subject="Budget",
                body="Hi Priya, please review and approve the Q4 budget by Friday.",
            ),
            now=NOW,
        )
        self.assertTrue(result.needs_action)
        self.assertEqual(result.due, "Friday")
        self.assertIn("review and approve", result.action)

    def test_meeting_invitation_is_meetings_with_deadline(self):
        result = summarize_email(
            make_message(
                sender_name="Arjun Verma",
                sender_email="arjun.verma@northstar.example",
                subject="Invitation: Design review — Thursday 3:00 PM",
                body=(
                    "Hi team,\n\nLet's review the new onboarding flow and finalise the handoff.\n\n"
                    "Please confirm your availability by Wednesday so I can send the calendar invite."
                ),
            ),
            now=NOW,
        )
        self.assertEqual(result.category, "meetings")
        self.assertTrue(result.needs_action)
        self.assertEqual(result.due, "Wednesday")
        self.assertEqual(result.priority, "high")


class DeadlineTests(unittest.TestCase):
    def test_extract_deadline_variants(self):
        cases = {
            "Please send it by Friday.": "Friday",
            "Due 20 Dec": "20 Dec",
            "Submit by EOD": "EOD",
            "Reply within 3 days please": "Within 3 days",
            "Complete before December 22": "December 22",
            "Let's meet by next Monday": "Next Monday",
            "deadline is tomorrow": "Tomorrow",
            "by 5 p.m. tomorrow": "5 p.m. tomorrow",
            "No deadline here at all": None,
            "": None,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(extract_deadline(text), expected)

    def test_explicit_deadline_wins_over_other_dates(self):
        result = summarize_email(
            make_message(
                subject="Kickoff on Monday",
                body=(
                    "The kickoff is on Monday. Please sign the attached agreement by Thursday."
                ),
            ),
            now=NOW,
        )
        self.assertEqual(result.due, "Thursday")


class DigestBuildingTests(unittest.TestCase):
    def test_empty_inbox(self):
        digest = summarize_emails([], user_email="reader@example.com", now=NOW)
        self.assertEqual(digest.email_count, 0)
        self.assertEqual(digest.action_count, 0)
        self.assertEqual(digest.reading_minutes, 0)
        self.assertEqual(digest.senders_count, 0)
        self.assertIn("No emails have arrived today", digest.tldr)
        self.assertEqual(digest.date, "2026-12-15")

    def test_one_action_wording(self):
        digest = summarize_emails(
            [
                make_message(
                    uid="a",
                    sender_name="Priya",
                    subject="Budget approval by Friday",
                    body="Please approve the Q4 budget by Friday.",
                )
            ],
            now=NOW,
        )
        self.assertEqual(digest.action_count, 1)
        self.assertIn("One email arrived today, and 1 needs your attention.", digest.tldr)

    def test_no_action_wording(self):
        digest = summarize_emails(
            [
                make_message(
                    uid="a",
                    sender_name="Priya",
                    subject="Project update",
                    body="The project launch went smoothly and the report is attached for reference.",
                )
            ],
            now=NOW,
        )
        self.assertEqual(digest.action_count, 0)
        self.assertIn("One email arrived today. Nothing urgent", digest.tldr)

    def test_naive_datetime_messages_are_handled(self):
        naive = make_message(
            subject="Naive timestamp",
            body="The project update is ready for review next week.",
            received_at=datetime(2026, 12, 15, 9, 0),
        )
        digest = summarize_emails([naive], now=NOW)
        self.assertEqual(digest.email_count, 1)
        self.assertEqual(digest.date, "2026-12-15")

    def test_old_messages_keep_their_own_timestamp(self):
        older = NOW - timedelta(hours=6)
        digest = summarize_emails(
            [make_message(uid="old", subject="Older note", body="A routine project update for the team.", received_at=older)],
            now=NOW,
        )
        self.assertEqual(digest.emails[0].received_at, older.isoformat(timespec="seconds"))

    def test_digest_round_trip(self):
        digest = sample_digest(NOW)
        restored = type(digest).from_dict(digest.to_dict())
        self.assertEqual(restored.to_dict(), digest.to_dict())


if __name__ == "__main__":
    unittest.main()
