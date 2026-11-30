#!/usr/bin/env python3
"""최적화 단계별 FPS 측정 (WBS 1.4)

표준 테스트 장면(pifighter/bench_scene.py)을 60Hz 고정 틱 루프로 같은 시간 동안 돌리면서
프레임마다 합성·변환·전송 시간과 FPS를 기록한다. 최적화를 하나 적용할 때마다
--stage 이름만 바꿔 같은 조건으로 다시 돌리면 된다.

    python3 tools/measure.py --stage numpy_full              # 기본 10초, SPI 64MHz
    python3 tools/measure.py --stage numpy_full --baud 24    # 클럭만 바꿔 비교
    python3 tools/measure.py --stage numpy_full --no-overlay # 화면 FPS 표시 끄기
    python3 tools/measure.py --stage dirty --dirty           # 부분 갱신 (1.5)
    python3 tools/measure.py --stage dirty_merge --merge     # 부분 갱신 + 영역 합치기 (1.6)

부분 갱신 단계의 convert_ms 에는 프레임 비교 시간이 포함된다.

결과
- bench/results/frames/<날짜>_<stage>.csv : 프레임별 기록
- bench/results/summary.csv               : 단계별 요약 한 줄씩 누적

측정 중 조이스틱 가운데 버튼을 누르면 화면 FPS 표시를 켜고 끌 수 있다.
"""
import argparse
import datetime
import os
import sys
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)

from pifighter.bench_scene import TestScene  # noqa: E402
from pifighter.display import Display  # noqa: E402
from pifighter.dirty import DirtyPresenter  # noqa: E402
from pifighter.engine import FixedTickLoop  # noqa: E402
from pifighter.metrics import FpsCounter, FrameLogger  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="numpy_full")
    ap.add_argument("--secs", type=float, default=10.0)
    ap.add_argument("--baud", type=int, default=64, help="SPI MHz")
    ap.add_argument("--no-overlay", action="store_true", help="화면 FPS 표시 끄기")
    ap.add_argument("--no-input", action="store_true", help="버튼 읽지 않기")
    ap.add_argument("--headless", action="store_true", help="본넷 없이 (전송 생략)")
    ap.add_argument("--dirty", action="store_true", help="부분 갱신 (WBS 1.5)")
    ap.add_argument("--merge", action="store_true", help="부분 갱신 + 영역 합치기 (WBS 1.6)")
    ap.add_argument("--sparks", type=int, default=0, help="흩어진 작은 이펙트 수 (영역이 많아지는 장면)")
    ap.add_argument("--uncapped", action="store_true",
                    help="60FPS 상한 없이 최대한 빨리 그리기 (상한 효과 비교용, 같은 틱을 여러 번 그림)")
    ap.add_argument("--out", default=os.path.join(ROOT, "bench", "results"))
    a = ap.parse_args()

    sc = TestScene(sparks=a.sparks)
    sc.fps_text = ""
    fps = FpsCounter(enabled=not a.no_overlay)
    sc.comp.add("ui", fps.draw)
    log = FrameLogger(a.stage, meta={"date": datetime.date.today().isoformat(),
                                     "spi_mhz": a.baud})

    reader = None
    if not (a.no_input or a.headless):
        try:
            from pifighter.input import CENTER, InputReader
            reader = InputReader()
        except Exception as e:  # 본넷 없이 PC에서 돌릴 때
            print("입력 없이 측정 (%s)" % e)

    def tick(n):
        if reader is not None and reader.poll().pressed_any(CENTER):
            fps.toggle()
        sc.tick(n)

    with Display(baudrate=a.baud * 1_000_000, headless=a.headless) as disp:
        pres = DirtyPresenter(disp, merge=a.merge) if (a.dirty or a.merge) else None
        px = {"sum": 0, "rects": 0, "n": 0}

        def render(snap, n):
            t0 = time.perf_counter()
            img = sc.comp.compose(snap)
            if pres is None:
                disp.show(img)
                conv, send = disp.convert_ms, disp.send_ms
            else:
                pres.present(img)
                conv, send = pres.convert_ms + pres.diff_ms, pres.send_ms
                px["sum"] += pres.pixels
                px["rects"] += len(pres.rects)
                px["n"] += 1
            render_ms = (time.perf_counter() - t0) * 1000.0
            log.log(n, sc.comp.compose_ms, conv, send, render_ms, fps.frame())

        print("[%s] SPI %dMHz, %.0f초 측정 중..." % (a.stage, a.baud, a.secs), flush=True)
        loop = FixedTickLoop(tick, render, sc.snapshot)
        if a.uncapped:
            # 판정 틱은 그대로 60Hz, 렌더는 새 틱을 기다리지 않고 계속 그린다
            import threading
            th = threading.Thread(target=lambda: loop.run(duration=a.secs), daemon=True)
            loop_render, loop.render_fn = render, (lambda snap, n: None)
            th.start()
            time.sleep(0.05)
            while th.is_alive():
                loop_render(sc.snapshot(), loop.stats.ticks)
            th.join()
        ls = loop.stats.summary() if a.uncapped else loop.run(duration=a.secs).summary()
    if reader is not None:
        reader.close()

    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
    frames_path = log.save(os.path.join(a.out, "frames", "%s_%s.csv" % (stamp, a.stage)))
    row = log.append_summary(os.path.join(a.out, "summary.csv"),
                             {"tick_hz": ls["tick_hz"], "tick_late_p99_ms": ls["tick_late_p99_ms"],
                              "skipped_ticks": ls["skipped_ticks"]})
    print("  화면 평균 %.1fFPS (최저 %.1f) | 합성 %.2f 변환 %.2f 전송 %.2fms | 로직 %.2f틱/초, 지연 p99 %.2fms"
          % (row["fps_avg"], row["fps_min"], row["compose_ms"], row["convert_ms"], row["send_ms"],
             row["tick_hz"], row["tick_late_p99_ms"]))
    if px["n"]:
        print("  프레임당 평균 영역 %.1f개, %.0f픽셀 (전체의 %.1f%%)" % (
            px["rects"] / px["n"], px["sum"] / px["n"], 100.0 * px["sum"] / px["n"] / (240 * 240)))
    print("  프레임 기록 :", os.path.relpath(frames_path, ROOT))
    print("  요약 누적   :", os.path.relpath(os.path.join(a.out, "summary.csv"), ROOT))


if __name__ == "__main__":
    main()
