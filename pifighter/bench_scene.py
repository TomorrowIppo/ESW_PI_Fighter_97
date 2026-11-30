"""측정용 표준 테스트 장면

배경, 캐릭터 2명, 타격 이펙트, 체력 바·타이머가 있는 대전 장면.
최적화 단계마다 같은 장면으로 측정하기 위해 tools/check_display.py, tools/measure.py 가 함께 쓴다.
틱 번호만으로 장면이 정해지므로 같은 틱이면 항상 같은 화면이 나온다.
"""
from PIL import Image, ImageDraw, ImageFont

from .display import W, H
from .render import FrameComposer

try:
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
except Exception:
    FONT = ImageFont.load_default()


def make_background():
    bg = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(bg)
    for y in range(H):
        d.line((0, y, W, y), fill=(40 + y // 3, 20 + y // 6, 80 - y // 4))
    d.rectangle((0, 200, W, H), fill=(60, 50, 40))
    for x in range(0, W, 24):
        d.rectangle((x, 150, x + 16, 200), fill=(30, 30, 50))
    return bg


def make_sprite(color, w=40, h=64):
    s = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(s)
    d.ellipse((12, 0, 28, 16), fill=color)
    d.rectangle((10, 16, 30, 42), fill=color)
    d.rectangle((30, 20, 40, 26), fill=color)
    d.rectangle((10, 42, 18, 64), fill=color)
    d.rectangle((22, 42, 30, 64), fill=color)
    return s


class TestScene:
    """틱마다 캐릭터가 움직이고 HP가 줄어드는 테스트 장면."""

    def __init__(self, sparks=0):
        """sparks : 화면 여기저기 움직이는 작은 이펙트 수 (갱신 영역이 흩어지는 장면, WBS 1.6)."""
        self.sparks = sparks
        p1 = make_sprite((240, 200, 60))
        p2 = make_sprite((80, 200, 255)).transpose(Image.FLIP_LEFT_RIGHT)
        self.sprites = (p1, p2)
        self.n = 0
        self.fps_text = "FPS --"
        self.comp = FrameComposer(make_background())
        self.comp.add("fighters", self.draw_fighters)
        self.comp.add("effects", self.draw_effects)
        self.comp.add("ui", self.draw_hud)

    def tick(self, n):
        self.n = n

    def snapshot(self):
        t = self.n
        return {"t": t, "x1": 40 + (t * 3) % 60, "x2": 150 - (t * 2) % 50,
                "hp1": 100 - (t // 3) % 100, "hp2": 100 - (t // 5) % 100}

    def draw_fighters(self, img, _d, s):
        img.paste(self.sprites[0], (s["x1"], 136), self.sprites[0])
        img.paste(self.sprites[1], (s["x2"], 136), self.sprites[1])

    def draw_effects(self, _img, d, s):
        if s["t"] % 20 < 4:   # 타격 이펙트 흉내
            cx = (s["x1"] + s["x2"]) // 2 + 20
            d.ellipse((cx - 10, 150, cx + 10, 170), outline=(255, 255, 255), width=2)
        for i in range(self.sparks):          # 틱 번호로만 위치가 정해짐 (매번 같은 장면)
            t = s["t"] + i * 37
            x = 20 + (t * (3 + i % 4)) % 200
            y = 40 + (i * 53 + t * (1 + i % 3)) % 150
            d.rectangle((x, y, x + 5, y + 5), fill=(255, 160 + (i * 20) % 90, 40))

    def draw_hud(self, _img, d, s):
        d.rectangle((6, 8, 104, 18), outline=(255, 255, 255))
        d.rectangle((7, 9, 7 + s["hp1"] * 96 // 100, 17), fill=(255, 220, 0))
        d.rectangle((136, 8, 234, 18), outline=(255, 255, 255))
        d.rectangle((233 - s["hp2"] * 96 // 100, 9, 233, 17), fill=(255, 220, 0))
        d.text((110, 4), str(99 - (s["t"] // 60) % 100).zfill(2), font=FONT, fill=(255, 255, 255))
        d.text((6, 222), self.fps_text, font=FONT, fill=(0, 255, 0))
