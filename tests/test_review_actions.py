"""The actions available in the review table: accept, undo, edit, resolve."""

from __future__ import annotations

from helpers import RULES, D, live_codes, one, read

from team_hours.core import Level, NoteState, Status, reconcile
from team_hours.core.models import Reading

MOAIZ = (
    "Name : Moaiz\nWorking days : 5 from (23nov - 27nov)\nPaid Leaves: 0\nOvertime : 11.3 hours\n"
    "Total days including overtime & Paid leaves : 6 days and 4.5 hours"
)
ABDULLAH = (
    "Name : Abdullah\nWorking days : 5\nPaid Leaves: 1\nOvertime : 1.5 hour\n"
    "Total days including overtime & Paid leaves : 5 Days 1.5 hours"
)


def test_use_calculated_resolves_red_and_goes_into_report():
    row = one(MOAIZ)
    assert row.status is Status.ATTENTION
    reconcile.use_calculated(row, RULES)
    assert row.status is Status.INTERPRETED
    note = row.note("mismatch")
    assert note.state is NoteState.RESOLVED
    assert row.report_notes() == [
        "Submitted 49.5 h, calculated 48.8 h. The submitted total '6 days and 4.5 hours' doesn't match, "
        "and none of the usual explanations fit. Resolved: used the calculated 48.8 h."
    ]
    assert not reconcile.blocking_rows([row])


def test_editing_a_figure_can_fix_a_mismatch():
    row = one(MOAIZ)
    reconcile.edit_value(row, "overtime_hours", D(12), RULES)
    assert row.overtime_hours == D(12)
    assert row.note("mismatch").state is NoteState.RESOLVED
    assert row.status is Status.INTERPRETED
    assert any("Overtime changed by hand from 11.3 h to 12 h" in t for t in row.report_notes())
    # editing again updates the same note, keeping the original value
    reconcile.edit_value(row, "overtime_hours", D(11), RULES)
    edits = [n for n in row.notes if n.code == "edit_overtime_hours"]
    assert len(edits) == 1 and "from 11.3 h to 11 h" in edits[0].text
    assert row.note("mismatch").state is NoteState.OPEN  # broken again
    reconcile.edit_value(row, "overtime_hours", D(11), RULES)  # no change: nothing happens


def test_undo_reading_a_makes_row_red():
    row = one(ABDULLAH)
    note = row.note("reading_a")
    reconcile.undo(row, note, RULES)
    assert row.working_days == D(5)
    assert note.state is NoteState.UNDONE
    assert row.status is Status.ATTENTION
    assert "Submitted 39 h, calculated 46.5 h" in row.note("mismatch").text
    reconcile.undo(row, row.note("mismatch"), RULES)  # nothing to undo: no-op


def test_undo_an_edit():
    row = one("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 14 hrs")
    reconcile.edit_value(row, "working_days", D(4), RULES)
    reconcile.undo(row, row.note("edit_working_days"), RULES)
    assert row.working_days == D(5)
    assert row.status is Status.OK


def test_edit_resolves_missing_value():
    row = one("Name: Salman\nPaid leave: 0\nOvertime: 0")
    reconcile.edit_value(row, "working_days", D(5), RULES)
    assert row.status is Status.INTERPRETED
    assert row.note("missing_working_days").state is NoteState.RESOLVED
    assert "Resolved: entered 5 by hand." in row.report_notes()[0]


def test_edit_supersedes_amber_notes_for_that_field():
    row = one("Name: Salman\nWorking days: 5\nOvertime: 0")
    reconcile.edit_value(row, "paid_leave", D(0), RULES)  # same value: no change
    reconcile.edit_value(row, "paid_leave", D(1), RULES)
    assert row.note("missing_paid_leave") is None
    assert "edit_paid_leave" in live_codes(row)


def test_edit_rejects_unknown_attribute():
    row = one("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 0")
    try:
        reconcile.edit_value(row, "member", "x", RULES)
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("expected ValueError")


def test_accept_keeps_note_in_report():
    row = one(ABDULLAH)
    note = row.note("reading_a")
    reconcile.accept(row, note)
    assert note.state is NoteState.ACCEPTED
    assert row.report_notes() == [note.text]


def test_suggestion_moves_extra_days_into_overtime():
    row = one("Name: Salman\nWorking days: 6\nPaid leave: 0\nOvertime: 0")
    note = row.note("sanity_working_days")
    assert note.action == {"working_days": D(5), "overtime_hours": D("7.5")}
    reconcile.apply_suggestion(row, note, RULES)
    assert (row.working_days, row.overtime_hours) == (D(5), D("7.5"))
    assert "sanity_working_days" not in live_codes(row)
    applied = row.note("suggestion_applied")
    assert applied.text.startswith("Working days (6) is more than 5") and "Moved the extra 1 day" in applied.text
    reconcile.undo(row, applied, RULES)
    assert row.working_days == D(6)
    plain_note = row.add(Level.INFO, "info", "No suggestion here.")
    reconcile.apply_suggestion(row, plain_note, RULES)  # no action: no-op
    assert row.working_days == D(6)


def test_accepted_sanity_warning_stays_accepted_after_recheck():
    row = one("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 25 hours")
    reconcile.accept(row, row.note("sanity_overtime"))
    reconcile.recheck(row, RULES)
    assert row.note("sanity_overtime").state is NoteState.ACCEPTED


def test_set_member_resolves_unknown_name():
    row = one("Name: Bilal\nWorking days: 5\nPaid leave: 0\nOvertime: 0")
    reconcile.set_member(row, "Salman")
    assert row.member == "Salman"
    assert row.status is Status.INTERPRETED
    assert row.report_notes() == [
        "Name 'Bilal' isn't on the team list. Map it to a team member, or add them to the team. Resolved: set to Salman."
    ]


def test_set_member_accepts_fuzzy_note():
    row = one("Name: Zubiar\nWorking days: 5\nPaid leave: 0\nOvertime: 0")
    reconcile.set_member(row, "Zubair")
    assert row.note("name_matched").state is NoteState.ACCEPTED


def test_duplicates_confirm_and_keep_instead():
    text = (
        "Name: Salman\nWorking days: 4\nPaid leave: 0\nOvertime: 0\n\n"
        "Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 0"
    )
    result = read(text)
    first, latest = result.rows
    assert reconcile.blocking_rows(result.rows) == [latest]
    reconcile.confirm_duplicate(latest)
    assert latest.status is Status.INTERPRETED and reconcile.blocking_rows(result.rows) == []

    result = read(text)
    first, latest = result.rows
    reconcile.keep_instead(result.rows, first)
    assert not first.superseded and latest.superseded
    assert first.note("duplicate").state is NoteState.RESOLVED
    assert reconcile.blocking_rows(result.rows) == []


def test_resolve_dates_outside_week():
    row = one("Name: Salman\nWorking days: 5 (30 Nov - 4 Dec)\nPaid leave: 0\nOvertime: 0")
    assert row.status is Status.ATTENTION
    reconcile.resolve(row.note("dates_outside_working_days"), "Resolved: confirmed 5 days for this week.")
    assert row.status is Status.INTERPRETED


def test_several_readings_fit_is_red_and_user_chooses():
    row = one("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 2\nTotal: 7 days")
    # build the two-readings situation by hand: it can't arise from the fixtures
    row.notes = [n for n in row.notes if n.code != "reading_c"]
    row.overtime_hours = D(2)
    fake = [
        Reading("reading_c", {"overtime_hours": D(15)}, False, "Overtime read as days. This matches the submitted total."),
        Reading("reading_x", {"working_days": D(7)}, False, "Something else. This matches the submitted total."),
    ]
    row.readings = fake
    row.add(Level.RED, "mismatch", "Several fit.", options=[r.code for r in fake])
    reconcile.choose_reading(row, "reading_c", RULES)
    assert row.overtime_hours == D(15)
    assert row.note("mismatch").state is NoteState.RESOLVED
    assert row.status is Status.INTERPRETED


def test_multiple_readings_from_assess(monkeypatch):
    two = [
        Reading("reading_a", {"working_days": D(4)}, False, "A. This matches"),
        Reading("reading_c", {"overtime_hours": D(9)}, False, "C. This matches"),
    ]
    monkeypatch.setattr(reconcile, "find_readings", lambda row, rules: two)
    row = one(ABDULLAH)
    note = row.note("mismatch")
    assert row.status is Status.ATTENTION
    assert "more than one explanation fits: A / C" in note.text
    assert note.options == ["reading_a", "reading_c"]


def test_reading_d_undo_switches_back_to_primary_total():
    row = one("Name: Danish Ali\nWorking days: 4\nPaid leave: 1\nOvertime: 1.8 hrs\nTotal: 5.18 days")
    assert row.use_alternative_total
    reconcile.undo(row, row.note("reading_d"), RULES)
    assert not row.use_alternative_total
    assert row.status is Status.ATTENTION


def test_recheck_with_incomplete_row_keeps_going():
    row = one("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 1 day / 6 hrs\nTotal: 6 days")
    reconcile.recheck(row, RULES)
    assert "overtime_conflict" in live_codes(row)
    reconcile.edit_value(row, "overtime_hours", D("7.5"), RULES)
    assert row.status is Status.INTERPRETED


def test_use_calculated_when_mismatch_appears_later():
    row = one("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 14 hrs\nTotal: 51.5 hours")
    reconcile.use_calculated(row, RULES)  # matches anyway: nothing to resolve
    assert row.note("mismatch") is None
    reconcile.edit_value(row, "overtime_hours", D(10), RULES)
    note = row.note("mismatch")
    assert note.state is NoteState.RESOLVED and "used the calculated 47.5 h" in note.resolution


def test_mismatch_with_bare_total_shows_both_readings():
    row = one("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 14 hrs\nTotal: 5.5")
    assert row.note("mismatch").text.startswith("Submitted '5.5' (41.25 h or 42.5 h), calculated 51.5 h.")


def test_status_colours():
    assert [s.colour for s in Status] == ["green", "amber", "red"]
