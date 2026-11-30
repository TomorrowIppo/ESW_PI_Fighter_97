#!/usr/bin/env python3
"""캐릭터 프레임 데이터 표 (WBS 2.3)

data/characters/*.json 을 읽어 기술별 발생·지속·후딜레이와 유불리를 표로 출력한다.
--md 로 마크다운 표를 만들어 docs/frame_data.md 에 넣는다. 데이터 오류는 여기서 바로 잡힌다.

    python3 tools/frame_table.py
    python3 tools/frame_table.py --md > docs/frame_data.md
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from pifighter.fighter import Move, list_characters, load_character  # noqa: E402

COLS = ("기술", "발생", "지속", "후딜", "전체", "데미지", "히트 경직", "가드 경직", "히트 유불리", "가드 유불리", "비고")


def rows(cid):
    data = load_character(cid)
    out = []
    for name, mv in data["moves"].items():
        m = Move(name, **mv)
        hit, blk = m.advantage()
        notes = []
        if m.low:
            notes.append("하단")
        if m.knockdown:
            notes.append("다운")
        if m.extra.get("projectile"):
            notes.append("장풍")
        if m.extra.get("invincible"):
            notes.append("무적 %d틱" % m.extra["invincible"])
        if m.extra.get("command"):
            notes.append(m.extra["command"])
        span = "%d~%d" % (m.startup + 1, m.startup + m.active)
        out.append((name, "1~%d" % m.startup, span, m.recovery, m.total, m.damage, m.hitstun,
                    m.blockstun, "%+d" % hit, "%+d" % blk, ", ".join(notes)))
    return data, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", action="store_true")
    a = ap.parse_args()
    if a.md:
        print("# 프레임 데이터\n")
        print("`tools/frame_table.py --md` 로 `data/characters/*.json` 에서 만든 표. 단위는 틱(1틱 = 1/60초).\n")
        print("- 발생 : 버튼을 누른 틱을 0으로 셀 때 판정이 나오기 전까지의 틱")
        print("- 유불리 : 첫 지속 틱에 맞았을 때 맞힌 쪽이 먼저 움직일 수 있는 틱 수 (경직 - 남은 지속·후딜레이)")
        print("- 카운터 히트(발생 구간에 맞음)는 데미지 1.25배, 경직 +6틱\n")
    for cid in list_characters():
        data, rs = rows(cid)
        if a.md:
            print("## %s (%s)\n" % (data["name"], data.get("name_en", cid)))
            print("체력 %d, 걷기 앞 %.1f / 뒤 %.1f px/틱\n" % (data["hp"], data["walk_forward"], data["walk_back"]))
            print("| " + " | ".join(COLS) + " |")
            print("|" + "---|" * len(COLS))
            for r in rs:
                print("| " + " | ".join(str(x) for x in r) + " |")
            print()
        else:
            print("\n[%s] HP %d" % (data["name"], data["hp"]))
            print("  %-14s %5s %6s %4s %4s %5s %7s" % ("move", "start", "active", "rec", "tot", "dmg", "hit/blk"))
            for r in rs:
                print("  %-14s %5s %6s %4d %4d %5d %7s  %s" % (r[0], r[1], r[2], r[3], r[4], r[5],
                                                             r[8] + "/" + r[9], r[10]))


if __name__ == "__main__":
    main()
