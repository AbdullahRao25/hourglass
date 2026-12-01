"""Finding field labels ("Working days:", "OT -", "Paid leave") in a line.

A line can hold one field ("Overtime : 1.5 hour") or several
("Name: Zubair Working days: 5 Paid Leaves: 0 ..."). Labels at the start of
a line may use ":", "-", "=" or no separator; labels later in a line need
":" or "=" so ordinary words in values aren't mistaken for labels.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Mapping

from .models import Field
from .numbers import NUMBER_WORDS_RE


@dataclass
class FieldHit:
    field: Field
    label: str
    value: str
    unit_hint: str | None = None


@dataclass
class LineParse:
    hits: list[FieldHit] = field(default_factory=list)
    unknown: list[tuple[str, str]] = field(default_factory=list)
    comment: str | None = None


@dataclass(frozen=True)
class _Spec:
    field: Field
    pattern: str
    weak: bool  # a short/common word that only counts as a label in safe places
    priority: int


# Optional words after a label: "Overtime hours", "Paid leave (days)", "OT in hrs".
_SUFFIX = (
    r"(?:\s+(?:hours?|hrs?|days?))?"
    r"(?:\s*\(\s*(?:in\s+)?(?:hours?|hrs?|days?|h|d)\s*\))?"
    r"(?:\s+in\s+(?:hours?|hrs?|days?))?"
    r"(?:\s+(?:this|in\s+the|for\s+the|last)\s+week)?"
)

_BUILTIN = (
    # Labels that look like leave but must never be read as paid leave.
    _Spec(
        Field.UNKNOWN,
        r"unpaid(?:\s+leaves?)?|leaves?\s+without\s+pay|lwp|sick(?:ness)?(?:\s+leaves?)?"
        r"|compassionate(?:\s+leaves?)?|bereavement(?:\s+leaves?)?|maternity(?:\s+leaves?)?"
        r"|paternity(?:\s+leaves?)?|toil|time\s+off\s+in\s+lieu",
        False,
        1,
    ),
    _Spec(Field.NAME, r"(?:employee|staff|full|team\s+member|your)\s+name|employee|staff\s+member", False, 1),
    _Spec(Field.NAME, r"name", True, 2),
    _Spec(
        Field.WORKING_DAYS,
        r"(?:total\s+|no\.?\s*of\s+|number\s+of\s+)?(?:working\s*-?\s*days?|working\s+hours"
        r"|work\s+days?|days?\s+worked|worked\s+days|days\s+(?:at\s+)?work|days\s+present|attendance)",
        False,
        1,
    ),
    _Spec(Field.WORKING_DAYS, r"wd|days", True, 2),
    _Spec(
        Field.PAID_LEAVE,
        r"(?:no\.?\s*of\s+|number\s+of\s+)?(?:paid\s*-?\s*leaves?|paid\s+holidays?|paid\s+time\s+off"
        r"|annual\s+leaves?|holiday\s+leaves?|a/l|pto|vacations?)(?:\s+(?:taken|used|availed))?",
        False,
        1,
    ),
    _Spec(Field.PAID_LEAVE, r"(?:leaves?|holidays?)(?:\s+(?:taken|used|availed))?|pl", True, 2),
    _Spec(Field.OVERTIME, r"over\s*-?\s*times?|extra\s+(?:hours?|hrs|time)|additional\s+hours?", False, 1),
    _Spec(Field.OVERTIME, r"ot|o\.t\.?", True, 2),
    _Spec(Field.TOTAL, r"grand\s+total", False, 1),
    _Spec(
        Field.TOTAL,
        r"total(?:\s+(?:days?|hours?|hrs))?(?:\s*\([^)\n]*\))?"
        r"(?:\s*(?:including|incl\.?|inc\.?|with|plus)\b[^:=\n]*?)?",
        True,
        2,
    ),
)

_STRICT_SEP = r"\s*[:=]+(?:-+(?!\s*\d))?"
_LOOSE_SEP = r"(?:\s*[:=]+(?:-+(?!\s*\d))?|\s*-+(?!\d)|(?=\s+\S)|\s*$)"
_VALUE_LIKE = re.compile(r"(?:[\d½¼¾.]|-\s*\d|(?:" + NUMBER_WORDS_RE + r"|mon|tue|wed|thu|fri|sat|sun)\b)", re.I)
_COMMENT = re.compile(
    r"^(?:note|notes|comment|comments|remark|remarks|nb|n\.b\.?|ps|p\.s\.?)\s*[:=-]\s*(?P<text>.+)$", re.I
)
_GENERIC = re.compile(r"^(?P<label>[A-Za-z][A-Za-z0-9 &/'().-]{0,40}?)\s*[:=]\s*(?P<value>\S.*)$")
_NUMBERISH = re.compile(r"\d|\b(?:" + NUMBER_WORDS_RE + r")\b", re.I)
_GLUED_WORD = re.compile(r"([A-Za-z][\w'/-]*) $")

#: Labels that are never hours data, so they are not flagged as unrecognised.
IGNORABLE_LABELS = frozenset(
    {
        "tel", "telephone", "phone", "mobile", "mob", "cell", "fax", "email", "e-mail", "mail",
        "web", "website", "www", "from", "to", "cc", "bcc", "sent", "date", "dated", "subject",
        "re", "fw", "fwd", "time", "address", "ext", "extension", "ref", "reference", "week",
        "week commencing", "w/c", "wc", "period", "month", "team", "department", "dept",
        "designation", "role", "position", "id", "employee id", "emp id", "staff id", "http", "https",
    }
)


def normalise_label(text: str) -> str:
    """The key used to store a learned label mapping."""
    return re.sub(r"\s+", " ", text.strip().lower()).strip(" :=-")


def _compile(pattern: str, strict: bool) -> re.Pattern:
    sep = _STRICT_SEP if strict else _LOOSE_SEP
    return re.compile(rf"(?<![\w/])(?P<label>(?:{pattern}){_SUFFIX})(?![\w])(?P<sep>{sep})", re.I)


@dataclass(frozen=True)
class _Compiled:
    field: Field
    weak: bool
    priority: int
    strict: re.Pattern
    loose: re.Pattern


_COMPILED = tuple(
    _Compiled(s.field, s.weak, s.priority, _compile(s.pattern, True), _compile(s.pattern, False)) for s in _BUILTIN
)
_LEARNED_CACHE: dict[tuple[tuple[str, str], ...], tuple[_Compiled, ...]] = {}


def _learned(learned: Mapping[str, Field] | None) -> tuple[_Compiled, ...]:
    if not learned:
        return ()
    key = tuple(sorted((k, Field(v).value) for k, v in learned.items()))
    if key not in _LEARNED_CACHE:
        compiled = []
        for label, fld in key:
            words = [re.escape(w) for w in label.split()]
            if not words:
                continue
            pattern = r"\s+".join(words)
            compiled.append(_Compiled(Field(fld), False, 0, _compile(pattern, True), _compile(pattern, False)))
        _LEARNED_CACHE[key] = tuple(compiled)
    return _LEARNED_CACHE[key]


@dataclass
class _Candidate:
    start: int
    label_end: int
    value_start: int
    field: Field
    label: str
    weak: bool
    priority: int


def _loose_ok(spec: _Compiled, m: re.Match, text: str) -> bool:
    sep = m["sep"]
    if re.search(r"[:=-]", sep):
        return True
    rest = text[m.end():].lstrip()
    if not rest:
        return True  # label alone on its line; the value may be on the next line
    if spec.field is Field.NAME:
        return rest[0].isalpha()
    return bool(_VALUE_LIKE.match(rest))


def _candidates(text: str, specs: tuple[_Compiled, ...]) -> list[_Candidate]:
    found: list[_Candidate] = []
    for spec in specs:
        for m in spec.strict.finditer(text):
            found.append(_Candidate(m.start("label"), m.end("label"), m.end(), spec.field, m["label"], spec.weak, spec.priority))
        m = spec.loose.match(text)
        if m and _loose_ok(spec, m, text):
            found.append(_Candidate(0, m.end("label"), m.end(), spec.field, m["label"], spec.weak, spec.priority))
    return found


def _choose(candidates: list[_Candidate]) -> list[_Candidate]:
    chosen: list[_Candidate] = []
    end = -1
    for c in sorted(candidates, key=lambda c: (c.start, -c.label_end, c.priority, -c.value_start)):
        if c.start >= end:
            chosen.append(c)
            end = c.value_start
    return chosen


def _unit_hint(fld: Field, label: str) -> str | None:
    low = label.lower()
    if fld is Field.TOTAL:
        return "h" if re.match(r"(?:grand\s+)?total\s+(?:hours?|hrs?)\b", low) else None
    if fld in (Field.OVERTIME, Field.PAID_LEAVE, Field.WORKING_DAYS):
        if re.search(r"\b(?:hours?|hrs?|h)\b", low):
            return "h"
        if fld is Field.OVERTIME and re.search(r"\bdays?\b|\bd\b", low):
            return "d"
    return None


def _clean_value(value: str) -> str:
    v = value.strip().strip(",;|").strip()
    return re.sub(r"^[-:=]+\s+(?=\S)", "", v)


def is_ignorable_label(label: str) -> bool:
    key = normalise_label(label)
    return key in IGNORABLE_LABELS or key.startswith("http")


def parse_line(line: str, learned: Mapping[str, Field] | None = None) -> LineParse:
    """Find the labelled fields in one cleaned line of text."""
    result = LineParse()
    text = line.strip()
    if not text:
        return result
    comment = _COMMENT.match(text)
    if comment:
        result.comment = comment["text"].strip()
        return result

    chosen = _choose(_candidates(text, _learned(learned) + _COMPILED))
    if not chosen:
        generic = _GENERIC.match(text)
        if generic and not is_ignorable_label(generic["label"]) and _NUMBERISH.search(generic["value"]):
            result.unknown.append((generic["label"].strip(), _clean_value(generic["value"])))
        return result

    first = chosen[0]
    if first.start > 0 and first.weak:
        glued = _GLUED_WORD.search(text[: first.start])
        if glued:
            # "Casual leave: 1" - an unknown kind of leave, not plain "leave".
            first.field = Field.UNKNOWN
            first.start = glued.start(1)
            first.label = text[first.start : first.label_end]

    for i, c in enumerate(chosen):
        end = chosen[i + 1].start if i + 1 < len(chosen) else len(text)
        value = _clean_value(text[c.value_start : end])
        if c.field is Field.UNKNOWN:
            result.unknown.append((c.label.strip(), value))
        elif c.field is not Field.IGNORE:
            result.hits.append(FieldHit(c.field, c.label.strip(), value, _unit_hint(c.field, c.label)))
    return result
