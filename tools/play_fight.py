#!/usr/bin/env python3
"""히트박스 + 펀치/킥 + 가드 실기 확인 (WBS 2.2 완료 기준 : 피격 시 체력 감소, 가드 시 감소량 축소)

P1(강철)은 본넷으로 조작하고, P2(유나)는 다가와서 공격하거나 가드하는 허수아비다.
디버그 모드로 판정 박스를 색 사각형으로 표시한다.
초록 테두리 = 피격 박스(몸), 빨강 채움 = 공격 판정(지속 구간에만 나옴).

    python3 tools/play_fight.py              # 120초, A+B 2초 누르면 종료
    python3 tools/play_fight.py --no-boxes   # 판정 박스 숨기기

P2 행동 (6초 주기) : 다가와서 펀치 -> 킥 -> 2초 동안 뒤 방향 가드 -> 앉아 가드
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from play_state import FONT, GROUND, background, draw_fighter  # noqa: E402

from pifighter.combat import hitbox, hurtbox  # noqa: E402
from pifighter.display import Display  # noqa: E402
from pifighter.engine import FixedTickLoop  # noqa: E402
from pifighter.input import DOWN, LEFT, RIGHT, HoldDetector, InputReader, InputState  # noqa: E402
from pifighter.match import Match  # noqa: E402
from pifighter.metrics import FpsCounter  # noqa: E402
from pifighter.render import FrameComposer  # noqa: E402


def dummy_input(n, me, opp):
    c = n % 360
    held, pressed = set(), set()
    fwd = RIGHT if me.facing > 0 else LEFT
    back = LEFT if me.facing > 0 else RIGHT
    dist = abs(me.x - opp.x)
    if c < 150 and dist > 40:
        held.add(fwd)
    if c in (60, 120):
        pressed.add("A" if c == 60 else "B")
    if 180 <= c < 300:
        held.add(back)                      # 서서 가드
    elif 300 <= c < 360:
        held |= {back, DOWN}                # 앉아 가드
    held |= pressed
    return InputState(n, frozenset(held), frozenset(pressed), frozenset())


def box_to_screen(b):
    x0, y0, x1, y1 = b
    return (int(x0), int(GROUND - y1), int(x1), int(GROUND - y0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=float, default=120.0)
    ap.add_argument("--no-boxes", action="store_true")
    a = ap.parse_args()

    m = Match()
    reader = InputReader()
    fps = FpsCounter()
    comp = FrameComposer(background())
    quit_hold = HoldDetector()
    popup = {"text": "", "until": -1}
    loop = None

    def tick(n):
        i1 = reader.poll()
        hits = m.tick(i1, dummy_input(n, m.p2, m.p1))
        for h in hits:
            who = "P1>P2" if h["defender"] is m.p2 else "P2>P1"   # 때린 쪽 > 맞은 쪽
            kind = "GUARD" if h["blocked"] else "HIT"
            popup["text"] = "%s %s -%d" % (who, kind, h["damage"])
            popup["until"] = n + 40
            print("tick %6d %s %s %s -%d  (HP P1 %d / P2 %d)" % (
                n, who, kind, h["move"].name, h["damage"], m.p1.hp, m.p2.hp), flush=True)
        if m.winner is not None and m.p1.state != "DOWN" and m.p2.state != "DOWN":
            # 확인용이므로 K.O. 후 일어나면 체력을 다시 채운다 (라운드는 WBS 3.2)
            print("tick %6d K.O. -> 체력 리셋" % n, flush=True)
            m.p1.hp, m.p2.hp, m.winner = m.p1.max_hp, m.p2.max_hp, None
        if quit_hold.update(i1):
            loop.stop()

    def snapshot():
        s1, s2 = m.snapshot()
        boxes = [] if a.no_boxes else [
            ("hurt", hurtbox(m.p1)), ("hurt", hurtbox(m.p2)),
            ("hit", hitbox(m.p1)), ("hit", hitbox(m.p2))]
        return s1, s2, boxes, popup["text"] if m.tick_no < popup["until"] else ""

    def draw(_img, d, snap):
        s1, s2, boxes, text = snap
        draw_fighter(d, s1, "P1")
        draw_fighter(d, s2, "P2")
        for kind, b in boxes:
            if b is None:
                continue
            r = box_to_screen(b)
            if kind == "hurt":
                d.rectangle(r, outline=(0, 255, 0))
            else:
                d.rectangle(r, fill=(255, 0, 0), outline=(255, 255, 255))

    def hud(_img, d, snap):
        s1, s2, _, text = snap
        for s, x0, x1 in ((s1, 6, 110), (s2, 130, 234)):
            w = int((x1 - x0 - 2) * s["hp"] / s["max_hp"])
            d.rectangle((x0, 8, x1, 18), outline=(255, 255, 255))
            if s is s1:
                d.rectangle((x0 + 1, 9, x0 + 1 + w, 17), fill=(255, 220, 0))
            else:
                d.rectangle((x1 - 1 - w, 9, x1 - 1, 17), fill=(255, 220, 0))
            d.text((x0, 20), "%d" % s["hp"], font=FONT, fill=(255, 255, 255))
        if text:
            d.text((70, 60), text, font=FONT, fill=(255, 80, 80) if "HIT" in text else (80, 220, 255))

    comp.add("fighters", draw)
    comp.add("ui", hud)
    comp.add("ui", fps.draw)
    print("판정 확인 시작 (%.0f초). A+B 2초 누르면 종료." % a.secs, flush=True)
    with Display() as disp:
        def render(snap, n):
            disp.show(comp.compose(snap))
            fps.frame()

        loop = FixedTickLoop(tick, render, snapshot)
        s = loop.run(duration=a.secs).summary()
    reader.close()
    print("\n로직 %.2f틱/초, 화면 %.1fFPS, 틱 지연 p99 %.2fms" % (
        s["tick_hz"], s["fps"], s["tick_late_p99_ms"]))


if __name__ == "__main__":
    main()
