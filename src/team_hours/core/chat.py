"""Removing chat and email noise, and splitting a paste into messages.

Recognises WhatsApp (phone, desktop and exported) and Slack message prefixes,
email "From:" / "On ... wrote:" headers, forwarded-message headers,
signatures, emojis, bullets and *bold* markers.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime

_INVISIBLE = dict.fromkeys(
    map(ord, "​‌‍‎‏‪‫‬‭‮"
             "⁠⁦⁧⁨⁩﻿︎️"),
    None,
)
_SPACES = {ord(c): " " for c in "      　\t"}
_DASHES = {ord(c): "-" for c in "‐‑‒–—―−﹘﹣－"}
_QUOTES = {0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"'}


def normalise_line(line: str) -> str:
    """Remove invisible characters and normalise spaces, dashes and quotes."""
    return (
        line.translate(_INVISIBLE).translate(_SPACES).translate(_DASHES).translate(_QUOTES).rstrip()
    )


def _is_emoji(ch: str) -> bool:
    cp = ord(ch)
    if 0x1F000 <= cp <= 0x1FAFF or 0x2600 <= cp <= 0x27BF or 0x2B00 <= cp <= 0x2BFF:
        return True
    if 0xE000 <= cp <= 0xF8FF:  # private use (some phones' emoji)
        return True
    return unicodedata.category(ch) in ("So", "Cs", "Co")


def strip_emoji(text: str) -> str:
    out = "".join(" " if _is_emoji(ch) else ch for ch in text)
    return re.sub(r" {2,}", " ", out) if out != text else out


_MARKDOWN = (
    (re.compile(r"\*+"), ""),
    (re.compile(r"(?<!\w)_(?=\S)(.+?)(?<=\S)_(?!\w)"), r"\1"),
    (re.compile(r"(?<!\w)~(?=\S)(.+?)(?<=\S)~(?!\w)"), r"\1"),
    (re.compile(r"`+"), ""),
)
_BULLET = re.compile(
    r"^\s*(?:[•·▪▫◦‣⁃→>]+\s*|[-+](?=\s)\s*|\(?\d{1,2}[.)]\s+(?=[A-Za-z])|\(?[a-z]\)\s+(?=[A-Za-z]))"
)
_EDITED = re.compile(r"\s*\(edited\)\s*$", re.I)

_NOISE = re.compile(
    r"""^(?:
        sent\s+from\s+.*
      | get\s+outlook\s+for\s+.*
      | -*\s*forwarded\s+message\s*-*
      | begin\s+forwarded\s+message:?
      | -*\s*original\s+message\s*-*
      | forwarded(?:\s+many\s+times)?
      | <?\s*media\s+omitted\s*>?
      | .*\b(?:image|video|audio|sticker|document|gif|contact\s+card)\s+omitted
      | (?:this|you\s+deleted\s+this)\s+message\s+was\s+deleted
      | you\s+deleted\s+this\s+message
      | messages\s+and\s+calls\s+are\s+end-to-end\s+encrypted.*
      | (?:to|cc|bcc|subject|sent|date|importance)\s*:.*
    )$""",
    re.I | re.X,
)


def clean_content(line: str) -> str:
    """Remove emojis, markdown markers and bullets from one line of text."""
    s = strip_emoji(line)
    for pattern, repl in _MARKDOWN:
        s = pattern.sub(repl, s)
    for _ in range(3):
        stripped = _BULLET.sub("", s, count=1)
        if stripped == s:
            break
        s = stripped
    s = _EDITED.sub("", s)
    return s.strip()


def is_noise(line: str) -> bool:
    return bool(_NOISE.match(line.strip()))


# --- message headers ---------------------------------------------------------

_TIME = r"\d{1,2}[:.]\d{2}(?:[:.]\d{2})?(?:\s?[ap]\.?\s?m\.?)?"
_DATE = r"\d{1,4}[/.-]\d{1,2}[/.-]\d{2,4}"
_WA_BRACKET = re.compile(
    rf"^\[(?P<stamp>{_DATE},?\s*{_TIME}|{_TIME},?\s*{_DATE}|{_TIME})\]\s*"
    r"(?P<sender>[^:\[\]]{1,60}?)\s*:\s?(?P<text>.*)$",
    re.I,
)
_WA_DASH = re.compile(
    rf"^(?P<stamp>{_DATE},?\s*{_TIME})\s+-\s+(?P<sender>[^:]{{1,60}}?)\s*:\s?(?P<text>.*)$",
    re.I,
)
_SLACK_HEADER = re.compile(
    r"^(?P<sender>[A-Za-z][A-Za-z .'-]{0,40}?)\s+\[?(?P<stamp>\d{1,2}:\d{2}\s?[AaPp]\.?[Mm]\.?)\]?$"
)
_EMAIL_FROM = re.compile(r"^from\s*:\s*(?P<rest>.+)$", re.I)
_EMAIL_WROTE = re.compile(
    r"^on\s.+?,?\s*(?P<name>[A-Za-z][A-Za-z .'-]*?)\s*(?:<[^>]*>)?\s*wrote:?$", re.I
)


@dataclass
class Message:
    index: int
    sender: str | None = None
    timestamp: datetime | None = None
    lines: list[str] = field(default_factory=list)


def clean_sender(name: str) -> str:
    s = strip_emoji(name).strip().lstrip("~").strip()
    return re.sub(r"\s+", " ", s)


def parse_stamp(stamp: str) -> datetime | None:
    """Best-effort timestamp from a chat prefix (day-first dates)."""
    dm = re.search(r"(\d{1,4})[/.-](\d{1,2})[/.-](\d{2,4})", stamp)
    tm = re.search(r"(?<![/.\d-])(\d{1,2})[:.](\d{2})(?:[:.](\d{2}))?\s?([ap])?", stamp, re.I)
    if not dm or not tm:
        return None
    a, b, c = (int(x) for x in dm.groups())
    if a > 31:
        year, month, day = a, b, c
    else:
        day, month, year = a, b, c
        if month > 12 and day <= 12:
            day, month = month, day
    if year < 100:
        year += 2000
    hour, minute = int(tm[1]), int(tm[2])
    second = int(tm[3]) if tm[3] else 0
    if tm[4]:
        hour = hour % 12 + (12 if tm[4].lower() == "p" else 0)
    try:
        return datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None


def _email_sender(rest: str) -> str | None:
    rest = rest.strip()
    if "<" in rest:
        name = rest.split("<", 1)[0].strip(' "')
        if name:
            return name
        rest = rest.split("<", 1)[1].rstrip(">")
    if "@" in rest:
        local = rest.split("@", 1)[0]
        return re.sub(r"[._]+", " ", local).strip() or None
    if re.search(r"\d", rest):
        return None
    return rest.strip(' "') or None


def split_messages(text: str) -> list[Message]:
    """Split pasted text into messages, each with its sender if known."""
    messages: list[Message] = []
    current: Message | None = None

    def start(sender: str | None, stamp: str | None) -> Message:
        msg = Message(len(messages), clean_sender(sender) if sender else None, parse_stamp(stamp) if stamp else None)
        messages.append(msg)
        return msg

    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = normalise_line(raw)
        m = _WA_BRACKET.match(line) or _WA_DASH.match(line.strip())
        if m:
            current = start(m["sender"], m["stamp"])
            line = m["text"]
        else:
            stripped = line.strip()
            slack = _SLACK_HEADER.match(stripped)
            if slack:
                current = start(slack["sender"], None)
                continue
            frm = _EMAIL_FROM.match(stripped)
            if frm:
                sender = _email_sender(frm["rest"])
                if sender:
                    current = start(sender, None)
                    continue
            wrote = _EMAIL_WROTE.match(stripped)
            if wrote:
                current = start(wrote["name"], None)
                continue
        content = clean_content(line)
        if content and is_noise(content):
            continue
        if current is None:
            if not content:
                continue
            current = start(None, None)
        current.lines.append(content)
    return messages
