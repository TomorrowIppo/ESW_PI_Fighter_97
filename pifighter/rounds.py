"""라운드 시스템 (WBS 3.2) : 3판 2선승 + ROUND / FIGHT! / K.O. / TIME OVER 연출

Bout 은 Match(한 라운드의 대전) 위에서 라운드 흐름을 관리한다. 모든 연출 시간은 틱 단위라
화면 FPS와 관계없이 같은 길이로 나온다.

    INTRO   "ROUND 1"  (ROUND_TICKS)   입력 무시, 캐릭터 대기
    READY   "FIGHT!"   (FIGHT_TICKS)   입력 무시
    FIGHT   대전 진행 (타이머 동작)
    FINISH  "K.O." / "TIME OVER" / "DOUBLE K.O." / "DRAW" (FINISH_TICKS) 입력 무시, 쓰러지는 동작은 계속
    RESULT  "P1 WIN" 등 라운드 승자 (RESULT_TICKS) -> 다음 라운드 INTRO 또는 OVER
    OVER    경기 종료 "<이름> WINS" (승자 확정)

무승부(동시 K.O., TIME OVER 동점)는 양쪽 모두 승수를 얻지 않고 라운드를 다시 한다.
최대 MAX_ROUNDS 를 넘으면 승수가 많은 쪽, 같으면 무승부로 끝낸다.
"""
from .input import InputState
from .match import Match

WINS_NEEDED = 2
MAX_ROUNDS = 5

INTRO, READY, FIGHT, FINISH, RESULT, OVER = "INTRO", "READY", "FIGHT", "FINISH", "RESULT", "OVER"
ROUND_TICKS = 70
FIGHT_TICKS = 40
FINISH_TICKS = 120
RESULT_TICKS = 100

_NONE = InputState(0, frozenset(), frozenset(), frozenset())


class Bout:
    def __init__(self, p1="kangcheol", p2="yuna", match=None):
        self.match = match or Match(p1, p2)
        self.round = 1
        self.wins = [0, 0]
        self.phase = INTRO
        self.phase_t = 0
        self.round_winner = None    # 이번 라운드 승자 1/2, 0 = 무승부
        self.finish_kind = None     # "KO" / "TIME" / "DOUBLE" / "DRAW"
        self.winner = None          # 경기 승자 1/2, 0 = 무승부
        self.events = []

    # --------------------------------------------------------------
    def _go(self, phase):
        self.phase = phase
        self.phase_t = 0
        self.events.append("phase:" + phase)

    def tick(self, i1, i2):
        self.events = []
        self.phase_t += 1
        m = self.match
        if self.phase == FIGHT:
            hits = m.tick(i1, i2)
            if m.winner is not None:
                self.round_winner = m.winner
                if m.time_over:
                    self.finish_kind = "TIME" if m.winner else "DRAW"
                else:
                    self.finish_kind = "KO" if m.winner else "DOUBLE"
                self._go(FINISH)
            return hits
        # 연출 중에는 입력 없이 진행 (쓰러지는 동작, 히트스톱은 계속 흐름)
        if self.phase in (FINISH, RESULT):
            m.tick(_NONE, _NONE)
        if self.phase == INTRO and self.phase_t >= ROUND_TICKS:
            self._go(READY)
        elif self.phase == READY and self.phase_t >= FIGHT_TICKS:
            self._go(FIGHT)
        elif self.phase == FINISH and self.phase_t >= FINISH_TICKS:
            if self.round_winner:
                self.wins[self.round_winner - 1] += 1
            self._go(RESULT)
        elif self.phase == RESULT and self.phase_t >= RESULT_TICKS:
            if max(self.wins) >= WINS_NEEDED or self.round >= MAX_ROUNDS:
                self.winner = 0 if self.wins[0] == self.wins[1] else (1 if self.wins[0] > self.wins[1] else 2)
                self._go(OVER)
            else:
                self.round += 1
                m.reset_round()
                self._go(INTRO)
        return []

    @property
    def over(self):
        return self.phase == OVER

    # --------------------------------------------------------------
    def banner(self):
        """화면 가운데 큰 글자 (없으면 None)."""
        m = self.match
        if self.phase == INTRO:
            return "FINAL ROUND" if self.round >= 3 and self.wins == [1, 1] else "ROUND %d" % self.round
        if self.phase == READY:
            return "FIGHT!"
        if self.phase == FINISH:
            return {"KO": "K.O.", "TIME": "TIME OVER", "DOUBLE": "DOUBLE K.O.", "DRAW": "TIME OVER"}[self.finish_kind]
        if self.phase == RESULT:
            if not self.round_winner:
                return "DRAW"
            f = m.p1 if self.round_winner == 1 else m.p2
            return "%s WIN" % f.data.get("name_en", "P%d" % self.round_winner)
        if self.phase == OVER:
            if not self.winner:
                return "DRAW GAME"
            f = m.p1 if self.winner == 1 else m.p2
            return "%s WINS" % f.data.get("name_en", "P%d" % self.winner)
        return None

    def hud_snapshot(self):
        s = self.match.hud_snapshot()
        s.update({"round": self.round, "wins": tuple(self.wins), "phase": self.phase,
                  "phase_t": self.phase_t, "banner": self.banner()})
        return s
