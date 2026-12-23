"""ENECTOR quarter-hour plans in local KSEM time."""

from datetime import timedelta
from math import isfinite

STEP = timedelta(minutes=15)
CLOCK = [f"{i // 4:02}:{i % 4 * 15:02}" for i in range(97)]
FIELDS = {
    "art": ("Strategy", ["Tibber · Block", "Tibber · Flexible", "Manual"]),
    "start": ("Earliest", CLOCK[:-1]),
    "end": ("Deadline", CLOCK[:-1]),
    "duration": ("Duration", CLOCK[1:]),
}
DEFAULT = dict(art=FIELDS["art"][1][0], start="22:00", end="07:00", duration="02:00")


def window(cfg, now, *, remaining=True):
    start = (
        now.replace(hour=0, minute=0, second=0, microsecond=0)
        + CLOCK.index(cfg["start"]) * STEP
    )
    if start < now:
        start += timedelta(days=1)
    n = (CLOCK.index(cfg["end"]) - CLOCK.index(cfg["start"])) % 96 or 96
    count = n if cfg["art"] == "Manual" else CLOCK.index(cfg["duration"])
    if count > n:
        raise ValueError("Duration exceeds the window.")
    if remaining and n < 96:
        previous = start - timedelta(days=1)
        deadline = previous + n * STEP
        if previous <= now < deadline:
            first = now.replace(minute=now.minute // 15 * 15, second=0, microsecond=0)
            if first < now:
                first += STEP
            left = (deadline - first) // STEP
            if cfg["art"] == "Manual" and left:
                return first, deadline, left
            if left >= count:
                return first, deadline, count
    return start, start + n * STEP, count


def choose(cfg, start, end, count, prices):
    slots = [start + i * STEP for i in range((end - start) // STEP)]
    if any(
        t.utcoffset() != (t + STEP).utcoffset()
        or t.replace(fold=1).utcoffset() != t.utcoffset()
        for t in slots
    ):
        return [], "Clock change · locked"
    if cfg["art"] == "Manual":
        return slots, "Manual"
    if any(t not in prices or not isfinite(prices[t]) for t in slots):
        return [], "Incomplete prices · locked"
    if cfg["art"] == "Tibber · Block":
        chosen = min(
            (slots[i : i + count] for i in range(len(slots) - count + 1)),
            key=lambda block: round(sum(prices[t] for t in block), 9),
        )
    else:
        chosen = sorted(sorted(slots, key=prices.get)[:count])
    return chosen, f"Ø {sum(prices[t] for t in chosen) * 100 / count:.2f} ct/kWh"


def schedule(slots):
    points = {(t.isoweekday() % 7, t.hour * 4 + t.minute // 15) for t in slots}
    rows = []
    for day in range(7):
        last = None
        for q in range(96):
            mode = int((day, q) in points)
            if mode != last:
                rows.append(
                    dict(
                        weekday=day,
                        start_hour=q // 4,
                        start_minute=q % 4 * 15,
                        charge_mode=mode,
                    )
                )
            last = mode
    return rows


def intervals(slots):
    blocks = []
    for t in slots:
        if blocks and blocks[-1][1] == t:
            blocks[-1][1] += STEP
        else:
            blocks.append([t, t + STEP])
    return ", ".join(f"{a:%d.%m. %H:%M}–{b:%H:%M}" for a, b in blocks)
