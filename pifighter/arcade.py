"""아케이드 모드 (WBS 3.3, 3.4)

화면 상태 머신 : 장면(Scene)마다 tick(입력) -> 다음 장면 또는 None, snapshot(), draw() 를 가진다.

    타이틀(INSERT COIN -> PRESS START)
      -> 캐릭터 선택(10초 자동 선택) -> VS(2초) -> 대전
         이김 : YOU WIN! -> 다음 상대 (보스 전에는 WARNING!) ... 보스를 이기면 엔딩 + 스태프 롤 -> 타이틀
         짐   : CONTINUE? 9..0 (버튼 = 같은 상대와 다시) -> GAME OVER -> 타이틀

아케이드 순서 (3전) : 라이벌(다른 캐릭터, 레벨 1) -> 미러전(같은 캐릭터 다른 색, 레벨 2)
                      -> 보스 마감대마왕 데드라인(레벨 4)

모든 연출 길이는 틱 단위라 화면 FPS와 관계없이 같다.
"""
from PIL import Image

from .cpu import CPUController
from .display import H, W
from .game import Game
from .hud import BLACK, WHITE, _font
from .input import A, B, CENTER, DOWN, LEFT, RIGHT, UP
from .realtime import cpu_temp, deadline_info, overclock_mult

PLAYABLE = ("kangcheol", "yuna")
NAMES = {"kangcheol": ("KANGCHEOL", "POWER TYPE"), "yuna": ("YUNA", "SPEED TYPE"),
         "deadline": ("DEADLINE", "BOSS")}
SELECT_TICKS = 600          # 캐릭터 선택 제한 10초
VS_TICKS = 120              # VS 화면 2초
WIN_TICKS = 150
WARNING_TICKS = 180
CONTINUE_FROM = 9
GAMEOVER_TICKS = 180
ENDING_TICKS = 300          # 엔딩 그림 5초
ROLL_TICKS = 720            # 스태프 롤 12초
ANY = (A, B, UP, DOWN, LEFT, RIGHT, CENTER)

STAFF_ROLL = [
    "PI FIGHTER '97", "", "2026 KAU", "EMBEDDED SW", "TERM PROJECT", "",
    "PROGRAM", "KIM BYEONG JIN", "", "CHARACTER DOT", "KIM BYEONG JIN", "",
    "HARDWARE", "RASPBERRY PI 5", "1.3\" TFT BONNET", "", "SPECIAL THANKS",
    "ALL PLAYTESTERS", "", "", "THANK YOU", "FOR PLAYING!",
]


def stages_for(player):
    rival = "yuna" if player == "kangcheol" else "kangcheol"
    return [(rival, 1), (player, 2), ("deadline", 4)]


def _center(d, text, y, font, color, outline=True):
    tw = d.textlength(text, font=font)
    size = getattr(font, "size", 0)
    while tw > W - 8 and size > 8:              # 화면보다 긴 글자는 줄여서 한 줄에
        size -= 1
        font = _font(size)
        tw = d.textlength(text, font=font)
    x = (W - tw) / 2
    if outline:
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, 1), (-1, 1), (1, -1)):
            d.text((x + dx, y + dy), text, font=font, fill=BLACK)
    d.text((x, y), text, font=font, fill=color)


class Scene:
    name = "scene"

    def __init__(self, app):
        self.app = app
        self.t = 0

    def tick(self, inp):
        self.t += 1
        return None

    def snapshot(self):
        return {"scene": self.name, "t": self.t}

    def draw(self, img, d, s):
        pass


# ------------------------------------------------------------------ 3.3
class TitleScene(Scene):
    """로고 + INSERT COIN 깜빡임. 아무 버튼 = 코인 투입 -> PRESS START, A = 시작."""
    name = "title"

    def __init__(self, app):
        super().__init__(app)
        self.coin = False

    def tick(self, inp):
        super().tick(inp)
        if self.t < 20:                 # 이전 화면에서 누르던 버튼이 바로 넘어가지 않게
            return None
        if not self.coin and inp.pressed_any(*ANY):
            self.coin = True
            self.coin_t = self.t
            return None
        if self.coin and self.t - self.coin_t > 10 and inp.pressed_any(A):
            self.app.mode = "arcade"
            return SelectScene(self.app)
        p2 = self.app.p2_input
        if self.app.phone_connected() and p2 is not None and p2.pressed_any(A) and self.t > 20:
            self.app.mode = "vs"                       # 폰으로 2P 가 들어오면 사람 대 사람 대전
            return SelectScene(self.app)
        return None

    def snapshot(self):
        return {"scene": self.name, "t": self.t, "coin": self.coin,
                "phone": self.app.phone_connected(), "url": self.app.phone_url}

    def draw(self, img, d, s):
        f = self.app.fonts
        d.rectangle((0, 0, W, H), fill=(14, 10, 30))
        for y in range(0, H, 6):                       # 스캔라인 느낌 줄무늬
            d.line((0, y, W, y), fill=(22, 16, 44))
        logo = self.app.sprites.logo if self.app.sprites else None
        if logo is not None:
            img.paste(logo, ((W - logo.width) // 2, 34), logo)
        else:
            _center(d, "PI FIGHTER '97", 60, f["big"], (255, 200, 40))
        blink = (s["t"] // 30) % 2 == 0
        if s["coin"]:
            if (s["t"] // 15) % 2 == 0:
                _center(d, "PRESS START (A)", 150, f["mid"], (255, 255, 255))
            _center(d, "CREDIT 1", 178, f["small"], (180, 180, 200), outline=False)
        elif blink:
            _center(d, "INSERT COIN", 150, f["mid"], (255, 220, 0))
        if s.get("phone"):
            _center(d, "2P PHONE READY - PRESS A ON PHONE", 198, f["small"], (120, 220, 255), outline=False)
        elif s.get("url"):
            _center(d, "2P PHONE : " + s["url"].replace("http://", ""), 198, f["small"], (150, 150, 190),
                    outline=False)
        _center(d, "(c) 2026 KAU ESW", 218, f["small"], (120, 120, 150), outline=False)


class SelectScene(Scene):
    """초상화 2개, 좌우로 고르고 A 로 결정. 10초 지나면 현재 커서로 자동 선택."""
    name = "select"

    def __init__(self, app):
        super().__init__(app)
        self.cursor = 0
        self.chosen = None
        self.chosen_t = 0
        self.vs = app.mode == "vs"
        self.cursor2 = 1
        self.chosen2 = None if self.vs else "-"

    def tick(self, inp):
        super().tick(inp)
        if self.chosen is not None and self.chosen2 is not None:
            if self.t - self.chosen_t >= 40:
                if self.vs:
                    self.app.start_vs(self.chosen, self.chosen2)
                else:
                    self.app.start_arcade(self.chosen)
                return VersusScene(self.app)
            return None
        timeout = self.t >= SELECT_TICKS
        if self.chosen is None:
            if inp.pressed_any(LEFT):
                self.cursor = (self.cursor - 1) % len(PLAYABLE)
            elif inp.pressed_any(RIGHT):
                self.cursor = (self.cursor + 1) % len(PLAYABLE)
            if (self.t > 15 and inp.pressed_any(A)) or timeout:
                self.chosen = PLAYABLE[self.cursor]
                self.chosen_t = self.t
        p2 = self.app.p2_input
        if self.chosen2 is None and p2 is not None:
            if p2.pressed_any(LEFT):
                self.cursor2 = (self.cursor2 - 1) % len(PLAYABLE)
            elif p2.pressed_any(RIGHT):
                self.cursor2 = (self.cursor2 + 1) % len(PLAYABLE)
            if (self.t > 15 and p2.pressed_any(A)) or timeout:
                self.chosen2 = PLAYABLE[self.cursor2]
                self.chosen_t = self.t
        return None

    def snapshot(self):
        done = self.chosen is not None and self.chosen2 is not None
        left = max(0, (SELECT_TICKS - self.t + 59) // 60) if not done else 0
        return {"scene": self.name, "t": self.t, "cursor": self.cursor, "chosen": self.chosen,
                "time": left, "vs": self.vs, "cursor2": self.cursor2, "chosen2": self.chosen2}

    def draw(self, img, d, s):
        f = self.app.fonts
        d.rectangle((0, 0, W, H), fill=(20, 24, 56))
        _center(d, "SELECT YOUR FIGHTER" if not s.get("vs") else "1P (PI) vs 2P (PHONE)", 10, f["mid"],
                (255, 220, 0))
        _center(d, "TIME %d" % s["time"], 30, f["small"], (255, 80, 80) if s["time"] <= 3 else WHITE, outline=False)
        for i, cid in enumerate(PLAYABLE):
            x0 = 30 + i * 116
            sel = i == s["cursor"]
            col = (255, 220, 0) if sel else (90, 90, 120)
            if sel and s["chosen"] and (s["t"] // 4) % 2:
                col = WHITE
            d.rectangle((x0 - 4, 46, x0 + 68, 118), outline=col, width=3)  # 초상화 테두리
            if s.get("vs") and i == s["cursor2"]:                          # 2P(폰) 커서는 파랑
                c2 = (80, 170, 255) if not s["chosen2"] or (s["t"] // 4) % 2 else WHITE
                d.rectangle((x0 - 8, 42, x0 + 72, 122), outline=c2, width=2)
                d.text((x0 + 50, 104), "2P", font=f["small"], fill=c2)
            pic = self.app.sprites.portraits.get(cid) if self.app.sprites else None
            if pic is not None:
                img.paste(pic, (x0, 50), pic)
            name, kind = NAMES[cid]
            tw = d.textlength(name, font=f["small"])
            d.text((x0 + 32 - tw / 2, 124), name, font=f["small"], fill=col)
        cid = PLAYABLE[s["cursor"]]
        cs = self.app.sprites.characters.get(cid) if self.app.sprites else None
        if cs is not None:                              # 고른 캐릭터 전신 (2배)
            frame = cs.right[cs.anims["super" if s["chosen"] else "idle"][(s["t"] // 10) % 2 if not s["chosen"] else 0]]
            big = frame.resize((int(frame.width * 1.25), int(frame.height * 1.25)), Image.NEAREST)
            img.paste(big, (120 - big.width // 2 + 6, 222 - big.height), big)
        _center(d, NAMES[cid][1], 142, f["small"], (180, 200, 255), outline=False)
        _center(d, "< >  MOVE    A  OK", 226, f["small"], (140, 140, 170), outline=False)


class VersusScene(Scene):
    """내 캐릭터와 상대를 좌우에 크게, VS 2초."""
    name = "versus"

    def tick(self, inp):
        super().tick(inp)
        if self.t >= VS_TICKS:
            return FightScene(self.app)
        return None

    def snapshot(self):
        a = self.app
        return {"scene": self.name, "t": self.t, "p1": a.player, "p2": a.opponent()[0],
                "stage": a.stage + 1, "stages": len(a.stages), "vs": a.mode == "vs"}

    def draw(self, img, d, s):
        f = self.app.fonts
        slide = max(0, 40 - s["t"]) * 3                 # 양쪽에서 미끄러져 들어옴
        d.rectangle((0, 0, W, H // 2), fill=(150, 30, 30))
        d.rectangle((0, H // 2, W, H), fill=(30, 40, 150))
        d.polygon([(0, H // 2 - 10), (W, H // 2 - 30), (W, H // 2 + 10), (0, H // 2 + 30)], fill=(20, 16, 30))
        for side, cid, x, y in ((1, s["p1"], 16 - slide, 20), (2, s["p2"], 160 + slide, 136)):
            pic = self.app.sprites.portraits.get(cid) if self.app.sprites else None
            if pic is not None:
                big = pic.resize((64, 64), Image.NEAREST)
                img.paste(big, (int(x), y), big)
            name = NAMES[cid][0]
            if side == 1:
                d.text((int(x) + 72, y + 22), name, font=f["mid"], fill=WHITE)
            else:
                tw = d.textlength(name, font=f["mid"])
                d.text((int(x) - 8 - tw, y + 22), name, font=f["mid"], fill=WHITE)
        if s["t"] > 30:
            _center(d, "VS", 98, f["big"], (255, 220, 0))
        _center(d, "1P vs 2P" if s.get("vs") else "STAGE %d / %d" % (s["stage"], s["stages"]), 6,
                f["small"], WHITE, outline=False)
        if s["p2"] == "deadline":
            info = deadline_info()
            line, col = {"on_time": ("SUBMITTED ON TIME! BOSS WEAKENED", (120, 255, 140)),
                         "late": ("SUBMITTED LATE...", (255, 200, 120)),
                         "overdue": ("OVERDUE! \"YOU MISSED ME\"", (255, 80, 80))}.get(
                info["state"], ("REAL DEADLINE " + info["text"], (255, 220, 0)))
            if info["text"]:
                _center(d, line, 222, f["small"], col)


class FightScene(Scene):
    """대전 : Game(3.2 라운드 + CPU) 을 그대로 돌린다."""
    name = "fight"

    def __init__(self, app):
        super().__init__(app)
        opp, level = app.opponent()
        self.game = Game(p1=app.player, p2=opp, sprites=app.sprites, hud=app.hud,
                         cpu=CPUController(level=level, seed=97 + app.stage * 13 + app.tries),
                         show_boxes=app.show_boxes, show_fps=False)
        # 차별점 : 보스는 진짜 제출 마감이 가까울수록 강해지고, 강철은 CPU 온도로 오버클럭
        self.deadline = deadline_info() if opp == "deadline" else None
        boost = {2: (self.deadline["hp_mult"], self.deadline["dmg_mult"])} if self.deadline else {}
        self.temp = {"c": None, "mult": 1.0}

        def gauge_source(side):
            cid = app.player if side == 1 else opp
            if cid != "kangcheol":
                return 1.0
            self.temp["c"] = cpu_temp()
            self.temp["mult"] = overclock_mult(self.temp["c"])
            return self.temp["mult"]

        self.game.bout.match.set_modifiers(boost=boost, gauge_source=gauge_source)

    def tick(self, inp):
        super().tick(inp)
        g = self.game
        m = g.bout.match
        if self.app.mode == "vs" and self.app.p2_input is not None:
            i2 = self.app.p2_input                       # 폰 2P (사람)
        else:
            i2 = g.cpu(self.t, m.p2, m.p1)
        g.step(inp, i2, self.t)
        if g.bout.over and g.bout.phase_t > 60:
            if self.app.mode == "vs":
                return VsResultScene(self.app, g.bout.winner)
            if g.bout.winner == 1:
                return WinScene(self.app)
            return ContinueScene(self.app)
        return None

    def snapshot(self):
        s = self.game.snapshot()
        s["scene"] = self.name
        s["stage"] = self.app.stage + 1
        if self.deadline:                               # 보스 체력 바 아래 : 진짜 마감 남은 시간
            s["boss_clock"] = deadline_info()["text"]
        if self.temp["c"] is not None:
            s["overclock"] = "CPU %d\u00b0C x%.1f" % (self.temp["c"], self.temp["mult"])
        return s

    def draw(self, img, d, s):
        bg = self.app.sprites.background if self.app.sprites else None
        if bg is not None:
            img.paste(bg, (0, 0))
        self.game.draw(img, d, s)
        f = self.app.fonts
        if s.get("boss_clock"):
            tw = d.textlength(s["boss_clock"], font=f["tiny"])
            d.text((237 - tw, 31), s["boss_clock"], font=f["tiny"], fill=(255, 90, 90))
        if s.get("overclock"):
            d.text((3, 31), s["overclock"], font=f["tiny"], fill=(255, 200, 80))


# ------------------------------------------------------------------ 3.4
class WinScene(Scene):
    """YOU WIN! 후 다음 상대 (다음이 보스면 WARNING), 마지막이면 엔딩."""
    name = "win"

    def tick(self, inp):
        super().tick(inp)
        if self.t >= WIN_TICKS or (self.t > 60 and inp.pressed_any(A)):
            a = self.app
            if a.stage + 1 >= len(a.stages):
                return EndingScene(a)
            a.stage += 1
            a.tries = 0
            if a.opponent()[0] == "deadline":
                return WarningScene(a)
            return VersusScene(a)
        return None

    def draw(self, img, d, s):
        f = self.app.fonts
        d.rectangle((0, 0, W, H), fill=(16, 14, 40))
        cs = self.app.sprites.characters.get(self.app.player) if self.app.sprites else None
        if cs is not None:
            fr = cs.right[cs.anims["super"][0]]
            big = fr.resize((fr.width * 2, fr.height * 2), Image.NEAREST)
            img.paste(big, (120 - big.width // 2 + 12, 210 - big.height), big)
        if (s["t"] // 10) % 4 != 3:
            _center(d, "YOU WIN!", 30, f["big"], (255, 220, 0))
        _center(d, "STAGE %d CLEAR" % (self.app.stage + 1), 70, f["small"], WHITE, outline=False)


class WarningScene(Scene):
    """보스 등장 전 붉은 화면 경고."""
    name = "warning"

    def tick(self, inp):
        super().tick(inp)
        if self.t >= WARNING_TICKS:
            return VersusScene(self.app)
        return None

    def draw(self, img, d, s):
        f = self.app.fonts
        on = (s["t"] // 12) % 2 == 0
        d.rectangle((0, 0, W, H), fill=(140, 0, 0) if on else (60, 0, 0))
        for y in (40, 184):                              # 위아래 경고 띠
            d.rectangle((0, y, W, y + 16), fill=(255, 210, 0))
            for x in range(-20 + (s["t"] % 20), W, 20):
                d.polygon([(x, y), (x + 10, y), (x + 2, y + 16), (x - 8, y + 16)], fill=BLACK)
        _center(d, "WARNING!", 82, f["big"], WHITE if on else (255, 200, 200))
        _center(d, "THE DEADLINE", 126, f["mid"], (255, 220, 0))
        _center(d, "IS APPROACHING", 148, f["mid"], (255, 220, 0))
        info = deadline_info()
        if info["text"]:
            _center(d, info["text"] if info["state"] in ("on_time", "late") else
                    "%s  %s" % (info["label"], info["text"]), 206, f["small"], WHITE, outline=False)
            weak = info["hp_mult"] < 1.0
            _center(d, "BOSS HP x%.2f  POWER x%.2f" % (info["hp_mult"], info["dmg_mult"]), 222,
                    f["small"], (140, 255, 160) if weak else (255, 200, 200), outline=False)


class ContinueScene(Scene):
    """CONTINUE? 9..0. 버튼을 누르면 같은 상대와 다시, 0이 되면 GAME OVER."""
    name = "continue"

    def tick(self, inp):
        super().tick(inp)
        if self.t > 30 and inp.pressed_any(A):
            self.app.tries += 1
            return VersusScene(self.app)
        if self.t > 30 and inp.pressed_any(B):          # B = 카운트 빨리
            self.t = (self.t // 60 + 1) * 60
        if self.count() < 0:
            return GameOverScene(self.app)
        return None

    def count(self):
        return CONTINUE_FROM - self.t // 60

    def snapshot(self):
        return {"scene": self.name, "t": self.t, "count": max(0, self.count())}

    def draw(self, img, d, s):
        f = self.app.fonts
        d.rectangle((0, 0, W, H), fill=(10, 10, 24))
        cs = self.app.sprites.characters.get(self.app.player) if self.app.sprites else None
        if cs is not None:
            fr = cs.right["down"] if "down" in cs.right else None
            if fr is not None:
                big = fr.resize((fr.width * 2, fr.height * 2), Image.NEAREST)
                img.paste(big, (120 - big.width // 2, 224 - big.height), big)
        _center(d, "CONTINUE?", 26, f["big"], WHITE)
        _center(d, "%d" % s["count"], 66, f["huge"], (255, 220, 0) if s["count"] > 3 else (255, 60, 60))
        _center(d, "A : CONTINUE", 140, f["small"], (180, 180, 200), outline=False)


class VsResultScene(Scene):
    """사람 대 사람 대전 결과 -> 다시 캐릭터 선택."""
    name = "vsresult"

    def __init__(self, app, winner):
        super().__init__(app)
        self.winner = winner

    def tick(self, inp):
        super().tick(inp)
        if self.t >= 180:
            return SelectScene(self.app) if self.app.phone_connected() else TitleScene(self.app)
        return None

    def snapshot(self):
        return {"scene": self.name, "t": self.t, "winner": self.winner}

    def draw(self, img, d, s):
        f = self.app.fonts
        d.rectangle((0, 0, W, H), fill=(16, 14, 40))
        text = {1: "1P WINS!", 2: "2P WINS!"}.get(s["winner"], "DRAW GAME")
        _center(d, text, 90, f["big"], (255, 220, 0) if s["winner"] == 1 else (80, 170, 255))
        _center(d, "NEXT : CHARACTER SELECT", 140, f["small"], (180, 180, 200), outline=False)


class GameOverScene(Scene):
    name = "gameover"

    def tick(self, inp):
        super().tick(inp)
        if self.t >= GAMEOVER_TICKS:
            return TitleScene(self.app)
        return None

    def draw(self, img, d, s):
        f = self.app.fonts
        d.rectangle((0, 0, W, H), fill=BLACK)
        k = min(1.0, s["t"] / 60.0)
        _center(d, "GAME OVER", 100, f["big"], (int(255 * k), int(40 * k), int(40 * k)))


class EndingScene(Scene):
    """캐릭터별 엔딩 그림(5초) -> 스태프 롤(12초) -> 타이틀. A 로 넘기기."""
    name = "ending"

    def tick(self, inp):
        super().tick(inp)
        if self.t >= ENDING_TICKS + ROLL_TICKS or (self.t > 120 and inp.pressed_any(A)
                                                  and self.t < ENDING_TICKS):
            if self.t < ENDING_TICKS:
                self.t = ENDING_TICKS                   # 그림 건너뛰고 스태프 롤
                return None
            return TitleScene(self.app)
        return None

    def draw(self, img, d, s):
        f = self.app.fonts
        t = s["t"]
        if t < ENDING_TICKS:
            pic = self.app.sprites.endings.get(self.app.player) if self.app.sprites else None
            if pic is not None:
                img.paste(pic, (0, 0))
            caption = {"kangcheol": ("THE BOARD WORKS!", "PROJECT SUBMITTED!"),
                       "yuna": ("ALL TESTS PASSED!", "PROJECT SUBMITTED!")}.get(self.app.player, ("", ""))
            _center(d, caption[0], 14, f["mid"], (255, 220, 0))
            _center(d, caption[1], 38, f["mid"], WHITE)
            return
        d.rectangle((0, 0, W, H), fill=BLACK)
        y0 = H - (t - ENDING_TICKS) * 0.6
        for i, line in enumerate(STAFF_ROLL):
            y = y0 + i * 18
            if -20 < y < H:
                head = line in ("PROGRAM", "CHARACTER DOT", "HARDWARE", "SPECIAL THANKS")
                _center(d, line, y, f["small"], (255, 200, 60) if head else WHITE, outline=False)


# ------------------------------------------------------------------ 앱
class Arcade:
    """장면 전환을 관리한다. 판정 스레드에서 tick(입력), 렌더에서 snapshot/draw."""

    def __init__(self, sprites=None, hud=None, show_boxes=False):
        from .hud import HUD
        from .sprites import SpriteBank
        try:
            self.sprites = sprites or SpriteBank()
        except (OSError, KeyError, ValueError):
            self.sprites = None
        self.hud = hud or HUD()
        self.show_boxes = show_boxes
        self.fonts = {"tiny": _font(9), "small": _font(11), "mid": _font(15), "big": _font(26),
                      "huge": _font(56)}
        self.player = PLAYABLE[0]
        self.stages = stages_for(self.player)
        self.stage = 0
        self.tries = 0
        self.mode = "arcade"               # arcade / vs (폰 2P)
        self.remote = None                 # 폰 컨트롤러 (RemoteServer)
        self.remote_reader = None
        self.p2_input = None
        self.phone_url = None
        self.scene = TitleScene(self)
        self.history = ["title"]           # 지나간 장면 (테스트·디버그)

    def start_arcade(self, player):
        self.player = player
        self.stages = stages_for(player)
        self.stage = 0
        self.tries = 0

    def attach_phone(self, server):
        from .input import InputReader
        from .remote import RemoteBackend
        self.remote = server
        self.remote_reader = InputReader(RemoteBackend(server.pad))
        self.phone_url = server.url()

    def phone_connected(self):
        return self.remote is not None and self.remote.pad.connected > 0

    def start_vs(self, p1, p2):
        self.player = p1
        self.stages = [(p2, 1)]          # 레벨은 쓰지 않음 (2P 는 사람)
        self.stage = 0
        self.tries = 0

    def opponent(self):
        return self.stages[self.stage]

    def tick(self, inp):
        self.p2_input = self.remote_reader.poll() if self.remote_reader is not None else None
        nxt = self.scene.tick(inp)
        if nxt is not None:
            self.scene = nxt
            self.history.append(nxt.name)
        return nxt

    def snapshot(self):
        s = self.scene.snapshot()
        s["_scene"] = self.scene            # 그 스냅샷을 만든 장면이 그린다 (전환 중에도 어긋나지 않음)
        return s

    def draw(self, img, d, s):
        s["_scene"].draw(img, d, s)


class ArcadeRunner:
    """본넷에서 아케이드 모드 실행 : 고정 틱 루프 + 부분 갱신 + FPS 표시."""

    def __init__(self, show_fps=True, show_boxes=False, reader=None, display=None, phone_port=8000):
        self.arcade = Arcade(show_boxes=show_boxes)
        self.server = None
        if phone_port:
            try:                                   # 폰 2P 컨트롤러 웹 서버 (실패해도 게임은 진행)
                from .remote import RemoteServer
                self.server = RemoteServer(phone_port).start()
                self.arcade.attach_phone(self.server)
            except OSError as e:
                print("폰 컨트롤러 서버를 열지 못함 :", e)
        self.reader = reader
        self.display = display
        from .input import HoldDetector
        from .metrics import FpsCounter
        from .render import FrameComposer
        self.fps = FpsCounter(pos=(104, 226), label="", enabled=show_fps)
        self.comp = FrameComposer()
        self.comp.add("ui", self._draw)
        self.quit_hold = HoldDetector((A, B), ticks=180)
        self.loop = None
        self.frame_hook = None             # 렌더 직후 호출 (측정 도구용)

    def _draw(self, img, d, s):
        self.arcade.draw(img, d, s)
        self.fps.draw(img, d)

    def tick(self, n):
        inp = self.reader.poll()
        self.arcade.tick(inp)
        if self.quit_hold.update(inp):
            self.loop.stop()

    def render(self, s, n):
        self.presenter.present(self.comp.compose(s))
        self.fps.frame()
        if self.frame_hook:
            self.frame_hook(s, n)

    def run(self, duration=None):
        from .dirty import DirtyPresenter
        from .display import Display
        from .engine import FixedTickLoop
        from .input import InputReader
        own_r, own_d = self.reader is None, self.display is None
        if own_r:
            self.reader = InputReader()
        if own_d:
            self.display = Display()
        self.presenter = DirtyPresenter(self.display, merge=True)
        try:
            self.loop = FixedTickLoop(self.tick, self.render, self.arcade.snapshot)
            return self.loop.run(duration=duration).summary()
        finally:
            if own_r:
                self.reader.close()
            if own_d:
                self.display.close()
            if self.server is not None:
                self.server.stop()
