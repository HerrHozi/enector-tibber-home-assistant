"""Compare three strategies on a synthetic winter night."""
from datetime import datetime
from zoneinfo import ZoneInfo
from planner import STEP, intervals, plan, weekly_rows

NOW = datetime(2026, 1, 13, 23, 35, tzinfo=ZoneInfo("Europe/Berlin"))
FIRST = NOW.replace(minute=45)
PRICES = {FIRST + i * STEP: (0.18 if i == 0 else
                             0.22 if 12 <= i < 27 else 0.38)
          for i in range(29)}

if __name__ == "__main__":
    for strategy in ("block", "flexible", "manual"):
        p = plan(NOW, "22:00", "07:00", 225, strategy, PRICES)
        print(strategy.upper(), len(p.power), "quarters")
        for a, b in intervals(p.power):
            print(f"  {a:%a %H:%M} to {b:%a %H:%M}")
        if p.average is not None:
            print(f"  {p.average * 100:.2f} ct/kWh")
        print("  Weekly transitions including midnight", len(weekly_rows(p.power)))
