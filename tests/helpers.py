"""Shared helpers for the tests."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from team_hours.core import DEFAULT_TEAM, Member, Rules, read_submissions
from team_hours.core.dates import Week

WEEK = Week(date(2026, 11, 23))  # Mon 23 – Sun 29 November 2026
RULES = Rules()
FIXTURES = Path(__file__).parent / "fixtures"


def team(*extra: Member) -> list[Member]:
    return [Member(n) for n in DEFAULT_TEAM] + list(extra)


def read(text: str, roster: list[Member] | None = None, **kwargs):
    return read_submissions(text, roster or team(), WEEK, RULES, **kwargs)


def one(text: str, **kwargs):
    rows = read(text, **kwargs).active_rows
    assert len(rows) == 1, f"expected 1 row, got {len(rows)}: {[r.display_name for r in rows]}"
    return rows[0]


def D(value) -> Decimal:
    return Decimal(str(value))


def live_codes(row) -> set[str]:
    return {n.code for n in row.notes if n.live}
