"""대전 화면 HUD (WBS 3.1)

240x240 화면 배치

    y   0 ┌──────────────────────────────────────────┐
        │ [P1 체력 ■■■■■■■■■▒▒]  99  [▒▒■■■■■■■■ P2 체력] │  체력 바 + 99초 타이머
     18 │ KANGCHEOL                           YUNA │  이름
        │                                          │
        │            (캐릭터 영역 32 ~ 216)          │
        │                                          │
    222 │ [P1 게이지 ■■■▒▒] LV     45.0    [▒▒■■■ P2] │  필살 게이지 (+ 디버그 FPS)
    240 └──────────────────────────────────────────┘

- 체력 바는 바깥쪽 끝에 붙어 있고 가운데(타이머) 쪽부터 줄어든다.
- 맞으면 줄어든 부분이 잠깐 빨갛게 남았다가 따라 줄어든다 (데미지 잔상).
- 체력 25% 이하는 깜빡이고, 타이머는 10초 이하에서 빨갛게 바뀐다.
- 게이지가 MAX 가 되면 "MAX" 가 깜빡인다 (초필살기 사용 가능, WBS 2.6).

HUD.draw(img, d, snap) 를 FrameComposer 의 "ui" 레이어에 등록한다.
snap 은 Match.hud_snapshot() 결과 (p1, p2 스냅샷 + time + tick).
"""
from PIL import ImageFont

from .display import W
from .fighter import GAUGE_MAX

FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _font(size):
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except Exception:
        return ImageFont.load_default()


WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
HP_FILL = (255, 214, 0)
HP_LOW = (255, 120, 0)
HP_TRAIL = (220, 30, 30)
HP_EMPTY = (60, 10, 10)
GAUGE_FILL = (40, 160, 255)
GAUGE_MAX_FILL = (120, 230, 255)
GAUGE_EMPTY = (15, 25, 60)

TRAIL_DELAY = 30      # 맞은 뒤 잔상이 줄어들기 시작할 때까지 (틱)
TRAIL_SPEED = 0.006   # 틱당 줄어드는 비율 (최대 체력 대비)


class HUD:
    # 배치 (px)
    BAR_W, BAR_H, BAR_Y = 98, 11, 4
    TIMER_W = 36
    GAUGE_W, GAUGE_H, GAUGE_Y = 76, 7, 228

    def __init__(self):
        self.f_timer = _font(20)
        self.f_name = _font(10)
        self.f_small = _font(9)
        self.f_banner = _font(20)          # 실기에서 28은 너무 커서 20으로 (긴 글자는 더 줄임)
        self.f_popup = _font(18)
        # 플레이어별 잔상 상태 : [표시 중인 잔상 비율, 마지막으로 체력이 줄어든 틱, 이전 체력]
        self._trail = {1: [1.0, -999, None], 2: [1.0, -999, None]}

    # ------------------------------------------------------------------
    def _update_trail(self, side, ratio, hp, tick):
        """렌더 FPS 와 관계없이 틱 기준으로 잔상을 줄인다 (렌더 스킵이 있어도 같은 속도)."""
        tr = self._trail[side]               # [잔상 비율, 마지막 피격 틱, 이전 체력, 마지막 처리 틱]
        if len(tr) < 4:
            tr.append(tick)
        if tr[2] is None or hp > tr[2]:      # 처음이거나 체력이 회복됨 -> 바로 맞춤
            tr[0] = ratio
        elif hp < tr[2]:
            tr[1] = tick
        tr[2] = hp
        elapsed = max(0, tick - tr[3])
        tr[3] = tick
        if tick - tr[1] > TRAIL_DELAY and tr[0] > ratio:
            tr[0] = max(ratio, tr[0] - TRAIL_SPEED * elapsed)
        tr[0] = max(tr[0], ratio)
        return tr[0]

    def _bar(self, d, x0, y0, w, h, ratio, trail, color, from_right):
        """from_right=True : 오른쪽 끝에 붙어서 왼쪽(가운데)부터 줄어든다 (P2 는 반대)."""
        d.rectangle((x0 - 1, y0 - 1, x0 + w, y0 + h), outline=WHITE, fill=HP_EMPTY)
        fill_w = int(round(w * ratio))
        trail_w = int(round(w * trail))
        if from_right:
            if trail_w > fill_w:
                d.rectangle((x0 + w - trail_w, y0, x0 + w - 1, y0 + h - 1), fill=HP_TRAIL)
            if fill_w > 0:
                d.rectangle((x0 + w - fill_w, y0, x0 + w - 1, y0 + h - 1), fill=color)
        else:
            if trail_w > fill_w:
                d.rectangle((x0, y0, x0 + trail_w - 1, y0 + h - 1), fill=HP_TRAIL)
            if fill_w > 0:
                d.rectangle((x0, y0, x0 + fill_w - 1, y0 + h - 1), fill=color)

    def draw_hp(self, d, side, s, tick):
        ratio = s["hp"] / float(s["max_hp"]) if s["max_hp"] else 0.0
        trail = self._update_trail(side, ratio, s["hp"], tick)
        low = ratio <= 0.25
        color = HP_LOW if low and (tick // 8) % 2 else HP_FILL
        if side == 1:
            x0 = 3
            self._bar(d, x0, self.BAR_Y, self.BAR_W, self.BAR_H, ratio, trail, color, from_right=False)
            d.text((x0, self.BAR_Y + self.BAR_H + 3), s.get("name_en", ""), font=self.f_name, fill=WHITE)
        else:
            x0 = W - 3 - self.BAR_W
            self._bar(d, x0, self.BAR_Y, self.BAR_W, self.BAR_H, ratio, trail, color, from_right=True)
            name = s.get("name_en", "")
            tw = d.textlength(name, font=self.f_name)
            d.text((x0 + self.BAR_W - tw, self.BAR_Y + self.BAR_H + 3), name, font=self.f_name, fill=WHITE)

    def draw_timer(self, d, seconds):
        text = "%02d" % max(0, min(99, seconds))
        color = (255, 60, 60) if seconds <= 10 else WHITE
        cx = W // 2
        tw = d.textlength(text, font=self.f_timer)
        d.rectangle((cx - self.TIMER_W // 2, 1, cx + self.TIMER_W // 2, 25), fill=BLACK, outline=(120, 120, 120))
        d.text((cx - tw / 2, 2), text, font=self.f_timer, fill=color)

    def draw_gauge(self, d, side, s, tick):
        ratio = min(1.0, s.get("gauge", 0) / float(GAUGE_MAX))
        full = ratio >= 1.0
        fill = GAUGE_MAX_FILL if full and (tick // 10) % 2 else GAUGE_FILL
        y0 = self.GAUGE_Y
        if side == 1:
            x0 = 3
            label_x = x0 + self.GAUGE_W + 4
        else:
            x0 = W - 3 - self.GAUGE_W
            label_x = x0 - 24
        d.rectangle((x0 - 1, y0 - 1, x0 + self.GAUGE_W, y0 + self.GAUGE_H), outline=WHITE, fill=GAUGE_EMPTY)
        fw = int(round(self.GAUGE_W * ratio))
        if fw > 0:
            if side == 1:
                d.rectangle((x0, y0, x0 + fw - 1, y0 + self.GAUGE_H - 1), fill=fill)
            else:
                d.rectangle((x0 + self.GAUGE_W - fw, y0, x0 + self.GAUGE_W - 1, y0 + self.GAUGE_H - 1), fill=fill)
        if full:
            if (tick // 10) % 2 == 0:
                d.text((label_x, y0 - 2), "MAX", font=self.f_small, fill=GAUGE_MAX_FILL)
        else:
            d.text((label_x, y0 - 2), "%d" % int(ratio * 100), font=self.f_small, fill=(150, 170, 220))

    def draw_wins(self, d, wins):
        """라운드 승리 표시 : 체력 바 아래 타이머 쪽에 동그라미 (WBS 3.2)."""
        for side, n in ((1, wins[0]), (2, wins[1])):
            for i in range(2):
                if side == 1:
                    cx = 3 + self.BAR_W - 6 - i * 12
                else:
                    cx = W - 3 - self.BAR_W + 6 + i * 12
                on = i < n
                d.ellipse((cx - 4, 20, cx + 4, 28), outline=WHITE,
                          fill=(255, 200, 0) if on else (40, 40, 40))

    def outlined(self, d, text, y, font, color):
        """검은 외곽선 글자를 가로 가운데에. 화면보다 길면 글자를 줄인다."""
        tw = d.textlength(text, font=font)
        size = getattr(font, "size", 20)
        while tw > W - 12 and size > 10:
            size -= 2
            font = _font(size)
            tw = d.textlength(text, font=font)
        x = (W - tw) / 2
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-2, -2), (2, 2), (-2, 2), (2, -2)):
            d.text((x + dx, y + dy), text, font=font, fill=BLACK)
        d.text((x, y), text, font=font, fill=color)

    def draw_popup(self, d, text):
        """COUNTER! / CLASH! / SUPER! 같은 짧은 알림 (실기 피드백으로 크게)."""
        if text:
            color = (255, 70, 40) if text == "COUNTER!" else (255, 220, 0)
            self.outlined(d, text, 48, self.f_popup, color)

    def draw_banner(self, d, text, tick):
        if not text:
            return
        color = (255, 60, 40) if text in ("K.O.", "DOUBLE K.O.") else (
            (255, 220, 0) if text in ("FIGHT!", "TIME OVER") else WHITE)
        self.outlined(d, text, 92, self.f_banner, color)

    def draw(self, _img, d, snap):
        tick = snap.get("tick", 0)
        self.draw_hp(d, 1, snap["p1"], tick)
        self.draw_hp(d, 2, snap["p2"], tick)
        self.draw_timer(d, snap.get("time", 99))
        self.draw_gauge(d, 1, snap["p1"], tick)
        self.draw_gauge(d, 2, snap["p2"], tick)
        if "wins" in snap:
            self.draw_wins(d, snap["wins"])
        self.draw_banner(d, snap.get("banner"), tick)
