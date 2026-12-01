"""Milestone 1 demo: read the real fixtures and print the review table.

Run from the project folder:  .venv\\Scripts\\python tools\\demo_m1.py [file]
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from team_hours.core import DEFAULT_TEAM, Level, Member, Rules, compute_totals, fmt, read_submissions  # noqa: E402
from team_hours.core.dates import Week  # noqa: E402

WEEK = Week(date(2026, 11, 23))
COLOURS = {"OK": "GREEN", "Interpreted": "AMBER", "Needs attention": "RED"}


def show(path: Path) -> None:
    roster = [Member(n) for n in DEFAULT_TEAM]
    rules = Rules()
    result = read_submissions(path.read_text(encoding="utf-8"), roster, WEEK, rules)
    print(f"\n=== {path.name}  (week {WEEK.long_label}) ===\n")
    header = f"{'Person':<22}{'WD':>5}{'PL':>5}{'OT h':>8}{'Total h':>9}  {'Total (Days + Hours)':<18}  Status"
    print(header)
    print("-" * len(header))
    order = {name: i for i, name in enumerate(DEFAULT_TEAM)}
    rows = sorted(result.active_rows, key=lambda r: order.get(r.member, 99))
    for row in rows:
        t = compute_totals(row.working_days, row.paid_leave, row.overtime_hours, rules)
        total = fmt(t.total_hours) if t else "?"
        text = t.days_hours if t else "?"
        print(
            f"{row.display_name:<22}{fmt(row.working_days):>5}{fmt(row.paid_leave):>5}"
            f"{fmt(row.overtime_hours):>8}{total:>9}  {text:<18}  {COLOURS[row.status.value]}"
        )
        for note in row.notes:
            if note.live and note.level is not Level.INFO or note.code in ("total_read", "overtime_converted"):
                print(f"{'':<4}[{note.level.value}] {note.text}")
    if result.ignored:
        print(f"\nIgnored (no figures): {len(result.ignored)} block(s)")


if __name__ == "__main__":
    files = [Path(a) for a in sys.argv[1:]] or [
        ROOT / "tests" / "fixtures" / "real_submissions.txt",
        ROOT / "tests" / "fixtures" / "whatsapp_combined.txt",
    ]
    for f in files:
        show(f)
