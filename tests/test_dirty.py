import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.dirty import DirtyPresenter, area, changed_rects, merge_rects  # noqa: E402
from pifighter.display import Display, to_565_array, rgb_to_565  # noqa: E402


class FakePanel:
    def __init__(self):
        self.calls = []

    def _block(self, x0, y0, x1, y1, data):
        self.calls.append((x0, y0, x1, y1, len(data)))


def frame():
    return np.zeros((240, 240, 3), dtype=np.uint8)


class DirtyTest(unittest.TestCase):
    def test_no_change_no_rects(self):
        self.assertEqual(changed_rects(frame(), frame()), [])

    def test_single_change(self):
        a, b = frame(), frame()
        b[10:20, 30:40] = 255
        self.assertEqual(changed_rects(a, b), [(30, 10, 39, 19)])

    def test_two_separate_regions(self):
        a, b = frame(), frame()
        b[10:20, 10:20] = 255         # 왼쪽 위
        b[100:110, 200:210] = 255     # 오른쪽 아래
        rs = changed_rects(a, b)
        self.assertEqual(len(rs), 2)
        self.assertEqual(sum(area(r) for r in rs), 200)

    def test_same_band_split_by_columns(self):
        a, b = frame(), frame()
        b[150:180, 20:50] = 255
        b[150:180, 180:210] = 255
        rs = changed_rects(a, b)
        self.assertEqual(len(rs), 2)

    def test_merge_close_rects(self):
        rs = [(0, 0, 9, 9), (12, 0, 21, 9)]          # 2열 틈 -> 합쳐도 20픽셀만 늘어남
        self.assertEqual(merge_rects(rs), [(0, 0, 21, 9)])
        far = [(0, 0, 9, 9), (200, 200, 209, 209)]   # 멀면 그대로
        self.assertEqual(len(merge_rects(far)), 2)

    def test_merge_reduces_cost(self):
        from pifighter.dirty import cost
        rs = [(i * 30, 100, i * 30 + 5, 105) for i in range(8)]    # 한 줄에 흩어진 작은 이펙트 8개
        m = merge_rects(rs)
        self.assertLess(len(m), len(rs))
        self.assertLessEqual(cost(m), cost(rs))

    def test_never_worse_than_full_screen(self):
        from pifighter.dirty import FULL, cost
        rs = [(x, y, x + 20, y + 20) for x in range(0, 220, 30) for y in range(0, 220, 30)]
        m = merge_rects(rs)
        self.assertLessEqual(cost(m), min(cost(rs), cost([FULL])))
        dense = [(x, y, x + 25, y + 25) for x in range(0, 210, 30) for y in range(0, 210, 30)]
        self.assertEqual(merge_rects(dense), [(0, 0, 205, 205)])   # 촘촘하면 감싸는 사각형 1장

    def test_presenter_sends_only_changes(self):
        d = Display(headless=True)
        d._disp = FakePanel()
        p = DirtyPresenter(d)
        a = frame()
        p.present(a)
        self.assertEqual(d._disp.calls[-1][:4], (0, 0, 239, 239))   # 첫 프레임은 전체
        b = a.copy()
        b[50:60, 70:90] = 200
        p.present(b)
        self.assertEqual(len(d._disp.calls), 2)
        self.assertEqual(d._disp.calls[-1][4], 10 * 20 * 2)
        p.present(b.copy())                                         # 같은 프레임 -> 전송 없음
        self.assertEqual(len(d._disp.calls), 2)
        p.invalidate()
        p.present(b)
        self.assertEqual(d._disp.calls[-1][4], 240 * 240 * 2)

    def test_565_array_matches(self):
        rgb = np.random.default_rng(0).integers(0, 256, (8, 8, 3), dtype=np.uint8)
        self.assertEqual(rgb_to_565(to_565_array(rgb)), rgb_to_565(rgb))


if __name__ == "__main__":
    unittest.main()
