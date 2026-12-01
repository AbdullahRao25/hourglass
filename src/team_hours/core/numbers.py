"""Reading numbers and amounts written in many different ways.

Handles "1.5", "1,5", "1/2", "1 1/2", "½", words ("one and a half",
"half day"), nil words ("nil", "none", "N/A", "-") and units ("7.5 hrs",
"2.5 days", "1h30m", "1:30", "90 mins").
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

ZERO = Decimal(0)
HALF = Decimal("0.5")
SIXTY = Decimal(60)

_SMALL = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_WORD_NUMBER = re.compile(
    r"\b(?:(?P<tens>" + "|".join(_TENS) + r")(?:[\s-]+(?P<ones>one|two|three|four|five|six|seven|eight|nine))?"
    r"|(?P<small>" + "|".join(sorted(_SMALL, key=len, reverse=True)) + r"))\b"
)
_UNIT_WORDS = r"(?:hours?|hrs?|days?|minutes?|mins?)"
_UNIT_AHEAD = rf"(?=\s*{_UNIT_WORDS}\b)"

NIL_WORDS = frozenset(
    {"nil", "nill", "none", "n/a", "na", "n.a", "no", "nothing", "null", "zero",
     "nope", "not applicable", "x", "-", "--", "---"}
)

# A value "looks like a number" (used to tell labels from ordinary chat text).
NUMBER_WORDS_RE = (
    r"zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"half|nil|nill|none|n/?a"
)


def plain(value: Decimal) -> str:
    """A Decimal as plain text without exponent or trailing zeros: 1.50 -> "1.5"."""
    if value == value.to_integral_value():
        return str(int(value))
    return format(value.normalize(), "f")


def _plus(number: str, extra: str) -> str:
    return plain(Decimal(number) + Decimal(extra))


def _word_to_digits(m: re.Match) -> str:
    if m["small"]:
        return str(_SMALL[m["small"]])
    return str(_TENS[m["tens"]] + (_SMALL[m["ones"]] if m["ones"] else 0))


def normalise_words(text: str) -> str:
    """Lower-case the text and turn number words and fractions into digits."""
    s = text.lower().replace("⁄", "/")
    s = re.sub(r"(\d)\s*([½¼¾])", r"\1 \2", s)
    s = s.replace("½", "1/2").replace("¼", "1/4").replace("¾", "3/4")
    s = _WORD_NUMBER.sub(_word_to_digits, s)
    # "half a day", "half an hour", "quarter of an hour", "3 quarters of an hour"
    s = re.sub(rf"\bhalf\s+(?:of\s+)?an?\s+{_UNIT_AHEAD}", "0.5 ", s)
    s = re.sub(rf"\b(?:a\s+)?quarter\s+(?:of\s+)?an?\s+{_UNIT_AHEAD}", "0.25 ", s)
    s = re.sub(
        rf"\b(\d+)\s+quarters\s+(?:of\s+)?an?\s+{_UNIT_AHEAD}",
        lambda m: plain(Decimal(m[1]) / 4) + " ",
        s,
    )
    # "a day", "an hour"
    s = re.sub(rf"\ban?\s+{_UNIT_AHEAD}", "1 ", s)
    # "1 hour and a half"
    s = re.sub(
        rf"(\d+(?:\.\d+)?)\s*({_UNIT_WORDS})\s+and\s+a\s+half\b",
        lambda m: f"{_plus(m[1], '0.5')} {m[2]}",
        s,
    )
    # "1 and a half", "2 and a quarter", "2 and 3 quarters", "1 and 1/2"
    s = re.sub(r"(\d+(?:\.\d+)?)\s*(?:and|&)\s*(?:a\s+)?half\b", lambda m: _plus(m[1], "0.5"), s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*(?:and|&)\s*(?:a\s+)?quarter\b", lambda m: _plus(m[1], "0.25"), s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*(?:and|&)\s*3\s+quarters\b", lambda m: _plus(m[1], "0.75"), s)
    s = re.sub(r"(\d+)\s*(?:and|&)\s*(\d/[2348])\b", r"\1 \2", s)
    s = re.sub(r"\b3\s+quarters\b", "0.75", s)
    s = re.sub(r"\b(?:an?\s+)?quarter\b", "0.25", s)
    s = re.sub(r"\b(?:an?\s+)?half\b", "0.5", s)
    return s


def is_nil(text: str) -> bool:
    """True for "nil", "none", "N/A", "-" and similar (with or without a unit)."""
    t = re.sub(rf"\b{_UNIT_WORDS}\b", " ", text.lower())
    t = re.sub(r"\s+", " ", t).strip(" .!,;:()")
    if t in NIL_WORDS:
        return True
    return t.replace(".", "").replace(" ", "") in {"na", "n/a", "nil", "none"}


@dataclass(frozen=True)
class Quantity:
    value: Decimal
    unit: str | None  # "h", "d", "min" or None
    start: int
    end: int
    number_text: str
    hhmm: bool = False


_UNIT_MAP = {
    "hours": "h", "hour": "h", "hrs": "h", "hr": "h", "h": "h",
    "days": "d", "day": "d", "d": "d",
    "minutes": "min", "minute": "min", "mins": "min", "min": "min", "m": "min",
}
_UNIT = r"(?P<unit>hours?|hrs?|hr|h|days?|d|minutes?|mins?|min|m)(?![a-z])"
_NUMBER = (
    r"(?P<neg>-)?(?:(?P<whole>\d+)\s+(?P<fn>\d)/(?P<fd>[2348])"
    r"|(?P<fn2>\d)/(?P<fd2>[2348])"
    r"|(?P<dec>\d+(?:[.,]\d+)?|[.,]\d+))"
)
_QUANTITY = re.compile(r"(?<![\d.,/])" + _NUMBER + r"(?![\d/])(?:\s*" + _UNIT + r")?")
_HHMM = re.compile(
    r"(?<![\w.:])(?P<neg>-)?(?P<hh>\d{1,2}):(?P<mm>[0-5]\d)(?![\d:])"
    r"(?:\s*(?P<unit>hours?|hrs?|hr|h)(?![a-z]))?"
)


def _number_value(m: re.Match) -> tuple[Decimal, str]:
    if m["whole"]:
        value = Decimal(m["whole"]) + Decimal(m["fn"]) / Decimal(m["fd"])
        text = f"{m['whole']} {m['fn']}/{m['fd']}"
    elif m["fn2"]:
        value = Decimal(m["fn2"]) / Decimal(m["fd2"])
        text = f"{m['fn2']}/{m['fd2']}"
    else:
        text = m["dec"]
        t = text.replace(",", "") if re.fullmatch(r"\d{1,3}(?:,\d{3})+", text) else text.replace(",", ".")
        if t.startswith("."):
            t = "0" + t
        value = Decimal(t)
    if m["neg"]:
        value = -value
        text = "-" + text
    return value, text


def extract_quantities(text: str) -> list[Quantity]:
    """All numbers in already-normalised text, with their units if given."""
    found: list[Quantity] = []
    for m in _HHMM.finditer(text):
        value = Decimal(int(m["hh"])) + Decimal(int(m["mm"])) / SIXTY
        if m["neg"]:
            value = -value
        found.append(Quantity(value, "h", m.start(), m.end(), m.group(0).strip(), hhmm=True))
    taken = [(q.start, q.end) for q in found]
    for m in _QUANTITY.finditer(text):
        if any(a < m.end() and m.start() < b for a, b in taken):
            continue
        value, number_text = _number_value(m)
        unit = _UNIT_MAP[m["unit"]] if m["unit"] else None
        found.append(Quantity(value, unit, m.start(), m.end(), number_text))
    found.sort(key=lambda q: q.start)
    return found


def to_hours(value: Decimal, unit: str, hours_per_day: Decimal) -> Decimal:
    if unit == "d":
        return value * hours_per_day
    if unit == "min":
        return value / SIXTY
    return value


def convert(value: Decimal, unit: str, target: str, hours_per_day: Decimal) -> Decimal:
    """Convert an amount to hours ("h") or days ("d")."""
    if unit == target:
        return value
    hours = to_hours(value, unit, hours_per_day)
    return hours if target == "h" else hours / hours_per_day


def hours_minutes(number_text: str) -> tuple[int, int, Decimal] | None:
    """Read "11.3" / "11.30" as 11 h 30 m (reading b). None if it can't be."""
    m = re.fullmatch(r"(\d+)[.,](\d{1,2})", number_text.strip())
    if not m:
        return None
    minutes = int(m[2]) * (10 if len(m[2]) == 1 else 1)
    if minutes >= 60:
        return None
    hours = int(m[1])
    return hours, minutes, Decimal(hours) + Decimal(minutes) / SIXTY


def days_hours_shorthand(number_text: str, hours_per_day: Decimal) -> tuple[int, Decimal] | None:
    """Read "5.18" as 5 days 1.8 hrs. None if the hours part isn't below a day."""
    m = re.fullmatch(r"(\d+)[.,](\d+)", number_text.strip())
    if not m:
        return None
    digits = m[2]
    hours = Decimal(digits[0] + ("." + digits[1:] if len(digits) > 1 else ""))
    if hours >= hours_per_day:
        return None
    return int(m[1]), hours


@dataclass
class Amount:
    """An amount read from a value, converted to the unit the caller wanted."""

    value: Decimal
    units: frozenset[str] = frozenset()  # units as written ("h", "d", "min")
    assumed_unit: bool = False  # at least one number had no unit
    ways: list[Decimal] = field(default_factory=list)  # >1 when written two ways
    joined: str | None = None  # "plus" / "loose" when separate parts were added
    quantities: list[Quantity] = field(default_factory=list)
    single_number_text: str | None = None  # a single plain number, e.g. "11.3"
    nil: bool = False
    extra_numbers: bool = False  # first_only mode ignored some numbers


def _connector(text: str) -> str:
    c = text.strip().lower()
    if c in ("", ",", "and", "&", ", and"):
        return "compound"
    if re.search(r"\+|\bplus\b|\band\b|&", c):
        return "plus"
    if re.search(r"/|\bor\b|=|\(\s*$|\bi\.?\s?e\.?|~|\bequals?\b|\bwhich\s+is\b|\bthat'?s\b|\bmeans\b", c):
        return "alt"
    return "loose"


def read_amount(
    text: str,
    *,
    target: str,
    default_unit: str,
    hours_per_day: Decimal,
    first_only: bool = False,
) -> tuple[Amount | None, str | None]:
    """Read an amount from a value.

    Returns (amount, None) on success, (None, None) when there is no number at
    all, and (None, problem) when the value contradicts itself.
    """
    s = normalise_words(text)
    if is_nil(text) or is_nil(s):
        return Amount(ZERO, nil=True), None
    qs = extract_quantities(s)
    if not qs:
        return None, None

    if first_only:
        q = qs[0]
        unit = q.unit or default_unit
        value = convert(q.value, unit, target, hours_per_day)
        extra = any(
            convert(x.value, x.unit or default_unit, target, hours_per_day) != value for x in qs[1:]
        )
        return (
            Amount(
                value,
                units=frozenset({q.unit} if q.unit else ()),
                assumed_unit=q.unit is None,
                ways=[value],
                quantities=[q],
                single_number_text=q.number_text if not q.hhmm else None,
                extra_numbers=extra,
            ),
            None,
        )

    groups: list[list[Quantity]] = [[qs[0]]]
    joins: list[str] = []
    for prev, cur in zip(qs, qs[1:]):
        kind = _connector(s[prev.end : cur.start])
        if kind == "alt":
            groups.append([cur])
        else:
            groups[-1].append(cur)
            joins.append(kind)

    assumed = False
    ways: list[Decimal] = []
    for group in groups:
        total = ZERO
        prev_unit: str | None = None
        for q in group:
            unit = q.unit
            if unit is None:
                if prev_unit == "d":
                    unit = "h"
                elif prev_unit == "h" and len(group) > 1:
                    unit = "min"
                else:
                    unit = default_unit
                    assumed = True
            total += convert(q.value, unit, target, hours_per_day)
            prev_unit = unit
        ways.append(total)

    if len(ways) > 1:
        tolerance = Decimal("0.05") if target == "h" else Decimal("0.05") / hours_per_day
        if any(abs(w - ways[0]) > tolerance for w in ways[1:]):
            return None, "was given two ways that don't agree"

    joined = "loose" if "loose" in joins else ("plus" if "plus" in joins else None)
    single = qs[0].number_text if len(qs) == 1 and not qs[0].hhmm else None
    return (
        Amount(
            ways[0],
            units=frozenset(q.unit for q in qs if q.unit),
            assumed_unit=assumed,
            ways=ways,
            joined=joined,
            quantities=qs,
            single_number_text=single,
        ),
        None,
    )
