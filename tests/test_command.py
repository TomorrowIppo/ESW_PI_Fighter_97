import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.command import CHARGE_TICKS, InputBuffer, parse  # noqa: E402
from pifighter.fighter import ATTACK, Fighter, load_character  # noqa: E402
from pifighter.input import A, B, DOWN, LEFT, RIGHT, UP, InputState  # noqa: E402

PAD = {1: (DOWN, LEFT), 2: (DOWN,), 3: (DOWN, RIGHT), 4: (LEFT,), 5: (), 6: (RIGHT,),
       7: (UP, LEFT), 8: (UP,), 9: (UP, RIGHT)}


def st(d, pressed=()):
    held = frozenset(PAD[d]) | frozenset(pressed)
    return InputState(0, held, frozenset(pressed), frozenset())


class Dummy:
    def __init__(self, x):
        self.x = x
        self.state = "IDLE"


def feed(buf, dirs, facing=1):
    for d in dirs:
        buf.push(st(d), facing)


class BufferTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse("236A"), ("motion", (2, 3, 6), "A"))
        self.assertEqual(parse("[4]6B"), ("charge", (6,), "B"))

    def test_qcf_clean(self):
        b = InputBuffer()
        feed(b, [5, 2, 3, 6])
        self.assertTrue(b.match("236A", 1, {A}))
        self.assertFalse(b.match("236A", 1, {B}))      # 버튼이 다름

    def test_qcf_with_noise(self):
        b = InputBuffer()
        feed(b, [2, 2, 1, 2, 3, 3, 2, 3, 6, 6])          # 중간에 1·2가 섞여도 순서만 맞으면
        self.assertTrue(b.match("236A", 1, {A}))

    def test_qcf_wrong_order(self):
        b = InputBuffer()
        feed(b, [6, 3, 2])
        self.assertFalse(b.match("236A", 1, {A}))

    def test_qcf_too_old(self):
        b = InputBuffer()
        feed(b, [2, 3, 6] + [5] * 10)                      # 마지막 방향이 너무 오래 전
        self.assertFalse(b.match("236A", 1, {A}))
        b = InputBuffer()
        feed(b, [2] + [5] * 30 + [3, 6])                   # 시작 방향이 버퍼(30틱) 밖
        self.assertFalse(b.match("236A", 1, {A}))

    def test_facing_left_mirrors(self):
        b = InputBuffer()
        feed(b, [2, 1, 4], facing=-1)                      # 화면 기준 ↓↙← = 왼쪽을 볼 때 236
        self.assertTrue(b.match("236A", -1, {A}))

    def test_dp_motion(self):
        b = InputBuffer()
        feed(b, [6, 5, 2, 3])
        self.assertTrue(b.match("623A", 1, {A}))

    def test_charge(self):
        b = InputBuffer()
        feed(b, [4] * (CHARGE_TICKS - 1) + [6])
        self.assertFalse(b.match("[4]6B", 1, {B}))        # 59틱은 부족
        b = InputBuffer()
        feed(b, [4] * CHARGE_TICKS + [6])
        self.assertTrue(b.match("[4]6B", 1, {B}))
        b = InputBuffer()
        feed(b, [1] * CHARGE_TICKS + [5] * 5 + [6])        # ↙ 로 모아도 됨, 잠깐 떼도 인정
        self.assertTrue(b.match("[4]6B", 1, {B}))
        b = InputBuffer()
        feed(b, [4] * CHARGE_TICKS + [5] * 20 + [6])       # 너무 늦으면 실패
        self.assertFalse(b.match("[4]6B", 1, {B}))

    def test_success_rate_with_sloppy_inputs(self):
        """작은 조이스틱 흉내 : 대각선을 짧게 스치거나 놓쳐도 대부분 성공해야 한다."""
        patterns = [[2, 3, 6], [2, 2, 3, 6], [1, 2, 3, 6], [2, 3, 3, 6, 6], [5, 2, 5, 3, 6],
                    [2, 6, 3, 6], [2, 1, 3, 6], [4, 1, 2, 3, 6], [2, 3, 2, 3, 6], [2, 5, 3, 5, 6]]
        ok = 0
        for p in patterns:
            b = InputBuffer()
            feed(b, p)
            ok += b.match("236A", 1, {A})
        self.assertGreaterEqual(ok, 8)


class SpecialMoveTest(unittest.TestCase):
    def test_kangcheol_upper(self):
        f = Fighter(load_character("kangcheol"), x=80, facing=1)
        opp = Dummy(160)
        for d in (6, 5, 2):
            f.update(st(d), opp)
        f.update(st(3, pressed=(A,)), opp)
        self.assertEqual((f.state, f.move.name), (ATTACK, "overclock_upper"))
        f.update(st(5), opp)
        self.assertTrue(f.invincible)

    def test_plain_punch_without_motion(self):
        f = Fighter(load_character("kangcheol"), x=80, facing=1)
        f.update(st(6, pressed=(A,)), Dummy(160))
        self.assertEqual(f.move.name, "punch")

    def test_yuna_stack_overflow_dashes(self):
        f = Fighter(load_character("yuna"), x=170, facing=-1)
        opp = Dummy(60)
        for _ in range(CHARGE_TICKS):
            f.update(st(6), opp)                     # 왼쪽을 보므로 화면 → 가 뒤
        f.update(st(4, pressed=(B,)), opp)
        self.assertEqual(f.move.name, "stack_overflow")
        x0 = f.x
        for _ in range(10):
            f.update(st(5), opp)
        self.assertLess(f.x, x0 - 30)                # 앞(왼쪽)으로 돌진


if __name__ == "__main__":
    unittest.main()
