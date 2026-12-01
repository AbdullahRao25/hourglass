"""Weeks, date ranges written in submissions, months and leave years."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
MONTH_ABBR = tuple(m[:3] for m in MONTH_NAMES)
_MONTH_NUMBER = {m[:3].lower(): i + 1 for i, m in enumerate(MONTH_NAMES)}
_WEEKDAY_NUMBER = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


@dataclass(frozen=True)
class Week:
    """A reporting week of seven days starting on ``start``."""

    start: date

    @property
    def end(self) -> date:
        return self.start + timedelta(days=6)

    def days(self) -> list[date]:
        return [self.start + timedelta(days=i) for i in range(7)]

    def weekdays(self) -> list[date]:
        return [d for d in self.days() if d.weekday() < 5]

    def contains(self, d: date) -> bool:
        return self.start <= d <= self.end

    def day_for_weekday(self, weekday: int) -> date:
        return next(d for d in self.days() if d.weekday() == weekday)

    @property
    def long_label(self) -> str:
        """'23 – 29 November 2026' (used in the report heading)."""
        s, e = self.start, self.end
        if s.year != e.year:
            return f"{s.day} {MONTH_NAMES[s.month - 1]} {s.year} – {e.day} {MONTH_NAMES[e.month - 1]} {e.year}"
        if s.month != e.month:
            return f"{s.day} {MONTH_NAMES[s.month - 1]} – {e.day} {MONTH_NAMES[e.month - 1]} {e.year}"
        return f"{s.day} – {e.day} {MONTH_NAMES[e.month - 1]} {e.year}"

    @property
    def short_label(self) -> str:
        """'23–29 Nov 2026' (used in email subjects and messages)."""
        s, e = self.start, self.end
        if s.year != e.year:
            return f"{s.day} {MONTH_ABBR[s.month - 1]} {s.year}–{e.day} {MONTH_ABBR[e.month - 1]} {e.year}"
        if s.month != e.month:
            return f"{s.day} {MONTH_ABBR[s.month - 1]}–{e.day} {MONTH_ABBR[e.month - 1]} {e.year}"
        return f"{s.day}–{e.day} {MONTH_ABBR[e.month - 1]} {e.year}"

    @property
    def file_label(self) -> str:
        """'23-29_Nov_2026' (used in file names)."""
        s, e = self.start, self.end
        if s.year != e.year:
            return f"{s.day}_{MONTH_ABBR[s.month - 1]}_{s.year}-{e.day}_{MONTH_ABBR[e.month - 1]}_{e.year}"
        if s.month != e.month:
            return f"{s.day}_{MONTH_ABBR[s.month - 1]}-{e.day}_{MONTH_ABBR[e.month - 1]}_{e.year}"
        return f"{s.day}-{e.day}_{MONTH_ABBR[e.month - 1]}_{e.year}"


def week_containing(d: date, week_start: int = 0) -> Week:
    return Week(d - timedelta(days=(d.weekday() - week_start) % 7))


def last_completed_week(today: date, week_start: int = 0) -> Week:
    """The most recent week that has fully ended before today."""
    return Week(week_containing(today, week_start).start - timedelta(days=7))


def count_weekdays(dates) -> int:
    return sum(1 for d in dates if d.weekday() < 5)


def count_weekend_days(dates) -> int:
    return sum(1 for d in dates if d.weekday() >= 5)


def month_of_week(week: Week) -> tuple[int, int]:
    """(year, month) holding most of the week's Mon–Fri days."""
    counts: dict[tuple[int, int], int] = {}
    for d in week.weekdays():
        counts[(d.year, d.month)] = counts.get((d.year, d.month), 0) + 1
    return max(counts, key=lambda k: (counts[k], k))


def _safe_date(year: int, month: int, day: int) -> date:
    while True:
        try:
            return date(year, month, day)
        except ValueError:
            day -= 1


def leave_year_start(d: date, month: int = 1, day: int = 1) -> date:
    """Start of the leave year containing ``d``."""
    start = _safe_date(d.year, month, day)
    return start if start <= d else _safe_date(d.year - 1, month, day)


def leave_year_of_week(week: Week, month: int = 1, day: int = 1) -> date:
    """Start of the leave year holding most of the week's Mon–Fri days."""
    counts: dict[date, int] = {}
    for d in week.weekdays():
        key = leave_year_start(d, month, day)
        counts[key] = counts.get(key, 0) + 1
    return max(counts, key=lambda k: (counts[k], k))


def fmt_day(d: date) -> str:
    return f"{d.day} {MONTH_ABBR[d.month - 1]}"


def fmt_range(a: date, b: date) -> str:
    if a == b:
        return fmt_day(a)
    if (a.year, a.month) == (b.year, b.month):
        return f"{a.day}–{b.day} {MONTH_ABBR[b.month - 1]}"
    return f"{fmt_day(a)}–{fmt_day(b)}"


# --- dates written inside submissions ---------------------------------------

_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
_ORD = r"(?:st|nd|rd|th)?"
_SEP = r"\s*(?:-+|to|till|until|thru|through)\s*"
_WD = r"(?:mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:r(?:s(?:day)?)?)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)"

_RANGE_SLASH = re.compile(
    rf"(?<![\d/])(?P<d1>\d{{1,2}})/(?P<m1>\d{{1,2}})(?:/(?P<y1>\d{{2,4}}))?{_SEP}"
    rf"(?P<d2>\d{{1,2}})/(?P<m2>\d{{1,2}})(?:/(?P<y2>\d{{2,4}}))?(?![\d/])"
)
_RANGE_MD = re.compile(
    rf"\b(?P<m1>{_MONTH})\b\.?\s*(?P<d1>\d{{1,2}}){_ORD}{_SEP}"
    rf"(?:(?P<m2>{_MONTH})\b\.?\s*)?(?P<d2>\d{{1,2}}){_ORD}(?![\d./:])"
)
_RANGE_DM = re.compile(
    rf"(?<![\d./:])(?P<d1>\d{{1,2}}){_ORD}(?:\s*(?:of\s+)?(?P<m1>{_MONTH})\b\.?)?{_SEP}"
    rf"(?P<d2>\d{{1,2}}){_ORD}(?:\s*(?:of\s+)?(?P<m2>{_MONTH})\b\.?)?"
    rf"(?:\s*\(\s*(?P<m3>{_MONTH})\s*\))?(?![\d./:])"
)
_RANGE_WD = re.compile(rf"\b(?P<w1>{_WD})\b\.?{_SEP}(?P<w2>{_WD})\b\.?")
_SINGLE_SLASH = re.compile(r"(?<![\d/])(?P<d>\d{1,2})/(?P<m>\d{1,2})/(?P<y>\d{2,4})(?![\d/])")
_SINGLE_DM = re.compile(rf"(?<![\d./:])(?P<d>\d{{1,2}}){_ORD}\s*(?:of\s+)?(?P<m>{_MONTH})\b")
_SINGLE_MD = re.compile(rf"\b(?P<m>{_MONTH})\b\.?\s*(?P<d>\d{{1,2}}){_ORD}(?![\d./:])")
_SINGLE_WD = re.compile(rf"\b(?P<w>{_WD})\b\.?")
_ANY_MONTH = re.compile(rf"\b(?P<m>{_MONTH})\b")


@dataclass(frozen=True)
class DateMention:
    kind: str  # "range" or "single"
    start: date | None
    end: date | None
    span: tuple[int, int]
    text: str
    error: str | None = None

    def dates(self) -> list[date]:
        if self.start is None or self.end is None or self.end < self.start:
            return []
        return [self.start + timedelta(days=i) for i in range((self.end - self.start).days + 1)]

    def outside(self, week: Week) -> bool:
        return self.start is not None and not (week.contains(self.start) and week.contains(self.end))


def _month(name: str | None) -> int | None:
    return _MONTH_NUMBER[name[:3]] if name else None


def _closest(candidates: list[date], week: Week) -> date | None:
    def distance(d: date) -> int:
        if week.contains(d):
            return 0
        return min(abs((d - week.start).days), abs((d - week.end).days))

    return min(candidates, key=distance) if candidates else None


def _resolve(day: int, month: int, year: str | None, week: Week) -> date | None:
    if year:
        y = int(year)
        if y < 100:
            y += 2000
        try:
            return date(y, month, day)
        except ValueError:
            return None
    found = []
    for y in (week.start.year - 1, week.start.year, week.start.year + 1):
        try:
            found.append(date(y, month, day))
        except ValueError:
            pass
    return _closest(found, week)


def _resolve_day_only(day: int, week: Week) -> date | None:
    found = []
    for anchor in (week.start, week.end):
        for shift in (-1, 0, 1):
            m = anchor.month + shift
            y = anchor.year + (m - 1) // 12
            m = (m - 1) % 12 + 1
            try:
                found.append(date(y, m, day))
            except ValueError:
                pass
    return _closest(found, week)


def _range(text: str, span, a: date | None, b: date | None) -> DateMention:
    if a is None or b is None:
        return DateMention("range", None, None, span, text, f"'{text.strip()}' isn't a real date range")
    if b < a:
        return DateMention("range", a, b, span, text, f"'{text.strip()}' ends before it starts")
    return DateMention("range", a, b, span, text)


def find_dates(
    text: str,
    week: Week,
    *,
    day_only_ranges: bool = True,
    weekday_names: bool = True,
) -> list[DateMention]:
    """Find dates and date ranges in a value, resolved against the selected week.

    ``text`` should be lower-case with dashes normalised to "-".
    """
    mentions: list[DateMention] = []
    taken: list[tuple[int, int]] = []

    def free(m: re.Match) -> bool:
        return not any(a < m.end() and m.start() < b for a, b in taken)

    def keep(mention: DateMention) -> None:
        mentions.append(mention)
        taken.append(mention.span)

    for m in _RANGE_SLASH.finditer(text):
        if free(m):
            a = _resolve(int(m["d1"]), int(m["m1"]), m["y1"], week) if 1 <= int(m["m1"]) <= 12 else None
            b = _resolve(int(m["d2"]), int(m["m2"]), m["y2"] or m["y1"], week) if 1 <= int(m["m2"]) <= 12 else None
            keep(_range(m.group(0), m.span(), a, b))

    for m in _RANGE_MD.finditer(text):
        if free(m):
            m1 = _month(m["m1"])
            m2 = _month(m["m2"]) or (m1 if int(m["d2"]) >= int(m["d1"]) else m1 % 12 + 1)
            keep(_range(m.group(0), m.span(), _resolve(int(m["d1"]), m1, None, week), _resolve(int(m["d2"]), m2, None, week)))

    for m in _RANGE_DM.finditer(text):
        if not free(m):
            continue
        d1, d2 = int(m["d1"]), int(m["d2"])
        m2 = _month(m["m2"]) or _month(m["m3"])
        m1 = _month(m["m1"])
        if m1 is None and m2 is None:
            if not day_only_ranges:
                continue
            outer = _ANY_MONTH.search(text[m.end():]) or _ANY_MONTH.search(text[: m.start()])
            if outer:
                m1 = m2 = _month(outer["m"])
            else:
                keep(_range(m.group(0), m.span(), _resolve_day_only(d1, week), _resolve_day_only(d2, week)))
                continue
        if m2 is None:
            m2 = m1
        if m1 is None:
            m1 = m2 if d1 <= d2 else (m2 - 2) % 12 + 1
        keep(_range(m.group(0), m.span(), _resolve(d1, m1, None, week), _resolve(d2, m2, None, week)))

    if weekday_names:
        for m in _RANGE_WD.finditer(text):
            if free(m):
                a = week.day_for_weekday(_WEEKDAY_NUMBER[m["w1"][:3]])
                b = week.day_for_weekday(_WEEKDAY_NUMBER[m["w2"][:3]])
                keep(_range(m.group(0), m.span(), a, b))

    for m in _SINGLE_SLASH.finditer(text):
        if free(m):
            d = _resolve(int(m["d"]), int(m["m"]), m["y"], week) if 1 <= int(m["m"]) <= 12 else None
            keep(DateMention("single", d, d, m.span(), m.group(0), None if d else f"'{m.group(0)}' isn't a real date"))

    for pattern in (_SINGLE_DM, _SINGLE_MD):
        for m in pattern.finditer(text):
            if free(m):
                d = _resolve(int(m["d"]), _month(m["m"]), None, week)
                keep(DateMention("single", d, d, m.span(), m.group(0), None if d else f"'{m.group(0)}' isn't a real date"))

    if weekday_names:
        for m in _SINGLE_WD.finditer(text):
            if free(m):
                d = week.day_for_weekday(_WEEKDAY_NUMBER[m["w"][:3]])
                keep(DateMention("single", d, d, m.span(), m.group(0)))

    mentions.sort(key=lambda x: x.span[0])
    return mentions


def blank_out(text: str, mentions: list[DateMention]) -> str:
    """Replace the mentioned dates with spaces, keeping positions."""
    chars = list(text)
    for mention in mentions:
        a, b = mention.span
        chars[a:b] = " " * (b - a)
    return "".join(chars)
