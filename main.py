#!/usr/bin/env python3
"""PI FIGHTER '97 실행

    python3 main.py                 # P1 = 본넷 조작, P2 = CPU
    python3 main.py --boxes         # 판정 박스 표시 (디버그)
    python3 main.py --p1 yuna --p2 kangcheol

A+B 를 3초 누르고 있으면 종료한다.
"""
import argparse
import sys

from pifighter.game import Game


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--p1", default="kangcheol")
    ap.add_argument("--p2", default="yuna")
    ap.add_argument("--boxes", action="store_true", help="판정 박스 표시")
    ap.add_argument("--no-fps", action="store_true", help="FPS 표시 끄기")
    ap.add_argument("--secs", type=float, default=None, help="이 시간 뒤 자동 종료")
    a = ap.parse_args()
    g = Game(p1=a.p1, p2=a.p2, show_boxes=a.boxes, show_fps=not a.no_fps)
    stats = g.run(duration=a.secs)
    print("로직 %.2f틱/초, 화면 %.1fFPS, 틱 지연 p99 %.2fms" % (
        stats["tick_hz"], stats["fps"], stats["tick_late_p99_ms"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
