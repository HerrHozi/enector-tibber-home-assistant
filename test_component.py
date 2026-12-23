"""Offline checks for the distributable component. No device or HA required."""

import json
import runpy
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent
COMPONENT = ROOT / "custom_components" / "enector_tibber"
q = runpy.run_path(str(COMPONENT / "quarter.py"))


class ComponentTests(unittest.TestCase):
    def test_package(self):
        for path in COMPONENT.glob("*.py"):
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        for path in COMPONENT.rglob("*.json"):
            json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(
            json.loads((COMPONENT / "manifest.json").read_text())["domain"],
            COMPONENT.name,
        )
        dashboard = json.loads(
            (ROOT / "dashboard/wallbox.yaml").read_text(encoding="utf-8")
        )
        self.assertEqual([v["path"] for v in dashboard["views"]], ["wallbox", "today"])

    def setUp(self):
        self.now = datetime(2026, 1, 5, 23, 35, tzinfo=timezone.utc)
        self.cfg = dict(q["DEFAULT"], duration="00:30")
        self.start, self.end, self.n = q["window"](self.cfg, self.now)
        self.times = [self.start + i * q["STEP"] for i in range(29)]
        self.prices = dict.fromkeys(self.times, 0.30)
        for i, price in ((0, -0.02), (1, 0.05), (7, -0.01)):
            self.prices[self.times[i]] = price

    def choose(self):
        return q["choose"](self.cfg, self.start, self.end, self.n, self.prices)[0]

    def test_night_and_modes(self):
        self.assertEqual(self.start.strftime("%H:%M"), "23:45")
        self.assertEqual(self.choose(), self.times[:2])
        self.cfg["art"] = "Tibber · Flexible"
        self.assertEqual(self.choose(), [self.times[0], self.times[7]])
        self.cfg["art"] = "Manual"
        self.assertEqual(self.choose(), self.times)

    def test_gaps_and_nonfinite(self):
        self.prices[self.start] = float("nan")
        self.assertFalse(self.choose())
        del self.prices[self.start]
        self.assertFalse(self.choose())
        self.assertEqual([r["charge_mode"] for r in q["schedule"]([])], [0] * 7)

    def test_same_time(self):
        start, end, count = q["window"](
            dict(self.cfg, end="22:00", art="Manual"), self.now
        )
        self.assertEqual(end - start, timedelta(days=1))
        self.assertEqual(count, 96)

    def test_weekly_readback(self):
        rows = q["schedule"](self.choose())
        expected = {
            (t.isoweekday() % 7, t.hour * 4 + t.minute // 15) for t in self.choose()
        }
        for day in range(7):
            changes = {
                r["start_hour"] * 4 + r["start_minute"] // 15: r["charge_mode"]
                for r in rows
                if r["weekday"] == day
            }
            self.assertIn(0, changes)
            mode = None
            for slot in range(96):
                mode = changes.get(slot, mode)
                self.assertEqual(mode, int((day, slot) in expected))
