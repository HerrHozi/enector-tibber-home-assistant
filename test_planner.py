import unittest
from datetime import datetime
from demo import NOW, FIRST, PRICES
from planner import STEP, DAY, intervals, plan, weekly_rows


class PlannerTests(unittest.TestCase):
    def test_running_night(self):
        p = plan(NOW, "22:00", "07:00", 225, "block", PRICES)
        self.assertEqual(p.start, FIRST)
        self.assertEqual(intervals(p.power), [(FIRST + 12*STEP, FIRST + 27*STEP)])
        self.assertAlmostEqual(p.average, 0.22)

    def test_flexible(self):
        p = plan(NOW, "22:00", "07:00", 225, "flexible", PRICES)
        self.assertEqual(len(p.power), 15)
        self.assertEqual(len(intervals(p.power)), 2)
        self.assertLess(p.average, 0.22)

    def test_manual_week(self):
        p = plan(NOW, "22:00", "07:00", None, "manual", {})
        self.assertEqual(len(p.power), 29)
        rows = weekly_rows(p.power)
        expected = {(t.isoweekday() % 7, t.hour, t.minute) for t in p.power}
        for day in range(7):
            state = None
            for i in range(96):
                key = (day, i//4, i%4*15)
                for r in rows:
                    if (r["weekday"], r["start_hour"], r["start_minute"]) == key:
                        state = r["charge_mode"]
                self.assertEqual(state, int(key in expected))

    def test_after_midnight(self):
        p = plan(FIRST + STEP, "22:00", "07:00", 225, "block", PRICES)
        self.assertEqual(p.end.hour, 7)
        self.assertEqual(p.start.date(), p.end.date())
        self.assertEqual(len(p.power), 15)

    def test_too_late(self):
        t = (NOW + DAY).replace(hour=3, minute=16)
        p = plan(t, "22:00", "07:00", 225, "block", PRICES)
        self.assertEqual(p.start, t.replace(hour=22, minute=0))
        self.assertFalse(p.power)

    def test_missing_and_invalid(self):
        for price in (None, float("nan"), float("inf")):
            p = plan(NOW, "22:00", "07:00", 225, "block", {**PRICES, FIRST: price})
            self.assertFalse(p.power)
            self.assertEqual({r["charge_mode"] for r in weekly_rows(p.power)}, {0})
        with self.assertRaises(ValueError):
            plan(NOW, "22:00", "07:00", 226, "block", PRICES)

    def test_full_day_rollover(self):
        for day in range(7):
            t = NOW.replace(hour=22, minute=1) + day*DAY
            p = plan(t, "22:00", "22:00", None, "manual", {}, rolling=True)
            self.assertEqual(p.start, t.replace(minute=0))
            self.assertEqual(len(p.power), 96)

    def test_time_change(self):
        for month, day in [(3, 28), (10, 24)]:
            t = datetime(2026, month, day, 20, tzinfo=NOW.tzinfo)
            p = plan(t, "22:00", "07:00", None, "manual", {})
            self.assertEqual(p.status, "clock change")
            self.assertFalse(p.power)
