"""게임 본체 : 고정 틱 루프 + 입력 + 라운드 + 화면을 묶는다.

판정 스레드(tick)  : 입력 읽기 -> P2 입력(CPU) -> Bout.tick -> 이벤트 처리
렌더(render)       : 스냅샷 -> 배경 / 캐릭터 / 이펙트 / HUD 합성 -> 전송
"""
from collections import deque

from .cpu import CPUController
from .dirty import DirtyPresenter
from .display import Display
from .engine import FixedTickLoop
from .hud import HUD
from .input import A, B, LEFT, RIGHT, HoldDetector, InputReader, InputState
from .metrics import FpsCounter
from .render import FrameComposer
from .replay import Recorder, Replay, load, state_digest
from .rounds import FIGHT, FINISH, WINS_NEEDED, Bout
from .sprites import SpriteBank
from .view import (GROUND, collect_boxes, draw_boxes, draw_fighter_box, draw_projectiles,
                   plain_background)

QUIT_TICKS = 180      # A+B 3초 = 종료

# K.O. 슬로 리플레이 : 경기를 끝내는 K.O. 때, K.O. 직전 장면을 느린 속도로 다시 보여 준다
REPLAY_BUFFER = 150   # 기억해 두는 틱 수 (약 2.5초)
REPLAY_SLOW = 2       # 한 장면을 몇 틱 동안 보여 줄지 (2 = 0.5배속)
REPLAY_START = 45     # K.O. 뒤 몇 틱 지나서 리플레이를 시작할지 (쓰러지는 장면까지 담기)
REPLAY_SKIP_AFTER = 20


def idle_cpu(n, me, opp):
    """CPU 자리 표시 (4.1 전) : 가끔 다가와 펀치."""
    c = n % 150
    held, pressed = set(), set()
    if c < 60 and abs(me.x - opp.x) > 44:
        held.add(RIGHT if me.facing > 0 else LEFT)
    if c == 90:
        pressed.add(A)
    held |= pressed
    return InputState(n, frozenset(held), frozenset(pressed), frozenset())


class Game:
    def __init__(self, p1="kangcheol", p2="yuna", show_boxes=False, show_fps=True,
                 reader=None, display=None, cpu=None, record=None, replay=None, level=1,
                 sprites=None, hud=None):
        self.replay = None
        if replay:
            meta, frames = load(replay)
            p1, p2 = meta["p1"], meta["p2"]
            self.replay = Replay(frames)
        self.record_path = record
        self.recorder = Recorder(p1, p2) if record else None
        self.events = []           # (틱, 종류) : 카운터·상쇄·K.O. 등 결과 비교용 (WBS 2.7)
        self.bout = Bout(p1, p2)
        self.reader = reader
        self.display = display
        self.cpu = cpu or CPUController(level=level)
        self.show_boxes = show_boxes
        self.fps = FpsCounter(pos=(104, 226), label="", enabled=show_fps)
        self.hud = hud or HUD()
        self.sprites = sprites
        if self.sprites is None:
            try:
                self.sprites = SpriteBank()      # 시작할 때 한 번만 불러옴 (WBS 5.1)
            except (OSError, KeyError, ValueError):
                self.sprites = None              # 그림이 없으면 사각형으로
        background = self.sprites.background if self.sprites is not None else plain_background()
        # 같은 캐릭터끼리 붙으면 P2 는 다른 색 (WBS 3.4 미러전)
        self.p2_alt = self.bout.match.p1.data["id"] == self.bout.match.p2.data["id"]
        self._dark_bg = None
        self.comp = FrameComposer(background)
        self.comp.add("fighters", self._draw_fighters)
        self.comp.add("effects", self._draw_effects)
        self.comp.add("ui", self._draw_ui)
        self.quit_hold = HoldDetector((A, B), ticks=QUIT_TICKS)
        self.loop = None
        self.popup = None          # (글자, 사라질 틱)
        self.history = deque(maxlen=REPLAY_BUFFER)   # 리플레이용 최근 화면 상태 (판정 스레드에서 기록)
        self.replay_frames = None  # 재생 중이면 장면 목록
        self.replay_t = 0
        self.replayed_round = None

    # ---------------------------------------------------------- 판정 스레드
    def tick(self, n):
        live = self.reader.poll() if self.reader is not None else None
        m = self.bout.match
        if self.replay is not None:
            i1, i2 = self.replay.next()
        else:
            i1 = live
            i2 = self.cpu(n, m.p2, m.p1)
        if self.recorder is not None:
            self.recorder.add(i1, i2)
        self.step(i1, i2, n)
        if live is not None and self.quit_hold.update(live):
            self.loop.stop()
        if self.replay is not None and self.replay.i > len(self.replay.frames) + 60:
            self.loop.stop()          # 재생이 끝나고 1초 뒤 종료

    def _replay_trigger(self):
        """경기를 끝내는 K.O. 인가 (마지막 라운드의 K.O. 만 다시 보여 준다)."""
        b = self.bout
        return (b.phase == FINISH and b.finish_kind == "KO" and b.round_winner
                and b.wins[b.round_winner - 1] + 1 >= WINS_NEEDED
                and b.phase_t == REPLAY_START and self.replayed_round != b.round)

    def step(self, i1, i2, n):
        """한 틱 진행 (아케이드 모드에서도 이걸 부른다)."""
        if self.replay_frames is not None:
            # 리플레이 중 : 대전은 멈춰 두고 기억한 장면을 느리게 넘긴다. A 로 건너뛰기
            self.replay_t += 1
            done = self.replay_t // REPLAY_SLOW >= len(self.replay_frames)
            if done or (self.replay_t > REPLAY_SKIP_AFTER and i1 is not None and i1.pressed_any(A)):
                self.replay_frames = None
            return []
        if self._replay_trigger():
            self.replay_frames = list(self.history)
            self.replay_t = 0
            self.replayed_round = self.bout.round
            return []
        hits = self.bout.tick(i1, i2)
        for h in hits:
            kind = "clash" if h["clash"] else ("block" if h["blocked"] else ("counter" if h["counter"] else "hit"))
            self.events.append((n, kind, h["move"].name, h["damage"]))
            if h["clash"]:
                text = "CLASH!"
            elif h["counter"]:
                text = "COUNTER!"
            else:
                text = None
            if text:
                self.popup = (text, self.bout.match.tick_no + 45)
        if self.bout.phase in (FIGHT, FINISH):
            self.history.append(self._live_snapshot())
        return hits

    def snapshot(self):
        if self.replay_frames is not None:
            frames = self.replay_frames
            s = dict(frames[min(len(frames) - 1, self.replay_t // REPLAY_SLOW)])
            s["replay"] = True
            s["replay_t"] = self.replay_t
            return s
        return self._live_snapshot()

    def _live_snapshot(self):
        s = self.bout.hud_snapshot()
        # 보스 타임 아웃 예고 (발생 구간 동안 화면 테두리 경고)
        s["warning"] = any(f["move"] and f["phase"] == "startup" and
                           f["move"] in ("time_out",) for f in (s["p1"], s["p2"]))
        s["boxes"] = collect_boxes(self.bout.match) if self.show_boxes else []
        s["popup"] = self.popup[0] if self.popup and s["tick"] < self.popup[1] else None
        s["p2_alt"] = self.p2_alt
        return s

    def draw(self, img, d, s):
        """대전 화면 전체 (배경은 호출한 쪽이 깔아 둔 상태)."""
        self._draw_fighters(img, d, s)
        self._draw_effects(img, d, s)
        self._draw_ui(img, d, s)

    # ---------------------------------------------------------- 렌더
    def _draw_fighters(self, img, d, s):
        ox, oy = s.get("shake", (0, 0))
        if s.get("super_flash") and self.sprites is not None:
            # 초필살기 발동 정지 동안 배경을 어둡게 (정지 화면이라 첫 틀만 전체 전송)
            if self._dark_bg is None:
                self._dark_bg = self.sprites.background.point(lambda v: v * 2 // 7)
            img.paste(self._dark_bg, (0, 0))
        m = self.bout.match
        flash = s.get("flash", (False, False))
        for side, f, fighter in ((1, s["p1"], m.p1), (2, s["p2"], m.p2)):
            if self.sprites is not None and self.sprites.has(f["id"]):
                cs = self.sprites.alt(f["id"]) if side == 2 and s.get("p2_alt") else self.sprites.characters[f["id"]]
                extra = fighter.moves[f["move"]].extra if f["move"] in fighter.moves else {}
                ghost = 10 if (f["state"] == "ATTACK" and extra.get("ghost") and f["phase"] != "recovery") else None
                # 흔들림은 맞은 쪽만 크게, 때린 쪽은 그대로 (타격감)
                sx, sy = (ox, oy) if flash[side - 1] or s.get("shake") != (0, 0) and f["state"] in ("HIT", "DOWN") else (0, 0)
                cs.draw(img, f, GROUND, s["tick"], ox=sx, oy=sy, flash=flash[side - 1], ghost_dx=ghost)
                if extra.get("fx") and f["phase"] == "active":
                    name = "%s%d" % (extra["fx"], (f["t"] // 2) % 4)
                    if name in self.sprites.fx:
                        fr = self.sprites.fx[name][0]
                        self.sprites.draw_fx(img, name, f["x"] + f["facing"] * extra.get("fx_dx", 12),
                                             GROUND - f["y"] - fr.height // 2 + 4)
            else:
                draw_fighter_box(d, f)

    def _draw_effects(self, img, d, s):
        if self.sprites is None:
            draw_projectiles(d, s["projectiles"])
        else:
            for p in s["projectiles"]:
                kind = "fbomb" if p.get("fall") else ("breakpoint" if p["freeze"] else "solder")
                name = kind + str((p["age"] // 6) % 2)
                if name in self.sprites.fx:
                    self.sprites.draw_fx(img, name, p["x"], GROUND - p["y"] - p["h"] / 2.0, p["facing"])
                else:
                    draw_projectiles(d, [p])
            ox, oy = s.get("shake", (0, 0))
            for x, y, kind, age in s.get("sparks", ()):
                self.sprites.draw_fx(img, "%s%d" % (kind, min(3, age // 3)), x + ox, GROUND - y + oy)
        draw_boxes(d, s["boxes"])

    def _draw_ui(self, img, d, s):
        self.hud.draw(img, d, s)
        popup = s["popup"]
        if s.get("super_flash"):
            popup = "SUPER!"
        if s.get("warning"):
            popup = "TIME OUT!"
            if (s["tick"] // 6) % 2 == 0:
                d.rectangle((0, 30, 239, 219), outline=(255, 40, 40), width=4)
        self.hud.draw_popup(d, popup)
        if s.get("replay"):                      # 리플레이 : 위아래 검은 띠 + REPLAY
            d.rectangle((0, 0, 239, 27), fill=(0, 0, 0))
            d.rectangle((0, 213, 239, 239), fill=(0, 0, 0))
            if (s["replay_t"] // 20) % 2 == 0:
                d.ellipse((8, 9, 18, 19), fill=(230, 30, 30))
            self.hud.outlined(d, "REPLAY", 4, self.hud.f_popup, (255, 255, 255))
            d.text((200, 220), "x0.5", font=self.hud.f_name, fill=(200, 200, 200))
            d.text((8, 220), "A : SKIP", font=self.hud.f_name, fill=(150, 150, 150))
        if s.get("callout"):                     # 필살기 이름 (오버클럭 어퍼 등)
            self.hud.outlined(d, s["callout"], 70, self.hud.f_popup, (120, 230, 255))
        self.fps.draw(img, d)

    def render(self, s, _n):
        # 합성은 매번 전체(0.5ms), 전송은 바뀐 영역만 (WBS 1.5)
        self.presenter.present(self.comp.compose(s))
        self.fps.frame()

    # ----------------------------------------------------------
    def run(self, duration=None):
        own_reader = self.reader is None
        own_display = self.display is None
        if own_reader:
            self.reader = InputReader()
        if own_display:
            self.display = Display()
        self.presenter = DirtyPresenter(self.display, merge=True)   # 가까운 영역 합치기 (WBS 1.6)
        try:
            self.loop = FixedTickLoop(self.tick, self.render, self.snapshot)
            summary = self.loop.run(duration=duration).summary()
            if self.recorder is not None:
                self.recorder.save(self.record_path)
            summary["digest"] = state_digest(self.bout.match)
            summary["events"] = len(self.events)
            return summary
        finally:
            if own_reader:
                self.reader.close()
            if own_display:
                self.display.close()
