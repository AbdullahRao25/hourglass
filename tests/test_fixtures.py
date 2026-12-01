"""The six real submissions from the spec must give exactly these results."""

from __future__ import annotations

import pytest
from helpers import FIXTURES, RULES, D, live_codes, one, read

from team_hours.core import DEFAULT_TEAM, Status, compute_totals, fmt

#        person                 WD   PL   OT       total    days + hours        status               key note
EXPECTED = [
    ("Muhammad Awwab Riaz", "5", "0", "7.5", "45", "6 days", Status.INTERPRETED, "working_days_from_dates"),
    ("Moaiz", "5", "0", "11.3", "48.8", "6 days 3.8 hrs", Status.ATTENTION, "mismatch"),
    ("Danish Ali", "4", "1", "1.8", "39.3", "5 days 1.8 hrs", Status.OK, "total_read"),
    ("Salman", "5", "0", "14", "51.5", "6 days 6.5 hrs", Status.OK, None),
    ("Zubair", "5", "0", "18.75", "56.25", "7 days 3.75 hrs", Status.OK, "overtime_converted"),
    ("Abdullah", "4", "1", "1.5", "39", "5 days 1.5 hrs", Status.INTERPRETED, "reading_a"),
]


def _blocks() -> list[str]:
    text = (FIXTURES / "real_submissions.txt").read_text(encoding="utf-8")
    return [b for b in text.split("\n\n") if b.strip()]


def _check(row, expected) -> None:
    person, wd, pl, ot, total, text, status, code = expected
    assert row.member == person
    assert row.working_days == D(wd)
    assert row.paid_leave == D(pl)
    assert row.overtime_hours == D(ot)
    totals = compute_totals(row.working_days, row.paid_leave, row.overtime_hours, RULES)
    assert totals.total_hours == D(total)
    assert totals.days_hours == text
    assert fmt(totals.total_hours) == total
    assert row.status is status, [n.text for n in row.notes]
    if code:
        assert code in live_codes(row)


@pytest.mark.parametrize("index", range(6), ids=[e[0] for e in EXPECTED])
def test_each_fixture_on_its_own(index):
    _check(one(_blocks()[index]), EXPECTED[index])


@pytest.mark.parametrize("name", ["real_submissions.txt", "whatsapp_combined.txt"])
def test_all_six_together(name):
    result = read((FIXTURES / name).read_text(encoding="utf-8"))
    rows = result.active_rows
    assert [r.member for r in rows] == list(DEFAULT_TEAM)
    for row, expected in zip(rows, EXPECTED):
        _check(row, expected)


def test_all_six_whatsapp_without_blank_lines():
    """Fixture 1 has no Total; the rest run straight on with no blank lines."""
    blocks = _blocks()
    senders = ["Awwab Riaz", "Moaiz", "Danish Ali", "Salman", "Zubair", "Abdullah"]
    lines = []
    for i, (sender, block) in enumerate(zip(senders, blocks)):
        first, *rest = block.splitlines()
        lines.append(f"[30/11/2026, 09:{i:02d}] {sender}: {first}")
        lines.extend(rest)
    rows = read("\n".join(lines)).active_rows
    assert len(rows) == 6
    for row, expected in zip(rows, EXPECTED):
        _check(row, expected)


def test_awwab_note_says_weekend_covered_by_overtime():
    row = one(_blocks()[0])
    note = row.note("working_days_from_dates")
    assert "counted 5 weekdays" in note.text
    assert "weekend days are covered by the overtime (1 day / 7.5 hrs)" in note.text


def test_moaiz_shows_both_figures():
    row = one(_blocks()[1])
    note = row.note("mismatch")
    assert note.text.startswith("Submitted 49.5 h, calculated 48.8 h.")
    assert "none of the usual explanations fit" in note.text


def test_danish_shorthand_is_on_screen_only():
    row = one(_blocks()[2])
    assert "'5.18' read as 5 days 1.8 hrs" in row.note("total_read").text
    assert row.report_notes() == []


def test_abdullah_reading_a_goes_into_report_and_can_be_undone():
    row = one(_blocks()[5])
    note = row.note("reading_a")
    assert note.undo == {"working_days": D(5)}
    assert row.report_notes() == [note.text]


def test_zubair_one_line_fields():
    row = one(_blocks()[4])
    assert row.submitted_total.primary[0].hours == D("56.25")
