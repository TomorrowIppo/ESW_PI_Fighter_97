"""FPS 카운터 + 측정 로그 (WBS 1.4)

- ``FpsCounter`` : 최근 0.5초 동안 그린 프레임 수로 FPS를 계산하고, 화면 구석에 표시한다.
  ``enabled`` 로 켜고 끌 수 있다 (게임에서는 조이스틱 가운데 버튼으로 토글).
- ``FrameLogger`` : 프레임마다 합성·변환·전송 시간과 FPS를 메모리에 모았다가 CSV로 저장한다.
  측정 중 파일 쓰기가 화면 전송을 방해하지 않도록 끝날 때 한 번에 쓴다.

최적화 단계마다 같은 장면·같은 시간으로 ``tools/measure.py --stage <이름>`` 을 돌려
``bench/results/`` 에 프레임별 CSV와 단계 요약(summary.csv)을 남긴다.
"""
import csv
import os
import time
from collections import deque

from PIL import ImageFont

try:
    _FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 12)
except Exception:
    _FONT = ImageFont.load_default()


class FpsCounter:
    def __init__(self, window=0.5, enabled=True, pos=(4, 226), label="FPS "):
        self.window = window
        self.label = label
        self.enabled = enabled
        self.pos = pos
        self._times = deque()
        self.fps = 0.0

    def frame(self, now=None):
        """프레임을 하나 그릴 때마다 호출."""
        now = time.perf_counter() if now is None else now
        self._times.append(now)
        while self._times and now - self._times[0] > self.window:
            self._times.popleft()
        if len(self._times) >= 2:
            self.fps = (len(self._times) - 1) / (self._times[-1] - self._times[0])
        return self.fps

    def toggle(self):
        self.enabled = not self.enabled

    def draw(self, _img, d, _snap=None):
        """FrameComposer 의 "ui" 레이어에 등록해서 쓴다."""
        if not self.enabled:
            return
        x, y = self.pos
        text = "%s%4.1f" % (self.label, self.fps)
        w = int(d.textlength(text, font=_FONT)) if hasattr(d, "textlength") else 58
        d.rectangle((x - 2, y - 1, x + w + 2, y + 13), fill=(0, 0, 0))
        d.text((x, y), text, font=_FONT, fill=(0, 255, 0))


class FrameLogger:
    FIELDS = ("frame", "tick", "t_ms", "compose_ms", "convert_ms", "send_ms",
              "render_ms", "fps")

    def __init__(self, stage="", meta=None):
        self.stage = stage
        self.meta = dict(meta or {})
        self.rows = []
        self._t0 = None

    def log(self, tick, compose_ms, convert_ms, send_ms, render_ms, fps):
        now = time.perf_counter()
        if self._t0 is None:
            self._t0 = now
        self.rows.append((len(self.rows), tick, round((now - self._t0) * 1000.0, 2),
                          round(compose_ms, 3), round(convert_ms, 3), round(send_ms, 3),
                          round(render_ms, 3), round(fps, 1)))

    def summary(self):
        n = len(self.rows)
        if n == 0:
            return {"stage": self.stage, "frames": 0}
        secs = max(self.rows[-1][2] / 1000.0, 1e-9)

        def avg(i):
            return round(sum(r[i] for r in self.rows) / n, 2)

        def pct(i, p):
            s = sorted(r[i] for r in self.rows)
            return round(s[min(n - 1, int(n * p))], 2)

        fps_avg = round((n - 1) / secs, 1) if n > 1 else 0.0
        fps_vals = [r[7] for r in self.rows[n // 10:]] or [0]   # 앞 10%는 워밍업으로 제외
        return {"stage": self.stage, **self.meta, "frames": n, "secs": round(secs, 2),
                "fps_avg": fps_avg, "fps_min": round(min(fps_vals), 1),
                "compose_ms": avg(3), "convert_ms": avg(4), "send_ms": avg(5),
                "render_ms": avg(6), "render_p99_ms": pct(6, 0.99)}

    def save(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(self.FIELDS)
            w.writerows(self.rows)
        return path

    def append_summary(self, path, extra=None):
        """단계 요약 한 줄을 summary CSV에 덧붙인다 (없으면 헤더부터 만든다)."""
        row = {**self.summary(), **(extra or {})}
        new = not os.path.exists(path)
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        if not new:
            with open(path, newline="") as f:
                header = next(csv.reader(f), None)
            if header and header != list(row.keys()):
                # 열 구성이 바뀌면 기존 열 순서에 맞추고 없는 값은 비운다
                row = {k: row.get(k, "") for k in header}
        with open(path, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(row.keys()))
            if new:
                w.writeheader()
            w.writerow(row)
        return row
