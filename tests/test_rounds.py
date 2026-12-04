import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.input import InputState  # noqa: E402
from pifighter.rounds import (FIGHT, FIGHT_TICKS, FINISH, FINISH_TICKS, INTRO, OVER,  # noqa: E402
                              READY, RESULT, RESULT_TICKS, ROUND_TICKS, Bout)

NONE = InputState(0, frozenset(), frozenset(), frozenset())


def run_until(b, phase, limit=20000):
    for _ in range(limit):
        if b.phase == phase:
            return
        b.tick(NONE, NONE)
    raise AssertionError("phase %s not reached (now %s)" % (phase, b.phase))


def ko(b, loser):
    f = b.match.p1 if loser == 1 else b.match.p2
    f.hp = 0
    b.tick(NONE, NONE)


class RoundTest(unittest.TestCase):
    def test_intro_sequence(self):
        b = Bout()
        self.assertEqual(b.banner(), "ROUND 1")
        for _ in range(ROUND_TICKS):
            b.tick(NONE, NONE)
        self.assertEqual((b.phase, b.banner()), (READY, "FIGHT!"))
        for _ in range(FIGHT_TICKS):
            b.tick(NONE, NONE)
        self.assertEqual(b.phase, FIGHT)

    def test_timer_frozen_before_fight(self):
        b = Bout()
        t0 = b.match.time_left
        run_until(b, FIGHT)
        self.assertEqual(b.match.time_left, t0)

    def test_ko_two_rounds_wins(self):
        b = Bout()
        run_until(b, FIGHT)
        ko(b, 2)
        self.assertEqual((b.phase, b.banner()), (FINISH, "K.O."))
        run_until(b, RESULT)
        self.assertEqual(b.wins, [1, 0])
        self.assertEqual(b.banner(), "KANGCHEOL WIN")
        run_until(b, INTRO)
        self.assertEqual(b.round, 2)
        self.assertEqual(b.match.p2.hp, b.match.p2.max_hp)     # 체력 초기화
        run_until(b, FIGHT)
        ko(b, 2)
        run_until(b, OVER)
        self.assertEqual(b.winner, 1)
        self.assertEqual(b.banner(), "KANGCHEOL WINS")

    def test_final_round_and_split(self):
        b = Bout()
        run_until(b, FIGHT)
        ko(b, 2)
        run_until(b, INTRO)
        run_until(b, FIGHT)
        ko(b, 1)
        run_until(b, INTRO)
        self.assertEqual(b.banner(), "FINAL ROUND")
        run_until(b, FIGHT)
        ko(b, 1)
        run_until(b, OVER)
        self.assertEqual((b.wins, b.winner), ([1, 2], 2))

    def test_time_over_by_hp_ratio(self):
        b = Bout()
        run_until(b, FIGHT)
        b.match.p1.hp = 500          # 50%
        b.match.p2.hp = 500          # 500/900 = 56% -> 유나 승
        b.match.time_left = 1
        b.tick(NONE, NONE)
        self.assertEqual((b.phase, b.banner()), (FINISH, "TIME OVER"))
        self.assertEqual(b.round_winner, 2)

    def test_double_ko_is_draw_round(self):
        b = Bout()
        run_until(b, FIGHT)
        b.match.p1.hp = 0
        b.match.p2.hp = 0
        b.tick(NONE, NONE)
        self.assertEqual(b.banner(), "DOUBLE K.O.")
        run_until(b, INTRO)
        self.assertEqual((b.wins, b.round), ([0, 0], 2))

    def test_gauge_carries_over(self):
        b = Bout()
        run_until(b, FIGHT)
        b.match.p1.gauge = 70
        ko(b, 2)
        run_until(b, INTRO)
        self.assertEqual(b.match.p1.gauge, 70)

    def test_phase_lengths_fixed_in_ticks(self):
        b = Bout()
        run_until(b, FIGHT)
        ko(b, 2)
        n = 0
        while b.phase != INTRO:
            b.tick(NONE, NONE)
            n += 1
        self.assertEqual(n, FINISH_TICKS + RESULT_TICKS)


if __name__ == "__main__":
    unittest.main()


class KoReplayTest(unittest.TestCase):
    def setUp(self):
        from pifighter.game import Game
        self.g = Game(sprites=None, show_fps=False)
        self.g.sprites = None

    def run_to_fight(self):
        b = self.g.bout
        while b.phase != FIGHT:
            self.g.step(NONE, NONE, 0)

    def ko(self):
        self.g.bout.match.p2.hp = 0
        self.g.step(NONE, NONE, 0)

    def test_replay_only_on_deciding_ko(self):
        from pifighter.game import REPLAY_SLOW
        self.run_to_fight()
        for _ in range(30):
            self.g.step(NONE, NONE, 0)
        self.ko()                                       # 1라운드 K.O. : 리플레이 없음
        seen = False
        while self.g.bout.phase != INTRO:
            self.g.step(NONE, NONE, 0)
            seen |= self.g.replay_frames is not None
        self.assertFalse(seen)
        self.run_to_fight()
        for _ in range(60):
            self.g.step(NONE, NONE, 0)
        self.ko()                                       # 경기를 끝내는 K.O. : 리플레이
        n = 0
        while self.g.replay_frames is None and n < 200:
            self.g.step(NONE, NONE, 0)
            n += 1
        self.assertIsNotNone(self.g.replay_frames)
        frames = len(self.g.replay_frames)
        phase_t = self.g.bout.phase_t
        s = self.g.snapshot()
        self.assertTrue(s["replay"])
        ticks = 0
        while self.g.replay_frames is not None:
            self.g.step(NONE, NONE, 0)
            ticks += 1
        self.assertEqual(ticks, frames * REPLAY_SLOW)    # 0.5배속으로 끝까지
        self.assertEqual(self.g.bout.phase_t, phase_t)   # 재생하는 동안 대전은 멈춤
        while not self.g.bout.over:
            self.g.step(NONE, NONE, 0)
        self.assertEqual(self.g.bout.winner, 1)

    def test_skip_with_a(self):
        from pifighter.input import A, InputState
        press = InputState(0, frozenset((A,)), frozenset((A,)), frozenset())
        for _ in range(2):
            self.run_to_fight()
            self.ko()
            while self.g.bout.phase != INTRO and not self.g.bout.over and self.g.replay_frames is None:
                self.g.step(NONE, NONE, 0)
        while self.g.replay_frames is None:
            self.g.step(NONE, NONE, 0)
        for _ in range(25):
            self.g.step(NONE, NONE, 0)
        self.g.step(press, NONE, 0)
        self.assertIsNone(self.g.replay_frames)
