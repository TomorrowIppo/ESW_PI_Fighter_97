"""1:1 대전 한 판의 틱 처리 (M1 뼈대)

매 틱 : 양쪽 입력 반영(상태 머신) -> 몸 밀어내기 -> 히트 판정(동시 검사 후 적용) -> 화면 밖 보정.
라운드·타이머·HUD 는 WBS 3.1/3.2 에서 이 위에 얹는다.
"""
from .combat import resolve
from .engine import TICK_HZ
from .fighter import STAGE_LEFT, STAGE_RIGHT, Fighter, load_character, push_apart
from .input import InputState
from .projectile import spawn

ROUND_SECONDS = 99
SUPER_FREEZE = 40        # 초필살기 발동 순간 화면 정지 (틱)
SPARK_TICKS = 12         # 타격 불꽃 표시 시간 (4프레임 x 3틱)
SHAKE_TICKS = 8          # 강한 타격 시 캐릭터·이펙트 흔들림 (배경·HUD 는 그대로 → 부분 갱신 유지)
FLASH_TICKS = 3          # 맞은 쪽 하얗게 번쩍임
CALLOUT_TICKS = 60       # 필살기 이름 표시


class Match:
    def __init__(self, p1="kangcheol", p2="yuna", x1=70, x2=170):
        self.p1 = Fighter(load_character(p1), x=x1, facing=1)
        self.p2 = Fighter(load_character(p2), x=x2, facing=-1)
        self.start_x = (x1, x2)
        self.tick_no = 0
        self.time_over = False
        self.last_hits = []
        self.winner = None
        self.time_left = ROUND_SECONDS * TICK_HZ   # 남은 틱 (0 이면 TIME OVER, WBS 3.2)
        self.hitstop = 0                           # 남은 히트스톱 틱 (양쪽 정지)
        self.projectiles = []
        self.super_flash = None                    # (발동한 쪽 1/2, 끝나는 틱)
        self.sparks = []                           # 타격·가드 불꽃 (x, 높이, 종류, 시작 틱)
        self.shake = (0, 0)                        # (끝나는 틱, 세기 px)
        self.flash = [0, 0]                        # P1/P2 번쩍임 끝나는 틱
        self.callout = (None, 0)                   # (필살기 이름, 끝나는 틱)
        self._held_press = [frozenset(), frozenset()]   # 히트스톱 중 눌린 버튼 (풀린 뒤 반영)

    def tick(self, i1, i2):
        p1, p2 = self.p1, self.p2
        if self.hitstop > 0:
            # 히트스톱 : 캐릭터·타이머 정지. 그 사이 누른 버튼은 모아 두었다가 풀릴 때 넣어 준다.
            self.hitstop -= 1
            self._held_press = [self._held_press[0] | i1.pressed, self._held_press[1] | i2.pressed]
            for f in (p1, p2):
                f.events = []
            self.last_hits = []
            self.tick_no += 1
            return self.last_hits
        if self._held_press[0] or self._held_press[1]:
            i1 = _merge_press(i1, self._held_press[0])
            i2 = _merge_press(i2, self._held_press[1])
            self._held_press = [frozenset(), frozenset()]
        # 상대 상태는 둘 다 이번 틱 시작 시점 기준으로 보도록 미리 복사해 둔다
        o1, o2 = _View(p2), _View(p1)
        for side, f in ((1, p1), (2, p2)):
            f.projectile_alive = any(pr.side == side and pr.alive for pr in self.projectiles)
        p1.update(i1, o1)
        p2.update(i2, o2)
        push_apart(p1, p2)
        for pr in self.projectiles:
            pr.update()
        for side, f in ((1, p1), (2, p2)):
            if f.pending_spawn is not None:
                other = p2 if side == 1 else p1
                self.projectiles.extend(spawn(f, f.pending_spawn, side, other.x))
                f.pending_spawn = None
        self.last_hits = resolve(p1, p2, self.projectiles)
        self.projectiles = [pr for pr in self.projectiles if pr.alive]
        if self.last_hits:
            self.hitstop = max(h["hitstop"] for h in self.last_hits)
            for h in self.last_hits:
                d = h["defender"]
                fx = d.x - d.facing * d.data["width"] * 0.4
                kind = "guard" if h["blocked"] else ("counter" if h["counter"] else "hit")
                if h["clash"]:
                    fx, kind = (p1.x + p2.x) / 2.0, "hit"
                self.sparks.append((fx, d.y + d.data["height"] * 0.6, kind, self.tick_no))
                if h["clash"] or h["blocked"]:
                    continue
                mv = h["move"]
                side = 2 if d is p2 else 1
                self.flash[side - 1] = self.tick_no + FLASH_TICKS + self.hitstop
                heavy = h["damage"] >= 100 or h["counter"] or mv.extra.get("launch") or d.hp == 0
                if heavy:
                    mag = 4 if (mv.extra.get("callout") or d.hp == 0) else 2
                    self.shake = (self.tick_no + self.hitstop + SHAKE_TICKS, mag)
                if mv.extra.get("callout"):
                    self.callout = (mv.extra["callout"], self.tick_no + CALLOUT_TICKS)
        for f in (p1, p2):
            if "down_land" in f.events:                 # 쓰러져 땅에 닿을 때 먼지
                self.sparks.append((f.x, 6, "dust", self.tick_no))
        self.sparks = [sp for sp in self.sparks if self.tick_no - sp[3] < SPARK_TICKS]
        for side, f in ((1, p1), (2, p2)):
            if any(e.startswith("super:") for e in f.events):
                self.hitstop = max(self.hitstop, SUPER_FREEZE)   # 초필살기 발동 연출 정지
                self.super_flash = (side, self.tick_no + SUPER_FREEZE)
        for f in (p1, p2):
            f.x = min(STAGE_RIGHT, max(STAGE_LEFT, f.x))
        push_apart(p1, p2)
        if self.time_left > 0 and self.winner is None:
            self.time_left -= 1
        if self.winner is None and (p1.hp == 0 or p2.hp == 0):
            self.winner = 0 if p1.hp == p2.hp else (1 if p2.hp == 0 else 2)
        elif self.winner is None and self.time_left == 0:
            # TIME OVER : 남은 체력 비율이 높은 쪽 승리 (캐릭터마다 최대 체력이 달라 비율로 비교)
            self.time_over = True
            r1, r2 = p1.hp * p2.max_hp, p2.hp * p1.max_hp
            self.winner = 0 if r1 == r2 else (1 if r1 > r2 else 2)
        self.tick_no += 1
        return self.last_hits

    def reset_round(self):
        """다음 라운드 : 위치·체력·상태 초기화. 필살 게이지는 이어진다."""
        for f, x, facing in ((self.p1, self.start_x[0], 1), (self.p2, self.start_x[1], -1)):
            gauge = f.gauge
            f.__init__(f.data, x=x, facing=facing)
            f.gauge = gauge
        self.apply_modifiers()
        self.time_left = ROUND_SECONDS * TICK_HZ
        self.winner = None
        self.time_over = False
        self.hitstop = 0
        self._held_press = [frozenset(), frozenset()]
        self.last_hits = []
        self.projectiles = []
        self.super_flash = None
        self.sparks = []

    def set_modifiers(self, boost=None, gauge_source=None):
        """현실 연동 요소 (realtime.py).
        boost        : {1/2: (체력 배율, 데미지 배율)} 보스 진짜 마감 강화
        gauge_source : side -> 게이지 배율을 돌려주는 함수. 라운드 시작마다 한 번 불러 고정한다."""
        self.boost = boost or {}
        self.gauge_source = gauge_source
        self.apply_modifiers()

    def apply_modifiers(self):
        for side, f in ((1, self.p1), (2, self.p2)):
            hp_mult, dmg_mult = getattr(self, "boost", {}).get(side, (1.0, 1.0))
            if (hp_mult, dmg_mult) != (1.0, 1.0):
                f.power_up(hp_mult, dmg_mult)
            src = getattr(self, "gauge_source", None)
            f.gauge_mult = src(side) if src else 1.0

    def _shake_offset(self):
        until, mag = self.shake
        if self.tick_no >= until:
            return (0, 0)
        k = self.tick_no % 4                       # 좌우·위아래로 번갈아
        return ((mag, -mag, mag // 2, -mag // 2)[k], (0, mag // 2, -mag // 2, 0)[k])

    @property
    def seconds_left(self):
        """화면 표시용 남은 초 (올림 : 99.0~98.01초 동안 99)."""
        return -(-self.time_left // TICK_HZ)

    def snapshot(self):
        return self.p1.snapshot(), self.p2.snapshot()

    def hud_snapshot(self):
        return {"p1": self.p1.snapshot(), "p2": self.p2.snapshot(),
                "time": self.seconds_left, "tick": self.tick_no, "hitstop": self.hitstop,
                "projectiles": [pr.snapshot() for pr in self.projectiles],
                "sparks": [(x, y, k, self.tick_no - t0) for x, y, k, t0 in self.sparks
                           if self.tick_no - t0 < SPARK_TICKS],
                "shake": self._shake_offset(),
                "flash": (self.tick_no < self.flash[0], self.tick_no < self.flash[1]),
                "callout": self.callout[0] if self.tick_no < self.callout[1] else None,
                "super_flash": self.super_flash[0] if self.super_flash and self.tick_no < self.super_flash[1] else None}


def _merge_press(inp, extra):
    """히트스톱 동안 눌렸던 버튼을 이번 틱에 누른 것으로 합친다 (지금 떼었어도 한 번은 인정)."""
    return InputState(inp.tick, inp.held | extra, inp.pressed | extra, inp.released)


class _View:
    """update() 가 상대에게서 읽는 값(x, state)만 고정해 둔 복사본."""

    __slots__ = ("x", "state")

    def __init__(self, f):
        self.x = f.x
        self.state = f.state
