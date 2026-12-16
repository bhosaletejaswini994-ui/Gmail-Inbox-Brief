"""Local, extractive email summarization.

No email content and no credentials ever leave the Mac for summarization.  The
summarizer uses transparent heuristics to:

* classify each message and decide whether it needs the reader's attention,
* pick the most informative sentence as a one-line gist (extractive, so it
  never invents facts),
* pull out action requests and deadlines, and
* stitch together a short daily brief (TL;DR, action items and email list).

It is deliberately deterministic and dependency-free so it can be tested and
shipped inside a small macOS app bundle.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime
from typing import Iterable

from .models import ActionItem, Digest, EmailMessage, EmailSummary
from .text import (
    clean_email_body,
    ensure_period,
    is_greeting_only,
    one_line,
    split_sentences,
    strip_leading_greeting,
    truncate,
)

# ---------------------------------------------------------------------------
# Vocabulary and patterns
# ---------------------------------------------------------------------------

CATEGORY_LABELS: dict[str, str] = {
    "finance": "Finance",
    "meetings": "Meetings",
    "work": "Work",
    "personal": "Personal",
    "updates": "Updates",
    "social": "Social",
    "newsletters": "Newsletters",
}

PRIORITY_ORDER = {"high": 0, "normal": 1, "low": 2}

STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "also", "am", "an",
    "and", "any", "are", "aren't", "as", "at", "be", "because", "been", "before",
    "being", "below", "between", "both", "but", "by", "can", "can't", "cannot",
    "could", "couldn't", "did", "didn't", "do", "does", "doesn't", "doing", "don't",
    "down", "during", "each", "few", "for", "from", "further", "get", "got", "had",
    "hadn't", "has", "hasn't", "have", "haven't", "having", "he", "he'd", "he'll",
    "he's", "her", "here", "here's", "hers", "herself", "him", "himself", "his",
    "how", "how's", "i", "i'd", "i'll", "i'm", "i've", "if", "in", "into", "is",
    "isn't", "it", "it's", "its", "itself", "just", "let's", "like", "me", "more",
    "most", "mustn't", "my", "myself", "no", "nor", "not", "of", "off", "on", "once",
    "only", "or", "other", "ought", "our", "ours", "ourselves", "out", "over", "own",
    "please", "same", "say", "shall", "she", "she'd", "she'll", "she's", "should",
    "shouldn't", "so", "some", "such", "than", "that", "that's", "the", "their",
    "theirs", "them", "themselves", "then", "there", "there's", "these", "they",
    "they'd", "they'll", "they're", "they've", "this", "those", "through", "to", "too",
    "under", "until", "up", "very", "was", "wasn't", "we", "we'd", "we'll", "we're",
    "we've", "were", "weren't", "what", "what's", "when", "when's", "where", "where's",
    "which", "while", "who", "who's", "whom", "why", "why's", "will", "with", "won't",
    "would", "wouldn't", "you", "you'd", "you'll", "you're", "you've", "your", "yours",
    "yourself", "yourselves", "hi", "hello", "hey", "dear", "thanks", "thank", "regards",
    "best", "cheers", "sent", "subject", "fw", "fwd", "re",
}

_WORD_RE = re.compile(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'’-]{1,}")

_AUTOMATED_LOCAL_RE = re.compile(
    r"^(?:no-?reply|do-?not-?reply|donotreply|notifications?|notify|alerts?|mailer(?:-daemon)?|"
    r"newsletter|marketing|promo(?:tions)?|updates?|auto(?:mated)?|system|bounce[s]?|postmaster)$",
    re.I,
)
_AUTOMATED_LOCAL_CONTAINS_RE = re.compile(
    r"(?:no-?reply|do-?not-?reply|notification|mailer|newsletter|marketing|automated|bounce)",
    re.I,
)

_NEWSLETTER_LOCAL_RE = re.compile(
    r"(?:newsletter|news|digest|blog|marketing|promo|offers?|deals?|dispatch|journal|"
    r"magazine|insider|content|briefing|bulletin|weekly|mailer)",
    re.I,
)
_NEWSLETTER_NAME_RE = re.compile(
    r"(?:newsletter|news|digest|blog|daily|weekly|dispatch|journal|magazine|insider|"
    r"briefing|bulletin|media|academy|hq|times|post|club|studio|press)",
    re.I,
)
_NEWSLETTER_SUBJECT_RE = re.compile(
    r"\b(?:newsletter|digest|weekly|roundup|edition|issue\s*(?:#|no\.?)?\s*\d+|what'?s new|"
    r"this week|weekend|webinar|masterclass|bootcamp|sale|offers?|deals?|discount|coupon|"
    r"voucher|%\s*off|\d+\s*%\s*off|free\s+(?:guide|ebook|trial|webinar)|tips|playbook|"
    r"briefing|spotlight|insider|subscribe)\b",
    re.I,
)

_SOCIAL_DOMAINS = (
    "linkedin.com",
    "facebookmail.com",
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "pinterest.com",
    "meetup.com",
    "tiktok.com",
    "reddit.com",
    "discord.com",
    "quora.com",
    "threads.net",
)
_SOCIAL_TEXT_RE = re.compile(
    r"\b(?:connection request|connect with|invited you to connect|new message from|"
    r"mentioned you|tagged you|started following|followed you|reacted to|commented on|"
    r"people you may know|friend request|new follower|shared a post|sent you a message)\b",
    re.I,
)

_FINANCE_RE = re.compile(
    r"\b(?:invoice|payment|unpaid|receipt|refund|billing|bill(?:ing)?\s+(?:statement|due|summary)|"
    r"paid\s+(?:invoice|bill|order|amount|in full|on time)|"
    r"bank|account statement|(?:monthly|bank|account|credit card|billing)\s+statement|"
    r"transaction|transfer(?:red)?|balance|credited|debited|emi|loan|tax|gst|"
    r"subscription|renewal|amount due|payout|salary|payroll|credit card|debit card|"
    r"order\s*(?:#|no\.?|number)?\s*[A-Z0-9-]*\d[A-Z0-9-]*|"
    r"your order\b|order (?:confirmed|shipped|delivered|cancelled|placed|summary|update)|"
    r"payment method)\b",
    re.I,
)
_MEETINGS_RE = re.compile(
    r"\b(?:meeting|calendar|invit(?:e|ation)|zoom|google meet|microsoft teams|web conference|"
    r"reschedule|availability|agenda|rsvp|join us|sync|catch[- ]up|conference call|"
    r"kick[- ]off|stand[- ]?up|one[- ]on[- ]one|1:1)\b",
    re.I,
)
_WORK_RE = re.compile(
    r"\b(?:project|deadline|report|proposal|contract|agreement|client|sprint|task|ticket|"
    r"deliverable|onboarding|requirements?|design|release|deploy(?:ment)?|roadmap|"
    r"quarter(?:ly)?|q[1-4]|budget|approval|signature|meeting notes|minutes|presentation|"
    r"deck|strategy|campaign|hire|hiring|interview|candidate|performance|leave request|"
    r"timesheet|review|feedback|stakeholder|milestone|scope|brief)\b",
    re.I,
)
_UPDATES_RE = re.compile(
    r"\b(?:verification code|security alert|new sign-?in|password|otp|one[- ]time code|"
    r"appointment|reminder|scheduled|shipped|delivered|confirmed|account update|"
    r"service update|maintenance|status)\b",
    re.I,
)

_URGENT_TERMS_RE = re.compile(
    r"\b(?:urgent|asap|immediately|overdue|past due|final notice|action required|"
    r"action needed|payment failed|payment declined|expires? today|due today|"
    r"deadline today|account suspended|service suspended|suspended|terminated|"
    r"unauthori[sz]ed|security alert|last chance|final reminder)\b",
    re.I,
)

# Action requests.  Each pattern targets a concrete ask rather than generic
# marketing language such as "click here" or "check out this offer".
_ACTION_PATTERNS = [
    # Polite direct asks
    r"\bplease\s+(?:kindly\s+)?(?:review|approve|confirm|sign|complete|fill(?:\s+(?:in|out))?|"
    r"submit|send|share|update|verify|respond|reply|advise|provide|schedule|reschedule|pay|"
    r"settle|clear|upload|download|return|send back|finali[sz]e|renew|book|register|rsvp|"
    r"join|attend|call|contact|reach out|get back|choose|select|create|prepare|draft|"
    r"resolve|fix|process|release|ship|cancel|change|re-?activate|confirm|take a look|"
    r"look into|have a look|go through)\b",
    r"\bplease\s+let me know\s+(?:your|if you can|whether|by|as soon as|what)\b",
    # "Can you…" / "Could you…"
    r"\b(?:can|could|would|will)\s+you(?:\s+please)?\s+(?:review|approve|confirm|sign|complete|"
    r"fill|submit|send|share|update|check|verify|respond|reply|advise|provide|schedule|"
    r"reschedule|pay|settle|upload|return|send back|finali[sz]e|renew|book|register|rsvp|"
    r"join|attend|call|let me know|get back|help|take a look|look into|have a look|"
    r"go through|sign off|share your)\b",
    # "Need your approval…"
    r"\b(?:need|needs|require|requires|required|waiting for|awaiting)\s+(?:your|you to)\s+"
    r"(?:approval|review|feedback|response|reply|signature|confirmation|input|decision|"
    r"action|consent|go-ahead|sign-off|availability|attention|support|help)\b",
    r"\byour\s+(?:approval|review|feedback|response|reply|signature|confirmation|input|"
    r"decision|action|availability|presence|support)\s+(?:is|are)\s+(?:needed|required|"
    r"requested|appreciated|essential)\b",
    # "I need you to…"
    r"\b(?:need|want|would like|would love)\s+you to\s+(?:review|approve|confirm|sign|complete|"
    r"fill|submit|send|share|update|check|verify|respond|reply|advise|provide|schedule|"
    r"reschedule|join|attend|call|pay|upload|return|send back|take a look|look into|"
    r"have a look|go through|finali[sz]e|renew|book|let me know|get back)\b",
    # Explicit flags
    r"\b(?:action\s+(?:is\s+)?(?:required|needed)|(?:your\s+)?(?:immediate\s+)?action\s+required|"
    r"response\s+(?:needed|required)|reply\s+(?:needed|required)|approval\s+(?:needed|required)|"
    r"signature\s+(?:needed|required)|confirmation\s+(?:needed|required)|rsvp\s+(?:needed|required)|"
    r"decision\s+(?:needed|required))\b",
    # Verb + deadline
    r"\b(?:rsvp|respond|reply|confirm|submit|register|pay|approve|review|sign|complete|upload|"
    r"return|finali[sz]e|renew)\b.{0,48}\b(?:by|before|today|tonight|tomorrow|asap|"
    r"immediately|this\s+(?:morning|afternoon|evening|week)|next week|no later than)\b",
    # Scheduling
    r"\b(?:are|would)\s+you\s+(?:free|available)\b",
    r"\b(?:can|could|shall)\s+we\s+(?:meet|schedule|set up|hop on|have a (?:quick )?call|sync)\b",
    r"\b(?:let me know|confirm|share|send)\s+(?:your\s+)?(?:availability|a good time|your thoughts|"
    r"your feedback|your decision|your confirmation|by)\b",
    r"\b(?:does|would)\s+(?:tomorrow|today|monday|tuesday|wednesday|thursday|friday|"
    r"\d{1,2}(?::\d{2})?\s*(?:am|pm))\s+(?:work|suit)\b",
    # Attachments that need doing something with
    r"\b(?:please\s+)?(?:find|see)\s+(?:the\s+)?attached\b.{0,90}\b(?:review|sign|complete|fill|"
    r"approve|return|send back|let me know)\b",
    r"\b(?:please\s+)?(?:review|sign|complete|fill(?:\s+out)?|approve|return)\s+(?:the\s+)?attached\b",
    # Payments / overdue notices
    r"\b(?:payment|invoice|bill|balance|amount|subscription|renewal)\b.{0,32}"
    r"\b(?:is\s+|are\s+)?(?:due|overdue|outstanding|past due)\b",
    r"\b(?:invoice|bill|payment|subscription)\b.{0,32}\b(?:overdue|past due|unpaid|failed|declined)\b",
    r"\b(?:pay|settle|clear)\s+(?:the\s+|your\s+)?(?:outstanding|overdue|pending|due)?\s*"
    r"(?:invoice|bill|amount|balance|dues?)\b",
    # Calendar invites and reminders
    r"\b(?:you(?:'re|\s+are)\s+invited|invitation\s*:|join\s+us\s+(?:for|at|on)|"
    r"calendar\s+invite)\b",
    # Strong reminders
    r"\b(?:kindly|don'?t\s+forget\s+to|remember\s+to|make\s+sure\s+to|be\s+sure\s+to)\s+"
    r"(?:review|approve|confirm|sign|complete|fill|submit|send|share|update|check|verify|"
    r"respond|reply|schedule|reschedule|pay|settle|upload|return|register|rsvp|join|attend|"
    r"call|renew|book)\b",
    # Automated account / payment prompts
    r"\b(?:verify|confirm|update|complete|renew|re-?activate|restore|reset)\s+your\s+"
    r"(?:account|email|identity|payment method|billing information|subscription|password|"
    r"profile|details|card|membership)\b.{0,50}\b(?:now|today|immediately|within|by|before|"
    r"to (?:continue|keep|avoid|restore|unlock))\b",
    r"\b(?:verify|confirm|update|complete|renew|re-?activate|restore)\s+your\s+"
    r"(?:account|email|identity|payment method|billing information|subscription|password|"
    r"profile|details|card|membership)\b",
    r"\b(?:update|add|change)\s+(?:your\s+)?payment\s+(?:method|details|information)\b",
]
_ACTION_RE = re.compile("|".join(f"(?:{pattern})" for pattern in _ACTION_PATTERNS), re.I)

# Signals that override newsletter classification and flag an automated notice
# as something that needs action.
_URGENT_ACTION_PATTERNS = [
    r"\b(?:payment|invoice|bill|subscription|renewal)\b.{0,32}\b(?:failed|declined|overdue|past due|unpaid|suspended)\b",
    r"\b(?:overdue|past due|final notice|final reminder|immediate action|urgent action)\b",
    r"\baction\s+(?:is\s+)?(?:required|needed)\b",
    r"\b(?:verify|confirm|update|complete|renew|re-?activate|restore)\s+your\s+(?:account|email|identity|payment method|billing information|subscription|password|profile|details|membership)\b",
    r"\b(?:account|service|subscription|membership)\b.{0,24}\b(?:will be|has been|is)\s+(?:suspended|terminated|deactivated|closed|cancelled)\b",
    r"\b(?:re-?verify|unpaid|expires? today|due today)\b",
]
_URGENT_ACTION_RE = re.compile("|".join(f"(?:{p})" for p in _URGENT_ACTION_PATTERNS), re.I)

_SUBJECT_ACTION_RE = re.compile(
    r"(?:action\s+(?:required|needed)|approval\s+(?:needed|required)|signature\s+(?:needed|required)|"
    r"response\s+(?:needed|required)|reply\s+(?:needed|required)|rsvp|please\s+(?:review|approve|"
    r"confirm|sign|complete|respond|reply)|(?:payment|invoice|bill)\s+(?:due|overdue|failed|declined)|"
    r"overdue|past due|final notice|reminder\s*:|verify\s+your\s+(?:account|email|payment)|"
    r"confirm\s+your\s+(?:account|email|payment)|renew\s+now|complete\s+your\s+(?:payment|profile|account))",
    re.I,
)
_NO_ACTION_RE = re.compile(
    r"\bno action (?:is )?(?:needed|required|necessary)\b|\bfor your information only\b|"
    r"\bno reply (?:is )?(?:needed|required|necessary)\b|\bnot an action item\b",
    re.I,
)

_NOISE_SENTENCE_RE = re.compile(
    r"\bunsubscribe\b|\bview\s+(?:this\s+email|it)\s+in\s+(?:your\s+)?browser\b|"
    r"\bmanage\s+(?:your\s+)?(?:email\s+)?(?:preferences|subscription)\b|"
    r"\bemail\s+preferences\b|\bprivacy\s+policy\b|\bterms\s+(?:of\s+(?:service|use)|(?:and|&)\s+conditions)\b|"
    r"\ball\s+rights\s+reserved\b|\bcopyright\b|©|\bclick\s+here\b|\bno\s+longer\s+wish\b|"
    r"\bthis\s+(?:email|message)\s+was\s+sent\s+to\b|\badd\s+us\s+to\s+your\s+address\s+book\b|"
    r"\bfollow\s+us\s+on\b|\bconnect\s+with\s+us\b|\bhaving\s+trouble\s+viewing\b|"
    r"\bsponsored\b|\badvertisement\b|\baffiliate\b|\bopt[- ]out\b|\bmailing\s+address\b",
    re.I,
)

_CUE_WORDS = {
    "announce", "announced", "announcing", "update", "updated", "summary", "result",
    "results", "decision", "decided", "approved", "approval", "important", "key",
    "launch", "launched", "introducing", "new", "report", "deadline", "due", "reminder",
    "order", "statement", "offer", "discount", "sale", "invite", "invitation", "confirm",
    "schedule", "reschedule", "change", "changed", "cancel", "cancelled", "ready",
    "available", "issue", "issue", "total", "amount", "expires", "expired", "failed",
    "shipped", "delivered", "confirmed", "request", "requested", "opportunity", "save",
}

_CATEGORY_CUES: dict[str, tuple[str, ...]] = {
    "finance": (
        "statement", "invoice", "payment", "amount", "due", "total", "balance",
        "transaction", "order", "receipt", "refund", "credited", "debited", "bill",
    ),
    "meetings": (
        "meeting", "agenda", "discuss", "schedule", "time", "join", "invite", "calendar",
        "available", "reschedule", "call", "sync",
    ),
    "work": (
        "project", "deadline", "review", "approve", "proposal", "client", "report",
        "feedback", "deliverable", "plan", "budget", "contract", "team", "sprint",
    ),
    "personal": (
        "dinner", "weekend", "birthday", "congratulations", "family", "friend", "trip",
        "lunch", "coffee", "wedding", "party", "hope", "photos",
    ),
    "updates": (
        "verify", "code", "shipped", "delivered", "changed", "scheduled", "confirmed",
        "alert", "update", "password", "sign-in",
    ),
    "social": (
        "connected", "mentioned", "commented", "followed", "invitation", "message",
        "profile", "post", "network",
    ),
    "newsletters": (
        "introducing", "new", "launch", "feature", "announce", "offer", "discount",
        "guide", "tips", "read", "story", "issue", "edition", "save", "free",
    ),
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _tokens(text: str) -> list[str]:
    return [
        word.lower()
        for word in _WORD_RE.findall(text or "")
        if len(word) > 2 and word.lower() not in STOPWORDS
    ]


def _sender_parts(message: EmailMessage) -> tuple[str, str]:
    email = (message.sender_email or "").strip().lower()
    local = email.split("@", 1)[0] if "@" in email else email
    domain = email.rsplit("@", 1)[-1] if "@" in email else ""
    return local, domain


def _is_automated_sender(message: EmailMessage) -> bool:
    local, _ = _sender_parts(message)
    if _AUTOMATED_LOCAL_RE.match(local):
        return True
    if _AUTOMATED_LOCAL_CONTAINS_RE.search(local):
        return True
    name = (message.sender_name or "").lower()
    return bool(re.search(r"\b(?:no-?reply|do not reply|notifications?|mailer|newsletter|automated)\b", name))


def _is_social(message: EmailMessage) -> bool:
    _, domain = _sender_parts(message)
    if domain and any(domain == d or domain.endswith("." + d) for d in _SOCIAL_DOMAINS):
        return True
    return bool(_SOCIAL_TEXT_RE.search(one_line(message.subject) + " " + (message.body or "")[:1500]))


def _is_marketing_sender(message: EmailMessage) -> bool:
    local, _ = _sender_parts(message)
    if _NEWSLETTER_LOCAL_RE.search(local):
        return True
    return bool(_NEWSLETTER_NAME_RE.search(message.sender_name or ""))


def _newsletter_score(message: EmailMessage, urgent_override: bool) -> int:
    if urgent_override:
        return 0
    if _is_social(message):
        return 0
    score = 0
    if message.has_list_unsubscribe:
        score += 4
    if _is_marketing_sender(message):
        score += 2
    if _NEWSLETTER_SUBJECT_RE.search(message.subject or ""):
        score += 1
    if re.search(r"\bunsubscribe\b|\bemail preferences\b|\bview (?:this email )?in (?:your )?browser\b", message.body or "", re.I):
        score += 2
    if _is_automated_sender(message) and re.search(r"\b(?:newsletter|digest|roundup|webinar|sale|offer)\b", message.subject or "", re.I):
        score += 1
    return score


def _classify_category(
    message: EmailMessage,
    *,
    social: bool,
    newsletter: bool,
    automated: bool,
) -> str:
    haystack = " ".join(
        [message.subject or "", message.sender_name or "", (message.body or "")[:4000]]
    )
    if newsletter:
        return "newsletters"
    if social:
        return "social"
    if _FINANCE_RE.search(haystack):
        return "finance"
    if _MEETINGS_RE.search(haystack):
        return "meetings"
    if _WORK_RE.search(haystack):
        return "work"
    if automated or _UPDATES_RE.search(haystack):
        return "updates"
    return "personal"


def _is_noise_sentence(sentence: str) -> bool:
    if _NOISE_SENTENCE_RE.search(sentence):
        return True
    if is_greeting_only(sentence):
        return True
    if sentence.count("http://") + sentence.count("https://") > 3:
        return True
    return False


def _rank_sentences(
    subject: str, sentences: list[str], category: str
) -> list[tuple[float, int, str]]:
    """Score candidate sentences for extractive selection."""

    subject_tokens = set(_tokens(subject))
    candidates = [s for s in sentences if not _is_noise_sentence(s)]
    if not candidates:
        return []
    tokenised = [_tokens(s) for s in candidates]
    freq: Counter[str] = Counter()
    for tokens in tokenised:
        freq.update(set(tokens))
    cues = _CATEGORY_CUES.get(category, ())
    ranked: list[tuple[float, int, str]] = []
    for index, (sentence, tokens) in enumerate(zip(candidates, tokenised)):
        words = sentence.split()
        word_count = len(words)
        if word_count < 4 or len(sentence) < 22:
            continue
        token_set = set(tokens)
        score = 0.0
        # Earlier sentences usually carry the point of the email.
        score += 1.0 / (1.0 + 0.18 * index) if index < 7 else 0.15
        # Relevance to the subject line.
        if subject_tokens and token_set:
            overlap = len(token_set & subject_tokens) / len(subject_tokens)
            score += 1.9 * overlap
        # Salience: informative words repeated across the email.
        if token_set:
            salience = sum(freq[t] for t in token_set) / (len(token_set) * max(1, len(candidates)))
            score += 1.2 * min(1.0, salience * 2.5)
        # Cue words.
        cue_hits = sum(1 for token in token_set if token in _CUE_WORDS)
        score += 0.28 * min(3, cue_hits)
        category_hits = sum(1 for token in token_set if token in cues)
        score += 0.32 * min(3, category_hits)
        # Numbers, dates, money and percentages often matter.
        if re.search(r"\d", sentence):
            score += 0.22
        if re.search(r"[$€£₹]\s?\d|\b\d+(?:\.\d+)?%", sentence):
            score += 0.18
        # Shape preferences: medium-length, declarative sentences.
        if 7 <= word_count <= 28:
            score += 0.42
        elif word_count > 40:
            score -= 0.55
        elif word_count < 6:
            score -= 0.35
        if word_count > 55:
            score -= 0.8
        exclamations = sentence.count("!")
        if exclamations > 1:
            score -= 0.35 * exclamations
        if sentence.isupper() and len(sentence) > 25:
            score -= 0.4
        if len(sentence) > 320:
            score -= 0.5
        ranked.append((score, -index, sentence))
    ranked.sort(reverse=True)
    return ranked


def _polish(text: str) -> str:
    text = one_line(text).strip()
    text = strip_leading_greeting(text)
    text = re.sub(r"^[•*●▪◦‣·\-–—]\s*", "", text)
    if not text:
        return text
    if text[0].islower():
        text = text[0].upper() + text[1:]
    return text


def _fallback_gist(subject: str) -> str:
    subject = one_line(subject)
    if subject and subject != "(No subject)":
        return ensure_period(truncate(subject, 180))
    return "This email has no readable text preview."


def _make_gist(subject: str, sentences: list[str], category: str) -> str:
    ranked = _rank_sentences(subject, sentences, category)
    if not ranked:
        return _fallback_gist(subject)
    # Prefer the top-scoring sentence; add a second only when the first is tiny.
    best = _polish(ranked[0][2])
    if not best:
        return _fallback_gist(subject)
    if len(best.split()) <= 6 and len(ranked) > 1:
        second = _polish(ranked[1][2])
        if second and second.lower() != best.lower():
            best = ensure_period(best) + " " + second
    return ensure_period(truncate(best, 205))


# ---------------------------------------------------------------------------
# Action items and deadlines
# ---------------------------------------------------------------------------

_MONTHS = (
    "jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    "aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
_WEEKDAYS = r"mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:r(?:s(?:day)?)?)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?"
_TIME = (
    r"(?:[0-5]?\d)(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)"
    r"(?:\s*(?:ist|est|pst|cst|utc|gmt|bst))?(?:\s+(?:today|tomorrow|tonight))?"
)
_DATE_EXPR = (
    r"(?:today|tonight|tomorrow|eod|end\s+of\s+(?:the\s+)?day|"
    r"(?:the\s+)?end\s+of\s+(?:this|the|next)?\s*(?:day|week|month)|"
    r"(?:this|next)\s+(?:morning|afternoon|evening|week|weekend|" + _WEEKDAYS + r")|"
    r"(?:" + _WEEKDAYS + r")(?:,?\s+(?:by\s+)?\d{1,2}(?:st|nd|rd|th)?)?|"
    r"(?:" + _MONTHS + r")\.?\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s*\d{4})?|"
    r"\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:" + _MONTHS + r")\.?(?:,?\s*\d{4})?|"
    r"\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?|"
    r"\d{4}-\d{2}-\d{2}|"
    + _TIME
    + r")"
)
_DEADLINE_RE = re.compile(
    r"(?:\b(?:due(?:\s+date)?|by|before|on\s+or\s+before|no\s+later\s+than|not\s+later\s+than)"
    r"\s*(?:on\s+)?[:\-]?\s*|\bdeadline(?:\s+is|\s*:)?\s*)"
    r"(?P<date>" + _DATE_EXPR + r")(?![A-Za-z])",
    re.I,
)
_WITHIN_RE = re.compile(r"\b(?P<date>within\s+\d+\s+(?:hours?|days?|weeks?))\b", re.I)
_WEEKDAY_DUE_RE = re.compile(r"\b(?P<date>(?:this|next|coming|on)?\s*(?:" + _WEEKDAYS + r"))\b", re.I)


def _normalize_due(value: str) -> str:
    due = one_line(value).strip(" .,;:-")
    due = re.sub(r"^(?:the\s+)?end\s+of\s+(?:the\s+)?day$", "EOD", due, flags=re.I)
    due = re.sub(r"^eod$", "EOD", due, flags=re.I)
    if len(due) > 1 and due[0].islower():
        due = due[0].upper() + due[1:]
    return truncate(due, 36)


def extract_deadline(text: str) -> str | None:
    """Return a short, human-friendly deadline phrase such as 'Friday'."""

    if not text:
        return None
    match = _DEADLINE_RE.search(text)
    if match:
        return _normalize_due(match.group("date"))
    match = _WITHIN_RE.search(text)
    if match:
        return _normalize_due(match.group("date"))
    return None


def _clean_action_text(text: str) -> str:
    cleaned = _polish(text)
    cleaned = re.sub(r"^(?:action\s+(?:required|needed))\s*[:\-–—]\s*", "", cleaned, flags=re.I)
    return ensure_period(truncate(cleaned, 150))


def _find_action(
    subject: str, sentences: list[str], cleaned_body: str
) -> tuple[str | None, str | None]:
    """Return ``(action_text, action_sentence)`` for an email, if it has an ask."""

    haystack = subject + "\n" + cleaned_body[:6000]
    if _NO_ACTION_RE.search(haystack):
        return None, None

    candidates: list[str] = []
    for sentence in sentences:
        if _is_noise_sentence(sentence) or len(sentence) < 8:
            continue
        candidates.append(sentence)

    # Prefer a sentence that carries a concrete request; among those, favour
    # explicit "please / can you / action required" phrasing over a passing
    # mention of a deadline.
    best_sentence: str | None = None
    best_score = 0
    for index, sentence in enumerate(candidates):
        if not _ACTION_RE.search(sentence):
            continue
        score = 1
        if re.search(r"\b(?:please|kindly|action\s+(?:required|needed)|can you|could you|would you)\b", sentence, re.I):
            score += 2
        if re.search(r"\b(?:today|tomorrow|by|before|deadline|due|asap|immediately)\b", sentence, re.I):
            score += 1
        if index == 0:
            score += 1
        if score > best_score:
            best_score = score
            best_sentence = sentence

    if best_sentence is None:
        # Subject-only asks (e.g. "Action required: Renew your plan") still count.
        if _SUBJECT_ACTION_RE.search(subject) or _URGENT_ACTION_RE.search(subject):
            return _clean_action_text(subject), subject
        # Some automated notices only say "overdue" in the body.
        if _URGENT_ACTION_RE.search(cleaned_body[:2500]):
            for sentence in candidates:
                if _URGENT_ACTION_RE.search(sentence):
                    return _clean_action_text(sentence), sentence
        return None, None

    return _clean_action_text(best_sentence), best_sentence


def _detect_deadline(
    subject: str, action_sentence: str | None, cleaned_body: str, action_text: str
) -> str | None:
    # Explicit markers ("by Friday", "due 20 Dec", "within 3 days") win.
    for chunk in (action_sentence or "", subject, action_text, cleaned_body[:900]):
        due = extract_deadline(chunk)
        if due:
            return due
    # Then a plain weekday in the ask itself ("Are you free this Saturday?").
    for chunk in (action_sentence or "", subject, action_text):
        match = _WEEKDAY_DUE_RE.search(chunk)
        if match:
            return _normalize_due(re.sub(r"^on\s+", "", match.group("date"), flags=re.I))
    return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def summarize_email(
    message: EmailMessage, *, user_email: str = "", now: datetime | None = None
) -> EmailSummary:
    """Summarize one email into a structured :class:`EmailSummary`."""

    now = now or datetime.now().astimezone()
    subject = one_line(message.subject) or "(No subject)"
    cleaned_body = clean_email_body(message.body)
    sentences = split_sentences(cleaned_body)
    raw_for_urgency = subject + "\n" + (message.body or "")[:6000] + "\n" + cleaned_body
    urgent_override = bool(_URGENT_ACTION_RE.search(raw_for_urgency))

    automated = _is_automated_sender(message)
    social = _is_social(message)
    newsletter_score = _newsletter_score(message, urgent_override)
    newsletter = newsletter_score >= 2
    if newsletter:
        # Newsletters are never treated as action items.
        social = False
    category = _classify_category(
        message, social=social, newsletter=newsletter, automated=automated
    )

    needs_action = False
    action_text: str | None = None
    action_sentence: str | None = None
    due: str | None = None
    if category not in ("newsletters", "social"):
        action_text, action_sentence = _find_action(subject, sentences, cleaned_body)
        if action_text:
            needs_action = True
            due = _detect_deadline(subject, action_sentence, cleaned_body, action_text)

    # A concrete request or urgent notice upgrades a message to its real topic.
    if needs_action and category in ("updates", "personal"):
        if _FINANCE_RE.search(subject + " " + cleaned_body[:2500]):
            category = "finance"
        elif _WORK_RE.search(subject + " " + cleaned_body[:2500]) and not automated:
            category = "work"
        elif _MEETINGS_RE.search(subject + " " + cleaned_body[:2500]) and not automated:
            category = "meetings"

    if category in ("newsletters", "social"):
        priority = "low"
    elif needs_action:
        urgent = bool(_URGENT_TERMS_RE.search(subject + " " + cleaned_body[:1200])) or bool(
            action_sentence and _URGENT_TERMS_RE.search(action_sentence)
        )
        priority = "high" if (due or urgent) else "normal"
    elif automated and category == "updates":
        priority = "low"
    else:
        priority = "normal"

    gist = _make_gist(subject, sentences, category)
    received = message.received_at or now
    if received.tzinfo is None:
        received = received.replace(tzinfo=now.tzinfo)
    words = len(message.body.split()) if message.body else len(subject.split())

    return EmailSummary(
        uid=str(message.uid),
        sender_name=message.display_sender,
        sender_email=message.sender_email,
        subject=subject,
        received_at=received.isoformat(timespec="seconds"),
        category=category,
        needs_action=needs_action,
        priority=priority,
        gist=gist,
        unread=bool(message.is_unread),
        action=action_text,
        due=due,
        word_count=words,
    )


def _short_fragment(text: str, max_chars: int = 110) -> str:
    text = one_line(strip_leading_greeting(text)).rstrip(" .!")
    if len(text) > 55:
        # Drop a trailing purpose clause ("…by Friday so we can lock in spend")
        # so the TL;DR stays crisp while remaining a verbatim extract.
        clause = re.split(
            r"\s+(?:so\s+that|so\s+we\s+can|so\s+I\s+can|so\s+you\s+can|in\s+order\s+to|which\s+will)\b",
            text,
            maxsplit=1,
            flags=re.I,
        )[0].strip(" .,;:")
        if 28 <= len(clause) <= max_chars:
            return clause
    return truncate(text, max_chars)


def _build_tldr(summaries: list[EmailSummary], actions: list[ActionItem]) -> str:
    count = len(summaries)
    if count == 0:
        return "No emails have arrived today — a quiet inbox. Enjoy the pause."
    action_count = len(actions)
    if count == 1:
        opening = "One email arrived today"
    else:
        opening = f"{count} emails arrived today"
    if action_count:
        opening += f", and {action_count} {'needs' if action_count == 1 else 'need'} your attention."
    else:
        opening += ". Nothing urgent — here’s what’s worth a look."

    by_uid = {summary.uid: summary for summary in summaries}
    chosen: list[EmailSummary] = []
    for action in actions:
        summary = by_uid.get(action.email_uid)
        if summary is not None:
            chosen.append(summary)
        if len(chosen) == 2:
            break
    if not chosen:
        preferred = [s for s in summaries if s.priority != "low"]
        chosen = (preferred or summaries)[:2]

    fragments = [
        f"{summary.sender_name} — {_short_fragment(summary.gist)}" for summary in chosen
    ]
    label = "Top of the list" if action_count else "Worth a look"
    return f"{opening} {label}: {'; '.join(fragments)}."


def summarize_emails(
    messages: Iterable[EmailMessage],
    *,
    user_email: str = "",
    now: datetime | None = None,
) -> Digest:
    """Turn a day's emails into a :class:`Digest` (TL;DR, actions, summaries)."""

    now = now or datetime.now().astimezone()
    if now.tzinfo is None:
        now = now.astimezone()
    messages = list(messages)

    summaries = [
        summarize_email(message, user_email=user_email, now=now) for message in messages
    ]
    summaries.sort(
        key=lambda s: (
            PRIORITY_ORDER.get(s.priority, 9),
            -_timestamp(s.received_at),
        )
    )

    actions: list[ActionItem] = []
    for summary in summaries:
        if summary.needs_action and summary.action:
            actions.append(
                ActionItem(
                    text=summary.action,
                    sender=summary.sender_name,
                    subject=summary.subject,
                    email_uid=summary.uid,
                    due=summary.due,
                )
            )

    senders = {
        (summary.sender_email or summary.sender_name).lower() for summary in summaries
    }
    total_words = sum(summary.word_count for summary in summaries)
    reading_minutes = max(1, round(total_words / 200)) if total_words else 0
    return Digest(
        date=now.date().isoformat(),
        generated_at=now.isoformat(timespec="seconds"),
        tldr=_build_tldr(summaries, actions),
        action_items=actions,
        emails=summaries,
        senders_count=len(senders),
        reading_minutes=reading_minutes,
        total_words=total_words,
    )


def _timestamp(value: str) -> float:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except (ValueError, TypeError):
        return 0.0


def category_label(category: str) -> str:
    return CATEGORY_LABELS.get(category, category.title())


__all__ = [
    "CATEGORY_LABELS",
    "clean_email_body",
    "extract_deadline",
    "summarize_email",
    "summarize_emails",
]
