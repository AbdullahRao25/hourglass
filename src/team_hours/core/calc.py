"""The calculations, done in exact decimal arithmetic.

Total Hours = (Working Days + Paid Leave Days) x hours per day + Overtime Hours
Total Days = Total Hours / hours per day
Overtime (Days) = Overtime Hours / hours per day
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal

from .models import Rules

CENT = Decimal("0.01")


def q2(value: Decimal) -> Decimal:
    """Round to 2 decimal places, halves rounding up (as Excel's ROUND does)."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def fmt(value: Decimal | None) -> str:
    """Display a number rounded to 2 dp without trailing zeros: 3.80 -> "3.8"."""
    if value is None:
        return ""
    q = q2(value)
    if q == q.to_integral_value():
        return str(int(q))
    return format(q.normalize(), "f")


def total_hours(working_days: Decimal, paid_leave: Decimal, overtime_hours: Decimal, hours_per_day: Decimal) -> Decimal:
    return (working_days + paid_leave) * hours_per_day + overtime_hours


def split_days_hours(total: Decimal, hours_per_day: Decimal) -> tuple[int, Decimal]:
    """Whole days and remaining hours, after rounding the total to 2 dp."""
    t = q2(total)
    days = int((t / hours_per_day).to_integral_value(rounding=ROUND_FLOOR))
    rest = q2(t - days * hours_per_day)
    if rest >= hours_per_day:  # guard; can't normally happen
        days += 1
        rest -= hours_per_day
    return days, rest


def days_hours_text(total: Decimal, hours_per_day: Decimal) -> str:
    """'6 days 3.8 hrs', or '6 days' when there's no remainder."""
    if total < 0:
        return f"{fmt(total)} hrs"
    days, hours = split_days_hours(total, hours_per_day)
    day_word = "day" if days == 1 else "days"
    if hours == 0:
        return f"{days} {day_word}"
    hour_word = "hr" if hours == 1 else "hrs"
    return f"{days} {day_word} {fmt(hours)} {hour_word}"


@dataclass(frozen=True)
class Totals:
    working_days: Decimal
    paid_leave: Decimal
    overtime_hours: Decimal
    overtime_days: Decimal
    total_hours: Decimal
    total_days: Decimal
    days_hours: str


def compute_totals(
    working_days: Decimal | None,
    paid_leave: Decimal | None,
    overtime_hours: Decimal | None,
    rules: Rules,
) -> Totals | None:
    if working_days is None or paid_leave is None or overtime_hours is None:
        return None
    hpd = rules.hours_per_day
    hours = total_hours(working_days, paid_leave, overtime_hours, hpd)
    return Totals(
        working_days=working_days,
        paid_leave=paid_leave,
        overtime_hours=overtime_hours,
        overtime_days=overtime_hours / hpd,
        total_hours=hours,
        total_days=hours / hpd,
        days_hours=days_hours_text(hours, hpd),
    )
