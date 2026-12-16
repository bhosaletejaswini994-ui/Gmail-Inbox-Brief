import imaplib
import unittest
from datetime import date, datetime, timedelta, timezone

from inbox_brief.errors import AuthenticationError, ConnectionFailure, FetchError
from inbox_brief.gmail import (
    AUTH_ERROR_MESSAGE,
    CONNECTION_ERROR_MESSAGE,
    FETCH_ERROR_MESSAGE,
    INBOX_ERROR_MESSAGE,
    GmailClient,
    extract_body,
    parse_email_message,
    parse_fetch_meta,
)
import email
from email import policy


def raw_email(
    *,
    from_header="Priya Sharma <priya@northstar.example>",
    to_header="reader@example.com",
    subject="Q4 budget approval needed by Friday",
    date_header="Tue, 15 Dec 2026 09:40:00 +0000",
    body="Hi,\n\nPlease review and approve the Q4 budget by Friday.\n\nThanks,\nPriya",
    extra_headers="",
):
    lines = [
        f"From: {from_header}",
        f"To: {to_header}",
        f"Subject: {subject}",
    ]
    if date_header is not None:
        lines.append(f"Date: {date_header}")
    lines.extend(
        [
            "MIME-Version: 1.0",
            "Content-Type: text/plain; charset=utf-8",
            "Content-Transfer-Encoding: 8bit",
        ]
    )
    if extra_headers:
        lines.append(extra_headers.rstrip("\r\n"))
    return ("\r\n".join(lines) + "\r\n\r\n" + body).encode("utf-8")


def fetch_item(seq, uid, raw, *, flags="", internal="15-Dec-2026 08:00:00 +0000"):
    meta = (
        f'{seq} (UID {uid} FLAGS ({flags}) INTERNALDATE "{internal}" '
        f"BODY[] {{{len(raw)}}}"
    ).encode("ascii")
    return (meta, raw)


class FakeConnection:
    def __init__(
        self,
        *,
        login_result=("OK", [b"Logged in"]),
        login_error=None,
        select_result=("OK", [b"1"]),
        select_error=None,
        search_result=("OK", [b""]),
        search_error=None,
        fetch_results=None,
        fetch_error=None,
    ):
        self.login_result = login_result
        self.login_error = login_error
        self.select_result = select_result
        self.select_error = select_error
        self.search_result = search_result
        self.search_error = search_error
        self.fetch_results = list(fetch_results or [])
        self.fetch_error = fetch_error
        self.calls = []
        self.logout_called = False

    def login(self, user, password):
        self.calls.append(("login", user, password))
        if self.login_error is not None:
            raise self.login_error
        return self.login_result

    def select(self, mailbox, readonly=False):
        self.calls.append(("select", mailbox, readonly))
        if self.select_error is not None:
            raise self.select_error
        return self.select_result

    def uid(self, command, *args):
        self.calls.append(("uid", command, *args))
        if command == "search":
            if self.search_error is not None:
                raise self.search_error
            return self.search_result
        if command == "fetch":
            if self.fetch_error is not None:
                raise self.fetch_error
            return self.fetch_results.pop(0) if self.fetch_results else ("OK", [])
        raise AssertionError(f"unexpected UID command {command!r}")

    def logout(self):
        self.logout_called = True
        return ("BYE", [b"Logged out"])

    def shutdown(self):
        pass


class FakeFactory:
    def __init__(self, connection=None, error=None):
        self.connection = connection
        self.error = error
        self.calls = 0

    def __call__(self):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.connection


class ParseMetaTests(unittest.TestCase):
    def test_parse_fetch_meta(self):
        meta = (
            '1 (UID 4271 FLAGS (\\Seen \\Answered) INTERNALDATE '
            '"15-Dec-2026 08:00:00 +0000" BODY[] {1234}'
        )
        self.assertEqual(
            parse_fetch_meta(meta),
            ("4271", "\\Seen \\Answered", "15-Dec-2026 08:00:00 +0000"),
        )
        self.assertEqual(parse_fetch_meta("1 (FLAGS ())"), None)
        self.assertEqual(parse_fetch_meta("1 (UID 5)"), ("5", "", None))


class ParseEmailTests(unittest.TestCase):
    def test_plain_message_parsing(self):
        raw = raw_email(
            from_header="=?utf-8?q?Priya_Sharma?= <Priya.Sharma@Northstar.Example>",
            subject="=?utf-8?q?Please_review_the_Q4_budget_by_Friday?=",
            to_header="reader@example.com, second@example.com",
            extra_headers="List-Unsubscribe: <mailto:unsubscribe@example.com>\r\n"
            "Message-ID: <abc@example.com>",
        )
        parsed = parse_email_message(
            raw,
            uid="42",
            flags="\\Seen",
            tz=timezone.utc,
            fallback_now=datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(parsed.uid, "42")
        self.assertEqual(parsed.sender_name, "Priya Sharma")
        self.assertEqual(parsed.sender_email, "priya.sharma@northstar.example")
        self.assertEqual(parsed.subject, "Please review the Q4 budget by Friday")
        self.assertEqual(parsed.recipients, ["reader@example.com", "second@example.com"])
        self.assertEqual(parsed.received_at, datetime(2026, 12, 15, 9, 40, tzinfo=timezone.utc))
        self.assertEqual(parsed.received_at.tzinfo, timezone.utc)
        self.assertIn("Please review and approve", parsed.body)
        self.assertFalse(parsed.is_unread)
        self.assertTrue(parsed.has_list_unsubscribe)
        self.assertEqual(parsed.message_id, "<abc@example.com>")

    def test_unread_flag_and_missing_sender(self):
        raw = (
            b"Subject: Hello\r\n"
            b"Date: Tue, 15 Dec 2026 09:00:00 +0000\r\n\r\nBody here."
        )
        parsed = parse_email_message(raw, uid="7", flags="", tz=timezone.utc)
        self.assertTrue(parsed.is_unread)
        self.assertEqual(parsed.sender_name, "Unknown sender")
        self.assertEqual(parsed.sender_email, "")
        self.assertEqual(parsed.body, "Body here.")

    def test_html_only_body_strips_markup(self):
        raw = (
            b"From: Priya <priya@example.com>\r\n"
            b"Subject: Budget\r\n"
            b"Date: Tue, 15 Dec 2026 09:00:00 +0000\r\n"
            b"MIME-Version: 1.0\r\n"
            b"Content-Type: text/html; charset=utf-8\r\n\r\n"
            b"<html><head><style>p{color:red}</style></head><body>"
            b"<p>Hi,</p><p>Please review the Q4 budget by Friday.</p>"
            b"<script>alert('x')</script></body></html>"
        )
        parsed = parse_email_message(raw, uid="8", tz=timezone.utc)
        self.assertNotIn("script", parsed.body.lower())
        self.assertNotIn("color:red", parsed.body)
        self.assertIn("Please review the Q4 budget by Friday.", parsed.body)

    def test_multipart_prefers_plain_when_substantial(self):
        msg = email.message.EmailMessage()
        msg["From"] = "Priya <priya@example.com>"
        msg["To"] = "reader@example.com"
        msg["Subject"] = "Plan"
        msg["Date"] = "Tue, 15 Dec 2026 09:00:00 +0000"
        msg.set_content("Hi,\n\nPlease review the attached project plan by Friday.\n\nThanks,\nPriya")
        msg.add_alternative(
            "<html><body><p>Hi,</p><p>Please review the attached project plan by Friday.</p></body></html>",
            subtype="html",
        )
        parsed = parse_email_message(msg.as_bytes(), uid="9", tz=timezone.utc)
        self.assertIn("Please review the attached project plan by Friday.", parsed.body)
        self.assertNotIn("<p>", parsed.body)

    def test_multipart_uses_html_when_plain_is_a_stub(self):
        msg = email.message.EmailMessage()
        msg["From"] = "News <news@example.com>"
        msg["Subject"] = "Weekly"
        msg["Date"] = "Tue, 15 Dec 2026 09:00:00 +0000"
        msg.set_content("View in browser")
        msg.add_alternative(
            "<html><body><h1>The real story</h1>"
            "<p>This week we unpack how small teams launch products without the noise "
            "and share a practical checklist.</p></body></html>",
            subtype="html",
        )
        parsed = parse_email_message(msg.as_bytes(), uid="10", tz=timezone.utc)
        self.assertIn("The real story", parsed.body)
        self.assertIn("small teams launch products", parsed.body)
        self.assertNotIn("View in browser", parsed.body)

    def test_attachment_is_ignored(self):
        msg = email.message.EmailMessage()
        msg["From"] = "Priya <priya@example.com>"
        msg["Subject"] = "Agreement"
        msg["Date"] = "Tue, 15 Dec 2026 09:00:00 +0000"
        msg.set_content("Please sign the attached agreement by Thursday.")
        msg.add_attachment(
            b"%PDF-1.4 fake attachment content",
            maintype="application",
            subtype="pdf",
            filename="agreement.pdf",
        )
        parsed = parse_email_message(msg.as_bytes(), uid="11", tz=timezone.utc)
        self.assertIn("Please sign the attached agreement", parsed.body)
        self.assertNotIn("fake attachment content", parsed.body)

    def test_internal_date_used_when_date_header_missing_or_invalid(self):
        raw = raw_email(date_header=None, body="Please send the report.")
        fallback_now = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
        parsed = parse_email_message(
            raw,
            uid="13",
            internal_date="15-Dec-2026 08:15:00 +0000",
            tz=timezone.utc,
            fallback_now=fallback_now,
        )
        self.assertEqual(
            parsed.received_at, datetime(2026, 12, 15, 8, 15, tzinfo=timezone.utc)
        )

        raw_bad_date = raw_email(
            date_header="not a real date", body="Please send the report."
        )
        parsed = parse_email_message(
            raw_bad_date,
            uid="14",
            internal_date="15-Dec-2026 08:15:00 +0000",
            tz=timezone.utc,
            fallback_now=fallback_now,
        )
        self.assertEqual(
            parsed.received_at, datetime(2026, 12, 15, 8, 15, tzinfo=timezone.utc)
        )

    def test_fallback_now_when_no_dates(self):
        raw = raw_email(date_header=None, body="Hello.")
        fallback_now = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
        parsed = parse_email_message(
            raw, uid="15", tz=timezone.utc, fallback_now=fallback_now
        )
        self.assertEqual(parsed.received_at, fallback_now)

    def test_date_header_is_converted_to_local_timezone(self):
        raw = raw_email(
            date_header="Tue, 15 Dec 2026 09:40:00 +0530",
            body="Hello.",
        )
        ist = timezone(timedelta(hours=5, minutes=30))
        parsed = parse_email_message(raw, uid="16", tz=ist)
        self.assertEqual(parsed.received_at.utcoffset(), timedelta(hours=5, minutes=30))
        self.assertEqual(parsed.received_at.hour, 9)
        self.assertEqual(parsed.received_at.minute, 40)

    def test_extract_body_on_message_objects(self):
        plain = email.message_from_bytes(
            raw_email(body="Plain body text."), policy=policy.default
        )
        self.assertEqual(extract_body(plain), "Plain body text.")

        html = email.message_from_bytes(
            b"Subject: x\r\nMIME-Version: 1.0\r\n"
            b"Content-Type: text/html; charset=utf-8\r\n\r\n"
            b"<p>Hello <b>there</b></p><script>bad()</script>",
            policy=policy.default,
        )
        self.assertEqual(extract_body(html), "Hello there")

    def test_header_newlines_are_flattened(self):
        raw = raw_email(
            from_header='"Priya Sharma" <priya@example.com>',
            subject="Line one\r\n folded continuation",
            body="Please review the plan.",
        )
        parsed = parse_email_message(raw, uid="17", tz=timezone.utc)
        self.assertEqual(parsed.subject, "Line one folded continuation")
        self.assertEqual(parsed.sender_name, "Priya Sharma")


class GmailClientTests(unittest.TestCase):
    def make_client(self, connection, **kwargs):
        factory = FakeFactory(connection)
        client = GmailClient(
            "reader@example.com",
            "abcdefghijklmnop",
            imap_factory=factory,
            local_tz=timezone.utc,
            **kwargs,
        )
        return client, factory

    def test_verify_credentials_logs_in_read_only_and_logs_out(self):
        conn = FakeConnection()
        client, factory = self.make_client(conn)
        client.verify_credentials()
        self.assertEqual(factory.calls, 1)
        self.assertEqual(
            conn.calls,
            [
                ("login", "reader@example.com", "abcdefghijklmnop"),
                ("select", "INBOX", True),
            ],
        )
        self.assertTrue(conn.logout_called)

    def test_verify_login_rejected_raises_auth_error(self):
        conn = FakeConnection(
            login_error=imaplib.IMAP4.error("[AUTHENTICATIONFAILED] Invalid credentials")
        )
        client, _ = self.make_client(conn)
        with self.assertRaises(AuthenticationError) as ctx:
            client.verify_credentials()
        self.assertEqual(ctx.exception.message, AUTH_ERROR_MESSAGE)
        self.assertTrue(conn.logout_called)

    def test_verify_login_no_status_raises_auth_error(self):
        conn = FakeConnection(login_result=("NO", [b"nope"]))
        client, _ = self.make_client(conn)
        with self.assertRaises(AuthenticationError):
            client.verify_credentials()
        self.assertTrue(conn.logout_called)

    def test_verify_connection_refused(self):
        factory = FakeFactory(error=OSError("Connection refused"))
        client = GmailClient(
            "reader@example.com", "pw", imap_factory=factory, local_tz=timezone.utc
        )
        with self.assertRaises(ConnectionFailure) as ctx:
            client.verify_credentials()
        self.assertEqual(ctx.exception.message, CONNECTION_ERROR_MESSAGE)

    def test_verify_login_oserror_raises_connection_failure(self):
        conn = FakeConnection(login_error=OSError("network reset"))
        client, _ = self.make_client(conn)
        with self.assertRaises(ConnectionFailure):
            client.verify_credentials()
        self.assertTrue(conn.logout_called)

    def test_verify_select_failure_raises_fetch_error(self):
        conn = FakeConnection(select_result=("NO", [b"no inbox"]))
        client, _ = self.make_client(conn)
        with self.assertRaises(FetchError) as ctx:
            client.verify_credentials()
        self.assertEqual(ctx.exception.message, INBOX_ERROR_MESSAGE)
        self.assertTrue(conn.logout_called)

    def test_verify_abort_raises_connection_failure(self):
        conn = FakeConnection(select_error=imaplib.IMAP4.abort("socket closed"))
        client, _ = self.make_client(conn)
        with self.assertRaises(ConnectionFailure):
            client.verify_credentials()
        self.assertTrue(conn.logout_called)

    def test_fetch_for_day_filters_by_local_date_and_sorts(self):
        messages = [
            fetch_item(1, 11, raw_email(date_header="Tue, 15 Dec 2026 08:00:00 +0000", body="Seen today."), flags="\\Seen"),
            fetch_item(2, 12, raw_email(date_header="Tue, 15 Dec 2026 10:30:00 +0000", body="Unread today.")),
            fetch_item(3, 13, raw_email(date_header="Mon, 14 Dec 2026 23:00:00 +0000", body="Yesterday.")),
            fetch_item(4, 14, raw_email(date_header="Tue, 15 Dec 2026 11:45:00 +0000", body="Newest today.")),
        ]
        conn = FakeConnection(
            search_result=("OK", [b"11 12 13 14"]),
            fetch_results=[("OK", messages)],
        )
        client, _ = self.make_client(conn)
        result = client.fetch_for_day(date(2026, 12, 15))

        self.assertEqual([m.uid for m in result], ["14", "12", "11"])
        self.assertEqual([m.body for m in result], ["Newest today.", "Unread today.", "Seen today."])
        self.assertTrue(result[0].is_unread)
        self.assertTrue(result[1].is_unread)
        self.assertFalse(result[2].is_unread)

        self.assertEqual(
            conn.calls[0],
            ("login", "reader@example.com", "abcdefghijklmnop"),
        )
        self.assertEqual(conn.calls[1], ("select", "INBOX", True))
        self.assertEqual(conn.calls[2], ("uid", "search", None, "SINCE 14-Dec-2026"))
        self.assertEqual(
            conn.calls[3],
            (
                "uid",
                "fetch",
                b"11,12,13,14",
                "(UID FLAGS INTERNALDATE BODY.PEEK[])",
            ),
        )
        self.assertTrue(conn.logout_called)

    def test_fetch_unread_flag_false_for_seen(self):
        messages = [
            fetch_item(1, 11, raw_email(body="Seen today."), flags="\\Seen"),
            fetch_item(2, 12, raw_email(body="Unread today.")),
        ]
        conn = FakeConnection(
            search_result=("OK", [b"11 12"]),
            fetch_results=[("OK", messages)],
        )
        client, _ = self.make_client(conn)
        result = client.fetch_for_day(date(2026, 12, 15))
        by_uid = {m.uid: m for m in result}
        self.assertFalse(by_uid["11"].is_unread)
        self.assertTrue(by_uid["12"].is_unread)

    def test_fetch_empty_search_does_not_fetch(self):
        conn = FakeConnection(search_result=("OK", [b""]))
        client, _ = self.make_client(conn)
        self.assertEqual(client.fetch_for_day(date(2026, 12, 15)), [])
        self.assertFalse(any(call[0] == "uid" and call[1] == "fetch" for call in conn.calls))
        self.assertTrue(conn.logout_called)

    def test_fetch_search_failure_raises_fetch_error(self):
        conn = FakeConnection(search_result=("NO", [b"search failed"]))
        client, _ = self.make_client(conn)
        with self.assertRaises(FetchError) as ctx:
            client.fetch_for_day(date(2026, 12, 15))
        self.assertEqual(ctx.exception.message, FETCH_ERROR_MESSAGE)
        self.assertTrue(conn.logout_called)

    def test_fetch_failure_raises_fetch_error(self):
        conn = FakeConnection(
            search_result=("OK", [b"11"]), fetch_results=[("NO", [b"failed"])]
        )
        client, _ = self.make_client(conn)
        with self.assertRaises(FetchError):
            client.fetch_for_day(date(2026, 12, 15))
        self.assertTrue(conn.logout_called)

    def test_fetch_abort_raises_connection_failure(self):
        conn = FakeConnection(
            search_result=("OK", [b"11"]),
            fetch_error=imaplib.IMAP4.abort("connection lost"),
        )
        client, _ = self.make_client(conn)
        with self.assertRaises(ConnectionFailure):
            client.fetch_for_day(date(2026, 12, 15))
        self.assertTrue(conn.logout_called)

    def test_fetch_imap_error_raises_fetch_error(self):
        conn = FakeConnection(
            search_result=("OK", [b"11"]),
            fetch_error=imaplib.IMAP4.error("bad fetch"),
        )
        client, _ = self.make_client(conn)
        with self.assertRaises(FetchError):
            client.fetch_for_day(date(2026, 12, 15))

    def test_max_messages_keeps_most_recent_uids(self):
        conn = FakeConnection(search_result=("OK", [b"1 2 3 4 5"]))
        client, _ = self.make_client(conn, max_messages=2)
        self.assertEqual(client.fetch_for_day(date(2026, 12, 15)), [])
        fetch_call = next(c for c in conn.calls if c[0] == "uid" and c[1] == "fetch")
        self.assertEqual(fetch_call[2], b"4,5")

    def test_large_fetch_is_chunked(self):
        uids = " ".join(str(i) for i in range(1, 17))
        conn = FakeConnection(search_result=("OK", [uids.encode()]))
        client, _ = self.make_client(conn)
        self.assertEqual(client.fetch_for_day(date(2026, 12, 15)), [])
        fetch_calls = [c for c in conn.calls if c[0] == "uid" and c[1] == "fetch"]
        self.assertEqual(len(fetch_calls), 2)
        self.assertEqual(fetch_calls[0][2], b"1,2,3,4,5,6,7,8,9,10,11,12,13,14,15")
        self.assertEqual(fetch_calls[1][2], b"16")

    def test_malformed_fetch_items_are_skipped(self):
        good = fetch_item(1, 22, raw_email(body="Good message."))
        conn = FakeConnection(
            search_result=("OK", [b"11 22"]),
            fetch_results=[
                (
                    "OK",
                    [
                        b")",
                        (b"1 (FLAGS ())", raw_email(body="No UID")),
                        (b"2 (UID 33) BODY[] {3}", "not-bytes"),
                        good,
                    ],
                )
            ],
        )
        client, _ = self.make_client(conn)
        result = client.fetch_for_day(date(2026, 12, 15))
        self.assertEqual([m.uid for m in result], ["22"])

    def test_local_timezone_controls_which_day_a_message_belongs_to(self):
        # 23:30 in New York on 15 Dec is 04:30 UTC on 16 Dec.
        raw = raw_email(date_header="Tue, 15 Dec 2026 23:30:00 -0500", body="Late night.")
        new_york = timezone(timedelta(hours=-5))

        conn = FakeConnection(
            search_result=("OK", [b"11"]),
            fetch_results=[("OK", [fetch_item(1, 11, raw)])],
        )
        utc_client, _ = self.make_client(conn)
        self.assertEqual(utc_client.fetch_for_day(date(2026, 12, 15)), [])

        conn = FakeConnection(
            search_result=("OK", [b"11"]),
            fetch_results=[("OK", [fetch_item(1, 11, raw)])],
        )
        ny_client = GmailClient(
            "reader@example.com",
            "pw",
            imap_factory=FakeFactory(conn),
            local_tz=new_york,
        )
        result = ny_client.fetch_for_day(date(2026, 12, 15))
        self.assertEqual([m.uid for m in result], ["11"])

    def test_fetch_today_converts_now_to_local_timezone(self):
        conn = FakeConnection(search_result=("OK", [b""]))
        client = GmailClient(
            "reader@example.com",
            "pw",
            imap_factory=FakeFactory(conn),
            local_tz=timezone(timedelta(hours=-5)),
        )
        # 02:00 UTC on 16 Dec is 21:00 on 15 Dec in New York.
        now = datetime(2026, 12, 16, 2, 0, tzinfo=timezone.utc)
        client.fetch_today(now)
        search_call = next(c for c in conn.calls if c[0] == "uid" and c[1] == "search")
        self.assertEqual(search_call[3], "SINCE 14-Dec-2026")


if __name__ == "__main__":
    unittest.main()
