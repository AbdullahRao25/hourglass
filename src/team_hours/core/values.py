"""Reading the value of each field: working days, paid leave, overtime, total."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .calc import fmt
from .dates import DateMention, Week, blank_out, count_weekdays, count_weekend_days, find_dates, fmt_range
from .models import Field, Level, Note, Rules, SubmittedTotal, TotalCandidate
from .numbers import (
    Amount,
    days_hours_shorthand,
    extract_quantities,
    is_nil,
    normalise_words,
    plain,
    read_amount,
)


def _days_word(n: Decimal | int) -> str:
    return "day" if n == 1 else "days"


def _tidy(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _unit_text(q_unit: str | None) -> str:
    return {"h": "hrs", "d": "days", "min": "mins"}.get(q_unit or "", "")


@dataclass
class DayValue:
    value: Decimal | None
    notes: list[Note] = field(default_factory=list)
    weekdays: int = 0
    weekend_days: int = 0
    range_text: str | None = None
    from_dates: bool = False


def read_days(raw: str, fld: Field, week: Week, rules: Rules, unit_hint: str | None = None) -> DayValue:
    """Working days or paid leave, as a number of days."""
    label = fld.label
    code = fld.value
    text = _tidy(raw)
    low = text.lower()
    notes: list[Note] = []

    mentions = find_dates(low, week)
    good: list[DateMention] = []
    outside: list[DateMention] = []
    for m in mentions:
        if m.error:
            notes.append(Note(Level.RED if fld is Field.WORKING_DAYS else Level.AMBER, f"bad_date_{code}", f"{label}: {m.error}.", field=code))
        elif m.outside(week):
            outside.append(m)
        else:
            good.append(m)
    if outside:
        shown = ", ".join(fmt_range(m.start, m.end) for m in outside)
        notes.append(
            Note(
                Level.RED if fld is Field.WORKING_DAYS else Level.AMBER,
                f"dates_outside_{code}",
                f"{label}: {shown} is outside the selected week ({week.short_label}).",
                field=code,
            )
        )

    covered: set[date] = set()
    for m in good:
        covered.update(m.dates())
    weekdays = count_weekdays(covered)
    weekend = count_weekend_days(covered)
    ranges = [m for m in good if m.kind == "range"]
    range_text = ", ".join(fmt_range(m.start, m.end) for m in good) or None

    amount, problem = read_amount(
        blank_out(low, mentions),
        target="d",
        default_unit=unit_hint or "d",
        hours_per_day=rules.hours_per_day,
        first_only=True,
    )
    if amount is not None:
        value = amount.value
        if amount.units and amount.units != {"d"} and not amount.nil:
            q = amount.quantities[0]
            notes.append(
                Note(Level.INFO, f"converted_{code}", f"{label}: {plain(q.value)} {_unit_text(q.unit)} = {fmt(value)} {_days_word(value)}.", field=code)
            )
        elif unit_hint == "h" and not amount.nil:
            notes.append(
                Note(Level.INFO, f"converted_{code}", f"{label}: {plain(amount.quantities[0].value)} hrs = {fmt(value)} {_days_word(value)}.", field=code)
            )
        if amount.extra_numbers:
            notes.append(Note(Level.AMBER, f"first_number_{code}", f"{label}: used the first number ({fmt(value)}) from '{text}'.", field=code))
        if ranges and not outside:
            if weekdays != value:
                notes.append(
                    Note(
                        Level.AMBER,
                        f"number_vs_dates_{code}",
                        f"{label}: used the number {fmt(value)}; the dates given ({range_text}) cover {weekdays} {_days_word(weekdays)} Mon–Fri.",
                        field=code,
                    )
                )
            else:
                notes.append(Note(Level.INFO, f"dates_agree_{code}", f"{label}: dates also given ({range_text}); they agree.", field=code))
        return DayValue(value, notes, weekdays, weekend, range_text, False)

    if covered:
        counted = min(weekdays, rules.days_per_week)
        dv = DayValue(Decimal(counted), notes, weekdays, weekend, range_text, True)
        if fld is not Field.WORKING_DAYS:
            text_note = f"{label} given as dates ({range_text}): counted {counted} {_days_word(counted)} (Mon–Fri)."
            notes.append(Note(Level.AMBER, f"from_dates_{code}", text_note, field=code))
        return dv

    if not outside and not any(m.error for m in mentions):
        notes.append(Note(Level.RED, f"unreadable_{code}", f"Couldn't read {label.lower()} from '{text}'.", field=code))
    return DayValue(None, notes)


@dataclass
class OvertimeValue:
    hours: Decimal | None
    notes: list[Note] = field(default_factory=list)
    unit: str | None = None
    number_text: str | None = None


def _describe_quantities(amount: Amount) -> str:
    parts = []
    for q in amount.quantities:
        parts.append(q.number_text + (f" {_unit_text(q.unit)}" if q.unit and not q.hhmm else ""))
    return " + ".join(parts)


def read_overtime(raw: str, week: Week, rules: Rules, unit_hint: str | None = None) -> OvertimeValue:
    """Overtime, converted to hours."""
    text = _tidy(raw)
    low = text.lower()
    mentions = find_dates(low, week, day_only_ranges=False, weekday_names=False)
    amount, problem = read_amount(
        blank_out(low, mentions), target="h", default_unit=unit_hint or "h", hours_per_day=rules.hours_per_day
    )
    if problem:
        return OvertimeValue(None, [Note(Level.RED, "overtime_conflict", f"Overtime '{text}' {problem}.", field="overtime_hours")])
    if amount is None:
        return OvertimeValue(None, [Note(Level.RED, "unreadable_overtime", f"Couldn't read overtime from '{text}'.", field="overtime_hours")])

    hours = amount.value
    notes: list[Note] = []
    units = amount.units
    if amount.nil:
        pass
    elif len(amount.ways) > 1:
        notes.append(Note(Level.INFO, "overtime_two_ways", f"Overtime given as {text}; both agree ({fmt(hours)} h).", field="overtime_hours"))
    elif amount.joined == "loose":
        notes.append(
            Note(Level.AMBER, "overtime_added", f"Added up the overtime parts in '{text}': {fmt(hours)} h.", field="overtime_hours")
        )
    elif amount.joined == "plus":
        notes.append(Note(Level.INFO, "overtime_added", f"Overtime {_describe_quantities(amount)} = {fmt(hours)} h.", field="overtime_hours"))
    elif units - {"h"} or any(q.hhmm for q in amount.quantities):
        notes.append(Note(Level.INFO, "overtime_converted", f"Overtime {text} = {fmt(hours)} h.", field="overtime_hours"))

    if amount.assumed_unit and not unit_hint and not amount.nil and hours != 0:
        notes.append(
            Note(Level.AMBER, "overtime_unit_assumed", f"Overtime '{text}' has no unit, so it was taken as hours ({fmt(hours)} h).", field="overtime_hours")
        )
    unit = next(iter(units)) if len(units) == 1 else (None if not units else "mixed")
    if unit is None and unit_hint:
        unit = unit_hint
    return OvertimeValue(hours, notes, unit, amount.single_number_text)


def read_total(raw: str, week: Week, rules: Rules, unit_hint: str | None = None) -> tuple[SubmittedTotal | None, list[Note]]:
    """The person's own total, as one or more possible readings in hours."""
    text = _tidy(raw)
    if not text:
        return None, []
    low = text.lower()
    mentions = find_dates(low, week, day_only_ranges=False, weekday_names=False)
    cleaned = blank_out(low, mentions)
    hpd = rules.hours_per_day
    if is_nil(normalise_words(cleaned)):
        return None, [Note(Level.INFO, "total_not_given", f"Total given as '{text}', so there's nothing to cross-check.")]
    qs = extract_quantities(normalise_words(cleaned))
    if not qs:
        return None, [Note(Level.AMBER, "total_unreadable", f"Couldn't read the submitted total '{text}', so there's nothing to cross-check.")]

    if len(qs) == 1 and qs[0].unit is None and not qs[0].hhmm:
        q = qs[0]
        if unit_hint == "h":
            return SubmittedTotal(text, (TotalCandidate(q.value, "hours", f"{fmt(q.value)} h"),)), []
        candidates = [TotalCandidate(q.value * hpd, "decimal_days", f"{plain(q.value)} days")]
        shorthand = days_hours_shorthand(q.number_text, hpd)
        if shorthand:
            d, h = shorthand
            candidates.append(TotalCandidate(d * hpd + h, "shorthand", f"{d} {_days_word(d)} {fmt(h)} hrs"))
        if q.value >= hpd:
            candidates.append(TotalCandidate(q.value, "bare_hours", f"{fmt(q.value)} hours"))
        return SubmittedTotal(text, tuple(candidates)), []

    amount, problem = read_amount(cleaned, target="h", default_unit="h", hours_per_day=hpd)
    if problem or amount is None:
        return None, [Note(Level.AMBER, "total_unreadable", f"The submitted total '{text}' {problem or 'is unclear'}, so there's nothing to cross-check.")]
    alternative = None
    if len(qs) == 1 and qs[0].unit == "d":
        shorthand = days_hours_shorthand(qs[0].number_text, hpd)
        if shorthand:
            d, h = shorthand
            alternative = TotalCandidate(d * hpd + h, "shorthand", f"{d} {_days_word(d)} {fmt(h)} hrs")
    return SubmittedTotal(text, (TotalCandidate(amount.value, "explicit", f"{fmt(amount.value)} h"),), alternative), []
