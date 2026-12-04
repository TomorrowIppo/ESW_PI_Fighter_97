import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.combat import hitbox, hurtbox  # noqa: E402
from pifighter.fighter import ACTIVE, DOWN, GUARD, HIT, IDLE  # noqa: E402
from pifighter.input import A, B, DOWN as J_DOWN, LEFT, RIGHT, UP, InputState  # noqa: E402
from pifighter.match import Match  # noqa: E402


def inp(*held, pressed=()):
    return InputState(0, frozenset(held) | frozenset(pressed), frozenset(pressed), frozenset())


NONE = inp()


class CombatTest(unittest.TestCase):
    def setUp(self):
        # 강철(P1) 오른쪽을 봄, 유나(P2) 왼쪽을 봄, 펀치가 닿는 거리
        self.m = Match(x1=100, x2=140)

    def run_ticks(self, n, i1=NONE, i2=NONE):
        hits = []
        for _ in range(n):
            hits += self.m.tick(i1, i2)
        return hits

    def test_hitbox_only_in_active(self):
        p1 = self.m.p1
        self.m.tick(inp(pressed=(A,)), NONE)
        boxes = []
        for _ in range(p1.moves["punch"].total):
            boxes.append(hitbox(p1) is not None or p1.move_hit)
            self.m.tick(NONE, NONE)
        self.assertFalse(any(boxes[:4]))          # 발생 구간엔 판정 없음

    def test_punch_hit_reduces_hp_once(self):
        hp0 = self.m.p2.hp
        self.m.tick(inp(pressed=(A,)), NONE)
        hits = self.run_ticks(20)
        self.assertEqual(len(hits), 1)             # 지속 3틱이어도 한 번만
        self.assertEqual(self.m.p2.hp, hp0 - 60)
        self.assertGreater(self.m.p2.x, 140)       # 뒤로 밀림

    def test_hitstun_then_recover(self):
        self.m.tick(inp(pressed=(A,)), NONE)
        states = []
        for _ in range(30):
            self.m.tick(NONE, NONE)
            states.append(self.m.p2.state)
        self.assertIn(HIT, states)
        self.assertEqual(states[-1], IDLE)

    def test_guard_reduces_damage(self):
        hp0 = self.m.p2.hp
        back = RIGHT                               # 유나는 왼쪽을 보므로 오른쪽이 뒤
        self.m.tick(inp(pressed=(A,)), inp(back))
        hits = self.run_ticks(20, NONE, inp(back))
        self.assertEqual(len(hits), 1)
        self.assertTrue(hits[0]["blocked"])
        dmg = hp0 - self.m.p2.hp
        self.assertEqual(dmg, 9)                   # 60 * 0.15
        self.assertLess(dmg, 60)

    def test_guard_pushes_more_than_hit(self):
        m_hit = Match(x1=100, x2=140)
        m_hit.tick(inp(pressed=(A,)), NONE)
        for _ in range(10):
            m_hit.tick(NONE, NONE)
        self.m.tick(inp(pressed=(A,)), inp(RIGHT))
        for _ in range(10):
            self.m.tick(NONE, inp(RIGHT))
        self.assertGreater(self.m.p2.x, m_hit.p2.x)

    def test_low_needs_crouch_guard(self):
        # 서서 가드 -> 앉은 킥(하단)은 맞음
        self.m.tick(inp(J_DOWN, pressed=(B,)), inp(RIGHT))
        hits = self.run_ticks(15, NONE, inp(RIGHT))
        self.assertFalse(hits[0]["blocked"])
        self.assertEqual(self.m.p2.state, DOWN)    # 앉은 킥은 다운
        # 앉아 가드(↘ = 유나 기준 ↙) -> 막힘
        m = Match(x1=100, x2=140)
        m.tick(inp(J_DOWN, pressed=(B,)), inp(RIGHT, J_DOWN))
        hits = []
        for _ in range(15):
            hits += m.tick(NONE, inp(RIGHT, J_DOWN))
        self.assertTrue(hits[0]["blocked"])

    def test_cannot_guard_in_air(self):
        self.m.p2.x = 135
        self.m.tick(NONE, inp(UP))                 # 유나 점프
        self.m.tick(inp(pressed=(A,)), inp(RIGHT))
        hits = self.run_ticks(10, NONE, inp(RIGHT))
        for h in hits:
            self.assertFalse(h["blocked"])

    def test_out_of_range_misses(self):
        m = Match(x1=60, x2=180)
        m.tick(inp(pressed=(A,)), NONE)
        hits = []
        for _ in range(20):
            hits += m.tick(NONE, NONE)
        self.assertEqual(hits, [])

    def test_simultaneous_hits_clash(self):
        # 같은 틱에 서로 맞으면 상쇄 : 데미지 없이 둘 다 튕겨남 (처리 순서와 무관)
        m = Match(x1=100, x2=134)
        mv = m.p2.moves["punch"]
        mv.startup, mv.total = 5, 5 + mv.active + mv.recovery    # 발생을 강철과 같게
        m.tick(inp(pressed=(A,)), inp(pressed=(A,)))
        hits = []
        for _ in range(10):
            hits += m.tick(NONE, NONE)
        self.assertEqual(len(hits), 1)
        self.assertTrue(hits[0]["clash"])
        self.assertEqual((m.p1.hp, m.p2.hp), (m.p1.max_hp, m.p2.max_hp))
        self.assertLess(m.p1.x, 100)
        self.assertGreater(m.p2.x, 134)

    def test_counter_in_startup(self):
        m = Match(x1=100, x2=130)
        m.tick(inp(pressed=(A,)), NONE)            # 강철 펀치 (발생 5)
        m.tick(NONE, NONE)
        m.tick(NONE, NONE)
        m.tick(NONE, inp(pressed=(B,)))            # 유나 킥 (발생 5) -> 강철 지속 때 아직 발생 중
        hits = []
        for _ in range(6):
            hits += m.tick(NONE, NONE)
        self.assertEqual(len(hits), 1)
        self.assertTrue(hits[0]["counter"])
        self.assertEqual(m.p2.max_hp - m.p2.hp, 75)    # 60 * 1.25
        self.assertEqual(m.p2.stun, 16 + 6 - 0)        # 경직 + 카운터 보너스 (히트스톱 중엔 줄지 않음)

    def test_normal_hit_not_counter(self):
        self.m.tick(inp(pressed=(A,)), NONE)
        hits = self.run_ticks(10)
        self.assertFalse(hits[0]["counter"])

    def test_hitstop_freezes_and_buffers_press(self):
        self.m.tick(inp(pressed=(A,)), NONE)
        hits = []
        while not hits:
            hits = self.m.tick(NONE, NONE)
        stop = self.m.hitstop
        self.assertEqual(stop, 6)
        x2, t2, timer = self.m.p2.x, self.m.p2.t, self.m.time_left
        self.m.tick(NONE, inp(pressed=(A,)))       # 히트스톱 중 누른 버튼
        for _ in range(stop - 1):
            self.m.tick(NONE, NONE)
        self.assertEqual((self.m.p2.x, self.m.p2.t, self.m.time_left), (x2, t2, timer))
        self.m.tick(NONE, NONE)                    # 풀린 첫 틱 : 강철은 1틱 진행, 버퍼된 A 는 유나에게 전달
        self.assertEqual(self.m.p2.state, HIT)     # 유나는 경직 중이라 공격은 안 나감
        self.assertEqual(self.m.time_left, timer - 1)

    def test_ko(self):
        self.m.p2.hp = 30
        self.m.tick(inp(pressed=(A,)), NONE)
        self.run_ticks(10)
        self.assertEqual(self.m.p2.hp, 0)
        self.assertEqual(self.m.p2.state, DOWN)
        self.assertEqual(self.m.winner, 1)

    def test_hurtbox_lower_when_crouching(self):
        p2 = self.m.p2
        stand = hurtbox(p2)
        self.m.tick(NONE, inp(J_DOWN))
        self.assertLess(hurtbox(p2)[3], stand[3])


if __name__ == "__main__":
    unittest.main()


class UpperRangeTest(unittest.TestCase):
    """실기 피드백 : 오버클럭 어퍼 판정이 너무 위로만 좁다 -> 앞으로 길게."""

    def upper(self, gap, p2_input=None):
        m = Match(x1=100, x2=100 + gap)
        for i in (inp(RIGHT), NONE, inp(J_DOWN), inp(J_DOWN, RIGHT, pressed=(A,))):
            m.tick(i, p2_input or NONE)
        hits = []
        for _ in range(15):
            hits += m.tick(NONE, p2_input or NONE)
        return hits

    def test_reaches_far(self):
        self.assertTrue(self.upper(70))          # 예전에는 45px 까지만
        self.assertFalse(self.upper(90))

    def test_still_anti_air(self):
        hits = self.upper(36, p2_input=inp(UP))
        self.assertTrue(hits)
