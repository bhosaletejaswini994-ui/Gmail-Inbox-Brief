"""Human-friendly date formatting and digest exports (plain text, HTML, email)."""

from __future__ import annotations

import html
import textwrap
from datetime import date, datetime
from email.message import EmailMessage
from email.policy import SMTP as SMTP_POLICY
from email.utils import formataddr, formatdate, make_msgid

from .models import Digest, EmailSummary, split_digest_emails
from .paths import device_name
from .summarizer import category_label
from .text import one_line

_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

# Accent palette shared (by value) with the app theme.
CATEGORY_STYLES: dict[str, tuple[str, str, str]] = {
    "action": ("Action needed", "#AC4728", "#FAE7DE"),
    "finance": ("Finance", "#2D5B7A", "#E6F0F6"),
    "meetings": ("Meetings", "#614B85", "#EEE9F6"),
    "work": ("Work", "#1F665E", "#E2F1EE"),
    "personal": ("Personal", "#2B664B", "#E5F1EA"),
    "updates": ("Updates", "#56636B", "#EBEEF0"),
    "social": ("Social", "#8F4869", "#F6E7EE"),
    "newsletters": ("Newsletters", "#8A5C19", "#FAEDD8"),
}


def category_style(category: str, needs_action: bool = False) -> tuple[str, str, str]:
    """Return ``(label, foreground, background)`` for a category or action tag."""

    key = "action" if needs_action else category
    return CATEGORY_STYLES.get(key, (category_label(category), "#56636B", "#EBEEF0"))


def _coerce_date(value: date | str | None) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def format_long_date(value: date | str | None) -> str:
    day = _coerce_date(value)
    if day is None:
        return str(value or "")
    return f"{_WEEKDAYS[day.weekday()]}, {day.day} {_MONTHS[day.month - 1]} {day.year}"


def format_short_date(value: date | str | None) -> str:
    day = _coerce_date(value)
    if day is None:
        return str(value or "")
    return f"{_WEEKDAYS[day.weekday()][:3]}, {day.day} {_MONTHS[day.month - 1][:3]} {day.year}"


def format_eyebrow_date(value: date | str | None) -> str:
    day = _coerce_date(value)
    if day is None:
        return str(value or "").upper()
    return f"{_WEEKDAYS[day.weekday()].upper()} · {day.day} {_MONTHS[day.month - 1].upper()} {day.year}"


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def format_clock(value: str | None) -> str:
    """Format an ISO timestamp as local 12-hour time (e.g. ``9:05 AM``)."""

    dt = _parse_dt(value)
    if dt is None:
        return ""
    if dt.tzinfo is not None:
        dt = dt.astimezone()
    hour = dt.hour % 12 or 12
    return f"{hour}:{dt.minute:02d} {'AM' if dt.hour < 12 else 'PM'}"


def format_updated(generated_at: str | None) -> str:
    clock = format_clock(generated_at)
    return f"Updated {clock}" if clock else ""


def _email_time(email: EmailSummary) -> str:
    return format_clock(email.received_at)


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    return singular if count == 1 else (plural or singular + "s")


def _meta_summary(digest: Digest) -> str:
    parts = [f"{digest.email_count} {_plural(digest.email_count, 'email')}"]
    if digest.action_count:
        parts.append(
            f"{digest.action_count} {'needs' if digest.action_count == 1 else 'need'} action"
        )
    if digest.reading_minutes:
        parts.append(f"{digest.reading_minutes} min read")
    return " · ".join(parts)


# ---------------------------------------------------------------------------
# Plain text
# ---------------------------------------------------------------------------


def format_plain_text(digest: Digest, width: int = 88) -> str:
    """A clean plain-text brief for the clipboard and email fallback."""

    def wrap(text: str, indent: str = "", subsequent: str | None = None) -> list[str]:
        return textwrap.wrap(
            one_line(text),
            width=width,
            initial_indent=indent,
            subsequent_indent=subsequent if subsequent is not None else " " * len(indent),
            break_long_words=False,
            break_on_hyphens=False,
        ) or [indent.rstrip()]

    lines: list[str] = [
        "INBOX BRIEF",
        format_long_date(digest.date),
        _meta_summary(digest),
        "",
        "TODAY AT A GLANCE",
        *wrap(digest.tldr),
        "",
    ]

    if digest.action_items:
        lines.append("NEEDS YOUR ATTENTION")
        for item in digest.action_items:
            lines.extend(wrap(item.text, "  [ ] "))
            detail = item.sender
            if item.subject and item.subject.lower() not in item.text.lower():
                detail += f" · {item.subject}"
            if item.due:
                detail += f" · Due {item.due}"
            lines.extend(wrap(detail, "      ", "      "))
            lines.append("")
        if lines[-1] == "":
            lines.pop()
        lines.append("")

    primary, secondary = split_digest_emails(digest)
    if primary:
        lines.append("TOP OF THE DAY")
        for email in primary:
            label = category_style(email.category, email.needs_action)[0]
            meta = " · ".join(part for part in [email.sender_name, _email_time(email)] if part)
            lines.append(f"  {meta}")
            lines.extend(wrap(f"{email.subject}  [{label}]", "    ", "    "))
            lines.extend(wrap(email.gist, "    ", "    "))
            lines.append("")
        if secondary:
            lines.append("ALSO IN YOUR INBOX")
            for email in secondary:
                label = category_style(email.category, False)[0]
                meta = " · ".join(part for part in [email.sender_name, _email_time(email)] if part)
                lines.append(f"  • {meta} — {email.subject}  [{label}]")
                lines.extend(wrap(email.gist, "      ", "      "))
            lines.append("")
    elif secondary:
        # Every email was low priority (e.g. a day of newsletters).
        lines.append("ALSO IN YOUR INBOX")
        for email in secondary:
            label = category_style(email.category, False)[0]
            meta = " · ".join(part for part in [email.sender_name, _email_time(email)] if part)
            lines.append(f"  • {meta} — {email.subject}  [{label}]")
            lines.extend(wrap(email.gist, "      ", "      "))
        lines.append("")
    elif digest.email_count == 0:
        lines.extend(wrap("No emails arrived today. Nothing to do — enjoy the quiet inbox."))
        lines.append("")

    lines.append("—")
    lines.append(f"Summarized locally on your {device_name()} with Inbox Brief.")
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# HTML email / preview
# ---------------------------------------------------------------------------

_FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Avenir Next', 'Helvetica Neue', Arial, sans-serif"
_FONT_SERIF = "Georgia, 'Times New Roman', serif"


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


def _pill(label: str, color: str, background: str) -> str:
    return (
        f'<span style="display:inline-block;padding:3px 8px;border-radius:9px;'
        f"background:{background};color:{color};font-family:{_FONT_SANS};font-size:10px;"
        f'font-weight:700;letter-spacing:0.4px;white-space:nowrap;">{_e(label.upper())}</span>'
    )


def _avatar(email: EmailSummary) -> str:
    from .text import initials

    index = sum(ord(ch) for ch in (email.sender_email or email.sender_name)) % 6
    palette = [
        ("#1F5C45", "#DDEFE5"),
        ("#2D5B7A", "#E2EEF7"),
        ("#614B85", "#EEE8F7"),
        ("#8A5C19", "#F9ECD8"),
        ("#8F4869", "#F6E7EE"),
        ("#3E5A66", "#E6EEF1"),
    ]
    color, background = palette[index]
    return (
        f'<span style="display:inline-block;width:32px;height:32px;line-height:32px;'
        f"border-radius:16px;text-align:center;background:{background};color:{color};"
        f'font-family:{_FONT_SANS};font-size:12px;font-weight:800;">{_e(initials(email.sender_name))}</span>'
    )


def _html_highlights(primary: list[EmailSummary]) -> str:
    blocks: list[str] = []
    for email in primary:
        label, color, background = category_style(email.category, email.needs_action)
        clock = _email_time(email)
        blocks.append(
            f"""
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#FFFFFF;border:1px solid #E5E0D5;border-radius:14px;margin:0 0 10px 0;">
        <tr>
          <td style="padding:16px 18px 15px 18px;">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <td width="42" valign="top" style="padding-top:1px;">{_avatar(email)}</td>
                <td valign="top">
                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                    <tr>
                      <td style="font-family:{_FONT_SANS};font-size:13px;font-weight:700;color:#14231C;padding:0 8px 7px 0;">{_e(email.sender_name)}</td>
                      <td align="right" valign="top" style="font-family:{_FONT_SANS};font-size:11px;color:#7A867E;white-space:nowrap;">{_e(clock)}</td>
                    </tr>
                  </table>
                  <div style="margin:0 0 7px 0;">{_pill(label, color, background)}</div>
                  <div style="font-family:{_FONT_SANS};font-size:15px;line-height:1.35;font-weight:700;color:#14231C;margin:0 0 5px 0;">{_e(email.subject)}</div>
                  <div style="font-family:{_FONT_SANS};font-size:13.5px;line-height:1.55;color:#435048;">{_e(email.gist)}</div>
                </td>
              </tr>
            </table>
          </td>
        </tr>
      </table>"""
        )
    return "\n".join(blocks)


def _html_action_section(digest: Digest) -> str:
    if not digest.action_items:
        return """
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#ECF4EF;border-radius:14px;margin:0 0 22px 0;">
      <tr><td style="padding:18px 20px;">
        <div style="font-family:Georgia,'Times New Roman',serif;font-size:18px;color:#1F5C45;margin:0 0 4px 0;">You're all clear</div>
        <div style="font-family:-apple-system,BlinkMacSystemFont,'Avenir Next','Helvetica Neue',Arial,sans-serif;font-size:13.5px;line-height:1.55;color:#3D5A4C;">No replies, approvals or deadlines are waiting on you today.</div>
      </td></tr>
    </table>"""
    rows: list[str] = []
    for index, item in enumerate(digest.action_items):
        border = "border-bottom:1px solid #EFEBE3;" if index < len(digest.action_items) - 1 else ""
        due_html = ""
        if item.due:
            due_html = (
                f'<span style="display:inline-block;margin-left:6px;padding:3px 8px;border-radius:9px;'
                f"background:#FAE7DE;color:#AC4728;font-family:{_FONT_SANS};font-size:10px;"
                f'font-weight:700;letter-spacing:0.3px;white-space:nowrap;">DUE {_e(item.due.upper())}</span>'
            )
        detail = _e(item.sender)
        if item.subject and item.subject.lower() not in item.text.lower():
            detail += f" · {_e(item.subject)}"
        rows.append(
            f"""
        <tr>
          <td valign="top" width="26" style="padding:15px 0 15px 0;{border}">
            <div style="width:16px;height:16px;border:2px solid #C1704F;border-radius:9px;margin-top:2px;"></div>
          </td>
          <td valign="top" style="padding:14px 0 14px 0;{border}">
            <div style="font-family:{_FONT_SANS};font-size:14.5px;line-height:1.45;font-weight:700;color:#14231C;">{_e(item.text)}</div>
            <div style="font-family:{_FONT_SANS};font-size:12px;line-height:1.5;color:#6B776F;margin-top:5px;">{detail}{due_html}</div>
          </td>
        </tr>"""
        )
    return f"""
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#FFFFFF;border:1px solid #E5E0D5;border-radius:16px;margin:0 0 24px 0;">
      <tr><td style="padding:20px 22px 6px 22px;">
        <div style="font-family:Georgia,'Times New Roman',serif;font-size:20px;color:#14231C;margin:0 0 4px 0;">Needs your attention
          <span style="font-family:{_FONT_SANS};font-size:11px;font-weight:700;color:#AC4728;background:#FAE7DE;padding:3px 8px;border-radius:9px;vertical-align:middle;margin-left:6px;">{len(digest.action_items)} {_plural(len(digest.action_items), "action")}</span>
        </div>
      </td></tr>
      <tr><td style="padding:2px 22px 8px 22px;">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{''.join(rows)}
        </table>
      </td></tr>
    </table>"""


def _html_compact_list(secondary: list[EmailSummary]) -> str:
    rows: list[str] = []
    for index, email in enumerate(secondary):
        label, color, background = category_style(email.category, False)
        border = "border-bottom:1px solid #EFEBE3;" if index < len(secondary) - 1 else ""
        rows.append(
            f"""
        <tr>
          <td valign="top" style="padding:13px 0;{border}">
            <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
              <tr>
                <td style="font-family:{_FONT_SANS};font-size:12.5px;font-weight:700;color:#14231C;padding:0 8px 3px 0;">{_e(email.sender_name)}</td>
                <td align="right" style="font-family:{_FONT_SANS};font-size:11px;color:#7A867E;white-space:nowrap;">{_e(_email_time(email))}</td>
              </tr>
            </table>
            <div style="font-family:{_FONT_SANS};font-size:13.5px;line-height:1.4;font-weight:700;color:#22332B;margin:0 0 4px 0;">{_e(email.subject)}</div>
            <div style="font-family:{_FONT_SANS};font-size:12.5px;line-height:1.5;color:#56635B;margin:0 0 7px 0;">{_e(email.gist)}</div>
            <div>{_pill(label, color, background)}</div>
          </td>
        </tr>"""
        )
    return f"""
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#FAF8F3;border:1px solid #E5E0D5;border-radius:16px;margin:0 0 24px 0;">
      <tr><td style="padding:20px 22px 8px 22px;">
        <div style="font-family:Georgia,'Times New Roman',serif;font-size:20px;color:#14231C;margin:0;">Also in your inbox</div>
        <div style="font-family:{_FONT_SANS};font-size:12px;color:#6B776F;margin:5px 0 0 0;">Newsletters, updates and the rest of today's mail — summarized.</div>
      </td></tr>
      <tr><td style="padding:8px 22px 10px 22px;">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{''.join(rows)}
        </table>
      </td></tr>
    </table>"""


def build_digest_html(digest: Digest) -> str:
    """A self-contained, inline-styled HTML email for the daily brief."""

    tldr = _e(one_line(digest.tldr))
    preheader = _e(one_line(digest.tldr)[:150])
    primary, secondary = split_digest_emails(digest)
    highlights_html = ""
    if primary:
        highlights_html = f"""
    <div style="font-family:Georgia,'Times New Roman',serif;font-size:20px;color:#14231C;margin:0 0 10px 0;">Top of the day</div>
    {_html_highlights(primary)}"""
    elif digest.email_count == 0:
        highlights_html = """
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#FFFFFF;border:1px solid #E5E0D5;border-radius:16px;margin:0 0 24px 0;">
      <tr><td align="center" style="padding:34px 24px;">
        <div style="font-family:Georgia,'Times New Roman',serif;font-size:22px;color:#14231C;margin:0 0 7px 0;">A quiet inbox today</div>
        <div style="font-family:-apple-system,BlinkMacSystemFont,'Avenir Next','Helvetica Neue',Arial,sans-serif;font-size:13.5px;line-height:1.55;color:#5E6B63;">No emails arrived. Nothing to catch up on — enjoy the pause.</div>
      </td></tr>
    </table>"""
    compact_html = _html_compact_list(secondary) if secondary else ""
    actions_html = _html_action_section(digest)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light only">
  <title>Inbox Brief — {_e(format_long_date(digest.date))}</title>
</head>
<body style="margin:0;padding:0;background:#F4F1EA;color:#14231C;-webkit-font-smoothing:antialiased;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;">{preheader}</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#F4F1EA;margin:0;padding:0;">
    <tr>
      <td align="center" style="padding:26px 14px 34px 14px;">
        <table role="presentation" width="640" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:640px;">
          <tr>
            <td style="padding:0 4px 16px 4px;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td valign="middle">
                    <span style="display:inline-block;width:30px;height:30px;line-height:30px;border-radius:9px;background:#143D2F;color:#F3B45E;text-align:center;font-family:Georgia,'Times New Roman',serif;font-size:17px;font-weight:700;vertical-align:middle;margin-right:8px;">I</span>
                    <span style="font-family:Georgia,'Times New Roman',serif;font-size:21px;font-weight:700;color:#14231C;vertical-align:middle;letter-spacing:-0.2px;">Inbox Brief</span>
                  </td>
                  <td align="right" valign="middle" style="font-family:{_FONT_SANS};font-size:11px;font-weight:700;letter-spacing:0.8px;color:#6B776F;text-transform:uppercase;">{_e(format_short_date(digest.date))}</td>
                </tr>
              </table>
            </td>
          </tr>

          <tr>
            <td style="background:#143D2F;border-radius:20px;padding:28px 28px 24px 28px;">
              <div style="font-family:{_FONT_SANS};font-size:10.5px;font-weight:700;letter-spacing:1.6px;color:#AAC8B9;margin:0 0 10px 0;">TODAY AT A GLANCE</div>
              <div style="font-family:Georgia,'Times New Roman',serif;font-size:22px;line-height:1.42;color:#FBF8F1;margin:0 0 22px 0;">{tldr}</div>
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-top:1px solid #2D5747;">
                <tr>
                  <td width="33%" style="padding:16px 8px 0 0;">
                    <div style="font-family:{_FONT_SANS};font-size:25px;font-weight:700;color:#FBF8F1;line-height:1;">{digest.email_count}</div>
                    <div style="font-family:{_FONT_SANS};font-size:9.5px;font-weight:700;letter-spacing:1.1px;color:#AAC8B9;margin-top:6px;">{_e(_plural(digest.email_count, "EMAIL").upper())}</div>
                  </td>
                  <td width="33%" style="padding:16px 8px 0 0;border-left:1px solid #2D5747;padding-left:18px;">
                    <div style="font-family:{_FONT_SANS};font-size:25px;font-weight:700;color:#F3B45E;line-height:1;">{digest.action_count}</div>
                    <div style="font-family:{_FONT_SANS};font-size:9.5px;font-weight:700;letter-spacing:1.1px;color:#AAC8B9;margin-top:6px;">NEED ACTION</div>
                  </td>
                  <td width="33%" style="padding:16px 0 0 18px;border-left:1px solid #2D5747;">
                    <div style="font-family:{_FONT_SANS};font-size:25px;font-weight:700;color:#FBF8F1;line-height:1;">{digest.reading_minutes or 0}<span style="font-size:13px;font-weight:600;color:#CFE0D7;"> min</span></div>
                    <div style="font-family:{_FONT_SANS};font-size:9.5px;font-weight:700;letter-spacing:1.1px;color:#AAC8B9;margin-top:6px;">READ TIME</div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <tr><td style="height:22px;line-height:22px;font-size:0;">&nbsp;</td></tr>
          <tr><td>{actions_html}</td></tr>
          <tr><td>{highlights_html}</td></tr>
          <tr><td>{compact_html}</td></tr>

          <tr>
            <td align="center" style="padding:8px 10px 0 10px;font-family:{_FONT_SANS};font-size:11px;line-height:1.65;color:#7A867E;">
              Summarized locally on your {device_name()} with Inbox Brief.<br>
              No third-party AI service saw this email.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""


def build_digest_message(digest: Digest, from_email: str, to_email: str) -> EmailMessage:
    """Build the MIME message sent over Gmail SMTP."""

    message = EmailMessage(policy=SMTP_POLICY)
    message["Subject"] = f"Your Inbox Brief — {format_short_date(digest.date)}"
    message["From"] = formataddr(("Inbox Brief", from_email))
    message["To"] = to_email
    message["Date"] = formatdate(localtime=True)
    domain = from_email.rsplit("@", 1)[-1] if "@" in from_email else None
    message["Message-ID"] = make_msgid(domain=domain)
    message.set_content(format_plain_text(digest))
    message.add_alternative(build_digest_html(digest), subtype="html")
    return message


__all__ = [
    "CATEGORY_STYLES",
    "build_digest_html",
    "build_digest_message",
    "category_style",
    "format_clock",
    "format_eyebrow_date",
    "format_long_date",
    "format_plain_text",
    "format_short_date",
    "format_updated",
]
