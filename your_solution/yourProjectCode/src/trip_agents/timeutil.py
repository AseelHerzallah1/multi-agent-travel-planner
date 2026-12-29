from __future__ import annotations

import calendar
import datetime as dt

DOW = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def parse_date(value: str) -> dt.date:
    return dt.date.fromisoformat(value)


def dow(value: str | dt.date) -> str:
    date = value if isinstance(value, dt.date) else parse_date(value)
    return DOW[date.weekday()]


def tmin(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def fmt_min(minutes: int) -> str:
    minutes = max(0, minutes)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def add_months(date: dt.date, months: int) -> dt.date:
    year, month0 = divmod(date.month - 1 + months, 12)
    year += date.year
    month = month0 + 1
    last = calendar.monthrange(year, month)[1]
    return dt.date(year, month, min(date.day, last))


def daterange(start: str, end: str) -> list[str]:
    cur = parse_date(start)
    last = parse_date(end)
    out: list[str] = []
    while cur <= last:
        out.append(cur.isoformat())
        cur += dt.timedelta(days=1)
    return out


def nights_between(start: str, end: str) -> int:
    return (parse_date(end) - parse_date(start)).days
