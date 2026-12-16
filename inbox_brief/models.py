"""Data models shared by the mail client, summarizer, stores, exporters and UI."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class EmailMessage:
    """A single message as fetched from Gmail's IMAP server."""

    uid: str
    sender_name: str
    sender_email: str
    recipients: list[str] = field(default_factory=list)
    subject: str = ""
    received_at: datetime | None = None
    body: str = ""
    is_unread: bool = False
    has_list_unsubscribe: bool = False
    message_id: str = ""

    @property
    def display_sender(self) -> str:
        return self.sender_name.strip() or self.sender_email.strip() or "Unknown sender"


@dataclass
class ActionItem:
    """Something the reader may need to reply to, approve, sign, pay or attend."""

    text: str
    sender: str
    subject: str
    email_uid: str
    due: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "sender": self.sender,
            "subject": self.subject,
            "email_uid": self.email_uid,
            "due": self.due,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ActionItem":
        return cls(
            text=str(data.get("text", "")),
            sender=str(data.get("sender", "")),
            subject=str(data.get("subject", "")),
            email_uid=str(data.get("email_uid", "")),
            due=data.get("due"),
        )


@dataclass
class EmailSummary:
    """The structured, extractive summary of one email."""

    uid: str
    sender_name: str
    sender_email: str
    subject: str
    received_at: str
    category: str
    needs_action: bool
    priority: str
    gist: str
    unread: bool = False
    action: str | None = None
    due: str | None = None
    word_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "uid": self.uid,
            "sender_name": self.sender_name,
            "sender_email": self.sender_email,
            "subject": self.subject,
            "received_at": self.received_at,
            "category": self.category,
            "needs_action": self.needs_action,
            "priority": self.priority,
            "gist": self.gist,
            "unread": self.unread,
            "action": self.action,
            "due": self.due,
            "word_count": self.word_count,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EmailSummary":
        return cls(
            uid=str(data.get("uid", "")),
            sender_name=str(data.get("sender_name", "")),
            sender_email=str(data.get("sender_email", "")),
            subject=str(data.get("subject", "")),
            received_at=str(data.get("received_at", "")),
            category=str(data.get("category", "updates")),
            needs_action=bool(data.get("needs_action", False)),
            priority=str(data.get("priority", "normal")),
            gist=str(data.get("gist", "")),
            unread=bool(data.get("unread", False)),
            action=data.get("action"),
            due=data.get("due"),
            word_count=int(data.get("word_count", 0)),
        )


@dataclass
class Digest:
    """A complete daily brief, ready for display, copying, sending or caching."""

    date: str
    generated_at: str
    tldr: str
    action_items: list[ActionItem] = field(default_factory=list)
    emails: list[EmailSummary] = field(default_factory=list)
    senders_count: int = 0
    reading_minutes: int = 0
    total_words: int = 0

    @property
    def email_count(self) -> int:
        return len(self.emails)

    @property
    def action_count(self) -> int:
        return len(self.action_items)

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "generated_at": self.generated_at,
            "tldr": self.tldr,
            "action_items": [item.to_dict() for item in self.action_items],
            "emails": [email.to_dict() for email in self.emails],
            "senders_count": self.senders_count,
            "reading_minutes": self.reading_minutes,
            "total_words": self.total_words,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Digest":
        return cls(
            date=str(data.get("date", "")),
            generated_at=str(data.get("generated_at", "")),
            tldr=str(data.get("tldr", "")),
            action_items=[
                ActionItem.from_dict(item) for item in data.get("action_items", [])
            ],
            emails=[EmailSummary.from_dict(item) for item in data.get("emails", [])],
            senders_count=int(data.get("senders_count", 0)),
            reading_minutes=int(data.get("reading_minutes", 0)),
            total_words=int(data.get("total_words", 0)),
        )


def split_digest_emails(
    digest: Digest, max_primary: int = 8
) -> tuple[list[EmailSummary], list[EmailSummary]]:
    """Split emails into full-size highlights and compact "also in inbox" rows.

    High and normal priority messages come first (up to ``max_primary``); every
    remaining message — newsletters, social notices and overflow — stays in the
    second list so the whole day's inbox is still represented.
    """

    primary = [email for email in digest.emails if email.priority != "low"][:max_primary]
    primary_uids = {email.uid for email in primary}
    secondary = [email for email in digest.emails if email.uid not in primary_uids]
    return primary, secondary


def safe_datetime(value: str) -> datetime | None:
    """Parse an ISO timestamp, returning ``None`` rather than raising."""

    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
