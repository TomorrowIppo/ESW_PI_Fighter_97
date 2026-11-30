"""1:1 대전 한 판의 틱 처리 (M1 뼈대)

매 틱 : 양쪽 입력 반영(상태 머신) -> 몸 밀어내기 -> 히트 판정(동시 검사 후 적용) -> 화면 밖 보정.
라운드·타이머·HUD 는 WBS 3.1/3.2 에서 이 위에 얹는다.
"""
from .combat import resolve
from .engine import TICK_HZ

ROUND_SECONDS = 99
from .fighter import STAGE_LEFT, STAGE_RIGHT, Fighter, load_character, push_apart


class Match:
    def __init__(self, p1="kangcheol", p2="yuna", x1=70, x2=170):
        self.p1 = Fighter(load_character(p1), x=x1, facing=1)
        self.p2 = Fighter(load_character(p2), x=x2, facing=-1)
        self.tick_no = 0
        self.last_hits = []
        self.winner = None
        self.time_left = ROUND_SECONDS * TICK_HZ   # 남은 틱 (0 이면 TIME OVER, WBS 3.2)

    def tick(self, i1, i2):
        p1, p2 = self.p1, self.p2
        # 상대 상태는 둘 다 이번 틱 시작 시점 기준으로 보도록 미리 복사해 둔다
        o1, o2 = _View(p2), _View(p1)
        p1.update(i1, o1)
        p2.update(i2, o2)
        push_apart(p1, p2)
        self.last_hits = resolve(p1, p2)
        for f in (p1, p2):
            f.x = min(STAGE_RIGHT, max(STAGE_LEFT, f.x))
        push_apart(p1, p2)
        if self.time_left > 0 and self.winner is None:
            self.time_left -= 1
        if self.winner is None and (p1.hp == 0 or p2.hp == 0):
            self.winner = 0 if p1.hp == p2.hp else (1 if p2.hp == 0 else 2)
        self.tick_no += 1
        return self.last_hits

    @property
    def seconds_left(self):
        """화면 표시용 남은 초 (올림 : 99.0~98.01초 동안 99)."""
        return -(-self.time_left // TICK_HZ)

    def snapshot(self):
        return self.p1.snapshot(), self.p2.snapshot()

    def hud_snapshot(self):
        return {"p1": self.p1.snapshot(), "p2": self.p2.snapshot(),
                "time": self.seconds_left, "tick": self.tick_no}


class _View:
    """update() 가 상대에게서 읽는 값(x, state)만 고정해 둔 복사본."""

    __slots__ = ("x", "state")

    def __init__(self, f):
        self.x = f.x
        self.state = f.state
