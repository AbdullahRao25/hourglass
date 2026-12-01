"""Chat cleaning, label recognition and name matching."""

from __future__ import annotations

from datetime import datetime

import pytest
from helpers import team

from team_hours.core import Field, Member
from team_hours.core.chat import clean_content, is_noise, parse_stamp, split_messages
from team_hours.core.fields import is_ignorable_label, normalise_label, parse_line
from team_hours.core.names import clean_written_name, match_name, normalise_name

# --- chat --------------------------------------------------------------------


@pytest.mark.parametrize(
    "line, sender, stamp",
    [
        ("[01/12/2026, 09:14] Moaiz: hello", "Moaiz", datetime(2026, 12, 1, 9, 14)),
        ("[01/12/2026, 09:14:22] Moaiz: hello", "Moaiz", datetime(2026, 12, 1, 9, 14, 22)),
        ("[09:14, 01/12/2026] Moaiz: hello", "Moaiz", datetime(2026, 12, 1, 9, 14)),
        ("01/12/2026, 09:14 - Moaiz: hello", "Moaiz", datetime(2026, 12, 1, 9, 14)),
        ("12/13/26, 9:14 pm - Moaiz: hello", "Moaiz", datetime(2026, 12, 13, 21, 14)),
        ("[01/12/2026, 09:14] ~ Moaiz 😀: hello", "Moaiz", datetime(2026, 12, 1, 9, 14)),
    ],
)
def test_chat_prefixes(line, sender, stamp):
    (msg,) = split_messages(line)
    assert msg.sender == sender
    assert msg.timestamp == stamp
    assert msg.lines == ["hello"]


def test_slack_header_and_email_headers():
    text = (
        "Moaiz  9:14 AM\nfirst\n"
        "From: \"Salman\" <salman@example.com>\nsecond\n"
        "From: danish.ali@example.com\nthird\n"
        "On Mon, 30 Nov 2026 at 09:14, Zubair <z@example.com> wrote:\nfourth\n"
        "From: 23 Nov"
    )
    msgs = split_messages(text)
    assert [(m.sender, m.lines) for m in msgs] == [
        ("Moaiz", ["first"]),
        ("Salman", ["second"]),
        ("danish ali", ["third"]),
        ("Zubair", ["fourth", "From: 23 Nov"]),
    ]


def test_text_before_any_prefix_has_no_sender():
    msgs = split_messages("\n\nhello\n[01/12/2026, 09:14] Moaiz: hi")
    assert msgs[0].sender is None and msgs[0].lines == ["hello"]


@pytest.mark.parametrize(
    "line, cleaned",
    [
        ("*Name:* Zubair 👋", "Name: Zubair"),
        ("• Paid leave: nil", "Paid leave: nil"),
        ("- Working days: 5", "Working days: 5"),
        ("> > Overtime: 3", "Overtime: 3"),
        ("1) Name: Salman", "Name: Salman"),
        ("_Overtime_: 2 ~hrs~", "Overtime: 2 hrs"),
        ("Overtime: 2 (edited)", "Overtime: 2"),
        ("`code`", "code"),
    ],
)
def test_clean_content(line, cleaned):
    assert clean_content(line) == cleaned


@pytest.mark.parametrize(
    "line",
    [
        "Sent from my iPhone", "Get Outlook for Android", "---------- Forwarded message ---------",
        "Begin forwarded message:", "-----Original Message-----", "<Media omitted>", "image omitted",
        "This message was deleted", "Subject: hours", "To: team",
    ],
)
def test_noise_lines(line):
    assert is_noise(line)


def test_bad_stamp():
    assert parse_stamp("31/31/2026 25:99") is None
    assert parse_stamp("09:14") is None
    assert parse_stamp("2026-12-01 09:14") == datetime(2026, 12, 1, 9, 14)


def test_unicode_dashes_and_spaces_normalised():
    (msg,) = split_messages("Working days : 23 – 27 Nov")
    assert msg.lines == ["Working days : 23 - 27 Nov"]


# --- fields -------------------------------------------------------------------


def _fields(line, learned=None):
    return [(h.field, h.value) for h in parse_line(line, learned).hits]


def test_one_line_all_fields():
    line = "Name: Zubair Working days: 5 Paid Leaves: 0 Overtime: 2.5 days Total days including overtime & Paid leaves: 7.5 Days"
    assert _fields(line) == [
        (Field.NAME, "Zubair"),
        (Field.WORKING_DAYS, "5"),
        (Field.PAID_LEAVE, "0"),
        (Field.OVERTIME, "2.5 days"),
        (Field.TOTAL, "7.5 Days"),
    ]


@pytest.mark.parametrize(
    "line, field, value",
    [
        ("Total days including overtime & Paid leaves : 5.18", Field.TOTAL, "5.18"),
        ("Grand total = 6 days", Field.TOTAL, "6 days"),
        ("Days worked this week: 5", Field.WORKING_DAYS, "5"),
        ("Working hours: 37.5", Field.WORKING_DAYS, "37.5"),
        ("No. of paid leaves: 1", Field.PAID_LEAVE, "1"),
        ("A/L - 1", Field.PAID_LEAVE, "1"),
        ("O.T.: 3", Field.OVERTIME, "3"),
        ("Overtime (hrs): 3", Field.OVERTIME, "3"),
        ("Overtime", Field.OVERTIME, ""),
        ("Employee name: Salman", Field.NAME, "Salman"),
    ],
)
def test_label_variations(line, field, value):
    assert _fields(line) == [(field, value)]


def test_unit_hints():
    (hit,) = parse_line("Overtime days: 2").hits
    assert hit.unit_hint == "d"
    (hit,) = parse_line("Total hours: 51.5").hits
    assert hit.unit_hint == "h"
    (hit,) = parse_line("Paid leave hours: 3.75").hits
    assert hit.unit_hint == "h"


@pytest.mark.parametrize("line", ["Days are long", "Leave it with me", "OT is fine", "Thanks", "Overtime was great"])
def test_chat_text_is_not_a_label(line):
    assert parse_line(line).hits == []


def test_unknown_labels():
    assert parse_line("Weekend hours: 4").unknown == [("Weekend hours", "4")]
    assert parse_line("Casual leave: 1").unknown == [("Casual leave", "1")]
    assert parse_line("Sick leave: 1").unknown == [("Sick leave", "1")]
    assert parse_line("Phone: 0300 1234567").unknown == []
    assert parse_line("Weekend: lots").unknown == []


def test_comment_line():
    lp = parse_line("Note: overtime: 3 hrs was on Saturday")
    assert lp.comment == "overtime: 3 hrs was on Saturday" and lp.hits == []


def test_learned_label_and_normalise():
    assert normalise_label("  Weekend   Hours : ") == "weekend hours"
    assert _fields("Weekend hours: 4", {"weekend hours": Field.OVERTIME}) == [(Field.OVERTIME, "4")]
    assert _fields("Weekend hours: 4", {"weekend hours": Field.IGNORE}) == []
    assert is_ignorable_label("Tel") and is_ignorable_label("https") and not is_ignorable_label("Weekend hours")


def test_empty_line():
    assert parse_line("   ").hits == []


# --- names ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "written, member, kind",
    [
        ("Muhammad Awwab Riaz", "Muhammad Awwab Riaz", "exact"),
        ("abdullah", "Abdullah", "exact"),
        ("Awwab", "Muhammad Awwab Riaz", "partial"),
        ("Awwab Riaz", "Muhammad Awwab Riaz", "partial"),
        ("M. Awwab", "Muhammad Awwab Riaz", "partial"),
        ("Zubiar", "Zubair", "partial"),
        ("Danish", "Danish Ali", "partial"),
        ("Salman bhai", "Salman", "exact"),
        ("Muhamad Awab Riaz", "Muhammad Awwab Riaz", "partial"),
        ("Mo aiz", "Moaiz", "fuzzy"),
    ],
)
def test_name_matches(written, member, kind):
    m = match_name(written, team())
    assert (m.member, m.kind) == (member, kind)
    assert m.confident


def test_unknown_and_empty_names():
    assert match_name("Bilal", team()).kind == "unknown"
    assert match_name("!!!", team()).kind == "unknown"
    assert match_name("M", team()).kind == "unknown"


def test_ambiguous_name():
    m = match_name("Ali", team(Member("Ali Raza")))
    assert m.kind == "ambiguous" and set(m.candidates) == {"Danish Ali", "Ali Raza"}


def test_inactive_member():
    roster = [Member("Salman", active=False), Member("Zubair")]
    m = match_name("Salman", roster)
    assert (m.kind, m.member) == ("inactive", "Salman")
    assert not m.confident


def test_alias():
    m = match_name("Moaiz Khan", [Member("Moaiz", aliases=("Moaiz Khan",))])
    assert m.kind == "alias"


def test_name_cleaning():
    assert normalise_name("Dr. Zubair (team lead)") == "zubair"
    assert clean_written_name("Salman (late, sorry)!") == "Salman"
    assert clean_written_name("is Salman.") == "Salman"
