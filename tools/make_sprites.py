#!/usr/bin/env python3
"""스프라이트·배경·이펙트 생성 (WBS 5.1, 5.2)

도트 그림을 코드로 그린다. 관절(어깨·팔꿈치·엉덩이·무릎) 각도로 자세를 정의하고,
외곽선 → 채색 순서로 두 번 그려 90년대 아케이드 느낌의 굵은 외곽선을 만든다.
같은 코드면 항상 같은 그림이 나오므로, 수정은 이 파일에서 하고 다시 실행한다.

    python3 tools/make_sprites.py           # assets/ 에 PNG + sprites.json 생성
    python3 tools/make_sprites.py --sheet   # 확인용 시트(assets/preview_*.png, 커밋 안 함)도 생성

프레임 크기 48x64, 발 가운데(24, 63)가 기준점. 원본은 오른쪽을 본다 (왼쪽은 불러올 때 좌우 반전).
"""
import argparse
import json
import math
import os

from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(ROOT, "assets")
FW, FH = 48, 64
FOOT = (24, 63)
OUTLINE = (20, 14, 24, 255)

CHARS = {
    "kangcheol": {
        "height": 64, "head_r": 7, "torso": 19, "shoulder": 7, "hip": 5,
        "upper_arm": 11, "fore_arm": 10, "thigh": 13, "shin": 13,
        "limb": 5, "leg": 6,
        "skin": (236, 186, 136), "hair": (40, 28, 20), "band": (210, 40, 40),
        "top": (232, 232, 222), "pants": (44, 74, 150), "strap": (44, 74, 150),
        "glove": (250, 200, 40), "shoe": (90, 56, 30), "extra": "headband",
    },
    "yuna": {
        "height": 60, "head_r": 7, "torso": 17, "shoulder": 5, "hip": 4,
        "upper_arm": 10, "fore_arm": 9, "thigh": 12, "shin": 12,
        "limb": 4, "leg": 5,
        "skin": (246, 206, 170), "hair": (52, 30, 60), "band": (90, 220, 255),
        "top": (140, 76, 210), "pants": (40, 42, 66), "strap": (110, 56, 180),
        "glove": (246, 206, 170), "shoe": (240, 240, 250), "extra": "ponytail",
    },
}

# 자세 : 각도는 절대 각도(도). 0 = 앞(오른쪽), 90 = 아래, -90 = 위, 180 = 뒤
#   lean : 몸통 기울기(앞 +), drop : 엉덩이가 내려가는 정도(px)
#   af/ab : 앞/뒤 팔 (위팔, 아래팔), lf/lb : 앞/뒤 다리 (허벅지, 정강이)
POSES = {
    "idle0":   dict(lean=3, drop=1, af=(60, -35), ab=(75, -15), lf=(78, 96), lb=(104, 86)),
    "idle1":   dict(lean=3, drop=2, af=(62, -30), ab=(77, -10), lf=(76, 98), lb=(106, 84)),
    "walk0":   dict(lean=5, drop=1, af=(55, -30), ab=(85, -5), lf=(62, 100), lb=(118, 82)),
    "walk1":   dict(lean=5, drop=0, af=(62, -30), ab=(78, -10), lf=(86, 94), lb=(94, 88)),
    "walk2":   dict(lean=5, drop=1, af=(68, -25), ab=(70, -15), lf=(118, 82), lb=(62, 100)),
    "walk3":   dict(lean=5, drop=0, af=(62, -30), ab=(78, -10), lf=(94, 88), lb=(86, 94)),
    "punch_s": dict(lean=-2, drop=2, af=(125, -20), ab=(70, -30), lf=(72, 98), lb=(112, 84)),
    "punch_a": dict(lean=10, drop=2, af=(-2, -2), ab=(110, 60), lf=(66, 100), lb=(118, 80)),
    "punch_r": dict(lean=6, drop=2, af=(30, -10), ab=(100, 40), lf=(70, 98), lb=(114, 82)),
    "kick_s":  dict(lean=-6, drop=0, af=(100, 30), ab=(60, -40), lf=(15, 100), lb=(96, 90)),
    "kick_a":  dict(lean=-14, drop=0, af=(120, 70), ab=(50, -50), lf=(-8, -8), lb=(98, 88)),
    "kick_r":  dict(lean=-6, drop=0, af=(100, 30), ab=(60, -40), lf=(35, 105), lb=(96, 90)),
    "crouch":  dict(lean=12, drop=17, af=(50, -40), ab=(70, -20), lf=(20, 110), lb=(80, 165)),
    "c_punch": dict(lean=16, drop=17, af=(2, 2), ab=(90, 40), lf=(20, 110), lb=(80, 165)),
    "c_kick":  dict(lean=-4, drop=20, af=(100, 40), ab=(120, 60), lf=(4, 2), lb=(85, 170)),
    "jump":    dict(lean=2, drop=6, af=(-30, -80), ab=(-50, -95), lf=(25, 115), lb=(55, 135)),
    "guard":   dict(lean=-4, drop=3, af=(30, -85), ab=(20, -75), lf=(74, 98), lb=(110, 84)),
    "c_guard": dict(lean=8, drop=17, af=(25, -80), ab=(15, -70), lf=(20, 110), lb=(80, 165)),
    "hit0":    dict(lean=-16, drop=2, af=(150, 170), ab=(160, 185), lf=(72, 96), lb=(108, 90)),
    "hit1":    dict(lean=-24, drop=4, af=(165, 190), ab=(175, 200), lf=(66, 96), lb=(114, 92)),
    "upper":   dict(lean=8, drop=0, af=(-82, -92), ab=(110, 60), lf=(80, 96), lb=(116, 86)),
    "shoot":   dict(lean=10, drop=4, af=(-4, 0), ab=(6, 2), lf=(64, 100), lb=(120, 80)),
    "dash":    dict(lean=26, drop=6, af=(-12, -4), ab=(150, 170), lf=(48, 108), lb=(140, 150)),
    "super":   dict(lean=0, drop=2, af=(-60, -80), ab=(-120, -100), lf=(70, 100), lb=(110, 80)),
}


def _pt(p, ang, ln):
    a = math.radians(ang)
    return (p[0] + math.cos(a) * ln, p[1] + math.sin(a) * ln)


def _seg(d, a, b, w, col):
    d.line((a, b), fill=col, width=w)
    r = w / 2.0
    for p in (a, b):
        d.ellipse((p[0] - r, p[1] - r, p[0] + r, p[1] + r), fill=col)


def draw_pose(c, pose):
    img = Image.new("RGBA", (FW, FH), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    p = POSES[pose]
    legs = c["thigh"] + c["shin"]
    hip = (FOOT[0] - 2, FOOT[1] - legs - 1 + p["drop"])
    lean = math.radians(p["lean"])
    neck = (hip[0] + math.sin(lean) * c["torso"], hip[1] - math.cos(lean) * c["torso"])
    head = (neck[0] + math.sin(lean) * (c["head_r"] + 1), neck[1] - c["head_r"] - 1)
    sh_f = (neck[0] + 2, neck[1] + 2)
    sh_b = (neck[0] - 2, neck[1] + 2)
    hip_f, hip_b = (hip[0] + 2, hip[1]), (hip[0] - 2, hip[1])

    def limb(origin, angs, l1, l2):
        e = _pt(origin, angs[0], l1)
        return e, _pt(e, angs[1], l2)

    arm_f = limb(sh_f, p["af"], c["upper_arm"], c["fore_arm"])
    arm_b = limb(sh_b, p["ab"], c["upper_arm"], c["fore_arm"])
    leg_f = limb(hip_f, p["lf"], c["thigh"], c["shin"])
    leg_b = limb(hip_b, p["lb"], c["thigh"], c["shin"])

    def parts(outline):
        k = 2 if outline else 0
        col = (lambda x: OUTLINE) if outline else (lambda x: x + (255,))
        shade = (lambda x: OUTLINE) if outline else (lambda x: tuple(int(v * 0.72) for v in x) + (255,))
        # 뒤 팔·다리 (어둡게)
        _seg(d, sh_b, arm_b[0], c["limb"] + k, shade(c["top"]))
        _seg(d, arm_b[0], arm_b[1], c["limb"] - 1 + k, shade(c["skin"]))
        _seg(d, hip_b, leg_b[0], c["leg"] + k, shade(c["pants"]))
        _seg(d, leg_b[0], leg_b[1], c["leg"] - 1 + k, shade(c["pants"]))
        _seg(d, leg_b[1], (leg_b[1][0] + 3, leg_b[1][1]), c["leg"] - 1 + k, shade(c["shoe"]))
        # 몸통
        _seg(d, hip, neck, c["shoulder"] * 2 - 2 + k, col(c["top"]))
        if not outline:
            _seg(d, hip, ((hip[0] + neck[0]) / 2, (hip[1] + neck[1]) / 2), c["hip"] * 2, col(c["pants"]))
            if c["extra"] == "headband":   # 작업복 멜빵
                _seg(d, (neck[0] - 3, neck[1] + 3), (hip[0] - 3, hip[1] - 6), 2, col(c["strap"]))
                _seg(d, (neck[0] + 3, neck[1] + 3), (hip[0] + 3, hip[1] - 6), 2, col(c["strap"]))
        # 앞 다리
        _seg(d, hip_f, leg_f[0], c["leg"] + k, col(c["pants"]))
        _seg(d, leg_f[0], leg_f[1], c["leg"] - 1 + k, col(c["pants"]))
        _seg(d, leg_f[1], (leg_f[1][0] + 3, leg_f[1][1]), c["leg"] - 1 + k, col(c["shoe"]))
        # 머리
        r = c["head_r"] + (1 if outline else 0)
        if c["extra"] == "ponytail":
            tail = (head[0] - r - 4, head[1] + 2)
            _seg(d, (head[0] - r + 2, head[1] - 2), tail, 4 + k, col(c["hair"]))
        d.ellipse((head[0] - r, head[1] - r, head[0] + r, head[1] + r), fill=col(c["skin"]))
        if not outline:
            d.pieslice((head[0] - r, head[1] - r, head[0] + r, head[1] + r), 180, 360, fill=col(c["hair"]))
            d.rectangle((head[0] - r, head[1] - 1, head[0] - r + 3, head[1] + 2), fill=col(c["hair"]))
            ex = head[0] + r - 3
            d.point((ex, head[1] + 1), fill=OUTLINE)                       # 눈
            if c["extra"] == "headband":
                d.rectangle((head[0] - r, head[1] - 3, head[0] + r, head[1] - 2), fill=col(c["band"]))
                d.line((head[0] - r, head[1] - 2, head[0] - r - 4, head[1] + 2), fill=col(c["band"]))
            else:                                                           # 안경
                d.rectangle((ex - 2, head[1] - 1, ex + 2, head[1] + 2), outline=col(c["band"]))
        # 앞 팔
        _seg(d, sh_f, arm_f[0], c["limb"] + k, col(c["top"]))
        _seg(d, arm_f[0], arm_f[1], c["limb"] - 1 + k, col(c["skin"]))
        g = (c["limb"] + 1 + k) / 2.0
        d.ellipse((arm_f[1][0] - g, arm_f[1][1] - g, arm_f[1][0] + g, arm_f[1][1] + g), fill=col(c["glove"]))

    parts(True)
    parts(False)
    return img


def down_frame(c):
    """쓰러짐 : 서 있는 그림을 눕힌다 (머리가 뒤쪽)."""
    stand = draw_pose(c, "hit1")
    lying = stand.rotate(90, expand=True)              # 64x48
    lying = lying.crop(lying.getbbox())                # 실제 그림 부분만
    canvas = Image.new("RGBA", (FW + 16, FH), (0, 0, 0, 0))
    canvas.paste(lying, ((FW + 16 - lying.width) // 2 - 6, FH - lying.height), lying)
    return canvas


ANIMS = {
    # 이름 : 프레임 목록 (자세 이름)
    "idle": ["idle0", "idle0", "idle1", "idle1"],
    "walk": ["walk0", "walk1", "walk2", "walk3"],
    "punch": ["punch_s", "punch_a", "punch_r"],
    "kick": ["kick_s", "kick_a", "kick_r"],
    "crouch": ["crouch"], "crouch_punch": ["crouch", "c_punch", "crouch"],
    "crouch_kick": ["crouch", "c_kick", "crouch"],
    "jump": ["jump"], "guard": ["guard"], "crouch_guard": ["c_guard"],
    "hit": ["hit0", "hit1"], "upper": ["crouch", "upper", "idle0"],
    "shoot": ["punch_s", "shoot", "shoot"], "dash": ["punch_s", "dash", "punch_r"],
    "super": ["super", "dash", "upper"],
}


def build_character(cid):
    c = CHARS[cid]
    names = sorted({p for frames in ANIMS.values() for p in frames})
    frames = {n: draw_pose(c, n) for n in names}
    frames["down"] = down_frame(c)
    cols = 8
    order = names + ["down"]
    sheet = Image.new("RGBA", (cols * (FW + 16), ((len(order) + cols - 1) // cols) * FH), (0, 0, 0, 0))
    meta = {"frame_w": FW + 16, "frame_h": FH, "anchor": [FOOT[0], FOOT[1]], "frames": {}, "anims": ANIMS}
    for i, n in enumerate(order):
        x, y = (i % cols) * (FW + 16), (i // cols) * FH
        sheet.paste(frames[n], (x, y), frames[n])
        meta["frames"][n] = [x, y]
    return sheet, meta


# ---------------------------------------------------------------- 배경 / 이펙트
def background():
    """대전 배경 : 밤의 전자공학 실험실. 바닥 y=200 (게임 GROUND)."""
    W = H = 240
    bg = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(bg)
    for y in range(H):                                  # 벽 그라데이션
        t = y / 200.0
        d.line((0, y, W, y), fill=(int(18 + 20 * t), int(22 + 28 * t), int(48 + 30 * t)))
    for x in range(8, W, 26):                           # PCB 배선 무늬
        d.line((x, 34, x, 120 + (x * 7) % 40), fill=(28, 90, 70))
        d.line((x, 120 + (x * 7) % 40, x + 13, 133 + (x * 7) % 40), fill=(28, 90, 70))
        d.ellipse((x - 2, 32, x + 2, 36), fill=(200, 170, 60))
    d.rectangle((150, 46, 222, 96), fill=(16, 20, 30), outline=(90, 100, 120))   # 오실로스코프
    for i in range(70):
        y = 71 + int(14 * math.sin(i / 5.0))
        d.point((152 + i, y), fill=(90, 255, 140))
    d.rectangle((150, 98, 222, 104), fill=(60, 66, 80))
    d.rectangle((14, 60, 66, 104), fill=(40, 34, 30), outline=(110, 90, 70))    # 부품 서랍
    for r in range(4):
        for c in range(3):
            d.rectangle((18 + c * 16, 64 + r * 10, 30 + c * 16, 71 + r * 10), fill=(90, 72, 56))
            d.point((24 + c * 16, 67 + r * 10), fill=(220, 200, 150))
    d.rectangle((0, 150, W, 158), fill=(70, 56, 44))    # 작업대
    d.rectangle((0, 158, W, 162), fill=(40, 30, 24))
    for x in (20, 220):
        d.rectangle((x - 4, 162, x + 4, 200), fill=(40, 30, 24))
    d.rectangle((0, 200, W, H), fill=(58, 58, 66))      # 바닥 타일
    for x in range(0, W, 24):
        d.line((x, 200, x - 20, H), fill=(44, 44, 52))
    for y in (212, 226):
        d.line((0, y, W, y), fill=(44, 44, 52))
    d.line((0, 200, W, 200), fill=(120, 120, 136))
    return bg


def effects():
    """공용 이펙트 시트 (WBS 5.2, 실기 피드백 "이펙트가 너무 작다" 반영해 키움)
    - 타격 불꽃 48px x 4프레임, 카운터 불꽃 56px x 4프레임, 가드 불꽃 44px x 4프레임
    - 장풍 32px x 2종 x 2프레임 (꼬리 포함)
    프레임마다 크기가 달라 sprites.json 에 [x, y, 폭, 높이] 로 기록한다."""
    items = []

    def spark(i, size, col, core, rays=10, ring=False):
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        c = size / 2.0
        r = size * (0.22 + 0.09 * i)
        fade = 255 - i * 45
        if i == 0:                                       # 첫 프레임 : 하얀 섬광
            d.ellipse((c - r * 0.9, c - r * 0.9, c + r * 0.9, c + r * 0.9), fill=(255, 255, 255, 235))
        for k in range(rays):
            a = math.radians(k * 360.0 / rays + i * 9)
            ln = r * (1.0 if k % 2 == 0 else 0.6)
            w = 4 if k % 2 == 0 else 3
            p0 = (c + math.cos(a) * r * 0.25, c + math.sin(a) * r * 0.25)
            p1 = (c + math.cos(a) * ln, c + math.sin(a) * ln)
            d.line((p0, p1), fill=OUTLINE[:3] + (fade,), width=w + 2)
            d.line((p0, p1), fill=col + (fade,), width=w)
        if ring and i >= 1:
            rr = r * 1.15
            d.ellipse((c - rr, c - rr, c + rr, c + rr), outline=col + (fade,), width=3)
        cr = max(2, int(size * 0.12) - i * 2)
        d.ellipse((c - cr, c - cr, c + cr, c + cr), fill=core + (fade,))
        return img

    def guard(i, size=44):
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        c = size / 2.0
        r = size * (0.28 + 0.06 * i)
        fade = 255 - i * 50
        for w, col in ((7, OUTLINE[:3]), (5, (100, 200, 255)), (2, (230, 250, 255))):
            d.arc((c - r, c - r, c + r, c + r), 110, 250, fill=col + (fade,), width=w)
        for k in range(4):
            a = math.radians(150 + k * 20)
            d.line((c + math.cos(a) * r, c + math.sin(a) * r, c + math.cos(a) * (r + 6 + i * 2),
                    c + math.sin(a) * (r + 6 + i * 2)), fill=(180, 230, 255, fade), width=2)
        return img

    def blob(i, freeze, size=32):
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        c = size / 2.0
        if freeze:
            rr = 11 + i
            d.ellipse((c - rr - 3, c - rr - 3, c + rr + 3, c + rr + 3), outline=(150, 210, 255, 200), width=2)
            d.ellipse((c - rr, c - rr, c + rr, c + rr), fill=(70, 150, 255, 255), outline=(220, 240, 255, 255), width=2)
            d.rectangle((c - 5, c - 6, c - 2, c + 6), fill=(255, 255, 255, 255))   # 일시정지 표시
            d.rectangle((c + 2, c - 6, c + 5, c + 6), fill=(255, 255, 255, 255))
        else:
            for k in range(4):                                                   # 불꽃 꼬리
                x0 = 2 + k * 3 - i * 2
                d.line((x0, c - 3 + k * 2, c - 6, c - 3 + k * 2), fill=(255, 120 + k * 30, 30, 255), width=2)
            d.ellipse((c - 9, c - 8, c + 9, c + 8), fill=(205, 205, 215, 255), outline=OUTLINE, width=2)
            d.ellipse((c - 4, c - 5, c + 1, c - 1), fill=(255, 255, 255, 255))
        return img

    for i in range(4):
        items.append(("hit%d" % i, spark(i, 48, (255, 210, 60), (255, 255, 255))))
    for i in range(4):
        items.append(("counter%d" % i, spark(i, 56, (255, 70, 40), (255, 240, 120), rays=12, ring=True)))
    for i in range(4):
        items.append(("guard%d" % i, guard(i)))
    for i in range(2):
        items.append(("solder%d" % i, blob(i, False)))
        items.append(("breakpoint%d" % i, blob(i, True)))

    width = 240
    x = y = row_h = 0
    places = []
    for name, img in items:
        if x + img.width > width:
            x, y, row_h = 0, y + row_h, 0
        places.append((name, img, x, y))
        x += img.width
        row_h = max(row_h, img.height)
    sheet = Image.new("RGBA", (width, y + row_h), (0, 0, 0, 0))
    meta = {"frames": {}}
    for name, img, px, py in places:
        sheet.paste(img, (px, py), img)
        meta["frames"][name] = [px, py, img.width, img.height]
    return sheet, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", action="store_true", help="확인용 확대 미리보기도 저장")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    manifest = {"characters": {}, "background": "stage_lab.png", "effects": "effects.png"}
    for cid in CHARS:
        sheet, meta = build_character(cid)
        sheet.save(os.path.join(OUT, cid + ".png"))
        meta["sheet"] = cid + ".png"
        manifest["characters"][cid] = meta
        if a.sheet:
            sheet.resize((sheet.width * 3, sheet.height * 3), Image.NEAREST).save(
                os.path.join(OUT, "preview_%s.png" % cid))
    background().save(os.path.join(OUT, "stage_lab.png"))
    fx, fx_meta = effects()
    fx.save(os.path.join(OUT, "effects.png"))
    manifest["effects_meta"] = fx_meta
    with open(os.path.join(OUT, "sprites.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print("assets 생성 :", ", ".join(sorted(os.listdir(OUT))))


if __name__ == "__main__":
    main()
