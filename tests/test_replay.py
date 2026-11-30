import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.replay import Recorder, Replay, load, state_digest  # noqa: E402
from pifighter.rounds import Bout  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from replay_check import demo_frames  # noqa: E402


def play(frames):
    b = Bout()
    r = Replay(frames)
    digests, events = [], []
    while not r.done:
        i1, i2 = r.next()
        for h in b.tick(i1, i2):
            events.append((b.match.tick_no, h["clash"], h["counter"], h["damage"]))
        digests.append(state_digest(b.match))
    return digests, events


class ReplayTest(unittest.TestCase):
    def test_save_load_roundtrip(self):
        rec = demo_frames()
        with tempfile.TemporaryDirectory() as d:
            path = rec.save(os.path.join(d, "r.jsonl"))
            meta, frames = load(path)
        self.assertEqual(meta["p1"], "kangcheol")
        self.assertEqual(frames, [list(map(list, f)) for f in rec.frames])

    def test_same_input_same_result(self):
        frames = demo_frames().frames
        a = play(frames)
        b = play(frames)
        self.assertEqual(a, b)
        kinds = {(c, k) for _, c, k, _ in a[1]}
        self.assertIn((False, True), kinds)        # 카운터가 들어 있는 시나리오
        self.assertIn((True, False), kinds)        # 상쇄도 들어 있음

    def test_digest_changes_with_state(self):
        b = Bout()
        d0 = state_digest(b.match)
        b.match.p1.x += 1
        self.assertNotEqual(d0, state_digest(b.match))


if __name__ == "__main__":
    unittest.main()
