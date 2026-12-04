import datetime
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.match import Match  # noqa: E402
from pifighter.realtime import deadline_info, overclock_mult  # noqa: E402

KST = datetime.timezone(datetime.timedelta(hours=9))


class RealtimeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump({"deadline": "2026-12-05T23:00:00+09:00", "label": "T", "ramp_hours": 72}, self.tmp)
        self.tmp.close()

    def tearDown(self):
        os.unlink(self.tmp.name)

    def at(self, *dt, submitted=None):
        return deadline_info(datetime.datetime(*dt, tzinfo=KST), path=self.tmp.name, submitted=submitted)

    def test_boss_grows_as_deadline_nears(self):
        far = self.at(2026, 12, 1, 0, 0)
        mid = self.at(2026, 12, 4, 23, 0)
        near = self.at(2026, 12, 5, 22, 59)
        self.assertEqual(far["hp_mult"], 1.0)
        self.assertLess(far["hp_mult"], mid["hp_mult"])
        self.assertLess(mid["hp_mult"], near["hp_mult"])
        self.assertLessEqual(near["hp_mult"], 1.5)
        self.assertEqual(near["text"], "00:01:00 LEFT")

    def test_overdue(self):
        late = self.at(2026, 12, 6, 1, 0)
        self.assertTrue(late["overdue"])
        self.assertEqual(late["text"], "OVERDUE!")
        self.assertEqual((late["hp_mult"], late["dmg_mult"]), (1.7, 1.4))

    def test_submitting_weakens_boss(self):
        before = self.at(2026, 12, 5, 22, 0)
        on_time = self.at(2026, 12, 5, 22, 0, submitted=datetime.datetime(2026, 12, 5, 21, 30, tzinfo=KST))
        self.assertEqual(on_time["state"], "on_time")
        self.assertLess(on_time["hp_mult"], 1.0)
        self.assertLess(on_time["hp_mult"], before["hp_mult"])
        self.assertEqual(on_time["text"], "SUBMITTED ON TIME!")
        # 마감 뒤에도 제때 낸 기록이면 계속 약함
        self.assertEqual(self.at(2026, 12, 7, 0, 0, submitted=datetime.datetime(
            2026, 12, 5, 21, 30, tzinfo=KST))["state"], "on_time")
        late = self.at(2026, 12, 6, 2, 0, submitted=datetime.datetime(2026, 12, 6, 1, 0, tzinfo=KST))
        self.assertEqual(late["state"], "late")
        self.assertLess(late["hp_mult"], self.at(2026, 12, 6, 2, 0)["hp_mult"])   # 늦게라도 내면 OVERDUE 보단 약함

    def test_overclock_mult(self):
        self.assertEqual(overclock_mult(None), 1.0)
        self.assertEqual(overclock_mult(40), 1.0)
        self.assertEqual(overclock_mult(60), 1.25)
        self.assertEqual(overclock_mult(90), 1.5)

    def test_modifiers_survive_round_reset(self):
        m = Match(p1="kangcheol", p2="deadline")
        m.set_modifiers(boost={2: (1.5, 1.3)}, gauge_source=lambda side: 1.5 if side == 1 else 1.0)
        self.assertEqual(m.p2.max_hp, 2400)
        self.assertEqual(m.p2.moves["punch"].damage, 117)
        m.p1.add_gauge(10)
        self.assertEqual(m.p1.gauge, 15)
        m.reset_round()
        self.assertEqual(m.p2.max_hp, 2400)
        self.assertEqual(m.p1.gauge_mult, 1.5)


if __name__ == "__main__":
    unittest.main()
