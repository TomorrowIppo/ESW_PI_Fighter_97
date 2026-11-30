import os
import sys
import unittest
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.cpu import CPUController  # noqa: E402
from pifighter.input import A, LEFT, RIGHT, UP, InputState  # noqa: E402
from pifighter.match import Match  # noqa: E402
from pifighter.replay import state_digest  # noqa: E402

NONE = InputState(0, frozenset(), frozenset(), frozenset())


class CPUTest(unittest.TestCase):
    def collect(self, ticks, p1_input, **kw):
        m = Match(p2=kw.get("p2", "yuna"))
        cpu = CPUController(level=kw.get("level", 1), seed=kw.get("seed", 1))
        used = Counter()
        prev = None
        for n in range(ticks):
            i2 = cpu(n, m.p2, m.p1)
            if cpu.last != prev and cpu.last:
                used[cpu.last] += 1
            prev = cpu.last if cpu.plan else None
            m.tick(p1_input(n, m), i2)
            if m.winner is not None:
                m.reset_round()
        return m, used

    def test_mixes_actions(self):
        """가만히 있는 상대에게도 한 가지만 반복하지 않는다."""
        _, used = self.collect(3600, lambda n, m: NONE)
        self.assertGreaterEqual(len(used), 4)
        self.assertIn("walk_in", used)
        self.assertIn("poke", used)

    def test_guards_against_attacks(self):
        def puncher(n, m):
            return InputState(n, frozenset((A,)), frozenset((A,)), frozenset()) if n % 25 == 0 else NONE
        m, used = self.collect(2400, puncher, level=3)
        self.assertGreater(used["guard"], 0)

    def test_anti_air_against_jumps(self):
        def jumper(n, m):
            if n % 70 == 0:
                d = RIGHT if m.p1.facing > 0 else LEFT
                return InputState(n, frozenset((UP, d)), frozenset(), frozenset())
            return NONE
        _, used = self.collect(3600, jumper, level=3, p2="kangcheol")
        self.assertGreater(used["anti_air"], 0)

    def test_fireball_from_far(self):
        m = Match(x1=20, x2=220, p2="kangcheol")
        cpu = CPUController(level=2, seed=3)
        fired = False
        for n in range(600):
            m.tick(NONE, cpu(n, m.p2, m.p1))
            fired |= bool(m.projectiles)
            m.p1.x = 20                      # 멀리 붙잡아 둠
        self.assertTrue(fired)

    def test_same_seed_same_play(self):
        a, _ = self.collect(1200, lambda n, m: NONE, seed=7)
        b, _ = self.collect(1200, lambda n, m: NONE, seed=7)
        self.assertEqual(state_digest(a), state_digest(b))


if __name__ == "__main__":
    unittest.main()
