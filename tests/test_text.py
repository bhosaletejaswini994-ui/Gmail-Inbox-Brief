import unittest

from inbox_brief.text import (
    clean_email_body,
    ensure_period,
    initials,
    is_greeting_only,
    is_valid_email,
    normalize_app_password,
    normalize_email,
    one_line,
    split_sentences,
    strip_html,
    strip_leading_greeting,
    truncate,
)


class ValidationTests(unittest.TestCase):
    def test_email_validation_accepts_common_addresses(self):
        for address in (
            "you@gmail.com",
            "first.last+tag@company.co.uk",
            "USER@Example.COM",
            "a@b.co",
        ):
            with self.subTest(address=address):
                self.assertTrue(is_valid_email(address))

    def test_email_validation_rejects_bad_addresses(self):
        for address in (
            "",
            "plainaddress",
            "@example.com",
            "a@b",
            "a..b@example.com",
            "a b@example.com",
            "a@example..com",
            "a@-example.com",
            None,
        ):
            with self.subTest(address=address):
                self.assertFalse(is_valid_email(address or ""))

    def test_normalize_email_and_password(self):
        self.assertEqual(normalize_email("  You@Gmail.COM "), "you@gmail.com")
        self.assertEqual(
            normalize_app_password("abcd efgh  ijkl\tmnop"), "abcdefghijklmnop"
        )
        self.assertEqual(normalize_app_password(None or ""), "")


class TextHelperTests(unittest.TestCase):
    def test_one_line_collapses_whitespace(self):
        self.assertEqual(one_line("  a\n\tb\r\n c  "), "a b c")

    def test_truncate_prefers_word_boundaries(self):
        self.assertEqual(truncate("short text", 50), "short text")
        trimmed = truncate("The quick brown fox jumps over the lazy dog", 20)
        self.assertTrue(trimmed.endswith("…"))
        self.assertLessEqual(len(trimmed), 20)
        self.assertNotIn("jumps…", trimmed)
        self.assertEqual(truncate("anything", 0), "")
        self.assertEqual(truncate("abcdefghij", 5), "abcd…")

    def test_initials(self):
        self.assertEqual(initials("Priya Sharma"), "PS")
        self.assertEqual(initials("Madonna"), "MA")
        self.assertEqual(initials("HDFC Bank"), "HB")
        self.assertEqual(initials(""), "?")
        self.assertEqual(initials("   "), "?")
        self.assertEqual(initials("Rahul Kumar Deshmukh"), "RD")

    def test_ensure_period(self):
        self.assertEqual(ensure_period("Please review"), "Please review.")
        self.assertEqual(ensure_period("Done!"), "Done!")
        self.assertEqual(ensure_period("Really?"), "Really?")
        self.assertEqual(ensure_period(""), "")


class HtmlTests(unittest.TestCase):
    def test_strip_html_removes_scripts_and_styles(self):
        html = (
            "<html><head><title>Secret title</title><style>.x{color:red}</style></head>"
            "<body><h1>Hello</h1><p>First &amp; second.</p>"
            "<script>alert('x')</script><ul><li>One</li><li>Two</li></ul>"
            "<p>Line<br>break</p></body></html>"
        )
        text = strip_html(html)
        self.assertIn("Hello", text)
        self.assertIn("First & second.", text)
        self.assertIn("One", text)
        self.assertIn("Two", text)
        self.assertIn("Line\nbreak", text)
        self.assertNotIn("alert", text)
        self.assertNotIn("color:red", text)
        self.assertNotIn("Secret title", text)

    def test_strip_html_handles_empty_and_spacing(self):
        self.assertEqual(strip_html(""), "")
        self.assertEqual(strip_html("<p>  A&nbsp;&nbsp;B  </p>"), "A B")


class CleanBodyTests(unittest.TestCase):
    def test_removes_quoted_history_and_signature(self):
        body = (
            "Hi,\n\nPlease send the report by Friday.\n\n"
            "On Mon, 14 Dec 2026 at 10:00, Sam wrote:\n> old text\n> more old\n"
            "-- \nSam"
        )
        cleaned = clean_email_body(body)
        self.assertIn("Please send the report by Friday.", cleaned)
        self.assertNotIn("old text", cleaned)
        self.assertNotIn("Sam wrote", cleaned)

    def test_removes_boilerplate_footer(self):
        body = (
            "Hello,\n\nYour statement is ready.\n\n"
            "You are receiving this because you subscribed.\n"
            "Unsubscribe anytime. All rights reserved.\n"
            "Follow us on social media."
        )
        cleaned = clean_email_body(body)
        self.assertEqual(cleaned, "Hello,\n\nYour statement is ready.")

    def test_from_header_without_date_is_kept(self):
        body = "From: the design team\nPlease review the attached brief."
        cleaned = clean_email_body(body)
        self.assertIn("From: the design team", cleaned)
        self.assertIn("Please review", cleaned)

    def test_original_message_marker_cuts_body(self):
        body = "Sounds good, let's ship it.\n-----Original Message-----\nOld content here"
        cleaned = clean_email_body(body)
        self.assertEqual(cleaned, "Sounds good, let's ship it.")

    def test_all_boilerplate_falls_back_to_raw(self):
        body = "Unsubscribe here.\nAll rights reserved."
        cleaned = clean_email_body(body)
        self.assertIn("Unsubscribe here.", cleaned)

    def test_empty_body(self):
        self.assertEqual(clean_email_body(""), "")

    def test_greeting_helpers(self):
        self.assertTrue(is_greeting_only("Hi Priya,"))
        self.assertTrue(is_greeting_only("Thanks!"))
        self.assertTrue(is_greeting_only("Best regards"))
        self.assertTrue(is_greeting_only("Hi Priya, hope you're well."))
        self.assertTrue(is_greeting_only("Hello team,"))
        self.assertFalse(is_greeting_only("Hi Priya, please review the budget."))
        self.assertFalse(is_greeting_only("Hi Priya, can you send the report by Friday?"))
        self.assertEqual(
            strip_leading_greeting("Hi Priya, Please review the budget."),
            "Please review the budget.",
        )
        self.assertEqual(
            strip_leading_greeting("Hello team,\nPlease note the change."),
            "Please note the change.",
        )
        self.assertEqual(strip_leading_greeting("Please review"), "Please review")


class SentenceTests(unittest.TestCase):
    def test_split_sentences_preserves_abbreviations_and_times(self):
        text = (
            "Hi, please review the Q4 plan by 5 p.m. on Friday. "
            "Dr. Rao will join at 3 p.m. tomorrow! Is that okay? Yes."
        )
        sentences = split_sentences(text)
        self.assertEqual(len(sentences), 4)
        self.assertIn("5 p.m. on Friday.", sentences[0])
        self.assertIn("Dr. Rao", sentences[1])
        self.assertEqual(sentences[2], "Is that okay?")
        self.assertEqual(sentences[3], "Yes.")

    def test_split_sentences_handles_bullets_and_closings(self):
        text = "The agenda:\n- Walk through the wireframes\n- Review QA feedback\n\nThanks,\nArjun\nCheers"
        sentences = split_sentences(text)
        self.assertEqual(
            sentences[:3],
            ["The agenda:", "Walk through the wireframes", "Review QA feedback"],
        )
        self.assertNotIn("Thanks,", sentences)
        self.assertNotIn("Cheers", sentences)

    def test_split_sentences_empty(self):
        self.assertEqual(split_sentences(""), [])


if __name__ == "__main__":
    unittest.main()
