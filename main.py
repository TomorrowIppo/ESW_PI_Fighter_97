#!/usr/bin/env python3
"""PI FIGHTER '97 실행

    python3 main.py                 # P1 = 본넷 조작, P2 = CPU
    python3 main.py --boxes         # 판정 박스 표시 (디버그)
    python3 main.py --p1 yuna --p2 kangcheol
    python3 main.py --record play.jsonl   # 양쪽 입력 기록
    python3 main.py --replay play.jsonl   # 기록한 입력 그대로 재생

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
    ap.add_argument("--level", type=int, default=1, help="CPU 난이도 1~3 (보스는 4)")
    ap.add_argument("--no-fps", action="store_true", help="FPS 표시 끄기")
    ap.add_argument("--secs", type=float, default=None, help="이 시간 뒤 자동 종료")
    ap.add_argument("--record", help="양쪽 입력을 이 파일에 기록 (리플레이용)")
    ap.add_argument("--replay", help="기록한 입력을 그대로 재생")
    a = ap.parse_args()
    g = Game(p1=a.p1, p2=a.p2, show_boxes=a.boxes, show_fps=not a.no_fps,
             record=a.record, replay=a.replay, level=a.level)
    stats = g.run(duration=a.secs)
    print("로직 %.2f틱/초, 화면 %.1fFPS, 틱 지연 p99 %.2fms" % (
        stats["tick_hz"], stats["fps"], stats["tick_late_p99_ms"]))
    print("판정 이벤트 %d개, 최종 상태 %s" % (stats["events"], stats["digest"]))
    if a.record:
        print("입력 기록 :", a.record)
    return 0


if __name__ == "__main__":
    sys.exit(main())
