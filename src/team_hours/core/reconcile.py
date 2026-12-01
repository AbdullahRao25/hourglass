"""Cross-checking against the submitted total, alternative readings, sanity
checks, and the actions available on a row in the review table.

Alternative readings tried when the calculated total doesn't match:
  a) working days already include the paid leave
  b) overtime written as hours.minutes (11.30 = 11 h 30 m)
  c) overtime given in days rather than hours
  d) the total written as days.hours shorthand (5.18 days = 5 days 1.8 hrs)
"""

from __future__ import annotations

from decimal import Decimal

from .calc import fmt, total_hours
from .models import VALUE_FIELDS, Level, Note, NoteState, Reading, ReviewRow, Rules, TotalCandidate
from .numbers import hours_minutes

ZERO = Decimal(0)


def calculated_hours(row: ReviewRow, rules: Rules) -> Decimal | None:
    if not row.complete:
        return None
    return total_hours(row.working_days, row.paid_leave, row.overtime_hours, rules.hours_per_day)


def _days(n: Decimal) -> str:
    return f"{fmt(n)} {'day' if n == 1 else 'days'}"


def _match(calc: Decimal, candidates, tolerance: Decimal) -> TotalCandidate | None:
    for c in candidates:
        if c is not None and abs(calc - c.hours) <= tolerance:
            return c
    return None


def _current_candidates(row: ReviewRow) -> tuple:
    sub = row.submitted_total
    if row.use_alternative_total and sub.alternative is not None:
        return (sub.alternative,)
    return sub.primary


def _submitted_text(row: ReviewRow) -> str:
    cands = _current_candidates(row)
    if len(cands) == 1:
        return f"{fmt(cands[0].hours)} h"
    return "'" + row.submitted_total.text + "' (" + " or ".join(f"{fmt(c.hours)} h" for c in cands) + ")"


def _mismatch_text(row: ReviewRow, calc: Decimal) -> str:
    return (
        f"Submitted {_submitted_text(row)}, calculated {fmt(calc)} h. "
        f"The submitted total '{row.submitted_total.text}' doesn't match"
    )


def find_readings(row: ReviewRow, rules: Rules) -> list[Reading]:
    """Alternative readings (a-d) that make the row match its submitted total."""
    sub = row.submitted_total
    if sub is None or not row.complete:
        return []
    hpd, tol = rules.hours_per_day, rules.tolerance_hours
    wd, pl, ot = row.working_days, row.paid_leave, row.overtime_hours
    readings: list[Reading] = []

    if pl > 0 and wd - pl >= 0:
        hit = _match(total_hours(wd - pl, pl, ot, hpd), sub.primary, tol)
        if hit:
            readings.append(
                Reading(
                    "reading_a",
                    {"working_days": wd - pl},
                    False,
                    f"Working days {fmt(wd)} seem to include the {_days(pl)} of paid leave, so used "
                    f"{fmt(wd - pl)} working days + {fmt(pl)} paid leave. This matches the submitted total ({sub.text}).",
                )
            )

    number = row.overtime_number_text
    if number and row.overtime_unit in ("h", None):
        hm = hours_minutes(number)
        if hm is not None and hm[2] != ot:
            h, m, hours = hm
            hit = _match(total_hours(wd, pl, hours, hpd), sub.primary, tol)
            if hit:
                readings.append(
                    Reading(
                        "reading_b",
                        {"overtime_hours": hours},
                        False,
                        f"Overtime '{number}' read as hours.minutes ({h} h {m} min = {fmt(hours)} h). "
                        f"This matches the submitted total ({sub.text}).",
                    )
                )
        if ot:
            as_days = ot * hpd
            hit = _match(total_hours(wd, pl, as_days, hpd), sub.primary, tol)
            if hit:
                readings.append(
                    Reading(
                        "reading_c",
                        {"overtime_hours": as_days},
                        False,
                        f"Overtime '{number}' read as days ({number} days = {fmt(as_days)} h). "
                        f"This matches the submitted total ({sub.text}).",
                    )
                )

    if sub.alternative is not None:
        calc = total_hours(wd, pl, ot, hpd)
        if _match(calc, (sub.alternative,), tol):
            readings.append(
                Reading(
                    "reading_d",
                    {},
                    True,
                    f"Submitted total '{sub.text}' read as {sub.alternative.description} (days.hours shorthand). "
                    f"This matches the calculated {fmt(calc)} h.",
                )
            )
    return readings


def apply_reading(row: ReviewRow, reading: Reading, rules: Rules, level: Level = Level.AMBER) -> Note:
    undo: dict[str, object] = {k: getattr(row, k) for k in reading.values}
    for k, v in reading.values.items():
        setattr(row, k, v)
    if reading.use_alternative_total:
        undo["use_alternative_total"] = row.use_alternative_total
        row.use_alternative_total = True
    if reading.code == "reading_c":
        unit_note = row.note("overtime_unit_assumed")
        if unit_note:
            unit_note.state = NoteState.SUPERSEDED
    note = row.add(level, reading.code, reading.text, undo=undo)
    return note


def assess(row: ReviewRow, rules: Rules) -> None:
    """First look after parsing: cross-check, try readings, sanity checks."""
    sub = row.submitted_total
    calc = calculated_hours(row, rules)
    if sub is not None and calc is not None:
        hit = _match(calc, sub.primary, rules.tolerance_hours)
        if hit is not None:
            if hit.kind == "shorthand":
                row.add(Level.INFO, "total_read", f"'{sub.text}' read as {hit.description} (days.hours shorthand).")
            elif hit.kind == "bare_hours":
                row.add(Level.AMBER, "total_read", f"Submitted total '{sub.text}' read as hours ({fmt(hit.hours)} h).")
            elif hit.hours != calc:
                row.add(
                    Level.INFO,
                    "total_rounding",
                    f"Submitted {sub.text} = {fmt(hit.hours)} h, which matches the calculated {fmt(calc)} h within rounding.",
                )
        else:
            readings = find_readings(row, rules)
            if len(readings) == 1:
                apply_reading(row, readings[0], rules)
            elif len(readings) > 1:
                row.readings = readings
                row.add(
                    Level.RED,
                    "mismatch",
                    _mismatch_text(row, calc) + ", and more than one explanation fits: "
                    + " / ".join(r.text.split(". This matches")[0] for r in readings) + ". Choose one, or use the calculated figure.",
                    options=[r.code for r in readings],
                )
            else:
                row.add(Level.RED, "mismatch", _mismatch_text(row, calc) + ", and none of the usual explanations fit.")
    sanity_checks(row, rules)


def recheck(row: ReviewRow, rules: Rules) -> None:
    """Re-run the cross-check and sanity checks after any change to a row."""
    calc = calculated_hours(row, rules)
    note = row.note("mismatch")
    if row.submitted_total is not None and calc is not None:
        matched = _match(calc, _current_candidates(row), rules.tolerance_hours) is not None
        if matched:
            if note is not None and note.state is NoteState.OPEN:
                note.state = NoteState.RESOLVED
                note.resolution = f"Resolved: corrected by hand; the calculated {fmt(calc)} h now matches."
        elif row.use_calculated:
            if note is None:
                note = row.add(Level.RED, "mismatch", _mismatch_text(row, calc) + ".")
            note.state = NoteState.RESOLVED
            note.resolution = f"Resolved: used the calculated {fmt(calc)} h."
        else:
            text = _mismatch_text(row, calc) + "."
            if note is None:
                row.add(Level.RED, "mismatch", text)
            else:
                note.text = text
                note.state = NoteState.OPEN
                note.resolution = None
    elif note is not None and note.state is NoteState.OPEN and calc is None:
        pass  # still incomplete; the missing-value note explains why
    sanity_checks(row, rules)


def sanity_checks(row: ReviewRow, rules: Rules) -> None:
    """Amber warnings for unusual figures. Re-created on every check."""
    previous = {n.code: n.state for n in row.notes if n.code.startswith("sanity_")}
    row.notes = [n for n in row.notes if not n.code.startswith("sanity_")]
    wd, pl, ot = row.working_days, row.paid_leave, row.overtime_hours
    dpw = Decimal(rules.days_per_week)
    hpd = rules.hours_per_day

    def warn(code: str, text: str, action: dict | None = None) -> None:
        n = row.add(Level.AMBER, code, text, action=action)
        if previous.get(code) is NoteState.ACCEPTED:
            n.state = NoteState.ACCEPTED

    if wd is not None and wd > dpw:
        extra = wd - dpw
        if not ot:
            warn(
                "sanity_working_days",
                f"Working days ({fmt(wd)}) is more than {fmt(dpw)}, and overtime is empty. "
                f"Suggest moving the extra {_days(extra)} into overtime ({fmt(extra * hpd)} h).",
                action={"working_days": dpw, "overtime_hours": extra * hpd},
            )
        else:
            warn("sanity_working_days", f"Working days ({fmt(wd)}) is more than {fmt(dpw)}.")
    elif wd is not None and pl is not None and wd + pl > dpw:
        warn("sanity_days_and_leave", f"Working days + paid leave = {fmt(wd + pl)}, more than {fmt(dpw)}.")
    if ot is not None and ot > rules.overtime_warning_hours:
        warn("sanity_overtime", f"Overtime of {fmt(ot)} h is more than {fmt(rules.overtime_warning_hours)} h in a week.")
    negatives = [label.lower() for attr, label in VALUE_FIELDS.items() if (getattr(row, attr) or ZERO) < 0]
    if negatives:
        warn("sanity_negative", f"Negative number in {' and '.join(negatives)}.")
    if wd is not None and wd == 0 and (pl or ZERO) == 0:
        warn("sanity_nothing", "Zero working days and no leave.")


# --- actions from the review table -----------------------------------------


def accept(row: ReviewRow, note: Note) -> None:
    if note.state is NoteState.OPEN:
        note.state = NoteState.ACCEPTED


def undo(row: ReviewRow, note: Note, rules: Rules) -> None:
    """Undo an interpretation, restoring the values it changed."""
    if not note.undo:
        return
    for attr, value in note.undo.items():
        setattr(row, attr, value)
    note.state = NoteState.UNDONE
    recheck(row, rules)


def edit_value(row: ReviewRow, attr: str, value: Decimal | None, rules: Rules) -> None:
    """Change Working days, Paid leave or Overtime by hand."""
    if attr not in VALUE_FIELDS:
        raise ValueError(f"Not an editable figure: {attr}")
    old = getattr(row, attr)
    if old == value:
        return
    label = VALUE_FIELDS[attr]
    unit = " h" if attr == "overtime_hours" else ""
    for n in row.notes:
        if n.field == attr and n.live and n.level is not Level.INFO and not n.code.startswith("edit_"):
            if n.level is Level.RED and n.state is NoteState.OPEN:
                n.state = NoteState.RESOLVED
                n.resolution = f"Resolved: entered {fmt(value)}{unit} by hand."
            elif n.level is Level.AMBER:
                n.state = NoteState.SUPERSEDED
    existing = row.note(f"edit_{attr}")
    original = existing.undo[attr] if existing else old
    text = f"{label} changed by hand from {fmt(original) or 'blank'}{unit if original is not None else ''} to {fmt(value) or 'blank'}{unit if value is not None else ''}."
    if existing:
        existing.text = text
    else:
        row.add(Level.AMBER, f"edit_{attr}", text, field=attr, undo={attr: old}, state=NoteState.ACCEPTED)
    setattr(row, attr, value)
    recheck(row, rules)


def use_calculated(row: ReviewRow, rules: Rules) -> None:
    """Keep the calculated total and ignore the submitted one."""
    row.use_calculated = True
    recheck(row, rules)


def choose_reading(row: ReviewRow, code: str, rules: Rules) -> None:
    """When several readings fit, apply the one the user picked."""
    reading = next(r for r in row.readings if r.code == code)
    note = row.note("mismatch")
    if note is not None:
        note.state = NoteState.RESOLVED
        note.resolution = "Resolved: chose the reading below."
    apply_reading(row, reading, rules)
    recheck(row, rules)


def apply_suggestion(row: ReviewRow, note: Note, rules: Rules) -> None:
    """Apply a sanity-check suggestion (e.g. move extra days into overtime)."""
    if not note.action:
        return
    undo_values = {k: getattr(row, k) for k in note.action}
    for k, v in note.action.items():
        setattr(row, k, v)
    row.add(Level.AMBER, "suggestion_applied", note.text.replace("Suggest moving", "Moved"), undo=undo_values, state=NoteState.ACCEPTED)
    recheck(row, rules)


def set_member(row: ReviewRow, member: str) -> None:
    """Set the person a row belongs to (after choosing from a dropdown)."""
    row.member = member
    for n in row.notes:
        if n.code.startswith("name_") and n.live:
            if n.level is Level.RED and n.state is NoteState.OPEN:
                n.state = NoteState.RESOLVED
                n.resolution = f"Resolved: set to {member}."
            elif n.level is Level.AMBER:
                n.state = NoteState.ACCEPTED


def resolve(note: Note, resolution: str) -> None:
    """Mark a red item as dealt with, recording how."""
    note.state = NoteState.RESOLVED
    note.resolution = resolution


def keep_instead(rows: list[ReviewRow], chosen: ReviewRow) -> None:
    """For a person who submitted twice, keep ``chosen`` and drop the others."""
    group = [r for r in rows if r.member == chosen.member]
    for r in group:
        r.superseded = r is not chosen
        dup = r.note("duplicate")
        if dup is not None:
            dup.state = NoteState.SUPERSEDED
    chosen.add(
        Level.RED,
        "duplicate",
        f"{chosen.member} submitted {len(group)} times in this paste.",
        state=NoteState.RESOLVED,
        resolution="Resolved: you chose which one to keep.",
    )


def confirm_duplicate(row: ReviewRow) -> None:
    for code in ("duplicate", "duplicate_saved"):
        n = row.note(code)
        if n is not None and n.state is NoteState.OPEN:
            n.state = NoteState.RESOLVED
            n.resolution = "Resolved: confirmed."


def blocking_rows(rows: list[ReviewRow]) -> list[ReviewRow]:
    """Rows that must be fixed before a report can be generated."""
    return [r for r in rows if not r.superseded and any(n.blocking for n in r.notes)]
