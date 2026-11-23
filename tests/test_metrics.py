import csv
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.metrics import FpsCounter, FrameLogger  # noqa: E402


class FpsCounterTest(unittest.TestCase):
    def test_steady_rate(self):
        c = FpsCounter(window=0.5)
        for i in range(60):
            c.frame(now=i / 45.0)          # 45FPS
        self.assertAlmostEqual(c.fps, 45.0, delta=0.5)

    def test_toggle(self):
        c = FpsCounter()
        c.toggle()
        self.assertFalse(c.enabled)
        c.draw(None, None)                 # 꺼져 있으면 아무것도 그리지 않음 (draw 객체 불필요)


class FrameLoggerTest(unittest.TestCase):
    def test_save_and_summary(self):
        log = FrameLogger("unit", meta={"spi_mhz": 64})
        for i in range(10):
            log.log(i, 0.5, 1.0, 20.0, 21.5, 45.0)
        with tempfile.TemporaryDirectory() as d:
            p = log.save(os.path.join(d, "frames", "f.csv"))
            with open(p) as f:
                rows = list(csv.reader(f))
            self.assertEqual(rows[0], list(FrameLogger.FIELDS))
            self.assertEqual(len(rows), 11)
            sp = os.path.join(d, "summary.csv")
            log.append_summary(sp, {"tick_hz": 60.0})
            log.append_summary(sp, {"tick_hz": 60.0})
            with open(sp) as f:
                srows = list(csv.DictReader(f))
            self.assertEqual(len(srows), 2)
            self.assertEqual(srows[0]["stage"], "unit")
            self.assertEqual(float(srows[0]["send_ms"]), 20.0)


if __name__ == "__main__":
    unittest.main()
