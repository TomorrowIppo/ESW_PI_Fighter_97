#!/usr/bin/env python3
"""입력 지연 측정 (WBS 1.7 완료 기준 : 버튼 → 화면 반영 시간 기록)

버튼을 누른 순간부터 그 결과가 화면 전송을 마칠 때까지를 세 구간으로 나눠 잰다.

    ① 샘플링 대기 : 실제로 누른 순간 → 판정 틱이 읽은 순간
                   (별도 스레드가 A 핀을 1ms 마다 읽어 누른 순간을 잡는다)
    ② 판정 → 렌더 시작 : 틱이 처리한 순간 → 그 틱의 스냅샷을 렌더가 집어 든 순간
    ③ 합성 + 전송 : 렌더 시작 → 화면 전송 끝

화면 가운데 사각형이 A 를 누르는 동안 하얗게 바뀐다 (게임에서 공격 동작이 바뀌는 것과 같은 경로).

    python3 tools/measure_latency.py                 # A 를 20번 눌러 측정 (부분 갱신)
    python3 tools/measure_latency.py --full          # 전체 화면 전송으로 비교 (최적화 전)
    python3 tools/measure_latency.py --auto 60       # 사람 없이 : 입력을 소프트웨어로 60번 넣어 ②③만 측정
    python3 tools/measure_latency.py --csv bench/results/latency.csv
"""
import argparse
import csv
import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.bench_scene import TestScene  # noqa: E402
from pifighter.dirty import DirtyPresenter  # noqa: E402
from pifighter.display import Display  # noqa: E402
from pifighter.engine import FixedTickLoop  # noqa: E402
from pifighter.input import A, InputReader, InputState, ScriptBackend  # noqa: E402

try:
    from PIL import ImageFont
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 13)
except Exception:
    FONT = None


def pct(v, p):
    s = sorted(v)
    return s[min(len(s) - 1, int(len(s) * p))] if s else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--presses", type=int, default=20)
    ap.add_argument("--full", action="store_true", help="부분 갱신 없이 전체 화면 전송")
    ap.add_argument("--auto", type=int, default=0, help="소프트웨어 입력 횟수 (사람 없이)")
    ap.add_argument("--csv")
    a = ap.parse_args()

    scene = TestScene()                 # 대전 장면 위에 사각형 (실제 게임과 비슷한 부하)
    scene.fps_text = ""
    rec = {}                            # press_id -> 시각들
    st = {"lit": False, "id": 0, "done_id": 0, "n": 0}
    lock = threading.Lock()

    if a.auto:
        # 0.5초마다 6틱 누르기를 반복하는 입력 (샘플링 대기 ①은 0으로 기록)
        frames = []
        for _ in range(a.auto):
            frames += [[A]] * 6 + [[]] * 24
        reader = InputReader(ScriptBackend(frames))
        pin = None
    else:
        reader = InputReader()
        pin = dict(reader.backend._ios)[A]     # 같은 핀 객체를 1ms 폴링 스레드도 읽는다

    raw = {"t": None, "prev": False, "stop": False}

    def poller():
        while not raw["stop"]:
            v = not pin.value
            if v and not raw["prev"]:
                raw["t"] = time.perf_counter()
            raw["prev"] = v
            time.sleep(0.001)

    if pin is not None:
        threading.Thread(target=poller, daemon=True).start()

    total = a.auto or a.presses

    def tick(n):
        inp = reader.poll()
        now = time.perf_counter()
        if inp.pressed_any(A):
            st["id"] += 1
            t_raw = raw["t"] if (pin is not None and raw["t"] is not None) else now
            rec[st["id"]] = {"raw": t_raw, "tick": now}
        st["lit"] = inp.is_held(A)
        st["n"] = n
        scene.tick(n)
        if st["done_id"] >= total and not inp.is_held(A):
            loop.stop()

    def snapshot():
        s = scene.snapshot()
        s.update(lit=st["lit"], id=st["id"], t_snap=time.perf_counter())
        return s

    def draw_box(_img, d, s):
        col = (255, 255, 255) if s["lit"] else (40, 40, 60)
        d.rectangle((90, 60, 150, 120), fill=col, outline=(255, 220, 0), width=2)
        if FONT:
            d.text((60, 128), "PRESS A  %d / %d" % (min(s["id"], total), total), font=FONT, fill=(255, 255, 255))

    scene.comp.add("ui", draw_box)

    with Display() as disp:
        pres = DirtyPresenter(disp, merge=True)

        def render(s, n):
            t0 = time.perf_counter()
            img = scene.comp.compose(s)
            if a.full:
                disp.show(img)
            else:
                pres.present(img)
            t1 = time.perf_counter()
            pid = s["id"]
            if s["lit"] and pid > st["done_id"] and pid in rec:
                r = rec[pid]
                r["render_start"] = t0
                r["done"] = t1
                st["done_id"] = pid

        print("입력 지연 측정 : %s, %s" % ("부분 갱신" if not a.full else "전체 전송",
                                         "자동 %d회" % a.auto if a.auto else "A 를 %d번 눌러 주세요" % total), flush=True)
        loop = FixedTickLoop(tick, render, snapshot)
        loop.run(duration=600)
    raw["stop"] = True
    reader.close()

    rows = []
    for pid in sorted(rec):
        r = rec[pid]
        if "done" not in r:
            continue
        rows.append({"press": pid,
                     "sample_ms": round((r["tick"] - r["raw"]) * 1000, 2),
                     "tick_to_render_ms": round((r["render_start"] - r["tick"]) * 1000, 2),
                     "render_ms": round((r["done"] - r["render_start"]) * 1000, 2),
                     "total_ms": round((r["done"] - r["raw"]) * 1000, 2)})
    if not rows:
        print("측정된 입력 없음")
        return 1
    print("\n%-20s %8s %8s %8s" % ("구간", "평균", "p95", "최대"))
    for k, label in (("sample_ms", "① 샘플링 대기"), ("tick_to_render_ms", "② 판정→렌더 시작"),
                     ("render_ms", "③ 합성+전송"), ("total_ms", "합계 (누름→화면)")):
        v = [r[k] for r in rows]
        print("%-20s %7.1fms %7.1fms %7.1fms" % (label, sum(v) / len(v), pct(v, 0.95), max(v)))
    print("(%d회, %s)" % (len(rows), "전체 전송" if a.full else "부분 갱신"))
    if a.csv:
        os.makedirs(os.path.dirname(os.path.abspath(a.csv)), exist_ok=True)
        with open(a.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print("CSV 저장 :", a.csv)
    return 0


if __name__ == "__main__":
    sys.exit(main())
