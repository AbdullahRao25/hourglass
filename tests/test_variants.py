"""Messy variants of real submissions, covering every edge case in the spec."""

from __future__ import annotations

import pytest
from helpers import D, live_codes, one, read, team

from team_hours.core import Field, Member, Status

GREEN, AMBER, RED = Status.OK, Status.INTERPRETED, Status.ATTENTION


def case(text: str, id: str, **expected):
    return pytest.param(text, expected, id=id)


VARIANTS = [
    # --- structure and format ------------------------------------------------
    case(
        "Name = Salman, WD = 5, PL = 0, OT = 14 hrs, Total = 51.5 hours",
        "one-line-with-equals",
        member="Salman", wd=5, pl=0, ot=14, status=GREEN,
    ),
    case(
        "name salman\nworking days 5\npaid leave 0\novertime 14 hours",
        "no-colons-lower-case",
        member="Salman", wd=5, pl=0, ot=14, status=GREEN,
    ),
    case(
        "Employee - Danish Ali\nDays worked - 4\nLeave - 1\nExtra hours - 1.8\nGrand total - 5 days 1.8 hrs",
        "dash-separators-and-synonyms",
        member="Danish Ali", wd=4, pl=1, ot="1.8", status=GREEN,
    ),
    case(
        "NAME :- Salman\nWORKING DAYS :- 5\nPAID LEAVE :- 0\nOVERTIME :- 14 hrs",
        "colon-dash-separators-upper-case",
        member="Salman", wd=5, pl=0, ot=14, status=GREEN,
    ),
    case(
        "1. Name: Salman\n2. WD: 5\n3. PL: 0\n4. OT: 14 hrs",
        "numbered-list-short-labels",
        member="Salman", wd=5, pl=0, ot=14, status=GREEN,
    ),
    case(
        "Name: Salman\nDays: 5\nHoliday: 1\nOver time: 2 hrs",
        "days-holiday-over-time-labels",
        member="Salman", wd=5, pl=1, ot=2, codes=["sanity_days_and_leave"],
    ),
    case(
        "Name: Salman\nWorking days: 4\nAnnual leave: 1\nOvertime: 0",
        "annual-leave-label",
        member="Salman", wd=4, pl=1, ot=0, status=GREEN,
    ),
    case(
        "Hi Abdullah 👋\n*Name:* Zubair\n*Working days:* 5 ✅\n• Paid leave: nil\n• OT: 2.5 days\nThanks!\nSent from my iPhone",
        "emojis-bold-bullets-signature",
        member="Zubair", wd=5, pl=0, ot="18.75", status=GREEN,
    ),
    case(
        "---------- Forwarded message ---------\nFrom: Moaiz <moaiz@example.com>\nDate: Mon, 30 Nov 2026 at 09:14\n"
        "Subject: Hours\nTo: Abdullah <abdullah@example.com>\n\nHi,\n\nName: Moaiz\nWorking days: 5\nPaid leave: 0\n"
        "Overtime: 12 hours\nTotal: 6 days 4.5 hours\n\nRegards,\nMoaiz",
        "forwarded-email",
        member="Moaiz", wd=5, pl=0, ot=12, status=GREEN,
    ),
    case(
        "[30/11/2026, 09:14] Salman: Working days: 5\nPaid leave: 0\nOvertime: 14 hours",
        "no-name-line-sender-on-team",
        member="Salman", wd=5, ot=14, status=AMBER, codes=["name_from_sender"],
    ),
    case(
        "[30/11/2026, 09:14] Awwab: Working days: 5\nPaid leave: 0\nOvertime: 0",
        "no-name-line-sender-first-name",
        member="Muhammad Awwab Riaz", status=AMBER, codes=["name_from_sender"],
    ),
    case(
        "[30/11/2026, 09:14] Bilal: Working days: 5\nPaid leave: 0\nOvertime: 2 hours",
        "no-name-line-sender-not-on-team",
        member=None, status=RED, codes=["name_unknown"],
    ),
    case(
        "Working days: 5\nPaid leave: 0\nOvertime: 2 hours",
        "no-name-at-all",
        member=None, status=RED, codes=["name_missing"],
    ),
    case(
        "Moaiz  9:14 AM\nName: Moaiz\nWorking days: 5\nPaid leave: 0\nOvertime: 3 hrs",
        "slack-copy",
        member="Moaiz", ot=3, status=GREEN,
    ),
    case(
        "30/11/2026, 09:14 - Salman: Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 14 hours",
        "whatsapp-android-export",
        member="Salman", ot=14, status=GREEN,
    ),
    case(
        "[09:14, 30/11/2026] Danish Ali: Name: Danish Ali\nWorking days: 4\nPaid leave: 1\nOvertime: 1.8 hrs",
        "whatsapp-desktop-copy",
        member="Danish Ali", wd=4, pl=1, status=GREEN,
    ),
    case(
        "Name:\nSalman\nWorking days:\n5\nPaid leave:\n0\nOvertime:\n14 hrs",
        "values-on-next-line",
        member="Salman", wd=5, pl=0, ot=14, status=GREEN,
    ),
    case(
        "Overtime: 3 hours\nName: Salman\nWorking days: 5\nPaid leave: 0",
        "fields-in-any-order",
        member="Salman", wd=5, ot=3, status=GREEN,
    ),
    case(
        "Name: Salman\nWorking days: 5",
        "missing-leave-and-overtime",
        wd=5, pl=0, ot=0, status=AMBER, codes=["missing_paid_leave", "missing_overtime"],
    ),
    case(
        "Name: Salman\nPaid leave: 0\nOvertime: 3 hours",
        "missing-working-days",
        wd=None, status=RED, codes=["missing_working_days"],
    ),
    # --- names -----------------------------------------------------------------
    case("Name: zubiar\nWorking days: 5\nPaid leave: 0\nOvertime: 0", "name-typo",
         member="Zubair", status=AMBER, codes=["name_matched"]),
    case("Name: Awwab\nWorking days: 5\nPaid leave: 0\nOvertime: 0", "name-first-name-only",
         member="Muhammad Awwab Riaz", status=AMBER),
    case("Name: M. Awwab\nWorking days: 5\nPaid leave: 0\nOvertime: 0", "name-initial",
         member="Muhammad Awwab Riaz", status=AMBER),
    case("Name: awwab riaz\nWorking days: 5\nPaid leave: 0\nOvertime: 0", "name-two-of-three-words",
         member="Muhammad Awwab Riaz", status=AMBER),
    case("Name: SALMAN\nWorking days: 5\nPaid leave: 0\nOvertime: 0", "name-different-case",
         member="Salman", status=GREEN),
    case("Name: Bilal\nWorking days: 5\nPaid leave: 0\nOvertime: 0", "name-unknown",
         member=None, status=RED, codes=["name_unknown"]),
    # --- numbers and units ---------------------------------------------------------
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 1,5 hours", "comma-decimal", ot="1.5", status=GREEN),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 1 1/2 hours", "mixed-fraction", ot="1.5", status=GREEN),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: one and a half hours", "number-words", ot="1.5", status=GREEN),
    case("Name: Salman\nWorking days: five\nPaid leave: 0\nOvertime: 0", "working-days-in-words", wd=5, status=GREEN),
    case("Name: Salman\nWorking days: 4 and a half\nPaid leave: half day\nOvertime: none", "half-days",
         wd="4.5", pl="0.5", ot=0, status=GREEN),
    case("Name: Salman\nWorking days: 4.5\nPaid leave: 1/2\nOvertime: N/A", "fraction-and-n-a",
         wd="4.5", pl="0.5", ot=0, status=GREEN),
    case("Name: Salman\nWorking days: 5\nPaid leave: -\nOvertime: nil", "dash-and-nil", pl=0, ot=0, status=GREEN),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 1h30m", "hours-and-minutes", ot="1.5", status=GREEN),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 1:30", "colon-time", ot="1.5", status=GREEN),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 90 mins", "minutes", ot="1.5", status=GREEN),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: half a day", "half-a-day-overtime", ot="3.75", status=GREEN),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 3", "overtime-no-unit",
         ot=3, status=AMBER, codes=["overtime_unit_assumed"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime hours: 3", "unit-in-label",
         ot=3, status=GREEN, absent=["overtime_unit_assumed"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 1 day / 6 hrs", "overtime-two-ways-disagree",
         ot=None, status=RED, codes=["overtime_conflict"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 1 day (7.5 hrs)", "overtime-two-ways-agree",
         ot="7.5", status=GREEN, codes=["overtime_two_ways"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 2 hrs (Sat) + 3 hrs (Sun)", "overtime-added-with-plus",
         ot=5, status=GREEN),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 2 hrs Sat, 3 hrs Sun", "overtime-added-loosely",
         ot=5, status=AMBER, codes=["overtime_added"]),
    case("Name: Salman\nWorking days: 4.5\nPaid leave: 3.75 hrs\nOvertime: 0", "leave-in-hours",
         pl="0.5", status=GREEN),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 3 hrs on 28 Nov", "date-in-overtime-ignored",
         ot=3, status=GREEN),
    # --- working days as dates -------------------------------------------------------
    case("Name: Salman\nWorking days: Mon-Fri\nPaid leave: 0\nOvertime: 0", "weekday-range",
         wd=5, status=AMBER, codes=["working_days_from_dates"]),
    case("Name: Salman\nWorking days: 23rd to 27th Nov\nPaid leave: 0\nOvertime: 0", "ordinal-date-range",
         wd=5, status=AMBER),
    case("Name: Salman\nWorking days: 23/11 - 27/11\nPaid leave: 0\nOvertime: 0", "slash-date-range",
         wd=5, status=AMBER),
    case("Name: Salman\nWorking days: 23 - 29\nPaid leave: 0\nOvertime: 0", "day-only-range-weekend-no-overtime",
         wd=5, status=AMBER),
    case("Name: Salman\nWorking days: 5 (w/c 23 Nov)\nPaid leave: 0\nOvertime: 0", "number-and-single-date",
         wd=5, status=GREEN),
    case("Name: Salman\nWorking days: 5 days (Mon-Fri)\nPaid leave: 0\nOvertime: 0", "number-and-agreeing-range",
         wd=5, status=GREEN, codes=["dates_agree_working_days"]),
    case("Name: Salman\nWorking days: 4 (23 - 27 Nov)\nPaid leave: 0\nOvertime: 0", "number-and-disagreeing-range",
         wd=4, status=AMBER, codes=["number_vs_dates_working_days"]),
    case("Name: Salman\nWorking days: 30 Nov - 4 Dec\nPaid leave: 0\nOvertime: 0", "dates-outside-week",
         status=RED, codes=["dates_outside_working_days"]),
    case("Name: Salman\nWorking days: 4 (+1 PL)\nPaid leave: 1\nOvertime: 0", "extra-numbers-in-working-days",
         wd=4, pl=1, status=AMBER, codes=["first_number_working_days"]),
    case("Name: Salman\nWorking days: 4\nPaid leave: 27 Nov\nOvertime: 0", "leave-as-a-date",
         pl=1, status=AMBER, codes=["from_dates_paid_leave"]),
    case("Name: Salman\nWorking days: lots\nPaid leave: 0\nOvertime: 0", "unreadable-working-days",
         wd=None, status=RED, codes=["unreadable_working_days"]),
    # --- totals and reconciliation -----------------------------------------------------
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 11.30 hours\nTotal: 49 hours", "reading-b-hours-minutes",
         ot="11.5", status=AMBER, codes=["reading_b"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 2\nTotal: 7 days", "reading-c-overtime-in-days",
         ot=15, status=AMBER, codes=["reading_c"], absent=["overtime_unit_assumed"]),
    case("Name: Danish Ali\nWorking days: 4\nPaid leave: 1\nOvertime: 1.8 hrs\nTotal: 5.18 days", "reading-d-shorthand-with-unit",
         status=AMBER, codes=["reading_d"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 7.5 hrs\nTotal: 45", "bare-total-as-hours",
         status=AMBER, codes=["total_read"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 14 hrs\nTotal (incl. OT & PL): 51.5 hours", "total-label-with-brackets",
         status=GREEN),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 14 hrs\nTotal: N/A", "total-not-given",
         status=GREEN, codes=["total_not_given"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 14 hrs\nTotal: lots", "total-unreadable",
         status=AMBER, codes=["total_unreadable"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 14 hrs\nTotal: 7 days", "total-mismatch",
         status=RED, codes=["mismatch"]),
    # --- sanity checks ------------------------------------------------------------
    case("Name: Salman\nWorking days: 6\nPaid leave: 0\nOvertime: 0", "six-working-days-no-overtime",
         wd=6, status=AMBER, codes=["sanity_working_days"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 1\nOvertime: 0", "days-plus-leave-over-five",
         status=AMBER, codes=["sanity_days_and_leave"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 25 hours", "overtime-over-20",
         status=AMBER, codes=["sanity_overtime"]),
    case("Name: Salman\nWorking days: 0\nPaid leave: 0\nOvertime: 0", "nothing-at-all",
         status=AMBER, codes=["sanity_nothing"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: -2 hours", "negative-number",
         ot=-2, status=AMBER, codes=["sanity_negative"]),
    # --- unrecognised labels ------------------------------------------------------
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 0\nWeekend hours: 4", "unrecognised-label",
         ot=0, status=AMBER, codes=["unknown_label"]),
    case("Name: Salman\nWorking days: 4\nUnpaid leave: 1\nOvertime: 0", "unpaid-leave-is-not-paid-leave",
         pl=0, status=AMBER, codes=["unknown_label", "missing_paid_leave"]),
    case("Name: Salman\nWorking days: 4\nSick leave: 1\nOvertime: 0", "sick-leave-is-not-paid-leave",
         pl=0, codes=["unknown_label"]),
    case("Name: Salman\nWorking days: 4\nCasual leave: 1\nOvertime: 0", "unknown-kind-of-leave",
         pl=0, codes=["unknown_label"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 0\nNote: worked from home on Friday", "comment-line",
         status=GREEN, codes=["comment"]),
    case("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 0\nPhone: 0300 1234567", "signature-label-ignored",
         status=GREEN, absent=["unknown_label"]),
]


@pytest.mark.parametrize("text, expected", VARIANTS)
def test_variant(text, expected):
    row = one(text)
    if "member" in expected:
        assert row.member == expected["member"]
    for key, attr in (("wd", "working_days"), ("pl", "paid_leave"), ("ot", "overtime_hours")):
        if key in expected:
            want = expected[key]
            assert getattr(row, attr) == (None if want is None else D(want)), attr
    if "status" in expected:
        assert row.status is expected["status"], [(n.level.value, n.text) for n in row.notes if n.live]
    codes = live_codes(row)
    for code in expected.get("codes", []):
        assert code in codes, [(n.code, n.text) for n in row.notes]
    for code in expected.get("absent", []):
        assert code not in codes


def test_enough_variants():
    assert len(VARIANTS) >= 30


def test_several_people_without_blank_lines():
    text = (
        "Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 14 hrs\n"
        "Name: Zubair\nWorking days: 5\nPaid leave: 0\nOvertime: 2.5 days"
    )
    rows = read(text).active_rows
    assert [r.member for r in rows] == ["Salman", "Zubair"]
    assert rows[1].overtime_hours == D("18.75")


def test_two_nameless_submissions_split_on_repeated_field():
    text = "Working days: 5\nOvertime: 1\n\nWorking days: 4\nOvertime: 2"
    rows = read(text).active_rows
    assert [r.working_days for r in rows] == [D(5), D(4)]


def test_same_person_twice_keeps_latest_and_is_red():
    text = (
        "[29/11/2026, 10:00] Salman: Name: Salman\nWorking days: 4\nPaid leave: 0\nOvertime: 0\n"
        "[30/11/2026, 10:00] Salman: Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 14 hrs"
    )
    result = read(text)
    assert len(result.rows) == 2
    first, latest = result.rows
    assert first.superseded and not latest.superseded
    assert latest.working_days == D(5)
    assert latest.status is RED
    assert "duplicate" in live_codes(latest)


def test_latest_by_timestamp_even_if_pasted_first():
    text = (
        "[30/11/2026, 10:00] Salman: Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 0\n"
        "[29/11/2026, 10:00] Salman: Name: Salman\nWorking days: 4\nPaid leave: 0\nOvertime: 0"
    )
    result = read(text)
    kept = result.active_rows
    assert len(kept) == 1 and kept[0].working_days == D(5)


def test_person_already_saved_this_week_is_red():
    row = one("Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 0", already_saved={"Salman"})
    assert row.status is RED
    assert "duplicate_saved" in live_codes(row)


def test_two_possible_names_is_red_with_choices():
    roster = team(Member("Muhammad Ali"))
    row = read("Name: Muhammad\nWorking days: 5\nPaid leave: 0\nOvertime: 0", roster=roster).active_rows[0]
    note = row.note("name_ambiguous")
    assert row.status is RED and row.member is None
    assert set(note.options) == {"Muhammad Awwab Riaz", "Muhammad Ali"}


def test_alias_matches_exactly():
    roster = [Member("Moaiz", aliases=("Moaiz Khan",))]
    row = read("Name: moaiz khan\nWorking days: 5\nPaid leave: 0\nOvertime: 0", roster=roster).active_rows[0]
    assert row.member == "Moaiz" and row.status is GREEN


def test_learned_label_is_used():
    text = "Name: Salman\nWorking days: 5\nPaid leave: 0\nWeekend hours: 4"
    row = one(text, learned_labels={"weekend hours": Field.OVERTIME})
    assert row.overtime_hours == D(4)
    assert "unknown_label" not in live_codes(row)


def test_learned_ignore_label_is_skipped_quietly():
    text = "Name: Salman\nWorking days: 5\nPaid leave: 0\nOvertime: 0\nShift: 2"
    row = one(text, learned_labels={"shift": Field.IGNORE})
    assert "unknown_label" not in live_codes(row)


def test_learned_label_can_override_built_in():
    text = "Name: Salman\nWorking days: 4\nCasual leave: 1\nOvertime: 0"
    row = one(text, learned_labels={"casual leave": Field.PAID_LEAVE})
    assert row.paid_leave == D(1)


def test_chat_without_figures_is_ignored():
    result = read("[30/11/2026, 09:00] Abdullah: Name please?\n[30/11/2026, 09:01] Salman: ok")
    assert result.rows == []
    assert result.ignored
