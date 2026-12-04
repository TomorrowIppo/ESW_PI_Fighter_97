import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from PIL import Image, ImageDraw  # noqa: E402

from pifighter.arcade import (SELECT_TICKS, Arcade, FightScene, stages_for)  # noqa: E402
from pifighter.input import A, B, RIGHT, InputState  # noqa: E402

NONE = InputState(0, frozenset(), frozenset(), frozenset())


def press(*bs):
    return InputState(0, frozenset(bs), frozenset(bs), frozenset())


class ArcadeTest(unittest.TestCase):
    def setUp(self):
        self.a = Arcade()
        self.frames = 0

    def run_ticks(self, n, inp=NONE, draw_every=37):
        for i in range(n):
            self.a.tick(inp)
            if i % draw_every == 0:
                self.draw()

    def draw(self):
        img = Image.new("RGB", (240, 240))
        self.a.draw(img, ImageDraw.Draw(img), self.a.snapshot())
        self.frames += 1

    def until(self, name, limit=6000, inp=NONE):
        for _ in range(limit):
            if self.a.scene.name == name:
                return
            self.a.tick(inp)
        self.fail("scene %s not reached (now %s)" % (name, self.a.scene.name))

    def to_fight(self, pick=None):
        self.run_ticks(25)
        self.a.tick(press(A))                    # 코인
        self.run_ticks(15)
        self.a.tick(press(A))                    # 시작
        self.assertEqual(self.a.scene.name, "select")
        self.run_ticks(20)
        if pick == "yuna":
            self.a.tick(press(RIGHT))
        self.a.tick(press(A))
        self.until("versus")
        self.draw()
        self.until("fight")

    def win_fight(self):
        m = self.a.scene.game.bout.match
        for _ in range(2):                      # 두 라운드 K.O.
            self.until_phase("FIGHT")
            m.p2.hp = 0
            self.a.tick(NONE)
            self.draw()
        self.until("win")

    def until_phase(self, phase, limit=2000):
        b = self.a.scene.game.bout
        for _ in range(limit):
            if b.phase == phase:
                return
            self.a.tick(NONE)
        self.fail("phase " + phase)

    def test_full_run_title_to_ending(self):
        """타이틀 -> 선택 -> 라이벌 -> 미러 -> WARNING -> 보스 -> 엔딩 -> 타이틀."""
        self.to_fight(pick="yuna")
        self.assertEqual(self.a.player, "yuna")
        self.assertEqual(self.a.opponent(), ("kangcheol", 1))
        self.win_fight()
        self.until("versus")
        self.until("fight")
        self.assertEqual(self.a.opponent(), ("yuna", 2))
        self.assertTrue(self.a.scene.game.p2_alt)             # 미러전은 다른 색
        self.win_fight()
        self.until("warning")
        self.draw()
        self.until("fight")
        self.assertEqual(self.a.opponent()[0], "deadline")
        self.win_fight()
        self.until("ending")
        self.run_ticks(400)
        self.until("title", limit=2000)
        self.assertEqual(self.a.history[-1], "title")
        for n in ("title", "select", "versus", "fight", "win", "warning", "ending"):
            self.assertIn(n, self.a.history)

    def test_lose_continue_and_game_over(self):
        self.to_fight()
        m = self.a.scene.game.bout.match
        for _ in range(2):
            self.until_phase("FIGHT")
            m.p1.hp = 0
            self.a.tick(NONE)
        self.until("continue")
        self.run_ticks(40)
        self.a.tick(press(A))                                 # 이어하기 -> 같은 상대
        self.until("fight")
        self.assertEqual(self.a.stage, 0)
        self.assertEqual(self.a.tries, 1)
        m = self.a.scene.game.bout.match
        for _ in range(2):
            self.until_phase("FIGHT")
            m.p1.hp = 0
            self.a.tick(NONE)
        self.until("continue")
        self.run_ticks(60 * 10 + 5)                           # 9..0 카운트다운
        self.assertEqual(self.a.scene.name, "gameover")
        self.until("title", limit=400)

    def test_select_auto_after_10s(self):
        self.run_ticks(25)
        self.a.tick(press(B))
        self.run_ticks(15)
        self.a.tick(press(A))
        self.run_ticks(SELECT_TICKS + 45)
        self.assertEqual(self.a.scene.name, "versus")
        self.assertEqual(self.a.player, "kangcheol")

    def test_stage_order(self):
        self.assertEqual([s[0] for s in stages_for("kangcheol")], ["yuna", "kangcheol", "deadline"])
        self.assertEqual([lv for _, lv in stages_for("yuna")], [1, 2, 4])


if __name__ == "__main__":
    unittest.main()
