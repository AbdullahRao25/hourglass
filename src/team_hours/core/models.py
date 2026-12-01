"""Plain data types shared by the parser, the calculations and the reports.

Nothing in ``team_hours.core`` imports Qt or Windows code, so all of it can be
tested directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dc_field
from datetime import datetime
from decimal import Decimal
from enum import Enum

DEFAULT_TEAM = (
    "Muhammad Awwab Riaz",
    "Moaiz",
    "Danish Ali",
    "Salman",
    "Zubair",
    "Abdullah",
)


class Field(str, Enum):
    NAME = "name"
    WORKING_DAYS = "working_days"
    PAID_LEAVE = "paid_leave"
    OVERTIME = "overtime"
    TOTAL = "total"
    UNKNOWN = "unknown"  # a label the app doesn't understand (yet)
    IGNORE = "ignore"  # a label the user chose to skip

    @property
    def label(self) -> str:
        return _FIELD_LABELS[self]


_FIELD_LABELS = {
    Field.NAME: "Name",
    Field.WORKING_DAYS: "Working days",
    Field.PAID_LEAVE: "Paid leave",
    Field.OVERTIME: "Overtime",
    Field.TOTAL: "Total",
    Field.UNKNOWN: "Unrecognised",
    Field.IGNORE: "Ignore",
}

#: Fields an unrecognised label can be mapped to in Settings.
MAPPABLE_FIELDS = (
    Field.NAME,
    Field.WORKING_DAYS,
    Field.PAID_LEAVE,
    Field.OVERTIME,
    Field.TOTAL,
    Field.IGNORE,
)

#: Row attributes holding the three figures, with their display names.
VALUE_FIELDS = {
    "working_days": "Working days",
    "paid_leave": "Paid leave",
    "overtime_hours": "Overtime",
}


class Level(str, Enum):
    INFO = "info"  # shown on screen only
    AMBER = "amber"  # an interpretation; goes into the report notes
    RED = "red"  # must be resolved before a report can be generated


class NoteState(str, Enum):
    OPEN = "open"
    ACCEPTED = "accepted"
    RESOLVED = "resolved"
    UNDONE = "undone"
    SUPERSEDED = "superseded"


class Status(str, Enum):
    OK = "OK"
    INTERPRETED = "Interpreted"
    ATTENTION = "Needs attention"

    @property
    def colour(self) -> str:
        return {"OK": "green", "Interpreted": "amber", "Needs attention": "red"}[self.value]


@dataclass(frozen=True)
class Rules:
    hours_per_day: Decimal = Decimal("7.5")
    days_per_week: int = 5
    week_start: int = 0  # 0 = Monday ... 6 = Sunday
    tolerance_hours: Decimal = Decimal("0.05")
    overtime_warning_hours: Decimal = Decimal("20")

    @property
    def hours_per_week(self) -> Decimal:
        return self.hours_per_day * self.days_per_week


@dataclass
class Member:
    name: str
    aliases: tuple[str, ...] = ()
    active: bool = True


@dataclass
class Note:
    """One thing the app noticed, assumed or needs help with on a row."""

    level: Level
    code: str
    text: str
    field: str | None = None
    undo: dict[str, object] | None = None  # attribute values to restore on Undo
    action: dict[str, object] | None = None  # suggested values (one click to apply)
    options: list[str] = dc_field(default_factory=list)
    state: NoteState = NoteState.OPEN
    resolution: str | None = None

    @property
    def live(self) -> bool:
        return self.state not in (NoteState.UNDONE, NoteState.SUPERSEDED)

    @property
    def blocking(self) -> bool:
        return self.level is Level.RED and self.state is NoteState.OPEN

    @property
    def for_report(self) -> bool:
        if not self.live:
            return False
        if self.level is Level.AMBER:
            return True
        return self.level is Level.RED and self.state is NoteState.RESOLVED

    @property
    def report_text(self) -> str:
        return f"{self.text} {self.resolution}" if self.resolution else self.text


@dataclass(frozen=True)
class TotalCandidate:
    """One way of reading the person's own total, in hours."""

    hours: Decimal
    kind: str  # explicit | decimal_days | shorthand | hours | bare_hours
    description: str


@dataclass(frozen=True)
class SubmittedTotal:
    text: str
    primary: tuple[TotalCandidate, ...]  # tried during normal parsing
    alternative: TotalCandidate | None = None  # reading (d), days.hours shorthand


@dataclass(frozen=True)
class Reading:
    """An alternative reading of a submission that makes it add up."""

    code: str
    values: dict[str, Decimal]
    use_alternative_total: bool
    text: str


@dataclass
class ReviewRow:
    """One person's submission as it appears in the review table."""

    position: int
    raw_text: str = ""
    name_text: str | None = None
    sender: str | None = None
    timestamp: datetime | None = None
    member: str | None = None
    working_days: Decimal | None = None
    paid_leave: Decimal | None = None
    overtime_hours: Decimal | None = None
    submitted_total: SubmittedTotal | None = None
    overtime_text: str | None = None
    overtime_number_text: str | None = None
    overtime_unit: str | None = None
    notes: list[Note] = dc_field(default_factory=list)
    unknown_labels: list[tuple[str, str]] = dc_field(default_factory=list)
    readings: list[Reading] = dc_field(default_factory=list)
    use_calculated: bool = False
    use_alternative_total: bool = False
    superseded: bool = False
    manual: bool = False

    @property
    def display_name(self) -> str:
        return self.member or self.name_text or self.sender or "(no name)"

    @property
    def complete(self) -> bool:
        return None not in (self.working_days, self.paid_leave, self.overtime_hours)

    @property
    def status(self) -> Status:
        live = [n for n in self.notes if n.live]
        if any(n.blocking for n in live):
            return Status.ATTENTION
        if any(n.level in (Level.AMBER, Level.RED) for n in live):
            return Status.INTERPRETED
        return Status.OK

    def note(self, code: str) -> Note | None:
        for n in self.notes:
            if n.code == code and n.live:
                return n
        return None

    def add(self, level: Level, code: str, text: str, **kwargs) -> Note:
        n = Note(level, code, text, **kwargs)
        self.notes.append(n)
        return n

    def report_notes(self) -> list[str]:
        return [n.report_text for n in self.notes if n.for_report]


@dataclass
class ReadResult:
    rows: list[ReviewRow]
    ignored: list[str] = dc_field(default_factory=list)

    @property
    def active_rows(self) -> list[ReviewRow]:
        return [r for r in self.rows if not r.superseded]
