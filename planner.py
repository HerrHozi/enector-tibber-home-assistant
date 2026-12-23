"""Offline reference for local quarter-hour charging. No device I/O."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite

STEP = timedelta(minutes=15)
DAY = timedelta(days=1)


@dataclass(frozen=True)
class Plan:
    start: datetime
    end: datetime
    power: tuple[datetime, ...]
    status: str
    average: float | None = None  # EUR/kWh


def quarter(clock):
    """Convert HH:MM to a quarter index from 0 to 95."""
    h, m = map(int, clock.split(":"))
    if h not in range(24) or m not in (0, 15, 30, 45):
        raise ValueError("Use a quarter-hour boundary.")
    return h * 4 + m // 15


def plan(now, earliest, ready, minutes, mode, prices, *, rolling=False):
    """Use aware local datetimes and EUR/kWh. Rolling resumes a full-day cycle."""
    if now.utcoffset() is None or mode not in ("block", "flexible", "manual"):
        raise ValueError("Supply local time with a zone and a supported mode.")
    q = quarter(earliest)
    size = (quarter(ready) - q) % 96 or 96
    if mode != "manual" and (type(minutes) is not int or minutes <= 0
                             or minutes % 15 or minutes > size * 15):
        raise ValueError("Duration must fit and use whole quarters.")
    count = size if mode == "manual" else minutes // 15
    anchor = now.replace(hour=q // 4, minute=q % 4 * 15, second=0,
                         microsecond=0, fold=0)
    if anchor > now:
        anchor -= DAY
    deadline = anchor + size * STEP
    first = now.replace(minute=now.minute // 15 * 15, second=0, microsecond=0)
    if first < now:
        first += STEP
    if size == 96 and rolling:
        first = anchor
    elif (size == 96 and now > anchor) or first >= deadline or (
            mode != "manual" and first + count * STEP > deadline):
        first = anchor + DAY
        deadline = first + size * STEP

    slots = tuple(first + i * STEP for i in range((deadline - first) // STEP))
    if any(t.utcoffset() != (t + STEP).utcoffset() or
           t.replace(fold=0).utcoffset() != t.replace(fold=1).utcoffset()
           for t in slots):
        return Plan(first, deadline, (), "clock change")
    if mode == "manual":
        return Plan(first, deadline, slots, "manual")
    if any(type(prices.get(t)) not in (float, int) or
           not isfinite(prices[t]) for t in slots):
        return Plan(first, deadline, (), "incomplete prices")
    if mode == "block":
        blocks = (slots[i:i + count] for i in range(len(slots) - count + 1))
        chosen = min(blocks, key=lambda group: round(sum(prices[t] for t in group), 9))
    else:
        chosen = tuple(sorted(sorted(slots, key=prices.get)[:count]))
    return Plan(first, deadline, chosen, mode, sum(prices[t] for t in chosen) / count)


def intervals(slots):
    """Merge adjacent quarters into half-open intervals."""
    result = []
    for t in sorted(slots):
        if result and result[-1][1] == t:
            result[-1] = (result[-1][0], t + STEP)
        else:
            result.append((t, t + STEP))
    return result


def weekly_rows(slots):
    """Encode local changes, Sunday 0. Review before using with any firmware."""
    points = {(t.isoweekday() % 7, t.hour * 4 + t.minute // 15) for t in slots}
    rows = []
    for day in range(7):
        last = None
        for q in range(96):
            state = int((day, q) in points)
            if state != last:
                rows.append(dict(weekday=day, start_hour=q // 4,
                                 start_minute=q % 4 * 15, charge_mode=state))
                last = state
    return rows
