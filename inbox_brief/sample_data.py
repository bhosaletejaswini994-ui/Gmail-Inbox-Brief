"""Sample inbox used by ``--demo`` and the packaged self-test.

The demo preview runs these messages through the real summarizer, so what you
see in preview mode is exactly how Inbox Brief would treat a real morning.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from .models import Digest, EmailMessage
from .summarizer import summarize_emails

SAMPLE_USER_EMAIL = "you@example.com"


def _at(now: datetime, hour: int, minute: int) -> datetime:
    return now.replace(hour=hour, minute=minute, second=0, microsecond=0)


def sample_emails(now: datetime | None = None) -> list[EmailMessage]:
    now = now or datetime.now().astimezone()
    if now.tzinfo is None:
        now = now.astimezone()
    # Keep dates on "today" even for an early-morning demo run; the clock time
    # is only illustrative.  The digest itself is generated at ``now``.
    def stamp(hour: int, minute: int) -> datetime:
        candidate = _at(now, hour, minute)
        if candidate > now:
            candidate = now - timedelta(minutes=max(5, (now.hour * 60 + now.minute) // 3))
        return candidate

    return [
        EmailMessage(
            uid="demo-1",
            sender_name="Priya Sharma",
            sender_email="priya.sharma@northstar.example",
            recipients=[SAMPLE_USER_EMAIL],
            subject="Q4 budget approval needed by Friday",
            received_at=stamp(10, 15),
            is_unread=True,
            body=(
                "Hi Tejaswini,\n\n"
                "I hope your week is going well. I've attached the final Q4 budget for the "
                "marketing team after our planning session yesterday.\n\n"
                "Please review and approve it by Friday so we can lock in the campaign spend "
                "before the new quarter begins. The numbers are largely unchanged from last "
                "month, with a small increase in paid social and a new allocation for video.\n\n"
                "Let me know if anything looks off.\n\n"
                "Thanks,\nPriya"
            ),
        ),
        EmailMessage(
            uid="demo-2",
            sender_name="Arjun Verma",
            sender_email="arjun.verma@northstar.example",
            recipients=[SAMPLE_USER_EMAIL],
            subject="Invitation: Design review — Thursday 3:00 PM",
            received_at=stamp(9, 50),
            is_unread=True,
            body=(
                "Hi team,\n\n"
                "Let's review the new onboarding flow and finalise the handoff for engineering.\n\n"
                "Please confirm your availability by Wednesday so I can send the calendar invite.\n\n"
                "The agenda:\n"
                "- Walk through the updated wireframes\n"
                "- Review the open feedback from QA\n"
                "- Agree on the launch checklist\n\n"
                "Join link: https://meet.example.com/design-review\n\n"
                "Thanks,\nArjun"
            ),
        ),
        EmailMessage(
            uid="demo-3",
            sender_name="Meera Nair",
            sender_email="meera@frameline.example",
            recipients=[SAMPLE_USER_EMAIL],
            subject="Client agreement ready for your signature",
            received_at=stamp(9, 20),
            is_unread=True,
            body=(
                "Hi Tejaswini,\n\n"
                "Thank you for the quick turnaround on the edits. I've updated the scope "
                "section and attached the final agreement for the Frameline website redesign.\n\n"
                "Please sign the attached agreement by Thursday so we can start the kickoff "
                "on Monday. You can use e-signature or send back a scanned copy.\n\n"
                "Best,\nMeera"
            ),
        ),
        EmailMessage(
            uid="demo-4",
            sender_name="Rahul Deshmukh",
            sender_email="rahul.deshmukh@example.com",
            recipients=[SAMPLE_USER_EMAIL],
            subject="Dinner this Saturday?",
            received_at=stamp(8, 55),
            body=(
                "Hey!\n\n"
                "It's been far too long since we caught up. Are you free for dinner this Saturday "
                "around 8 PM at the new place on Lane 7? No pressure at all — let me know what "
                "works for you.\n\n"
                "Also, I finally booked that trip to Ladakh in January, so I'll have plenty of "
                "photos and plans to share.\n\n"
                "Cheers,\nRahul"
            ),
        ),
        EmailMessage(
            uid="demo-5",
            sender_name="HDFC Bank",
            sender_email="no-reply@hdfcbank.example",
            recipients=[SAMPLE_USER_EMAIL],
            subject="Your December account statement is ready",
            received_at=stamp(7, 45),
            body=(
                "Dear Customer,\n\n"
                "Your account statement for December 2026 is now available. Log in to net "
                "banking to view and download it. Your opening balance was 1,24,500 and your "
                "closing balance was 1,38,210.\n\n"
                "This is an automated message. Please do not reply to this email."
            ),
        ),
        EmailMessage(
            uid="demo-6",
            sender_name="Bluewave Hosting",
            sender_email="billing@bluewave.example",
            recipients=[SAMPLE_USER_EMAIL],
            subject="Receipt for your November invoice",
            received_at=stamp(8, 20),
            body=(
                "Hi Tejaswini,\n\n"
                "Thanks for your payment of ₹18,500 for invoice #INV-2048. This receipt "
                "confirms that your account is paid up to 30 November 2026.\n\n"
                "No action is needed. You can download the GST invoice from your billing "
                "dashboard whenever you need it.\n\n"
                "Warm regards,\nBluewave Billing"
            ),
        ),
        EmailMessage(
            uid="demo-7",
            sender_name="GitHub",
            sender_email="notifications@github.com",
            recipients=[SAMPLE_USER_EMAIL],
            subject="[northstar/web] Security alert: dependency update available",
            received_at=stamp(9, 5),
            body=(
                "A new Dependabot alert was found in northstar/web. One of your dependencies "
                "has a known vulnerability.\n\n"
                "Review the alert and update the package when convenient."
            ),
        ),
        EmailMessage(
            uid="demo-8",
            sender_name="The Product Brew",
            sender_email="newsletter@productbrew.example",
            recipients=[SAMPLE_USER_EMAIL],
            subject="Issue #42: The quiet launch playbook",
            received_at=stamp(7, 10),
            has_list_unsubscribe=True,
            body=(
                "Hi there,\n\n"
                "This week we're unpacking how small teams launch products without the noise. "
                "Our lead story looks at why a quiet beta can beat a big-bang announcement, and "
                "we share a five-step checklist you can steal.\n\n"
                "Also inside:\n"
                "- A teardown of three onboarding emails that convert\n"
                "- Five tools for shipping faster\n"
                "- A reader question on pricing a side project\n\n"
                "You are receiving this because you subscribed to our newsletter. "
                "Unsubscribe anytime."
            ),
        ),
        EmailMessage(
            uid="demo-9",
            sender_name="LinkedIn",
            sender_email="notifications@linkedin.com",
            recipients=[SAMPLE_USER_EMAIL],
            subject="You have 3 new connection requests",
            received_at=stamp(8, 40),
            body=(
                "You have new connection requests waiting. Accept them to grow your network "
                "and see who's been looking at your profile.\n\n"
                "See all invitations: https://www.linkedin.com/mynetwork/"
            ),
        ),
        EmailMessage(
            uid="demo-10",
            sender_name="Zomato",
            sender_email="offers@zomato.example",
            recipients=[SAMPLE_USER_EMAIL],
            subject="Weekend treat: 50% off your next order",
            received_at=stamp(8, 0),
            has_list_unsubscribe=True,
            body=(
                "Craving something delicious this weekend? Get 50% off your next order when "
                "you spend ₹299 or more. Use code WEEKEND50 at checkout.\n\n"
                "Offer valid until Sunday midnight. Unsubscribe from promotional emails anytime."
            ),
        ),
    ]


def sample_digest(now: datetime | None = None) -> Digest:
    now = now or datetime.now().astimezone()
    return summarize_emails(sample_emails(now), user_email=SAMPLE_USER_EMAIL, now=now)
