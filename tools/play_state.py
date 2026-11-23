#!/usr/bin/env python3
"""캐릭터 상태 머신 실기 확인 (WBS 2.1 완료 기준 : 상태별 허용 행동 동작)

P1(강철)을 본넷으로 조작하고, P2(유나)는 일정 간격으로 걷다가 공격하는 허수아비다.
임시 그래픽(사각형)으로 그리며, 몸 색이 상태를 나타낸다. 공격 중에는 팔 색이
발생(노랑) -> 지속(빨강) -> 후딜레이(파랑)로 바뀐다.

    python3 tools/play_state.py            # 90초, A+B 2초 누르면 종료

확인할 것
- 공격 중 이동 불가, 공중에서 입력 무시, 앉은 상태에서 A/B 는 앉은 공격
- P2가 공격(팔이 나옴)할 때 뒤(←)를 누르면 GUARD, ↙ 는 앉아 가드
- P2를 점프로 넘어가면 좌우가 바뀌고(코 방향), 조작도 '앞/뒤' 기준으로 유지
- 판정(2.2)은 아직 없으므로 맞아도 체력은 줄지 않는다
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from pifighter.display import Display, W, H  # noqa: E402
from pifighter.engine import FixedTickLoop  # noqa: E402
from pifighter.fighter import (ACTIVE, ATTACK, CROUCH, DOWN, GUARD, HIT, IDLE,  # noqa: E402
                               JUMP, RECOVERY, STARTUP, WALK, Fighter,
                               load_character, push_apart)
from pifighter.input import LEFT, RIGHT, HoldDetector, InputReader, InputState  # noqa: E402
from pifighter.metrics import FpsCounter  # noqa: E402
from pifighter.render import FrameComposer  # noqa: E402

try:
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 12)
except Exception:
    FONT = ImageFont.load_default()

GROUND = 200
STATE_COLOR = {IDLE: (200, 200, 200), WALK: (120, 220, 120), JUMP: (120, 180, 255),
               CROUCH: (200, 160, 255), ATTACK: (255, 200, 80), GUARD: (80, 220, 220),
               HIT: (255, 90, 90), DOWN: (130, 60, 60)}
PHASE_COLOR = {STARTUP: (255, 230, 0), ACTIVE: (255, 40, 40), RECOVERY: (60, 110, 255)}


def dummy_input(n, me, opp):
    """P2 허수아비 : 3초 주기로 다가가기 -> 펀치 -> 쉬기 -> 킥."""
    c = n % 180
    held, pressed = set(), set()
    fwd = RIGHT if me.facing > 0 else LEFT
    if 20 <= c < 60 and abs(me.x - opp.x) > 50:
        held.add(fwd)
    if c in (70, 150):
        pressed.add("A" if c == 70 else "B")
    held |= pressed
    return InputState(n, frozenset(held), frozenset(pressed), frozenset())


def background():
    bg = Image.new("RGB", (W, H), (25, 25, 45))
    d = ImageDraw.Draw(bg)
    d.rectangle((0, GROUND, W, H), fill=(60, 50, 40))
    return bg


def draw_fighter(d, s, label):
    x, top_y = s["x"], GROUND - s["y"]
    w, h = s["width"], s["height"]
    if s["state"] == DOWN:
        w, h = s["height"], 14
    x0, y0 = int(x - w / 2), int(top_y - h)
    d.rectangle((x0, y0, x0 + w, int(top_y)), fill=STATE_COLOR[s["state"]])
    f = s["facing"]
    # 코 (보는 방향)
    nx = int(x + f * w / 2)
    d.rectangle((min(nx, nx + f * 5), y0 + 6, max(nx, nx + f * 5), y0 + 11), fill=(255, 255, 255))
    # 공격 팔
    if s["phase"]:
        reach = 24 if s["phase"] == ACTIVE else 12
        ay = y0 + (h // 3 if "punch" in s["move"] else h * 2 // 3)
        ax = int(x + f * w / 2)
        d.rectangle((min(ax, ax + f * reach), ay - 3, max(ax, ax + f * reach), ay + 3),
                    fill=PHASE_COLOR[s["phase"]])
    d.text((x0, y0 - 14), label, font=FONT, fill=(255, 255, 255))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=float, default=90.0)
    a = ap.parse_args()

    p1 = Fighter(load_character("kangcheol"), x=70, facing=1)
    p2 = Fighter(load_character("yuna"), x=170, facing=-1)
    reader = InputReader()
    fps = FpsCounter()
    comp = FrameComposer(background())
    quit_hold = HoldDetector()          # A+B 2초 = 종료
    loop = None

    def tick(n):
        i1 = reader.poll()
        i2 = dummy_input(n, p2, p1)
        # 양쪽 입력을 같은 틱 기준으로 처리 (상대 상태는 이번 틱 시작 시점 것을 봄)
        p1.update(i1, p2)
        p2.update(i2, p1)
        push_apart(p1, p2)
        for tag, f in (("P1", p1), ("P2", p2)):
            for e in f.events:
                print("tick %6d %s %s" % (n, tag, e), flush=True)
        if quit_hold.update(i1):
            loop.stop()

    def snapshot():
        return p1.snapshot(), p2.snapshot()

    def draw(_img, d, snap):
        s1, s2 = snap
        draw_fighter(d, s1, "P1 " + s1["state"])
        draw_fighter(d, s2, "P2 " + s2["state"])
        d.text((6, 6), "STATE TEST  P1=%s" % (s1["move"] or ""), font=FONT, fill=(255, 255, 255))

    comp.add("fighters", draw)
    comp.add("ui", fps.draw)
    print("상태 머신 확인 시작 (%.0f초). A+B 2초 누르면 종료." % a.secs, flush=True)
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
