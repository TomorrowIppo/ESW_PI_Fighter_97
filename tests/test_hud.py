import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from PIL import Image, ImageDraw  # noqa: E402

from pifighter.hud import HUD, TRAIL_DELAY  # noqa: E402
from pifighter.input import A, InputState  # noqa: E402
from pifighter.match import Match  # noqa: E402

NONE = InputState(0, frozenset(), frozenset(), frozenset())
PUNCH = InputState(0, frozenset((A,)), frozenset((A,)), frozenset())


class HudTest(unittest.TestCase):
    def test_timer_counts_down(self):
        m = Match()
        self.assertEqual(m.seconds_left, 99)
        for _ in range(60):
            m.tick(NONE, NONE)
        self.assertEqual(m.seconds_left, 98)
        for _ in range(60 * 98):
            m.tick(NONE, NONE)
        self.assertEqual(m.seconds_left, 0)
        self.assertEqual(m.time_left, 0)

    def test_gauge_charges_on_hit(self):
        m = Match(x1=100, x2=140)
        m.tick(PUNCH, NONE)
        for _ in range(10):
            m.tick(NONE, NONE)
        self.assertGreater(m.p1.gauge, m.p2.gauge)
        self.assertGreater(m.p2.gauge, 0)

    def test_draw_and_trail(self):
        hud = HUD()
        img = Image.new("RGB", (240, 240))
        d = ImageDraw.Draw(img)
        m = Match(x1=100, x2=140)
        hud.draw(img, d, m.hud_snapshot())
        m.p2.hp -= 300
        snap = m.hud_snapshot()
        hud.draw(img, d, snap)
        trail = hud._trail[2][0]
        self.assertAlmostEqual(trail, 1.0)              # 맞은 직후엔 잔상이 남음
        snap["tick"] += TRAIL_DELAY + 200
        hud.draw(img, d, snap)
        self.assertAlmostEqual(hud._trail[2][0], m.p2.hp / m.p2.max_hp)   # 따라 줄어듦


if __name__ == "__main__":
    unittest.main()
