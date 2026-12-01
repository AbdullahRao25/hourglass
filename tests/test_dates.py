"""Weeks, labels, months, leave years and dates written in submissions."""

from __future__ import annotations

from datetime import date

import pytest
from helpers import WEEK

from team_hours.core.dates import (
    Week,
    blank_out,
    find_dates,
    fmt_range,
    last_completed_week,
    leave_year_of_week,
    leave_year_start,
    month_of_week,
    week_containing,
)


def test_default_week_is_last_completed():
    assert last_completed_week(date(2026, 12, 1)) == Week(date(2026, 11, 23))
    assert last_completed_week(date(2026, 11, 30)) == Week(date(2026, 11, 23))
    # On a Sunday the current week isn't finished yet
    assert last_completed_week(date(2026, 11, 29)) == Week(date(2026, 11, 16))


def test_week_start_setting():
    assert week_containing(date(2026, 12, 1), week_start=6).start == date(2026, 11, 29)


@pytest.mark.parametrize(
    "start, long, short, file",
    [
        (date(2026, 11, 23), "23 – 29 November 2026", "23–29 Nov 2026", "23-29_Nov_2026"),
        (date(2026, 11, 30), "30 November – 6 December 2026", "30 Nov–6 Dec 2026", "30_Nov-6_Dec_2026"),
        (date(2026, 12, 28), "28 December 2026 – 3 January 2027", "28 Dec 2026–3 Jan 2027", "28_Dec_2026-3_Jan_2027"),
    ],
)
def test_week_labels(start, long, short, file):
    week = Week(start)
    assert (week.long_label, week.short_label, week.file_label) == (long, short, file)


def test_month_of_week_uses_most_weekdays():
    # Mon 30 Nov is November; Tue 1 – Fri 4 Dec are December (4 of 5)
    assert month_of_week(Week(date(2026, 11, 30))) == (2026, 12)
    # Mon 28 – Wed 30 Sep are September (3 of 5); Thu 1 – Fri 2 Oct are October
    assert month_of_week(Week(date(2026, 9, 28))) == (2026, 9)
    # The weekend doesn't count: Mon 26 – Fri 30 Oct, Sat 31 Oct, Sun 1 Nov
    assert month_of_week(Week(date(2026, 10, 26))) == (2026, 10)


def test_leave_year():
    assert leave_year_start(date(2026, 11, 23)) == date(2026, 1, 1)
    assert leave_year_start(date(2026, 3, 1), month=4, day=1) == date(2025, 4, 1)
    # A 29 Feb start falls back to 28 Feb in non-leap years
    assert leave_year_start(date(2027, 3, 1), month=2, day=29) == date(2027, 2, 28)
    assert leave_year_start(date(2028, 2, 28), month=2, day=29) == date(2027, 2, 28)
    assert leave_year_of_week(Week(date(2026, 12, 28))) == date(2026, 1, 1)  # Mon 28 - Thu 31 Dec
    assert leave_year_of_week(Week(date(2027, 3, 29)), month=4) == date(2026, 4, 1)


def _one(text, **kwargs):
    (m,) = find_dates(text, WEEK, **kwargs)
    return m


@pytest.mark.parametrize(
    "text, start, end",
    [
        ("23 - 29 (november)", 23, 29),
        ("23nov - 27nov", 23, 27),
        ("23rd to 27th nov", 23, 27),
        ("nov 23 - 27", 23, 27),
        ("nov 23 - nov 27", 23, 27),
        ("23/11 - 27/11", 23, 27),
        ("23/11/2026 - 27/11/2026", 23, 27),
        ("23 - 29", 23, 29),
        ("mon-fri", 23, 27),
        ("monday to friday", 23, 27),
        ("23 - 27 of november", 23, 27),
    ],
)
def test_ranges(text, start, end):
    m = _one(text)
    assert (m.kind, m.start, m.end) == ("range", date(2026, 11, start), date(2026, 11, end))
    assert not m.outside(WEEK) and m.error is None


def test_range_across_months_and_outside_week():
    m = _one("30 nov - 4 dec")
    assert (m.start, m.end) == (date(2026, 11, 30), date(2026, 12, 4))
    assert m.outside(WEEK)
    m = _one("28 - 3 dec")
    assert m.start == date(2026, 11, 28)


def test_month_first_range_wraps_to_next_month():
    m = _one("nov 30 - 4")
    assert m.end == date(2026, 12, 4)


def test_singles():
    assert _one("w/c 23 nov").start == date(2026, 11, 23)
    assert _one("nov 24th").start == date(2026, 11, 24)
    assert _one("on 25/11/26").start == date(2026, 11, 25)
    assert _one("sat").start == date(2026, 11, 28)


def test_invalid_dates():
    assert _one("31 nov").error
    assert _one("31/11/2026").error
    assert _one("23/13 - 24/13").error
    assert "ends before" in _one("fri - mon").error


def test_weekday_names_off():
    assert find_dates("mon-fri", WEEK, weekday_names=False) == []
    assert find_dates("23 - 29", WEEK, day_only_ranges=False) == []


def test_year_inferred_from_week():
    week = Week(date(2026, 12, 28))
    (m,) = find_dates("2 jan", week)
    assert m.start == date(2027, 1, 2)


def test_blank_out_keeps_positions():
    text = "5 from (23nov - 27nov)"
    out = blank_out(text, find_dates(text, WEEK))
    assert len(out) == len(text) and out.split() == ["5", "from", "(", ")"]


def test_fmt_range():
    assert fmt_range(date(2026, 11, 23), date(2026, 11, 29)) == "23–29 Nov"
    assert fmt_range(date(2026, 11, 30), date(2026, 12, 4)) == "30 Nov–4 Dec"
    assert fmt_range(date(2026, 11, 27), date(2026, 11, 27)) == "27 Nov"
