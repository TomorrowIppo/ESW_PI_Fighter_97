import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from PIL import Image  # noqa: E402

from pifighter.fighter import ATTACK, DOWN, GUARD, HIT, IDLE, WALK  # noqa: E402
from pifighter.match import Match  # noqa: E402
from pifighter.sprites import SpriteBank  # noqa: E402


class SpriteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = SpriteBank()

    def test_arcade_assets(self):
        """5.3 : 보스, 로고, 초상화, 엔딩."""
        self.assertTrue(self.bank.has("deadline"))
        self.assertIsNotNone(self.bank.logo)
        for cid in ("kangcheol", "yuna", "deadline"):
            self.assertEqual(self.bank.portraits[cid].size, (64, 64))
        for cid in ("kangcheol", "yuna"):
            self.assertEqual(self.bank.endings[cid].size, (240, 240))
        self.assertIn("fbomb0", self.bank.fx)

    def test_boss_every_move_has_frame(self):
        m = Match(p2="deadline")
        cs = self.bank.characters["deadline"]
        for name in m.p2.moves:
            for phase in ("startup", "active", "recovery"):
                s = dict(m.p2.snapshot(), state=ATTACK, move=name, phase=phase)
                self.assertIn(cs.frame_name(s, 0), cs.right)

    def test_all_characters_have_sprites(self):
        for cid in ("kangcheol", "yuna"):
            self.assertTrue(self.bank.has(cid))
            cs = self.bank.characters[cid]
            for anim in ("idle", "walk", "punch", "kick", "hit"):     # 5.1 완료 기준 동작
                self.assertIn(anim, cs.anims)
            self.assertEqual(len(cs.right), len(cs.left))           # 반전본 미리 만듦

    def test_every_move_has_a_frame(self):
        m = Match()
        for f in (m.p1, m.p2):
            cs = self.bank.characters[f.data["id"]]
            for name, mv in f.moves.items():
                for phase in ("startup", "active", "recovery"):
                    s = dict(f.snapshot(), state=ATTACK, move=name, phase=phase)
                    self.assertIn(cs.frame_name(s, 0), cs.right)

    def test_state_frames(self):
        f = Match().p1
        cs = self.bank.characters["kangcheol"]
        for st in (IDLE, WALK, GUARD, HIT, DOWN):
            s = dict(f.snapshot(), state=st)
            self.assertIn(cs.frame_name(s, 5), cs.right)

    def test_draw_anchor_feet_on_ground(self):
        img = Image.new("RGB", (240, 240))
        f = Match().p1
        self.bank.characters["kangcheol"].draw(img, f.snapshot(), 200, 0)
        # 발이 바닥(y=199 근처)에 닿아 있다
        col = [img.getpixel((x, 199)) for x in range(int(f.x) - 12, int(f.x) + 12)]
        self.assertTrue(any(c != (0, 0, 0) for c in col))
        self.assertTrue(all(img.getpixel((x, 205)) == (0, 0, 0) for x in range(240)))

    def test_effects_present(self):
        for name in ("hit0", "hit3", "counter3", "guard1", "solder0", "breakpoint1"):
            self.assertIn(name, self.bank.fx)
        self.assertEqual(self.bank.background.size, (240, 240))
        self.assertGreaterEqual(self.bank.fx["hit0"][0].width, 48)      # 실기 피드백 : 이펙트 키움
        self.assertGreaterEqual(self.bank.fx["solder0"][0].width, 32)


if __name__ == "__main__":
    unittest.main()
