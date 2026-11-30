#!/usr/bin/env python3
"""커맨드 입력 성공률 확인 (WBS 2.5 완료 기준 : ↓↘→ + A 10회 중 8회 이상 성공)

화면에 연습할 커맨드를 띄우고, A(또는 B)를 누를 때마다 시도 1회로 센다.
버퍼에 커맨드가 순서대로 들어 있었으면 성공. 화면 아래에 최근 방향 입력이 숫자패드로 보인다.

    python3 tools/check_command.py               # ↓↘→ + A (오른쪽을 보는 상태)
    python3 tools/check_command.py --cmd 623A
    python3 tools/check_command.py --cmd "[4]6B"
    python3 tools/check_command.py --left        # 왼쪽을 보는 상태로 연습

A+B 2초 누르면 종료, 종료 시 성공률을 출력한다.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from PIL import ImageFont  # noqa: E402

from pifighter.command import InputBuffer, parse  # noqa: E402
from pifighter.display import Display  # noqa: E402
from pifighter.dirty import DirtyPresenter  # noqa: E402
from pifighter.engine import FixedTickLoop  # noqa: E402
from pifighter.input import HoldDetector, InputReader  # noqa: E402
from pifighter.render import FrameComposer  # noqa: E402

try:
    BIG = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 13)
except Exception:
    BIG = FONT = ImageFont.load_default()

ARROW = {1: "DL", 2: "D", 3: "DR", 4: "L", 5: "-", 6: "R", 7: "UL", 8: "U", 9: "UR"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cmd", default="236A")
    ap.add_argument("--left", action="store_true", help="왼쪽을 보는 캐릭터 기준")
    ap.add_argument("--secs", type=float, default=180.0)
    a = ap.parse_args()
    facing = -1 if a.left else 1
    kind, seq, button = parse(a.cmd)

    reader = InputReader()
    buf = InputBuffer()
    quit_hold = HoldDetector()
    st = {"tries": 0, "ok": 0, "last": None, "until": -1, "log": []}
    loop = None

    def tick(n):
        inp = reader.poll()
        buf.push(inp, facing)
        if button in inp.pressed and not (inp.is_held("A") and inp.is_held("B")):
            hit = buf.match(a.cmd, facing, inp.pressed)
            if kind == "charge" and hit:
                buf.consume_charge()
            st["tries"] += 1
            st["ok"] += hit
            st["last"] = hit
            st["until"] = n + 40
            recent = [d for i, d in enumerate(buf.numpads(facing)) if i == 0 or d != buf.numpads(facing)[i - 1]]
            print("try %2d %s  dirs=%s" % (st["tries"], "OK  " if hit else "MISS",
                                           "".join(str(d) for d in recent)), flush=True)
        st["n"] = n
        if quit_hold.update(inp):
            loop.stop()

    def snapshot():
        dirs = buf.numpads(facing)[-12:]
        return dict(st, dirs=dirs, charge=buf.charge)

    def draw(_img, d, s):
        d.text((10, 10), "COMMAND TEST", font=FONT, fill=(200, 200, 200))
        d.text((10, 30), a.cmd + ("  (facing L)" if a.left else ""), font=BIG, fill=(255, 220, 0))
        d.text((10, 80), "%d / %d" % (s["ok"], s["tries"]), font=BIG, fill=(255, 255, 255))
        if s["tries"]:
            d.text((120, 86), "%d%%" % (100 * s["ok"] // s["tries"]), font=FONT, fill=(180, 180, 180))
        if s["last"] is not None and s.get("n", 0) < s["until"]:
            d.text((10, 120), "OK!" if s["last"] else "MISS", font=BIG,
                   fill=(80, 255, 120) if s["last"] else (255, 80, 80))
        if kind == "charge":
            w = min(200, s["charge"] * 200 // 60)
            d.rectangle((10, 160, 210, 170), outline=(255, 255, 255))
            d.rectangle((11, 161, 11 + w, 169), fill=(80, 200, 255) if w >= 200 else (60, 90, 140))
        d.text((10, 190), " ".join(ARROW[x] for x in s["dirs"]), font=FONT, fill=(150, 220, 255))
        d.text((10, 220), "hold A+B 2s to quit", font=FONT, fill=(120, 120, 120))

    comp = FrameComposer()
    comp.add("ui", draw)
    print("커맨드 연습 : %s. A+B 2초 누르면 종료." % a.cmd, flush=True)
    with Display() as disp:
        pres = DirtyPresenter(disp, merge=True)
        loop = FixedTickLoop(tick, lambda s, n: pres.present(comp.compose(s)), snapshot)
        loop.run(duration=a.secs)
    reader.close()
    if st["tries"]:
        print("\n성공 %d / %d (%.0f%%)" % (st["ok"], st["tries"], 100.0 * st["ok"] / st["tries"]))


if __name__ == "__main__":
    main()
