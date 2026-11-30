import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.fighter import ATTACK, GAUGE_MAX  # noqa: E402
from pifighter.input import A, B, DOWN, LEFT, RIGHT, InputState  # noqa: E402
from pifighter.match import SUPER_FREEZE, Match  # noqa: E402

PAD = {1: (DOWN, LEFT), 2: (DOWN,), 3: (DOWN, RIGHT), 4: (LEFT,), 5: (), 6: (RIGHT,)}


def st(d=5, pressed=(), held=()):
    h = frozenset(PAD[d]) | frozenset(pressed) | frozenset(held)
    return InputState(0, h, frozenset(pressed), frozenset())


NONE = st()


def fireball(m, side=1, button=A):
    """P1(오른쪽을 봄) 기준 ↓↘→ + 버튼. P2(왼쪽을 봄)는 화면 기준 ↓↙←."""
    seq = (2, 3, 6) if side == 1 else (2, 1, 4)
    for d in seq[:-1]:
        m.tick(st(d), NONE) if side == 1 else m.tick(NONE, st(d))
    last = st(seq[-1], pressed=(button,))
    return m.tick(last, NONE) if side == 1 else m.tick(NONE, last)


class ProjectileTest(unittest.TestCase):
    def test_fireball_spawns_travels_and_hits(self):
        m = Match(x1=60, x2=180)
        fireball(m)
        self.assertEqual(m.p1.move.name, "solder_wave")
        hits = []
        for _ in range(80):
            hits += m.tick(NONE, NONE)
            if hits:
                break
        self.assertTrue(hits and hits[0].get("projectile") is not None)
        self.assertEqual(m.p2.max_hp - m.p2.hp, 70)
        self.assertEqual(m.projectiles, [])               # 맞으면 사라짐
        self.assertGreater(m.p1.gauge, 0)                  # 장풍도 게이지 충전

    def test_one_projectile_at_a_time(self):
        m = Match(x1=20, x2=228)
        fireball(m)
        for _ in range(50):                                 # 장풍 날아가는 중, 후딜 끝남
            m.tick(NONE, NONE)
        self.assertEqual(len(m.projectiles), 1)
        fireball(m)                                         # 두 번째는 나가지 않고 펀치
        self.assertNotEqual(m.p1.move.name if m.p1.move else None, "solder_wave")

    def test_projectiles_cancel(self):
        m = Match(x1=40, x2=200)
        for d1, d2 in ((2, 2), (3, 1)):
            m.tick(st(d1), st(d2))
        m.tick(st(6, pressed=(A,)), st(4, pressed=(B,)))   # 동시에 장풍
        for _ in range(80):
            m.tick(NONE, NONE)
        self.assertEqual((m.p1.hp, m.p2.hp), (m.p1.max_hp, m.p2.max_hp))
        self.assertEqual(m.projectiles, [])

    def test_breakpoint_freezes_long(self):
        m = Match(x1=60, x2=180)
        fireball(m, side=2, button=B)
        self.assertEqual(m.p2.move.name, "breakpoint")
        hits = []
        for _ in range(100):
            hits += m.tick(NONE, NONE)
            if hits:
                break
        self.assertEqual(m.p1.stun, 34)

    def test_guarded_fireball_chip(self):
        m = Match(x1=60, x2=180)
        fireball(m)
        hits = []
        for _ in range(80):
            hits += m.tick(NONE, st(6))                     # 유나 뒤(화면 →) 가드
            if hits:
                break
        self.assertTrue(hits[0]["blocked"])
        self.assertEqual(m.p2.max_hp - m.p2.hp, 10)         # 70 * 0.15


class SuperTest(unittest.TestCase):
    def test_needs_max_gauge(self):
        m = Match(x1=100, x2=140)
        m.p1.gauge = GAUGE_MAX - 1
        m.tick(st(pressed=(A, B)), NONE)
        self.assertNotEqual(m.p1.move.name, "full_reflow")

    def test_super_consumes_gauge_and_freezes(self):
        m = Match(x1=100, x2=140)
        m.p1.gauge = GAUGE_MAX
        m.tick(st(pressed=(A, B)), NONE)
        self.assertEqual((m.p1.state, m.p1.move.name, m.p1.gauge), (ATTACK, "full_reflow", 0))
        self.assertEqual(m.hitstop, SUPER_FREEZE)
        self.assertEqual(m.hud_snapshot()["super_flash"], 1)
        hp0 = m.p2.hp
        for _ in range(SUPER_FREEZE + 30):
            m.tick(NONE, NONE)
        self.assertEqual(hp0 - m.p2.hp, 300)

    def test_ab_one_pressed_other_held(self):
        m = Match(x1=100, x2=140)
        m.p2.gauge = GAUGE_MAX
        m.tick(NONE, st(pressed=(B,), held=(A,)))
        self.assertEqual(m.p2.move.name, "kernel_panic")


if __name__ == "__main__":
    unittest.main()
