"""Offline self-test used by ``Inbox Brief --self-test`` and the DMG build.

It exercises the same code paths as the app without touching the network, the
user's Keychain, or the real Application Support folder.
"""

from __future__ import annotations

import tempfile
from datetime import datetime, timezone
from pathlib import Path

from . import APP_NAME, __version__
from .formatting import build_digest_html, build_digest_message, format_plain_text
from .gmail import parse_email_message
from .paths import resource_path
from .sample_data import sample_digest
from .storage import DigestCache, Settings, SettingsStore
from .text import clean_email_body


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def run_self_test() -> int:
    print(f"{APP_NAME} {__version__} — self-test")

    # 1. Summarization and exports on the built-in sample inbox.
    now = datetime(2026, 12, 15, 11, 0, tzinfo=timezone.utc)
    digest = sample_digest(now)
    _check(digest.email_count == 10, "sample digest should contain 10 emails")
    _check(digest.action_count >= 3, "sample digest should detect action items")
    _check(bool(digest.tldr), "digest needs a TL;DR")
    _check(all(email.gist for email in digest.emails), "every email needs a gist")
    _check(
        any(item.due for item in digest.action_items),
        "at least one sample action should have a deadline",
    )
    plain = format_plain_text(digest)
    html = build_digest_html(digest)
    _check("TODAY AT A GLANCE" in plain, "plain-text export missing TL;DR heading")
    _check("Needs your attention" in html, "HTML export missing action heading")
    _check("<script" not in html.lower() and "<script" not in plain.lower(), "unsafe markup in export")
    message = build_digest_message(digest, "sender@example.com", "reader@example.com")
    _check(message["Subject"].startswith("Your Inbox Brief"), "email subject is wrong")
    _check(message.get_body(preferencelist=("plain",)) is not None, "missing text part")
    _check(message.get_body(preferencelist=("html",)) is not None, "missing HTML part")
    print("  [ok] summarizer, plain text, HTML and SMTP message")

    # 2. MIME parsing (HTML-only email, encoded subject, List-Unsubscribe).
    raw = (
        "From: =?utf-8?q?Priya_Sharma?= <priya@example.com>\r\n"
        "To: reader@example.com\r\n"
        "Subject: =?utf-8?q?Please_review_the_Q4_budget_by_Friday?=\r\n"
        "Date: Tue, 15 Dec 2026 09:40:00 +0000\r\n"
        "List-Unsubscribe: <mailto:unsubscribe@example.com>\r\n"
        "MIME-Version: 1.0\r\n"
        "Content-Type: text/html; charset=utf-8\r\n\r\n"
        "<html><body><p>Hi,</p><p>Please review the Q4 budget by Friday.</p>"
        "<script>alert('x')</script></body></html>"
    ).encode("utf-8")
    parsed = parse_email_message(
        raw, uid="42", flags="", tz=timezone.utc, fallback_now=now
    )
    _check(parsed.uid == "42", "UID was not preserved")
    _check(parsed.sender_name == "Priya Sharma", "encoded sender name not decoded")
    _check("Q4 budget" in parsed.subject, "encoded subject not decoded")
    _check("script" not in parsed.body.lower(), "HTML script content leaked into body")
    _check("Please review the Q4 budget" in parsed.body, "HTML body not extracted")
    _check(parsed.has_list_unsubscribe, "List-Unsubscribe header was not detected")
    _check(parsed.is_unread, "message should be unread without the Seen flag")
    print("  [ok] Gmail MIME parsing")

    # 3. Local storage round-trip in a throwaway folder.
    with tempfile.TemporaryDirectory(prefix="inboxbrief-selftest-") as temp_dir:
        base = Path(temp_dir)
        store = SettingsStore(base / "settings.json")
        cache = DigestCache(base / "digest.json")
        settings = Settings(
            email="reader@example.com",
            send_to="reader@example.com",
            connected_at=now.isoformat(),
        )
        store.save(settings)
        loaded = store.load()
        _check(loaded is not None and loaded.email == "reader@example.com", "settings round-trip failed")
        cache.save(digest)
        cached = cache.load()
        _check(cached is not None and cached.email_count == 10, "digest cache round-trip failed")
        _check(cached.tldr == digest.tldr, "cached TL;DR changed")
        raw_settings = (base / "settings.json").read_text(encoding="utf-8")
        _check("password" not in raw_settings.lower(), "settings file must not contain a password")
    print("  [ok] settings and digest cache")

    # 4. Bundled icon asset is where the UI expects it.
    icon = resource_path("assets", "app_icon.png")
    _check(icon.exists() and icon.stat().st_size > 1000, "app icon asset is missing")
    print("  [ok] bundled resources")

    # 5. A small sanity check on reply cleanup.
    cleaned = clean_email_body(
        "Hello,\n\nPlease send the report by Friday.\n\nOn Mon, Sam wrote:\n> old text\n-- \nSam"
    )
    _check("old text" not in cleaned and "send the report" in cleaned, "quote cleanup failed")
    print("  [ok] reply cleanup")

    print("Self-test passed.")
    return 0
