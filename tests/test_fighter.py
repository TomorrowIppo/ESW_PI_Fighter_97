import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.fighter import (ACTIVE, ATTACK, CROUCH, DOWN, GUARD, HIT, IDLE,  # noqa: E402
                               JUMP, RECOVERY, STARTUP, WALK, Fighter,
                               load_character, push_apart)
from pifighter.input import A, B, DOWN as J_DOWN, LEFT, RIGHT, UP, InputState  # noqa: E402


def inp(*held, pressed=()):
    return InputState(0, frozenset(held), frozenset(pressed), frozenset())


def press(*bs, held=()):
    return InputState(0, frozenset(held) | frozenset(bs), frozenset(bs), frozenset())


NONE = inp()


class Dummy:
    """상대 역할 : 위치와 상태만."""

    def __init__(self, x, state=IDLE):
        self.x = x
        self.state = state


class FighterTest(unittest.TestCase):
    def setUp(self):
        self.f = Fighter(load_character("kangcheol"), x=80, facing=1)
        self.opp = Dummy(160)

    def step(self, i, n=1):
        for _ in range(n):
            self.f.update(i, self.opp)

    def test_walk_and_idle(self):
        self.step(inp(RIGHT), 10)
        self.assertEqual(self.f.state, WALK)
        self.assertAlmostEqual(self.f.x, 80 + 10 * 1.6)
        self.step(NONE)
        self.assertEqual(self.f.state, IDLE)

    def test_attack_phases_and_no_move(self):
        mv = self.f.moves["punch"]          # 5 / 3 / 10
        self.step(press(A))
        self.assertEqual(self.f.state, ATTACK)
        phases = []
        x0 = self.f.x
        for _ in range(mv.total):
            self.step(inp(RIGHT))           # 공격 중 이동 입력은 무시
            phases.append(self.f.attack_phase)
        self.assertEqual(phases, [STARTUP] * 5 + [ACTIVE] * 3 + [RECOVERY] * 10)
        self.assertEqual(self.f.x, x0)
        self.step(inp(RIGHT))               # 후딜레이 다음 틱 바로 행동
        self.assertEqual(self.f.state, WALK)

    def test_attack_cannot_be_interrupted_by_attack(self):
        self.step(press(A))
        self.step(press(B))
        self.assertEqual(self.f.move.name, "punch")

    def test_crouch_and_crouch_attack(self):
        self.step(inp(J_DOWN), 3)
        self.assertEqual(self.f.state, CROUCH)
        self.assertTrue(self.f.crouching)
        self.step(press(B, held=(J_DOWN,)))
        self.assertEqual(self.f.move.name, "crouch_kick")

    def test_guard_back_only_when_threatened(self):
        self.step(inp(LEFT))                # 상대가 공격 안 하면 뒤로 걷기
        self.assertEqual(self.f.state, WALK)
        self.assertTrue(self.f.is_guarding())
        self.opp.state = ATTACK
        self.step(inp(LEFT))
        self.assertEqual(self.f.state, GUARD)
        self.assertFalse(self.f.guard_low)
        self.step(inp(LEFT, J_DOWN))        # ↙ 앉아 가드
        self.assertEqual(self.f.state, GUARD)
        self.assertTrue(self.f.guard_low and self.f.crouching)
        self.step(inp(RIGHT))               # 앞을 누르면 가드 아님
        self.assertFalse(self.f.is_guarding())

    def test_jump_ignores_input_and_lands(self):
        self.step(inp(UP, RIGHT))
        self.assertEqual(self.f.state, JUMP)
        ticks = 0
        while self.f.state == JUMP and ticks < 200:
            self.step(press(A, held=(LEFT,)))   # 공중 입력 무시
            ticks += 1
        self.assertEqual(self.f.state, IDLE)
        self.assertEqual(self.f.y, 0.0)
        self.assertGreater(self.f.x, 80)        # ↗ 방향으로 날아감
        self.assertGreater(ticks, 20)

    def test_hitstun_ignores_input(self):
        self.f.take_hit(stun_ticks=12)
        for _ in range(12):
            self.step(press(A))
            self.assertEqual(self.f.state, HIT)
        self.step(press(A))                 # 13번째 틱에 바로 행동
        self.assertEqual(self.f.state, ATTACK)

    def test_down_and_wakeup(self):
        self.f.take_hit(0, knockdown=True)
        total = self.f.data["down_ticks"] + self.f.data["wakeup_ticks"]
        self.step(press(A), total)
        self.assertEqual(self.f.state, DOWN)
        self.step(NONE)
        self.assertEqual(self.f.state, IDLE)

    def test_turn_and_relative_controls(self):
        self.opp.x = 20                     # 상대가 왼쪽으로 넘어감
        self.step(NONE)
        self.assertEqual(self.f.facing, -1)
        self.assertTrue(self.f.flip)
        self.opp.state = ATTACK
        self.step(inp(RIGHT))               # 이제 오른쪽이 '뒤' -> 가드
        self.assertEqual(self.f.state, GUARD)

    def test_no_turn_during_attack(self):
        self.step(press(A))
        self.opp.x = 20
        self.step(NONE)
        self.assertEqual(self.f.facing, 1)

    def test_push_apart(self):
        a = Fighter(load_character("kangcheol"), x=100)
        b = Fighter(load_character("yuna"), x=105, facing=-1)
        push_apart(a, b)
        self.assertGreaterEqual(b.x - a.x, (28 + 24) / 2 - 1e-9)
        a.x, b.x = 12, 14                   # 왼쪽 벽
        push_apart(a, b)
        self.assertEqual(a.x, 12)
        self.assertGreaterEqual(b.x - a.x, 26 - 1e-9)


if __name__ == "__main__":
    unittest.main()


class FrameDataTest(unittest.TestCase):
    def test_all_characters_valid(self):
        from pifighter.fighter import list_characters
        for cid in list_characters():
            load_character(cid)

    def test_validation_catches_errors(self):
        from pifighter.fighter import validate_character
        data = load_character("kangcheol")
        data["moves"]["punch"]["startup"] = 0
        del data["moves"]["kick"]["hitstun"]
        with self.assertRaises(ValueError) as cm:
            validate_character(data, "t")
        self.assertIn("punch.startup", str(cm.exception))
        self.assertIn("kick.hitstun", str(cm.exception))

    def test_advantage(self):
        f = Fighter(load_character("kangcheol"), x=0)
        self.assertEqual(f.moves["punch"].advantage(), (4, 0))   # 16 - (2 + 10), 12 - 12
