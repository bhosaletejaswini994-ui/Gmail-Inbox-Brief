"""Text helpers: HTML stripping, email cleanup, sentence splitting, validation."""

from __future__ import annotations

import re
from html.parser import HTMLParser

# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

_EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)


def normalize_email(value: str) -> str:
    return (value or "").strip().lower()


def is_valid_email(value: str) -> bool:
    email = normalize_email(value)
    if not email or len(email) > 254 or ".." in email.split("@", 1)[0]:
        return False
    return bool(_EMAIL_RE.match(email))


def normalize_app_password(value: str) -> str:
    """Google shows App Passwords as 'abcd efgh ijkl mnop'; strip whitespace."""

    return re.sub(r"\s+", "", value or "")


# ---------------------------------------------------------------------------
# Basic text helpers
# ---------------------------------------------------------------------------

_WS_RE = re.compile(r"[ \t\f\v]+")
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff]")

_CLOSINGS = {
    "thanks",
    "thank you",
    "thanks!",
    "thank you!",
    "regards",
    "best",
    "best regards",
    "warm regards",
    "kind regards",
    "cheers",
    "sincerely",
    "sent from my iphone",
    "sent from my ipad",
    "sent from my android",
    "sent from mail for windows",
    "get outlook for ios",
}


def one_line(text: str) -> str:
    return _WS_RE.sub(" ", (text or "").replace("\n", " ").replace("\r", " ")).strip()


def truncate(text: str, max_chars: int, ellipsis: str = "…") -> str:
    """Trim to a word boundary and add an ellipsis when shortened."""

    text = one_line(text)
    if max_chars <= 0:
        return ""
    if len(text) <= max_chars:
        return text
    budget = max(1, max_chars - len(ellipsis))
    cut = text[:budget]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    cut = cut.rstrip(" .,;:!?-–—")
    if not cut:
        cut = text[:budget]
    return cut + ellipsis


def initials(name: str, fallback: str = "?") -> str:
    words = re.findall(r"[A-Za-z0-9À-ÿ]+", name or "")
    if not words:
        return fallback
    if len(words) == 1:
        return words[0][:2].upper() if len(words[0]) > 1 else words[0].upper()
    return (words[0][0] + words[-1][0]).upper()


# ---------------------------------------------------------------------------
# HTML → text
# ---------------------------------------------------------------------------


class _HTMLTextExtractor(HTMLParser):
    _SKIP = {"script", "style", "head", "title", "noscript", "svg", "template"}
    _BLOCKS = {
        "p",
        "div",
        "section",
        "article",
        "header",
        "footer",
        "main",
        "aside",
        "blockquote",
        "table",
        "tr",
        "ul",
        "ol",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "pre",
        "hr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in self._SKIP:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag == "br":
            self.parts.append("\n")
        elif tag == "li":
            self.parts.append("\n• ")
        elif tag in ("td", "th"):
            self.parts.append(" ")
        elif tag in self._BLOCKS:
            self.parts.append("\n")

    def handle_startendtag(self, tag: str, attrs) -> None:
        if not self._skip_depth and tag.lower() in ("br", "hr"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self._SKIP:
            if self._skip_depth:
                self._skip_depth -= 1
            return
        if not self._skip_depth and tag in self._BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth and data:
            self.parts.append(data)


def strip_html(html: str) -> str:
    """Convert HTML email bodies into tidy plain text without scripts/styles."""

    if not html:
        return ""
    parser = _HTMLTextExtractor()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # malformed markup should never break summarization
        return one_line(re.sub(r"<[^>]+>", " ", html))
    raw = "".join(parser.parts).replace("\xa0", " ")
    return tidy_lines(raw)


def tidy_lines(raw: str) -> str:
    """Normalise spaces per line and collapse runs of blank lines."""

    out: list[str] = []
    blank = False
    for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        cleaned = _WS_RE.sub(" ", line).strip()
        if not cleaned or cleaned in {"•", "-", "*"}:
            if out and not blank:
                out.append("")
                blank = True
            continue
        out.append(cleaned)
        blank = False
    while out and not out[-1]:
        out.pop()
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Email cleanup
# ---------------------------------------------------------------------------

_QUOTE_START_PATTERNS = [
    re.compile(r"^on\s.{4,300}\bwrote:\s*$", re.I),
    re.compile(r"^-{2,}\s*original message\s*-{2,}\s*$", re.I),
    re.compile(r"^-{2,}\s*forwarded message\s*-{2,}\s*$", re.I),
    re.compile(r"^_{5,}\s*$"),
    re.compile(r"^from:\s.+@.+\s*$", re.I),
]

_BOILERPLATE_LINE_PATTERNS = [
    re.compile(r"\bunsubscribe\b", re.I),
    re.compile(r"\b(?:manage|update|change)\s+(?:your\s+)?(?:email\s+)?(?:preferences|subscription settings)\b", re.I),
    re.compile(r"\bview\s+(?:this\s+email|it)\s+in\s+(?:your\s+)?browser\b", re.I),
    re.compile(r"\b(?:having|can'?t see|trouble)\s+(?:trouble\s+)?(?:viewing|reading)\s+this\s+email\b", re.I),
    re.compile(r"\bthis\s+(?:email|message)\s+was\s+sent\s+to\b", re.I),
    re.compile(r"\byou\s+(?:are|were)\s+receiving\s+this\s+(?:(?:email|message)\s+)?because\b", re.I),
    re.compile(r"\bwhy\s+(?:did|are)\s+you\s+receiv(?:e|ing)\s+this\b", re.I),
    re.compile(r"\badd\s+us\s+to\s+your\s+address\s+book\b", re.I),
    re.compile(r"\bfollow\s+us\s+on\b", re.I),
    re.compile(r"\bconnect\s+with\s+us\b", re.I),
    re.compile(r"\bno\s+longer\s+wish\s+to\s+receive\b", re.I),
    re.compile(r"\b(?:all\s+)?rights\s+reserved\b", re.I),
    re.compile(r"^\s*(?:copyright|©)\s*(?:©\s*)?\d{4}\b", re.I),
    re.compile(r"\b(?:privacy\s+policy|terms\s+(?:of\s+(?:service|use)|(?:and|&)\s+conditions))\b", re.I),
    re.compile(r"\b(?:sent\s+from\s+my|get\s+outlook\s+for)\b", re.I),
    re.compile(r"^\s*confidentiality\s+notice\s*:?", re.I),
]


def _is_boilerplate_line(line: str) -> bool:
    if len(line) > 600:
        return False
    return any(pattern.search(line) for pattern in _BOILERPLATE_LINE_PATTERNS)


def clean_email_body(body: str, max_chars: int = 40_000) -> str:
    """Strip quoted replies, signatures and bulk-mail footers from a body."""

    if not body:
        return ""
    raw = body[:max_chars].replace("\r\n", "\n").replace("\r", "\n")
    raw = raw.replace("\xa0", " ").replace("\u034f", "")
    raw = _ZERO_WIDTH_RE.sub("", raw)
    lines = raw.split("\n")

    # Cut quoted history.
    kept: list[str] = []
    for index, line in enumerate(lines):
        stripped = line.strip()
        if any(pattern.match(stripped) for pattern in _QUOTE_START_PATTERNS):
            # "From: ..." only counts as a quote header if "Sent:"/"Date:" follows.
            if stripped.lower().startswith("from:") and index < len(lines) - 1:
                lookahead = " ".join(part.strip() for part in lines[index + 1 : index + 4])
                if not re.match(r"^(?:sent|date|to|subject):", lookahead, re.I):
                    kept.append(line)
                    continue
            break
        if stripped.startswith(">"):
            continue
        if stripped in ("--", "-- ") and any(part.strip() for part in kept):
            break
        kept.append(line)

    # Drop boilerplate lines, keeping paragraph breaks.
    filtered: list[str] = []
    for line in kept:
        stripped = _WS_RE.sub(" ", line).strip()
        if not stripped:
            filtered.append("")
            continue
        if _is_boilerplate_line(stripped):
            continue
        filtered.append(stripped)

    cleaned = tidy_lines("\n".join(filtered))
    if cleaned:
        return cleaned

    # If everything was classified as boilerplate, fall back to trimmed raw text.
    fallback = tidy_lines("\n".join(line for line in lines if not line.strip().startswith(">")))
    return fallback[:max_chars]


# ---------------------------------------------------------------------------
# Sentence splitting
# ---------------------------------------------------------------------------

_ABBREV_RE = re.compile(
    r"\b(e\.g|i\.e|a\.m|p\.m|etc|vs|mr|mrs|ms|dr|prof|sr|jr|inc|ltd|pvt|co|no|rs|st|ave|fig|approx|dept|est)\.",
    re.I,
)
_INITIAL_RE = re.compile(r"\b([A-Z])\.(?=\s*[A-Z])")
_BULLET_RE = re.compile(r"^\s*(?:[•*●▪◦‣·\-–—]|\d{1,2}[.)])\s+")


def split_sentences(text: str) -> list[str]:
    """Split cleaned email text into readable sentence-like units."""

    if not text:
        return []
    sentences: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line = _BULLET_RE.sub("", line)
        if not line:
            continue
        protected = _ABBREV_RE.sub(lambda m: m.group(1) + "<dot>", line)
        protected = _INITIAL_RE.sub(lambda m: m.group(1) + "<dot>", protected)
        pieces = re.split(r"(?<=[.!?])\s+", protected)
        for piece in pieces:
            sentence = piece.replace("<dot>", ".").strip()
            sentence = _WS_RE.sub(" ", sentence)
            if sentence and sentence.lower().strip(" ,!.;") not in _CLOSINGS:
                sentences.append(sentence)
    return sentences


_NAME_WORDS = r"(?-i:[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*)?)"
_GREETING_ONLY_RE = re.compile(
    r"^(?:hi|hello|hey|dear|good\s+(?:morning|afternoon|evening)|greetings)"
    r"(?:\s+(?:team|all|there|everyone|folks|" + _NAME_WORDS + r"))?"
    r"\s*(?:[,!.:;](?:\s*(?:and\s+)?hope\s+(?:you(?:'re| are)\s+well|all\s+is\s+well|"
    r"this\s+(?:email\s+)?finds\s+you\s+well))?)?[.!]?\s*$",
    re.I,
)
_GREETING_PREFIX_RE = re.compile(
    r"^(?:hi|hello|hey|dear)\s+(?:team|all|there|[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*)?)[,\s:!-]+",
    re.I,
)
_CLOSING_ONLY_RE = re.compile(
    r"^(?:thanks|thank\s+you|many\s+thanks|regards|best|best\s+regards|warm\s+regards|"
    r"kind\s+regards|cheers|sincerely|talk\s+soon|have\s+a\s+(?:great|good|nice)\s+(?:day|week|weekend))"
    r"[\s!,.&-]{0,25}$",
    re.I,
)


def is_greeting_only(sentence: str) -> bool:
    text = sentence.strip()
    if not text or len(text) > 60:
        return False
    return bool(_GREETING_ONLY_RE.match(text) or _CLOSING_ONLY_RE.match(text))


def strip_leading_greeting(sentence: str) -> str:
    """Turn 'Hi Priya, Please review…' into 'Please review…' when possible."""

    text = sentence.strip()
    match = _GREETING_PREFIX_RE.match(text)
    if match and len(text) - match.end() >= 12:
        return text[match.end() :].lstrip()
    return text


def ensure_period(text: str) -> str:
    text = text.rstrip()
    if not text:
        return text
    if text[-1] in ".!?…":
        return text
    return text + "."
