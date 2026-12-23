"""Synthetic EVSE frames. Run without Home Assistant."""

import runpy
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


def decoder(component):
    pkg = types.ModuleType("fixture")
    pkg.__path__ = [str(component)]
    with patch.dict(sys.modules, {"fixture": pkg}):
        return runpy.run_path(
            str(component / "protocol.py"), run_name="fixture.protocol"
        )["wallbox"]


def number(value):
    out = bytearray()
    while value >= 128:
        out.append(128 | (value & 127))
        value >>= 7
    return bytes(out) + bytes([value])


def message(tag, data):
    return bytes([8 * tag + 2]) + number(len(data)) + data


def frame(*values):
    codes = (0x100010400FF, 0x1001F0400FF, 0x100330400FF, 0x100470400FF)
    body = b"".join(
        message(4, b"\x08" + number(code) + b"\x10" + number(value))
        for code, value in zip(codes, values)
        if value is not None
    )
    return message(1, message(2, body))


decode = decoder(Path(__file__).parent / "custom_components" / "enector_tibber")


class Phases(unittest.TestCase):
    def test_three_phases(self):
        data = decode(frame(10350000, 14000, 15000, 16000))
        for i, current in enumerate((14, 15, 16), 1):
            self.assertEqual(data[f"evse_current_l{i}"], current)
            self.assertAlmostEqual(data[f"evse_estimate_l{i}"], current * 230)

    def test_single_phase_and_idle(self):
        for power in (0, 3200000):
            data = decode(frame(power, 0, 14000 if power else 0, 0))
            self.assertEqual(data["evse_estimate_l2"], power / 1000)
            self.assertEqual(data["evse_estimate_l1"], 0)

    def test_incomplete_or_inconsistent(self):
        for values in ((1000, 2000, 3000), (None, 1, 2, 3), (1000, 0, 0, 0)):
            self.assertFalse(any("estimate" in k for k in decode(frame(*values))))
