#!/usr/bin/env python3
"""최적화 결과 그래프 (WBS 6.3)

bench/results 의 측정 기록으로 "기준선 → 최종" 화면 FPS 막대 그래프를 그린다.
matplotlib 없이 Pillow 로 그려 Pi 에서도 바로 만들 수 있다.

    python3 tools/plot_results.py            # docs/img/fps_stages.png
"""
import csv
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
RES = os.path.join(ROOT, "bench", "results")
OUT = os.path.join(ROOT, "docs", "img")

# (그래프 이름, 원본 파일, stage 이름, 값 열)
STAGES = [
    ("기준선\nPIL 24MHz", "results_2026-11-17.csv", "1_pil_24MHz", "display_fps"),
    ("SPI\n64MHz", "results_2026-11-17.csv", "1_pil_64MHz", "display_fps"),
    ("numpy\n직접 전송", "summary.csv", "numpy_full_m2", "fps_avg"),
    ("부분 갱신\n(상한 없음)", "summary.csv", "dirty_uncapped", "fps_avg"),
    ("최종\n60FPS 상한", "summary.csv", "merge_capped", "fps_avg"),
]

FONTS = ["/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
         "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
         "/System/Library/Fonts/AppleSDGothicNeo.ttc",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def font(size):
    for p in FONTS:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    return ImageFont.load_default()


def value(fname, stage, col):
    path = os.path.join(RES, fname)
    rows = [r for r in csv.DictReader(open(path)) if r.get("stage") == stage and r.get(col)]
    return float(rows[-1][col]) if rows else None


def main():
    data = [(label, value(f, st, c)) for label, f, st, c in STAGES]
    missing = [label for label, v in data if v is None]
    if missing:
        print("측정값 없음 :", missing)
        return 1
    W, H = 900, 520
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)
    ft, fl, fv = font(26), font(16), font(18)
    d.text((40, 24), "PI FIGHTER '97  화면 FPS : 기준선 → 최종 (Raspberry Pi 5, 240x240)", font=ft, fill=(30, 30, 40))
    x0, y0, x1, y1 = 90, 90, W - 40, H - 90
    vmax = 120.0                                     # 상한 없는 446FPS 막대는 잘라서 표시 (축이 눌리지 않게)
    for v in (0, 20, 40, 60, 80, 100):               # 눈금 + 60FPS 선
        y = y1 - (y1 - y0) * v / vmax
        d.line((x0, y, x1, y), fill=(220, 30, 30) if v == 60 else (225, 225, 230), width=2 if v == 60 else 1)
        d.text((x0 - 50, y - 10), "%d" % v, font=fl, fill=(220, 30, 30) if v == 60 else (120, 120, 130))
    d.text((x0 + 8, y1 - (y1 - y0) * 60 / vmax - 24), "패널 주사율 약 60Hz", font=fl, fill=(220, 30, 30))
    n = len(data)
    bw = (x1 - x0) / n * 0.56
    for i, (label, v) in enumerate(data):
        cx = x0 + (x1 - x0) * (i + 0.5) / n
        top = y1 - (y1 - y0) * min(v, vmax) / vmax
        col = (70, 120, 220) if i < n - 1 else (240, 150, 30)
        d.rectangle((cx - bw / 2, top, cx + bw / 2, y1), fill=col)
        if v > vmax:                                 # 잘린 막대 : 물결 표시
            for k in (0, 8):
                yy = top + 22 + k
                d.line([(cx - bw / 2 - 4, yy + 4), (cx - bw / 6, yy - 4), (cx + bw / 6, yy + 4),
                        (cx + bw / 2 + 4, yy - 4)], fill=(255, 255, 255), width=4)
        tw = d.textlength("%.1f" % v, font=fv)
        d.text((cx - tw / 2, top - 26), "%.1f" % v, font=fv, fill=(30, 30, 40))
        for k, line in enumerate(label.split("\n")):
            lw = d.textlength(line, font=fl)
            d.text((cx - lw / 2, y1 + 10 + k * 20), line, font=fl, fill=(60, 60, 70))
    d.line((x0, y1, x1, y1), fill=(60, 60, 70), width=2)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "fps_stages.png")
    img.save(path)
    for label, v in data:
        print("  %-24s %6.1f FPS" % (label.replace("\n", " "), v))
    print("저장 :", os.path.relpath(path, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
