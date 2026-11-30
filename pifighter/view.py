"""대전 장면 그리기 (스테이지 배경 + 캐릭터 + 디버그 판정 박스)

캐릭터 스프라이트(WBS 5.1/5.2)가 없는 캐릭터는 상태별 색 사각형으로 그린다.
좌표 : 게임 x 는 화면 x 그대로, 높이 y 는 GROUND - y 로 뒤집어 그린다.
"""
from PIL import Image, ImageDraw, ImageFont

from .combat import hitbox, hurtbox
from .display import H, W
from .fighter import (ACTIVE, ATTACK, CROUCH, DOWN, GUARD, HIT, IDLE, JUMP, RECOVERY,
                      STARTUP, WALK)

GROUND = 200

STATE_COLOR = {IDLE: (200, 200, 200), WALK: (120, 220, 120), JUMP: (120, 180, 255),
               CROUCH: (200, 160, 255), ATTACK: (255, 200, 80), GUARD: (80, 220, 220),
               HIT: (255, 90, 90), DOWN: (130, 60, 60)}
PHASE_COLOR = {STARTUP: (255, 230, 0), ACTIVE: (255, 40, 40), RECOVERY: (60, 110, 255)}

try:
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 12)
except Exception:
    FONT = ImageFont.load_default()


def plain_background():
    bg = Image.new("RGB", (W, H), (25, 25, 45))
    d = ImageDraw.Draw(bg)
    d.rectangle((0, GROUND, W, H), fill=(60, 50, 40))
    return bg


def draw_fighter_box(d, s, label=None):
    """스프라이트 대신 사각형으로 캐릭터를 그린다."""
    x, top_y = s["x"], GROUND - s["y"]
    w, h = s["width"], s["height"]
    if s["state"] == DOWN:
        w, h = s["height"], 14
    x0, y0 = int(x - w / 2), int(top_y - h)
    d.rectangle((x0, y0, x0 + w, int(top_y)), fill=STATE_COLOR[s["state"]])
    f = s["facing"]
    nx = int(x + f * w / 2)
    d.rectangle((min(nx, nx + f * 5), y0 + 6, max(nx, nx + f * 5), y0 + 11), fill=(255, 255, 255))
    if s["phase"]:
        reach = 24 if s["phase"] == ACTIVE else 12
        ay = y0 + (h // 3 if "punch" in (s["move"] or "") else h * 2 // 3)
        ax = int(x + f * w / 2)
        d.rectangle((min(ax, ax + f * reach), ay - 3, max(ax, ax + f * reach), ay + 3),
                    fill=PHASE_COLOR[s["phase"]])
    if label:
        d.text((x0, y0 - 14), label, font=FONT, fill=(255, 255, 255))


def box_to_screen(b):
    x0, y0, x1, y1 = b
    return (int(x0), int(GROUND - y1), int(x1), int(GROUND - y0))


def collect_boxes(match):
    """디버그용 판정 박스 목록 (렌더 스냅샷에 담을 것)."""
    return [("hurt", hurtbox(match.p1)), ("hurt", hurtbox(match.p2)),
            ("hit", hitbox(match.p1)), ("hit", hitbox(match.p2))]


def draw_boxes(d, boxes):
    for kind, b in boxes:
        if b is None:
            continue
        r = box_to_screen(b)
        if kind == "hurt":
            d.rectangle(r, outline=(0, 255, 0))
        else:
            d.rectangle(r, fill=(255, 0, 0), outline=(255, 255, 255))


def draw_projectiles(d, projectiles):
    """장풍 : 솔더 웨이브는 은색 납 덩어리, 브레이크포인트는 파란 빛 구슬 (스프라이트 전 임시)."""
    for p in projectiles:
        x0, y1 = p["x"] - p["w"] / 2.0, GROUND - p["y"]
        y0 = y1 - p["h"]
        r = (int(x0), int(y0), int(x0 + p["w"]), int(y1))
        if p["freeze"]:
            d.ellipse(r, fill=(90, 170, 255), outline=(220, 240, 255))
        else:
            d.ellipse(r, fill=(200, 200, 210), outline=(255, 180, 60))
            tail = int(p["x"] - p["facing"] * (p["w"] / 2.0 + 6))
            d.line((tail, (y0 + y1) // 2, int(p["x"]), (y0 + y1) // 2), fill=(255, 140, 40), width=2)
