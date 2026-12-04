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
    "upper":   dict(lean=14, drop=0, af=(-38, -58), ab=(120, 70), lf=(62, 100), lb=(124, 84)),   # 앞으로 뻗으며 올려침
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
    "hit": ["hit0", "hit1"], "upper": ["crouch", "upper", "punch_r"],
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

    def fbomb(i, size=28):                               # 보스 F 학점 폭격 : 빨간 F 성적표
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.polygon([(6, 3 + i), (22, 1), (24, 23 - i), (4, 25)], fill=(250, 246, 230, 255), outline=OUTLINE)
        d.line((10, 7, 10, 20), fill=(220, 30, 30, 255), width=3)
        d.line((10, 7, 18, 7), fill=(220, 30, 30, 255), width=3)
        d.line((10, 13, 16, 13), fill=(220, 30, 30, 255), width=3)
        for k in range(3):
            d.line((4 + k * 8, 0, 4 + k * 8 - 2, -4 + i * 2), fill=(255, 120, 40, 255))
        return img

    for i in range(2):
        items.append(("fbomb%d" % i, fbomb(i)))

    def volt(i, w=48, h=104):                             # 오버클럭 어퍼 : 위로 치솟는 번개 기둥
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        c = w / 2.0
        a = (230, 200, 160, 110)[i]
        d.ellipse((c - 16, h - 20 - i * 6, c + 16, h), fill=(255, 220, 80, a // 2))
        for strand in range(3):                          # 지그재그 번개 3가닥
            pts = []
            seed = 13 * (strand + 1) + i * 7
            for k in range(9):
                seed = (seed * 37 + 11) % 97
                pts.append((c + (seed % 15) - 7 + (strand - 1) * 5, h - 4 - k * (h - 8) / 8.0))
            d.line(pts, fill=(255, 200, 60, a // 2), width=11)     # 바깥 빛
            d.line(pts, fill=(255, 240, 120, a), width=5)
            d.line(pts, fill=(255, 255, 255, 255), width=2)
        for k in range(6):                               # 튀는 불꽃
            sx = 4 + ((k * 29 + i * 11) % (w - 8))
            sy = h - 10 - ((k * 41 + i * 23) % (h - 20))
            d.rectangle((sx, sy, sx + 2, sy + 2), fill=(255, 255, 200, a))
        return img

    def dust(i, w=48, h=22):                             # 쓰러질 때 먼지
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        a = (220, 170, 110, 60)[i]
        for k, (dx, r) in enumerate(((-14, 6), (-5, 8), (5, 8), (14, 6))):
            rr = r + i * 2
            cx = w / 2.0 + dx * (1 + i * 0.25)
            d.ellipse((cx - rr, h - 2 - rr * 1.4, cx + rr, h - 2), fill=(190, 180, 160, a), outline=(120, 110, 100, a))
        return img

    for i in range(4):
        items.append(("volt%d" % i, volt(i)))
    for i in range(4):
        items.append(("dust%d" % i, dust(i)))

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


# ---------------------------------------------------------------- 보스 (WBS 5.3)
BW, BH = 80, 96
B_ANCHOR = (40, 95)
BOSS_POSES = {
    # hands : 시계 바늘 (분, 시 각도), arm_f/arm_b : 앞/뒤 팔 각도(도), leg : 다리 벌림, pend : 진자 각도(None = 없음)
    "b_idle0": dict(hands=(-60, 30), arm_f=110, arm_b=70, leg=(0, 0), tilt=0, glow=False, pend=None),
    "b_idle1": dict(hands=(-54, 32), arm_f=105, arm_b=75, leg=(0, 0), tilt=0, glow=False, pend=None),
    "b_walk0": dict(hands=(-50, 34), arm_f=95, arm_b=85, leg=(5, -5), tilt=2, glow=False, pend=None),
    "b_walk1": dict(hands=(-44, 36), arm_f=85, arm_b=95, leg=(-5, 5), tilt=2, glow=False, pend=None),
    "b_punch_s": dict(hands=(-90, 30), arm_f=200, arm_b=80, leg=(4, -4), tilt=-4, glow=False, pend=None),
    "b_punch_a": dict(hands=(0, 30), arm_f=0, arm_b=110, leg=(6, -6), tilt=8, glow=False, pend=None, blade=True),
    "b_punch_r": dict(hands=(-20, 30), arm_f=40, arm_b=100, leg=(4, -4), tilt=4, glow=False, pend=None),
    "b_kick_s": dict(hands=(-60, 30), arm_f=120, arm_b=60, leg=(0, 0), tilt=-2, glow=False, pend=150),
    "b_kick_a": dict(hands=(-60, 30), arm_f=130, arm_b=50, leg=(0, 0), tilt=-6, glow=False, pend=20),
    "b_kick_r": dict(hands=(-60, 30), arm_f=120, arm_b=60, leg=(0, 0), tilt=-2, glow=False, pend=80),
    "b_guard": dict(hands=(-90, 0), arm_f=-60, arm_b=-110, leg=(0, 0), tilt=-4, glow=False, pend=None),
    "b_hit0": dict(hands=(120, 200), arm_f=170, arm_b=200, leg=(4, -2), tilt=-12, glow=False, pend=None),
    "b_hit1": dict(hands=(150, 220), arm_f=190, arm_b=220, leg=(6, -4), tilt=-18, glow=False, pend=None),
    "b_cast0": dict(hands=(-90, -90), arm_f=-50, arm_b=-130, leg=(5, -5), tilt=0, glow=True, pend=None),
    "b_cast1": dict(hands=(-90, -90), arm_f=-40, arm_b=-140, leg=(6, -6), tilt=0, glow=True, pend=None),
    "b_bomb": dict(hands=(-90, 90), arm_f=-80, arm_b=100, leg=(0, 0), tilt=2, glow=True, pend=None),
}
BOSS_ANIMS = {
    "idle": ["b_idle0", "b_idle0", "b_idle1", "b_idle1"], "walk": ["b_walk0", "b_walk1", "b_walk0", "b_walk1"],
    "punch": ["b_punch_s", "b_punch_a", "b_punch_r"], "kick": ["b_kick_s", "b_kick_a", "b_kick_r"],
    "crouch": ["b_idle0"], "crouch_punch": ["b_punch_s", "b_punch_a", "b_punch_r"],
    "crouch_kick": ["b_kick_s", "b_kick_a", "b_kick_r"], "jump": ["b_idle1"], "guard": ["b_guard"],
    "crouch_guard": ["b_guard"], "hit": ["b_hit0", "b_hit1"], "upper": ["b_punch_s", "b_punch_a", "b_punch_r"],
    "shoot": ["b_bomb", "b_bomb", "b_idle0"], "dash": ["b_punch_s", "b_punch_a", "b_punch_r"],
    "super": ["b_cast0", "b_cast1", "b_idle0"],
}
BOSS_COL = {"rim": (110, 30, 120), "rim2": (170, 50, 170), "face": (250, 244, 220), "hand": (30, 20, 30),
            "glow": (255, 60, 50), "leg": (60, 40, 70), "metal": (180, 180, 200), "glove": (220, 40, 60)}


def draw_boss(pose):
    p = BOSS_POSES[pose]
    img = Image.new("RGBA", (BW, BH), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy, r = 40, 44, 24
    hip_y = cy + r - 2
    # 다리
    for i, off in enumerate(p["leg"]):
        x = cx + (-9 if i == 0 else 9) + off
        _seg(d, (cx + (-8 if i == 0 else 8), hip_y), (x, 92), 9, OUTLINE)
        _seg(d, (cx + (-8 if i == 0 else 8), hip_y), (x, 92), 7, BOSS_COL["leg"] + (255,))
        d.rectangle((x - 6, 90, x + 8, 95), fill=OUTLINE)
        d.rectangle((x - 5, 91, x + 7, 94), fill=(90, 70, 100, 255))
    # 진자 (하단 공격)
    if p["pend"] is not None:
        a = math.radians(p["pend"])
        end = (cx + math.cos(a) * 34, cy + r + math.sin(a) * 30)
        _seg(d, (cx, cy + r - 4), end, 4, OUTLINE)
        _seg(d, (cx, cy + r - 4), end, 2, (200, 170, 60, 255))
        d.ellipse((end[0] - 7, end[1] - 7, end[0] + 7, end[1] + 7), fill=(230, 190, 60, 255), outline=OUTLINE, width=2)

    def arm(ang, back):
        sh = (cx + (-r + 4 if back else r - 4), cy + 2)
        a = math.radians(ang)
        ln = 22
        end = (sh[0] + math.cos(a) * ln, sh[1] + math.sin(a) * ln)
        col = tuple(int(v * 0.75) for v in BOSS_COL["metal"]) if back else BOSS_COL["metal"]
        _seg(d, sh, end, 7, OUTLINE)
        _seg(d, sh, end, 5, col + (255,))
        g = 5
        d.ellipse((end[0] - g, end[1] - g, end[0] + g, end[1] + g), fill=BOSS_COL["glove"] + (255,), outline=OUTLINE)
        return end

    arm(p["arm_b"], True)
    # 시계 몸통
    if p["glow"]:
        d.ellipse((cx - r - 5, cy - r - 5, cx + r + 5, cy + r + 5), fill=BOSS_COL["glow"] + (140,))
    d.ellipse((cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2), fill=OUTLINE)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=BOSS_COL["rim"] + (255,))
    d.ellipse((cx - r + 3, cy - r + 3, cx + r - 3, cy + r - 3), fill=BOSS_COL["rim2"] + (255,))
    fr = r - 6
    d.ellipse((cx - fr, cy - fr, cx + fr, cy + fr),
              fill=((255, 210, 200) if p["glow"] else BOSS_COL["face"]) + (255,))
    for k in range(12):                                   # 눈금
        a = math.radians(k * 30)
        ln = 4 if k % 3 == 0 else 2
        d.line((cx + math.cos(a) * (fr - 1), cy + math.sin(a) * (fr - 1),
                cx + math.cos(a) * (fr - 1 - ln), cy + math.sin(a) * (fr - 1 - ln)), fill=OUTLINE, width=1)
    # 화난 눈썹 + 눈
    d.line((cx - 10, cy - 9, cx - 3, cy - 6), fill=OUTLINE, width=2)
    d.line((cx + 10, cy - 9, cx + 3, cy - 6), fill=OUTLINE, width=2)
    eye = BOSS_COL["glow"] if p["glow"] else (200, 30, 30)
    d.rectangle((cx - 8, cy - 5, cx - 5, cy - 2), fill=eye + (255,))
    d.rectangle((cx + 5, cy - 5, cx + 8, cy - 2), fill=eye + (255,))
    # 바늘
    for ang, ln, w in ((p["hands"][0], fr - 3, 2), (p["hands"][1], fr - 8, 3)):
        a = math.radians(ang)
        d.line((cx, cy + 4, cx + math.cos(a) * ln, cy + 4 + math.sin(a) * ln), fill=BOSS_COL["hand"] + (255,), width=w)
    d.ellipse((cx - 2, cy + 2, cx + 2, cy + 6), fill=(200, 40, 40, 255))
    # 뿔 + 위 종
    for sx in (-1, 1):
        d.polygon([(cx + sx * 12, cy - r + 2), (cx + sx * 20, cy - r - 12), (cx + sx * 6, cy - r)],
                  fill=(200, 40, 60, 255), outline=OUTLINE)
    d.rectangle((cx - 4, cy - r - 6, cx + 4, cy - r), fill=(200, 170, 60, 255), outline=OUTLINE)
    end = arm(p["arm_f"], False)
    if p.get("blade"):                                    # 펀치 지속 : 시계바늘 칼날
        d.polygon([(end[0], end[1] - 3), (end[0] + 18, end[1]), (end[0], end[1] + 3)],
                  fill=(40, 30, 40, 255), outline=(220, 220, 240, 255))
    if p["tilt"]:
        img = img.rotate(-p["tilt"], resample=Image.NEAREST, center=(40, 92))
    return img


def build_boss():
    names = sorted(BOSS_POSES)
    frames = {n: draw_boss(n) for n in names}
    lying = draw_boss("b_hit1").rotate(90, expand=True)
    lying = lying.crop(lying.getbbox())
    down = Image.new("RGBA", (BW + 16, BH), (0, 0, 0, 0))
    down.paste(lying, ((BW + 16 - lying.width) // 2 - 4, BH - lying.height), lying)
    fw = BW + 16
    order = names + ["down"]
    frames["down"] = down
    cols = 6
    sheet = Image.new("RGBA", (cols * fw, ((len(order) + cols - 1) // cols) * BH), (0, 0, 0, 0))
    meta = {"frame_w": fw, "frame_h": BH, "anchor": [B_ANCHOR[0], B_ANCHOR[1]], "frames": {}, "anims": BOSS_ANIMS}
    for i, n in enumerate(order):
        x, y = (i % cols) * fw, (i // cols) * BH
        f = frames[n]
        sheet.paste(f, (x, y), f)
        meta["frames"][n] = [x, y]
    return sheet, meta


# ---------------------------------------------------------------- 타이틀 로고 · 초상화 · 엔딩 (WBS 5.3)
FONT_PATHS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]


def _font(size):
    from PIL import ImageFont
    for p in FONT_PATHS:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def logo():
    """PI FIGHTER '97 로고 (224x88) : 노랑→주황 세로 그라데이션 글자 + 두꺼운 외곽선."""
    W_, H_ = 224, 88
    out = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    mask = Image.new("L", (W_, H_), 0)
    md = ImageDraw.Draw(mask)
    f1, f2 = _font(30), _font(40)
    md.text((10, 6), "PI", font=f1, fill=255)
    md.text((10, 34), "FIGHTER", font=f2, fill=255)
    grad = Image.new("RGBA", (W_, H_))
    gd = ImageDraw.Draw(grad)
    for y in range(H_):
        t = y / float(H_)
        gd.line((0, y, W_, y), fill=(255, int(235 - 150 * t), int(60 - 50 * t), 255))
    # 외곽선 : 마스크를 키워 검정, 그 위에 빨강 한 겹, 그 위에 그라데이션 글자
    from PIL import ImageFilter
    thick = mask.filter(ImageFilter.MaxFilter(7))
    mid = mask.filter(ImageFilter.MaxFilter(3))
    out.paste((20, 10, 30, 255), (0, 0), thick)
    out.paste((200, 30, 40, 255), (0, 0), mid)
    out.paste(grad, (0, 0), mask)
    # '97 (기울어진 빨간 숫자)
    tag = Image.new("RGBA", (70, 44), (0, 0, 0, 0))
    tm = Image.new("L", (70, 44), 0)
    ImageDraw.Draw(tm).text((4, 2), "'97", font=_font(30), fill=255)
    tag.paste((20, 10, 30, 255), (0, 0), tm.filter(ImageFilter.MaxFilter(5)))
    tag.paste((255, 60, 60, 255), (0, 0), tm)
    tag = tag.rotate(12, expand=True, resample=Image.BICUBIC)
    out.paste(tag, (118, -2), tag)
    return out


def portrait(sheet_img, meta, frame, crop, bg):
    """캐릭터 선택용 초상화 64x64 : 대기 그림의 얼굴 부분을 3배 확대 + 배경."""
    x, y = meta["frames"][frame]
    face = sheet_img.crop((x + crop[0], y + crop[1], x + crop[0] + crop[2], y + crop[1] + crop[2]))
    face = face.resize((60, 60), Image.NEAREST)
    out = Image.new("RGBA", (64, 64), OUTLINE)
    d = ImageDraw.Draw(out)
    for yy in range(2, 62):
        t = yy / 64.0
        d.line((2, yy, 61, yy), fill=tuple(int(c * (1.0 - 0.5 * t)) for c in bg) + (255,))
    out.paste(face, (2, 2), face)
    return out


def ending(bg, sheet_img, meta, pose, tint):
    """캐릭터별 엔딩 그림 240x240 : 어두운 실험실 + 스포트라이트 + 2배 캐릭터 + 색종이."""
    img = bg.convert("RGBA")
    dark = Image.new("RGBA", img.size, (0, 0, 20, 150))
    img = Image.alpha_composite(img, dark)
    d = ImageDraw.Draw(img)
    d.polygon([(90, 0), (150, 0), (200, 200), (40, 200)], fill=tint + (70,))
    d.ellipse((50, 186, 190, 212), fill=tint + (110,))
    x, y = meta["frames"][pose]
    fw, fh = meta["frame_w"], meta["frame_h"]
    ch = sheet_img.crop((x, y, x + fw, y + fh)).resize((fw * 2, fh * 2), Image.NEAREST)
    img.paste(ch, (120 - meta["anchor"][0] * 2, 200 - fh * 2), ch)
    rnd = 7
    for i in range(40):                                   # 색종이 (고정된 의사 난수)
        rnd = (rnd * 1103515245 + 12345) & 0x7FFFFFFF
        px, py = rnd % 240, (rnd // 240) % 180
        col = [(255, 80, 80), (255, 220, 60), (80, 200, 255), (120, 255, 140)][i % 4]
        d.rectangle((px, py, px + 3, py + 2), fill=col + (255,))
    return img.convert("RGB")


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
    boss_sheet, boss_meta = build_boss()
    boss_sheet.save(os.path.join(OUT, "deadline.png"))
    boss_meta["sheet"] = "deadline.png"
    manifest["characters"]["deadline"] = boss_meta
    if a.sheet:
        boss_sheet.resize((boss_sheet.width * 3, boss_sheet.height * 3), Image.NEAREST).save(
            os.path.join(OUT, "preview_deadline.png"))
    bg = background()
    bg.save(os.path.join(OUT, "stage_lab.png"))
    logo().save(os.path.join(OUT, "logo.png"))
    manifest["logo"] = "logo.png"
    sheets = {cid: Image.open(os.path.join(OUT, cid + ".png")).convert("RGBA") for cid in ("kangcheol", "yuna")}
    sheets["deadline"] = boss_sheet
    pcfg = {"kangcheol": ("idle0", (16, 0, 22), (210, 60, 60)), "yuna": ("idle0", (16, 2, 22), (130, 80, 220)),
            "deadline": ("b_idle0", (14, 14, 52), (110, 30, 120))}
    manifest["portraits"] = {}
    for cid, (fr, crop, bgc) in pcfg.items():
        portrait(sheets[cid], manifest["characters"][cid], fr, crop, bgc).save(os.path.join(OUT, "portrait_%s.png" % cid))
        manifest["portraits"][cid] = "portrait_%s.png" % cid
    manifest["endings"] = {}
    for cid, tint in (("kangcheol", (255, 210, 120)), ("yuna", (200, 160, 255))):
        ending(bg, sheets[cid], manifest["characters"][cid], "super", tint).save(os.path.join(OUT, "ending_%s.png" % cid))
        manifest["endings"][cid] = "ending_%s.png" % cid
    fx, fx_meta = effects()
    fx.save(os.path.join(OUT, "effects.png"))
    manifest["effects_meta"] = fx_meta
    with open(os.path.join(OUT, "sprites.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print("assets 생성 :", ", ".join(sorted(os.listdir(OUT))))


if __name__ == "__main__":
    main()
