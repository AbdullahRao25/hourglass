"""Number reading and the calculations."""

from __future__ import annotations

from decimal import Decimal

import pytest
from helpers import RULES, D

from team_hours.core.calc import compute_totals, days_hours_text, fmt, split_days_hours
from team_hours.core.numbers import (
    days_hours_shorthand,
    extract_quantities,
    hours_minutes,
    is_nil,
    normalise_words,
    plain,
    read_amount,
)

HPD = D("7.5")


def hours(text: str, default: str = "h") -> Decimal | None:
    amount, problem = read_amount(text, target="h", default_unit=default, hours_per_day=HPD)
    assert problem is None
    return amount.value if amount else None


@pytest.mark.parametrize(
    "text, expected",
    [
        ("1.5", "1.5"), ("1,5", "1.5"), ("1/2", "0.5"), ("1 1/2", "1.5"), ("1½", "1.5"), ("½", "0.5"),
        ("one", "1"), ("twenty one", "21"), ("one and a half", "1.5"), ("two and a quarter", "2.25"),
        ("1 and 3 quarters", "1.75"), ("1 and 1/2", "1.5"), ("half", "0.5"), ("a quarter", "0.25"),
        ("3 quarters", "0.75"), (".5", "0.5"), ("1,500", "1500"),
    ],
)
def test_number_forms(text, expected):
    assert hours(text) == D(expected)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("7.5 hrs", "7.5"), ("1 day", "7.5"), ("2.5 days", "18.75"), ("1h30m", "1.5"), ("1:30", "1.5"),
        ("90 mins", "1.5"), ("1 hr 30 mins", "1.5"), ("an hour and a half", "1.5"), ("half a day", "3.75"),
        ("half an hour", "0.5"), ("quarter of an hour", "0.25"), ("3 quarters of an hour", "0.75"),
        ("a day", "7.5"), ("1 day / 7.5 hrs", "7.5"), ("1 day (7.5 hrs)", "7.5"), ("2 hrs + 3 hrs", "5"),
        ("6 days and 4.5 hours", "49.5"), ("5 days 1.5", "39"), ("-2 hours", "-2"),
    ],
)
def test_amounts_in_hours(text, expected):
    assert hours(text) == D(expected)


@pytest.mark.parametrize("text", ["nil", "None", "N/A", "n.a.", "-", "--", "nil hours", "NA", "zero", "no"])
def test_nil_words(text):
    assert is_nil(text)
    amount, _ = read_amount(text, target="h", default_unit="h", hours_per_day=HPD)
    assert amount.value == 0 and amount.nil


@pytest.mark.parametrize("text", ["0", "5", "none of it", ""])
def test_not_nil(text):
    assert not is_nil(text)


def test_disagreeing_amounts_are_a_problem():
    amount, problem = read_amount("1 day / 6 hrs", target="h", default_unit="h", hours_per_day=HPD)
    assert amount is None and "don't agree" in problem


def test_no_number_at_all():
    assert read_amount("lots", target="h", default_unit="h", hours_per_day=HPD) == (None, None)


def test_first_only_flags_extra_numbers():
    amount, _ = read_amount("4 (+1 PL)", target="d", default_unit="d", hours_per_day=HPD, first_only=True)
    assert amount.value == 4 and amount.extra_numbers


def test_amount_in_days_from_hours():
    amount, _ = read_amount("3.75 hrs", target="d", default_unit="d", hours_per_day=HPD, first_only=True)
    assert amount.value == D("0.5")


def test_unit_after_days_defaults_to_hours():
    amount, _ = read_amount("5 days 1.5", target="h", default_unit="h", hours_per_day=HPD)
    assert amount.value == 39 and not amount.assumed_unit


def test_loose_join_is_reported():
    amount, _ = read_amount("2 hrs sat, 3 hrs sun", target="h", default_unit="h", hours_per_day=HPD)
    assert amount.value == 5 and amount.joined == "loose"


def test_quantities_keep_number_text():
    (q,) = extract_quantities(normalise_words("11.3 hours"))
    assert q.number_text == "11.3" and q.unit == "h"


def test_negative_hhmm():
    (q,) = extract_quantities("-1:30")
    assert q.value == D("-1.5")


@pytest.mark.parametrize(
    "text, expected",
    [("11.3", (11, 30)), ("11.30", (11, 30)), ("11.15", (11, 15)), ("1.5", (1, 50)), ("2.05", (2, 5))],
)
def test_hours_minutes(text, expected):
    h, m, value = hours_minutes(text)
    assert (h, m) == expected
    assert value == Decimal(h) + Decimal(m) / 60


@pytest.mark.parametrize("text", ["11", "11.75", "1.60", "abc"])
def test_not_hours_minutes(text):
    assert hours_minutes(text) is None


@pytest.mark.parametrize(
    "text, expected",
    [("5.18", (5, D("1.8"))), ("6.45", (6, D("4.5"))), ("5.3", (5, D(3))), ("5.375", (5, D("3.75")))],
)
def test_days_hours_shorthand(text, expected):
    assert days_hours_shorthand(text, HPD) == expected


@pytest.mark.parametrize("text", ["5.75", "6.87", "5.8", "7", "x"])
def test_not_shorthand(text):
    assert days_hours_shorthand(text, HPD) is None


def test_plain():
    assert plain(D("1.50")) == "1.5"
    assert plain(D("10")) == "10"
    assert plain(D("10.00")) == "10"


# --- calculations ----------------------------------------------------------------


@pytest.mark.parametrize(
    "total, text",
    [
        ("45", "6 days"),  # exactly 6 days, not "5 days 7.5 hrs"
        ("48.8", "6 days 3.8 hrs"),
        ("39.3", "5 days 1.8 hrs"),
        ("56.25", "7 days 3.75 hrs"),
        ("7.5", "1 day"),
        ("8.5", "1 day 1 hr"),
        ("3", "0 days 3 hrs"),
        ("0", "0 days"),
        ("44.999", "6 days"),  # rounds to 45.00 first
        ("-2", "-2 hrs"),
    ],
)
def test_days_hours_text(total, text):
    assert days_hours_text(D(total), HPD) == text


def test_no_floating_point_artefacts():
    # 0.1 + 0.2 style sums that trip up floats
    total = D("37.5") + D("0.1") + D("0.2") + D("7.2")
    assert days_hours_text(total, HPD) == "6 days"
    assert split_days_hours(D("45"), HPD) == (6, D("0.00"))


def test_compute_totals():
    t = compute_totals(D(4), D(1), D("1.8"), RULES)
    assert t.total_hours == D("39.3")
    assert t.overtime_days == D("0.24")
    assert fmt(t.total_days) == "5.24"
    assert t.days_hours == "5 days 1.8 hrs"


def test_compute_totals_incomplete():
    assert compute_totals(None, D(0), D(0), RULES) is None


@pytest.mark.parametrize(
    "value, text", [(None, ""), ("3.80", "3.8"), ("18.75", "18.75"), ("6.506666", "6.51"), ("2.005", "2.01"), ("-0", "0")]
)
def test_fmt(value, text):
    assert fmt(None if value is None else D(value)) == text
