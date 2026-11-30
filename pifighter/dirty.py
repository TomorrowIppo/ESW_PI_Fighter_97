"""부분 갱신 (Dirty Rectangle, WBS 1.5) + 갱신 영역 합치기 (WBS 1.6)

매 프레임 전체를 합성(약 0.5ms)한 뒤, 직전에 보낸 프레임과 비교해 **바뀐 사각형만** 전송한다.
전송이 프레임 시간의 90% 이상(전체 20ms 중 SPI 전송)을 차지하므로, 보내는 픽셀 수를 줄이는 게 핵심이다.

비교 기반이라 캐릭터·이펙트·HUD 중 무엇이 바뀌어도 빠짐없이 잡힌다 (누가 어디를 바꿨는지
일일이 신고할 필요가 없음). 비교 비용은 240x240 에서 약 0.3ms.

영역 만들기
1. 바뀐 픽셀이 있는 행들을 띠(band)로 묶는다 (row_gap 행 이하 틈은 같은 띠).
2. 띠마다 바뀐 열 구간을 찾는다 (col_gap 열 이하 틈은 이어 붙임) -> 사각형.
3. (1.6) 비용 = Σ(픽셀 수 + 영역 1개당 고정 비용). 두 사각형을 합쳐서 늘어나는 픽셀이
   영역 1개 고정 비용보다 적으면 합친다 (비용이 줄어드는 동안 반복).
   전체 비용이 화면 전체 1장 비용보다 크면 전체를 한 번에 보낸다.

영역 1개 고정 비용 RECT_OVERHEAD_PX 는 Pi 5 실측으로 정했다 (2026-12-01, 64MHz).
- 전체 화면 57,600픽셀 전송 20.15ms -> 픽셀당 약 0.35us
- 685픽셀 영역 1개 전송 0.66ms -> 픽셀분 0.24ms + 고정 약 0.42ms ≈ 1,200픽셀
주소 창 설정 명령 2개와 SPI 전송 호출 자체의 오버헤드가 생각보다 커서, 작은 영역을 여러 번
보내는 것보다 조금 넓게 한 번 보내는 편이 빠른 경우가 많다.
"""
import time

import numpy as np

from .display import H, W

RECT_OVERHEAD_PX = 1200
FULL = (0, 0, W - 1, H - 1)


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


def cost(rects, overhead=RECT_OVERHEAD_PX):
    return sum(area(r) + overhead for r in rects)


def merge_rects(rects, overhead=RECT_OVERHEAD_PX):
    """비용(픽셀 + 영역당 고정 비용)이 줄어드는 동안 가장 이득이 큰 두 사각형을 합친다 (WBS 1.6)."""
    rects = list(rects)
    while len(rects) > 1:
        best = None
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                u = union(rects[i], rects[j])
                gain = area(rects[i]) + area(rects[j]) + overhead - area(u)
                if gain > 0 and (best is None or gain > best[0]):
                    best = (gain, i, j, u)
        if best is None:
            break
        _, i, j, u = best
        rects = [r for k, r in enumerate(rects) if k not in (i, j)] + [u]
    if rects and cost(rects, overhead) >= cost([FULL], overhead):
        rects = [FULL]
    return sorted(rects, key=lambda r: (r[1], r[0]))


class DirtyPresenter:
    """합성된 프레임을 받아 바뀐 영역만 Display 로 보낸다."""

    def __init__(self, display, merge=False, row_gap=2, col_gap=8, overhead=RECT_OVERHEAD_PX):
        self.display = display
        self.merge = merge
        self.row_gap = row_gap
        self.col_gap = col_gap
        self.overhead = overhead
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
                rects = merge_rects(rects, self.overhead)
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
