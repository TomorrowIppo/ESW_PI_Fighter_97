#!/usr/bin/env python3
"""리플레이 결정성 확인 (WBS 2.7 완료 기준 : 같은 입력이면 FPS와 관계없이 같은 결과)

같은 입력 기록을 렌더 속도를 바꿔 가며(화면 없이 렌더 시간을 흉내) 재생하고,
판정 이벤트 목록(틱, 종류, 기술, 데미지)과 틱마다의 상태 해시가 모두 같은지 비교한다.

    python3 tools/replay_check.py                     # 내장 시나리오(카운터·상쇄·장풍 포함) 생성 후 확인
    python3 tools/replay_check.py play.jsonl          # 실기에서 기록한 입력으로 확인
    python3 tools/replay_check.py --save demo.jsonl   # 내장 시나리오를 파일로 저장
"""
import argparse
import hashlib
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.engine import FixedTickLoop  # noqa: E402
from pifighter.game import Game  # noqa: E402
from pifighter.replay import Recorder, load, state_digest  # noqa: E402
from pifighter.input import InputState  # noqa: E402
from pifighter.rounds import FIGHT_TICKS, ROUND_TICKS  # noqa: E402

RENDER_MS = (0, 16, 22, 50, 100)      # 렌더 시간 흉내 : 60, 60, 45, 20, 10 FPS 정도


def demo_frames():
    """카운터 · 상쇄 · 장풍 · 가드가 나오는 고정 시나리오 (약 12초)."""
    rec = Recorder()
    E = frozenset()

    def put(h1=(), p1=(), h2=(), p2=(), n=1):
        for _ in range(n):
            rec.add(InputState(0, frozenset(h1) | frozenset(p1), frozenset(p1), E),
                    InputState(0, frozenset(h2) | frozenset(p2), frozenset(p2), E))

    put(n=ROUND_TICKS + FIGHT_TICKS)                     # ROUND 1, FIGHT!
    put(h1=("RIGHT",), h2=("LEFT",), n=30)               # 서로 다가가기
    for k in range(6):
        put(p1=("A",))                                   # 강철 펀치
        put(n=2 + k)                                     # 간격을 바꿔 가며
        put(p2=("B",))                                   # 유나 킥 -> 카운터/상쇄/일반 섞임
        put(n=30)
    put(h1=("RIGHT",), h2=("LEFT",), n=30)               # 다시 붙기
    put(p1=("A",), p2=("B",))                            # 같은 틱 -> 발생이 같아 상쇄
    put(n=40)
    put(h1=("LEFT",), h2=("RIGHT",), n=40)              # 떨어지기
    put(h1=("DOWN",)), put(h1=("DOWN", "RIGHT")), put(h1=("RIGHT",), p1=("A",))   # 솔더 웨이브
    put(h2=("RIGHT",), n=80)                            # 유나 가드
    put(h2=("DOWN",)), put(h2=("DOWN", "LEFT")), put(h2=("LEFT",), p2=("B",))     # 브레이크포인트
    put(n=120)
    return rec


def run_once(frames_path, render_ms):
    g = Game(replay=frames_path)
    g.reader = None
    digests = []

    def tick(n):
        g.tick(n)
        digests.append(state_digest(g.bout.match))

    def render(_s, _n):
        if render_ms:
            time.sleep(render_ms / 1000.0)

    g.loop = FixedTickLoop(tick, render, g.snapshot)
    stats = g.loop.run().summary()
    h = hashlib.sha1("".join(digests).encode()).hexdigest()[:12]
    return g.events, h, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path", nargs="?")
    ap.add_argument("--save", help="내장 시나리오를 이 파일로 저장하고 끝냄")
    a = ap.parse_args()
    path = a.path
    if a.save or not path:
        path = a.save or os.path.join(tempfile.gettempdir(), "pifighter_demo_replay.jsonl")
        demo_frames().save(path)
        if a.save:
            print("저장 :", path)
            return 0
    meta, frames = load(path)
    print("리플레이 %s : %d틱 (%.1f초), %s vs %s" % (path, len(frames), len(frames) / 60.0, meta["p1"], meta["p2"]))
    results = []
    for ms in RENDER_MS:
        ev, h, st = run_once(path, ms)
        kinds = {}
        for e in ev:
            kinds[e[1]] = kinds.get(e[1], 0) + 1
        results.append((ev, h))
        print("  렌더 %3dms : 화면 %5.1fFPS, 로직 %.2f틱/초 | 이벤트 %s | 상태 해시 %s" % (
            ms, st["fps"], st["tick_hz"], " ".join("%s %d" % kv for kv in sorted(kinds.items())) or "-", h))
    same = all(r == results[0] for r in results)
    print("\n결과 :", "PASS - 모든 렌더 속도에서 이벤트·상태가 같음" if same else "FAIL - 결과가 다름")
    if not same:
        base = results[0][0]
        for (ev, _), ms in zip(results, RENDER_MS):
            if ev != base:
                print("  %dms 차이 : %s" % (ms, [e for e in ev if e not in base][:5]))
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
