#!/usr/bin/env python3
"""장시간 플레이 테스트 (WBS 6.2 완료 기준 : 속도 저하·메모리 문제 없음)

아케이드 모드를 사람 대신 자동으로 반복한다. 대전 중에는 P1 도 CPU(레벨 3)가 조작하고,
타이틀·선택·승리·컨티뉴 화면에서는 A 를 눌러 계속 진행한다. 실제 화면 전송까지 그대로 한다.
1분마다 화면 FPS(평균·최저), 렌더 p99, 로직 틱/초, 메모리(RSS)를 기록한다.

    python3 tools/soak_test.py --minutes 30
    python3 tools/soak_test.py --minutes 30 --csv bench/results/soak_2026-12-05.csv
"""
import argparse
import csv
import gc
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.arcade import ArcadeRunner, FightScene  # noqa: E402
from pifighter.cpu import CPUController  # noqa: E402
from pifighter.input import A, InputState  # noqa: E402

E = frozenset()


def rss_mb():
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except OSError:
        pass
    return 0.0


class AutoPlayer:
    """InputReader 대신 꽂는 입력 : 대전은 CPU, 나머지 화면은 A 연타."""

    def __init__(self, runner):
        self.runner = runner
        self.cpu = CPUController(level=3, seed=2026)
        self.n = 0
        self.fight = None

    def poll(self):
        self.n += 1
        sc = self.runner.arcade.scene
        if isinstance(sc, FightScene):
            if sc is not self.fight:
                self.fight = sc
                self.cpu = CPUController(level=3, seed=2026 + self.n)
            m = sc.game.bout.match
            return self.cpu(self.n, m.p1, m.p2)
        if self.n % 30 == 0:
            return InputState(self.n, frozenset((A,)), frozenset((A,)), E)
        return InputState(self.n, E, E, E)

    def close(self):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--csv")
    a = ap.parse_args()

    runner = ArcadeRunner(show_fps=True)
    runner.reader = AutoPlayer(runner)
    rows = []
    win = {"t0": time.perf_counter(), "frames": [], "render": []}
    last = {"t": time.perf_counter()}
    t_start = time.perf_counter()
    scenes = {"n": 0, "last": None}

    def hook(s, n):
        now = time.perf_counter()
        win["frames"].append(now)
        win["render"].append((now - last["t"]) * 1000.0)
        last["t"] = now
        sc = runner.arcade.scene.name
        if sc != scenes["last"]:
            scenes["n"] += 1
            scenes["last"] = sc
        if now - win["t0"] >= 60.0:
            fr = win["frames"]
            secs = fr[-1] - fr[0]
            # 1초 창마다 FPS -> 최저값 (마지막 덜 찬 1초는 제외)
            buckets = {}
            for x in fr:
                k = int(x - fr[0])
                buckets[k] = buckets.get(k, 0) + 1
            per_sec = [buckets.get(k, 0) for k in range(int(secs))]
            gaps = sorted(win["render"])
            row = {"minute": len(rows) + 1,
                   "fps_avg": round((len(fr) - 1) / secs, 1) if secs > 0 else 0,
                   "fps_min_1s": min(per_sec) if per_sec else 0,
                   "frame_gap_p99_ms": round(gaps[int(len(gaps) * 0.99) - 1], 1),
                   "tick_hz": round(runner.loop.stats.ticks / runner.loop.stats.elapsed(), 2),
                   "rss_mb": round(rss_mb(), 1),
                   "gc_objects": len(gc.get_objects()),
                   "scene_changes": scenes["n"],
                   "history_len": len(runner.arcade.history),
                   "endings": runner.arcade.history.count("ending")}
            rows.append(row)
            print("  %3d분  FPS %5.1f (1초 최저 %2d)  간격 p99 %5.1fms  틱 %.2f  RSS %.1fMB  객체 %d  장면 %d  엔딩 %d"
                  % (row["minute"], row["fps_avg"], row["fps_min_1s"], row["frame_gap_p99_ms"],
                     row["tick_hz"], row["rss_mb"], row["gc_objects"], row["scene_changes"], row["endings"]),
                  flush=True)
            win["t0"], win["frames"], win["render"] = now, [], []

    runner.frame_hook = hook
    print("장시간 테스트 %.0f분 시작" % a.minutes, flush=True)
    runner.run(duration=a.minutes * 60)
    print("\n총 %.1f분, 엔딩 %d회, 장면 전환 %d회" % ((time.perf_counter() - t_start) / 60.0,
                                                runner.arcade.history.count("ending"), scenes["n"]))
    if rows:
        first, lastr = rows[0], rows[-1]
        print("FPS %.1f -> %.1f, RSS %.1f -> %.1fMB, 객체 %d -> %d" % (
            first["fps_avg"], lastr["fps_avg"], first["rss_mb"], lastr["rss_mb"],
            first["gc_objects"], lastr["gc_objects"]))
    if a.csv and rows:
        os.makedirs(os.path.dirname(os.path.abspath(a.csv)), exist_ok=True)
        with open(a.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print("CSV 저장 :", a.csv)


if __name__ == "__main__":
    main()
