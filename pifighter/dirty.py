"""부분 갱신 (Dirty Rectangle, WBS 1.5) + 갱신 영역 합치기 (WBS 1.6)

매 프레임 전체를 합성(약 0.5ms)한 뒤, 직전에 보낸 프레임과 비교해 **바뀐 사각형만** 전송한다.
전송이 프레임 시간의 90% 이상(전체 20ms 중 SPI 전송)을 차지하므로, 보내는 픽셀 수를 줄이는 게 핵심이다.

비교 기반이라 캐릭터·이펙트·HUD 중 무엇이 바뀌어도 빠짐없이 잡힌다 (누가 어디를 바꿨는지
일일이 신고할 필요가 없음). 비교 비용은 240x240 에서 약 0.3ms.

영역 만들기
1. 바뀐 픽셀이 있는 행들을 띠(band)로 묶는다 (row_gap 행 이하 틈은 같은 띠).
2. 띠마다 바뀐 열 구간을 찾는다 (col_gap 열 이하 틈은 이어 붙임) -> 사각형.
3. (1.6) 가까운 사각형은 합쳤을 때 더 보내게 되는 픽셀 비용이 영역 명령 1회 비용보다
   작으면 하나로 합친다. 사각형이 max_rects 를 넘으면 전부 하나로 합친다.

영역 명령 1회 비용은 RECT_OVERHEAD_PX(픽셀 환산)로 둔다 : 주소 창 설정 명령 2개 + 전송 시작
오버헤드가 픽셀 수백 개를 보내는 시간과 비슷하다 (tools/measure.py 로 측정해 조정).
"""
import time

import numpy as np

from .display import H, W

RECT_OVERHEAD_PX = 400


def _runs(idx, gap):
    """정렬된 인덱스 배열을 gap 이하 틈은 이어서 [start, end] 구간 목록으로."""
    if idx.size == 0:
        return []
    breaks = np.flatnonzero(np.diff(idx) > gap + 1)
    starts = np.concatenate(([idx[0]], idx[breaks + 1]))
    ends = np.concatenate((idx[breaks], [idx[-1]]))
    return list(zip(starts.tolist(), ends.tolist()))


def changed_rects(prev, cur, row_gap=2, col_gap=8):
    """두 프레임(h, w, 3)의 차이를 덮는 사각형 목록 [(x0, y0, x1, y1)] (끝 포함)."""
    diff = np.any(prev != cur, axis=2)
    rows = np.flatnonzero(diff.any(axis=1))
    rects = []
    for y0, y1 in _runs(rows, row_gap):
        cols = np.flatnonzero(diff[y0:y1 + 1].any(axis=0))
        for x0, x1 in _runs(cols, col_gap):
            rects.append((x0, y0, x1, y1))
    return rects


def area(r):
    return (r[2] - r[0] + 1) * (r[3] - r[1] + 1)


def union(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def merge_rects(rects, overhead=RECT_OVERHEAD_PX, max_rects=6):
    """합쳐서 늘어나는 픽셀 수 < 영역 명령 1회 비용이면 합친다 (욕심쟁이 방식, WBS 1.6)."""
    rects = list(rects)
    merged = True
    while merged and len(rects) > 1:
        merged = False
        best = None
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                u = union(rects[i], rects[j])
                extra = area(u) - area(rects[i]) - area(rects[j])
                if extra < overhead and (best is None or extra < best[0]):
                    best = (extra, i, j, u)
        if best:
            _, i, j, u = best
            rects = [r for k, r in enumerate(rects) if k not in (i, j)] + [u]
            merged = True
    if len(rects) > max_rects:
        u = rects[0]
        for r in rects[1:]:
            u = union(u, r)
        rects = [u]
    return sorted(rects, key=lambda r: (r[1], r[0]))


class DirtyPresenter:
    """합성된 프레임을 받아 바뀐 영역만 Display 로 보낸다."""

    def __init__(self, display, merge=False, row_gap=2, col_gap=8, overhead=RECT_OVERHEAD_PX,
                 max_rects=6):
        self.display = display
        self.merge = merge
        self.row_gap = row_gap
        self.col_gap = col_gap
        self.overhead = overhead
        self.max_rects = max_rects
        self.prev = None
        # 마지막 프레임 통계
        self.rects = []
        self.pixels = 0
        self.diff_ms = 0.0
        self.convert_ms = 0.0
        self.send_ms = 0.0

    def invalidate(self):
        """다음 프레임은 전체 전송 (화면 전환 등)."""
        self.prev = None

    def present(self, frame):
        cur = np.asarray(frame.convert("RGB") if hasattr(frame, "convert") else frame)
        t0 = time.perf_counter()
        if self.prev is None or self.prev.shape != cur.shape:
            rects = [(0, 0, W - 1, H - 1)]
        else:
            rects = changed_rects(self.prev, cur, self.row_gap, self.col_gap)
            if self.merge:
                rects = merge_rects(rects, self.overhead, self.max_rects)
        self.diff_ms = (time.perf_counter() - t0) * 1000.0
        conv = send = 0.0
        for x0, y0, x1, y1 in rects:
            self.display.blit(cur[y0:y1 + 1, x0:x1 + 1], (x0, y0))
            conv += self.display.convert_ms
            send += self.display.send_ms
        self.convert_ms, self.send_ms = conv, send
        self.rects = rects
        self.pixels = sum(area(r) for r in rects)
        self.prev = cur
        return rects
