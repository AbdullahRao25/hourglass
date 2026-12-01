"""Pasted text in, review rows out."""

from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal
from typing import Iterable, Mapping

from .chat import split_messages
from .dates import Week
from .models import Field, Level, Member, ReadResult, ReviewRow, Rules
from .names import NameMatch, clean_written_name, match_name
from .reconcile import assess
from .splitter import Block, split_blocks
from .values import read_days, read_overtime, read_total

ZERO = Decimal(0)


def read_submissions(
    text: str,
    roster: list[Member],
    week: Week,
    rules: Rules | None = None,
    learned_labels: Mapping[str, Field] | None = None,
    already_saved: Iterable[str] = (),
) -> ReadResult:
    """Read one or many pasted submissions into review rows.

    ``already_saved`` lists members who already have an entry saved for this
    week, so a new submission for them is flagged as a duplicate.
    """
    rules = rules or Rules()
    blocks, ignored = split_blocks(split_messages(text), learned_labels)
    rows = [_build_row(block, roster, week, rules) for block in blocks]
    _mark_duplicates(rows, set(already_saved))
    return ReadResult(rows, ignored)


def _apply_name(row: ReviewRow, written: str, match: NameMatch) -> None:
    if match.kind in ("exact", "alias"):
        row.member = match.member
    elif match.kind in ("partial", "fuzzy"):
        row.member = match.member
        row.add(Level.AMBER, "name_matched", f"Name '{written}' matched to {match.member}.", options=match.candidates)
    elif match.kind == "ambiguous":
        row.add(
            Level.RED,
            "name_ambiguous",
            f"Name '{written}' could be {' or '.join(match.candidates)}. Choose one.",
            options=match.candidates,
        )
    elif match.kind == "inactive":
        row.add(
            Level.RED,
            "name_inactive",
            f"{match.member} is marked as inactive on the Team screen.",
            options=match.candidates,
        )
    else:
        row.add(
            Level.RED,
            "name_unknown",
            f"Name '{written}' isn't on the team list. Map it to a team member, or add them to the team.",
        )


def _read_name(row: ReviewRow, block: Block, roster: list[Member]) -> None:
    hit = block.hits.get(Field.NAME)
    written = clean_written_name(hit.value) if hit else ""
    if written:
        row.name_text = written
        _apply_name(row, written, match_name(written, roster))
        return
    if block.sender:
        match = match_name(block.sender, roster)
        if match.confident:
            row.member = match.member
            via = "" if match.member == block.sender else f" (matched to {match.member})"
            row.add(Level.AMBER, "name_from_sender", f"No Name line, so used the message sender, {block.sender}{via}.")
            return
        row.name_text = block.sender
        _apply_name(row, block.sender, match)
        return
    row.add(Level.RED, "name_missing", "No name given. Choose who this submission belongs to.")


def _build_row(block: Block, roster: list[Member], week: Week, rules: Rules) -> ReviewRow:
    row = ReviewRow(
        position=block.position,
        raw_text="\n".join(line for line in block.lines if line.strip()),
        sender=block.sender,
        timestamp=block.timestamp,
    )
    _read_name(row, block, roster)
    hits = block.hits

    wd_hit = hits.get(Field.WORKING_DAYS)
    working = None
    if wd_hit is None or not wd_hit.value.strip():
        row.add(Level.RED, "missing_working_days", "Working days missing.", field="working_days")
    else:
        working = read_days(wd_hit.value, Field.WORKING_DAYS, week, rules, wd_hit.unit_hint)
        row.notes.extend(working.notes)
        row.working_days = working.value

    pl_hit = hits.get(Field.PAID_LEAVE)
    if pl_hit is None or not pl_hit.value.strip():
        row.paid_leave = ZERO
        row.add(Level.AMBER, "missing_paid_leave", "Paid leave not given, so taken as 0.", field="paid_leave")
    else:
        leave = read_days(pl_hit.value, Field.PAID_LEAVE, week, rules, pl_hit.unit_hint)
        row.notes.extend(leave.notes)
        row.paid_leave = leave.value

    ot_hit = hits.get(Field.OVERTIME)
    if ot_hit is None or not ot_hit.value.strip():
        row.overtime_hours = ZERO
        row.add(Level.AMBER, "missing_overtime", "Overtime not given, so taken as 0.", field="overtime_hours")
    else:
        overtime = read_overtime(ot_hit.value, week, rules, ot_hit.unit_hint)
        row.notes.extend(overtime.notes)
        row.overtime_hours = overtime.hours
        row.overtime_text = re.sub(r"\s+", " ", ot_hit.value).strip()
        row.overtime_number_text = overtime.number_text
        row.overtime_unit = overtime.unit

    if working is not None and working.from_dates:
        n = working.weekdays
        text = f"Working days were given as dates ({working.range_text}): counted {n} weekday{'s' if n != 1 else ''} (Mon–Fri)"
        if n > rules.days_per_week:
            text += f", capped at {rules.days_per_week}"
        text += "."
        if working.weekend_days:
            we = working.weekend_days
            days = f"{we} weekend day{'s' if we != 1 else ''}"
            if row.overtime_hours:
                text += f" The {days} {'are' if we != 1 else 'is'} covered by the overtime ({row.overtime_text})."
            else:
                text += f" The range includes {days}, but no overtime was given; weekend work belongs in overtime."
        row.add(Level.AMBER, "working_days_from_dates", text, field="working_days")

    total_hit = hits.get(Field.TOTAL)
    if total_hit is not None and total_hit.value.strip():
        row.submitted_total, total_notes = read_total(total_hit.value, week, rules, total_hit.unit_hint)
        row.notes.extend(total_notes)

    for label, value in block.unknown:
        row.unknown_labels.append((label, value))
        row.add(
            Level.AMBER,
            "unknown_label",
            f"'{label}: {value}' wasn't recognised, so it was ignored. Map '{label}' to a field to use it.",
            options=[label],
        )
    for comment in block.comments:
        row.add(Level.INFO, "comment", f"Comment: {comment}")

    assess(row, rules)
    return row


def _mark_duplicates(rows: list[ReviewRow], already_saved: set[str]) -> None:
    groups: dict[str, list[ReviewRow]] = defaultdict(list)
    for row in rows:
        if row.member:
            groups[row.member].append(row)
    for member, group in groups.items():
        if len(group) > 1:
            if all(r.timestamp for r in group):
                group.sort(key=lambda r: (r.timestamp, r.position))
            else:
                group.sort(key=lambda r: r.position)
            keep = group[-1]
            for r in group[:-1]:
                r.superseded = True
                r.add(Level.INFO, "superseded", f"Replaced by a later submission from {member}.")
            keep.add(
                Level.RED,
                "duplicate",
                f"{member} submitted {len(group)} times in this paste; the latest one is used. Confirm to keep it, or pick another.",
            )
        if member in already_saved:
            group[-1].add(
                Level.RED,
                "duplicate_saved",
                f"{member} already has an entry saved for this week; this one will replace it. Confirm to keep it.",
            )
