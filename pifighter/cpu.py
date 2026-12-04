"""규칙 기반 CPU AI 1단계 (WBS 4.1)

거리, 상대 상태, 남은 체력을 보고 행동을 확률적으로 고른다.

- 반응 지연 : 상대 상태를 reaction 틱 전 것으로 본다 (사람처럼 늦게 반응). 난이도 조절의 핵심.
- 생각 간격 : think 틱마다 한 번 행동을 고르고, 고른 행동(입력 몇 틱 분량)을 차례로 실행한다.
- 거리별 행동
    멀다 (> 110px)    : 장풍 / 앞으로 걷기 / 모으며 기다리기
    중간 (50~110px)   : 다가가기 / 장풍 / 점프 공격 / 뒤 모으기 (돌진기 준비)
    가깝다 (<= 50px)  : 상대가 공격 중이면 확률적으로 가드(하단기면 앉아 가드), 아니면 펀치·킥·앉은 킥, 가끔 물러나기
- 상대가 점프해서 다가오면 확률적으로 대공기 (무적 커맨드 기술이 있으면 그것, 없으면 킥)
- 게이지 MAX 이고 가까우면 초필살기
- 체력이 30% 아래면 가드 확률이 오른다

스테이지 난이도 (WBS 4.2) : 아케이드는 스테이지가 오를수록 level 을 올린다.
반응 지연(틱)과 생각 간격이 줄고, 가드·대공 확률과 공격성이 오른다 (LEVELS 표).

보스 데드라인 (WBS 4.2) : 캐릭터 데이터에 "boss": true 면 보스 패턴을 쓴다.
- 타임 아웃(214A, 화면 전체 공격, 발생 45틱 동안 경고) : 6~9초마다
- F 학점 폭격(214B, 상대 머리 위로 폭탄 3개) : 상대가 멀거나 점프하면, 4초 쿨타임
- 가까우면 시계바늘 베기(펀치), 하단 진자 차기(킥), 그 외 천천히 다가오며 가드
- 점프하지 않는다

난수는 seed 를 받은 random.Random 만 쓴다. 같은 seed + 같은 상황이면 같은 행동 (리플레이 기록에도 남음).
CPU 는 사람과 똑같이 InputState(방향 + 버튼)만 만들어 넘기므로, 상태 머신·커맨드 인식 규칙을 그대로 따른다.
"""
import random
from collections import deque

from .fighter import ATTACK, GAUGE_MAX, JUMP
from .input import A, B, DOWN, LEFT, RIGHT, UP, InputState

LEVELS = {
    # reaction : 반응 지연(틱), think : 행동 고르는 간격, guard : 가드 확률, aa : 대공 확률, aggro : 공격성
    1: dict(reaction=24, think=14, guard=0.35, aa=0.25, aggro=0.45, fireball=0.25),
    2: dict(reaction=16, think=10, guard=0.55, aa=0.45, aggro=0.55, fireball=0.35),
    3: dict(reaction=10, think=7, guard=0.75, aa=0.65, aggro=0.65, fireball=0.40),
    4: dict(reaction=8, think=6, guard=0.70, aa=0.40, aggro=0.60, fireball=0.40),   # 보스
}
BOSS_TIMEOUT_EVERY = (360, 540)    # 타임 아웃 간격 (틱)
BOSS_BOMB_COOLDOWN = 240
FAR, NEAR = 110, 50


class CPUController:
    def __init__(self, level=1, seed=97):
        self.p = dict(LEVELS[level])
        self.rng = random.Random(seed)
        self.plan = deque()            # 앞으로 넣을 입력 [(held 상대방향, pressed)]
        self.seen = deque(maxlen=64)   # 상대 상태 기록 (반응 지연용)
        self.next_think = 0
        self.last = None               # 최근 고른 행동 이름 (디버그)
        self.n = 0
        self.next_timeout = self.rng.randint(*BOSS_TIMEOUT_EVERY)
        self.next_bomb = 120

    # ------------------------------------------------------------ 보조
    @staticmethod
    def _abs(me, rel):
        """상대 방향('fwd','back','up','down') 집합 -> 화면 방향 버튼."""
        out = set()
        for r in rel:
            if r == "fwd":
                out.add(RIGHT if me.facing > 0 else LEFT)
            elif r == "back":
                out.add(LEFT if me.facing > 0 else RIGHT)
            elif r == "up":
                out.add(UP)
            elif r == "down":
                out.add(DOWN)
        return out

    def _queue(self, steps):
        self.plan.extend(steps)

    def _motion(self, cmd):
        """'236A' 같은 커맨드를 입력 단계로 바꾼다 (한 방향당 2틱)."""
        rel = {1: ("down", "back"), 2: ("down",), 3: ("down", "fwd"), 4: ("back",), 6: ("fwd",)}
        steps = []
        digits = [int(c) for c in cmd[:-1]]
        for i, d in enumerate(digits):
            last = i == len(digits) - 1
            steps.append((rel[d], ()))
            steps.append((rel[d], (cmd[-1],) if last else ()))
        return steps

    def _find(self, me, pred):
        for m in me.moves.values():
            if pred(m):
                return m
        return None

    # ------------------------------------------------------------ 판단
    def _decide(self, me, opp_seen, dist):
        p, r = self.p, self.rng.random
        fireball = self._find(me, lambda m: "projectile" in m.extra and m.extra.get("command"))
        anti_air = self._find(me, lambda m: m.extra.get("invincible") and m.extra.get("command")
                              and not m.extra.get("super"))
        charge = self._find(me, lambda m: str(m.extra.get("command", "")).startswith("["))
        low_hp = me.hp < me.max_hp * 0.3
        guard_p = min(0.95, p["guard"] + (0.2 if low_hp else 0.0))

        # 초필살기
        if me.super_move is not None and me.gauge >= GAUGE_MAX and dist < 70 and r() < 0.6:
            self.last = "super"
            return [((), (A, B))]
        # 대공
        if opp_seen["state"] == JUMP and dist < 90 and r() < p["aa"]:
            self.last = "anti_air"
            if anti_air is not None:
                return self._motion(anti_air.extra["command"])
            return [((), (B,))]
        # 상대 공격 -> 가드
        if opp_seen["state"] == ATTACK and dist < 90 and r() < guard_p:
            self.last = "guard"
            low = opp_seen["low"]
            return [(("back", "down") if low else ("back",), ())] * 12
        # 모아 둔 돌진기
        if charge is not None and me.buffer.charge_kept >= 60 and me.buffer.since_release <= 2 \
                and dist < 120 and r() < 0.7:
            self.last = "charge_move"
            return [(("fwd",), (charge.extra["command"][-1],))]
        if dist > FAR:
            x = r()
            if fireball is not None and not me.projectile_alive and x < p["fireball"] + 0.15:
                self.last = "fireball"
                return self._motion(fireball.extra["command"])
            if charge is not None and x < 0.6:
                self.last = "charge_wait"
                return [(("back", "down"), ())] * 20
            self.last = "walk_in"
            return [(("fwd",), ())] * 16
        if dist > NEAR:
            x = r()
            if fireball is not None and not me.projectile_alive and x < p["fireball"]:
                self.last = "fireball"
                return self._motion(fireball.extra["command"])
            if x < p["fireball"] + 0.12:
                self.last = "jump_in"
                return [(("up", "fwd"), ())] * 2 + [((), ())] * 20 + [((), (B,))]
            if charge is not None and x < 0.6:
                self.last = "charge_wait"
                return [(("back",), ())] * 16
            self.last = "walk_in"
            return [(("fwd",), ())] * 10
        # 가까움
        x = r()
        if x < p["aggro"]:
            y = r()
            self.last = "poke"
            if y < 0.4:
                return [((), (A,))] + [((), ())] * 6
            if y < 0.7:
                return [((), (B,))] + [((), ())] * 8
            return [(("down",), ()), (("down",), (B,))] + [(("down",), ())] * 6
        if x < p["aggro"] + 0.2:
            self.last = "back_off"
            return [(("back",), ())] * 12
        self.last = "wait_guard"
        return [(("back",), ())] * 8

    def _decide_boss(self, me, opp_seen, dist):
        r = self.rng.random
        n = self.n
        if n >= self.next_timeout and "time_out" in me.moves:
            self.next_timeout = n + self.rng.randint(*BOSS_TIMEOUT_EVERY)
            self.last = "time_out"
            return self._motion(me.moves["time_out"].extra["command"])
        if n >= self.next_bomb and "f_bomb" in me.moves and not me.projectile_alive \
                and (dist > 90 or opp_seen["state"] == JUMP) and r() < 0.7:
            self.next_bomb = n + BOSS_BOMB_COOLDOWN
            self.last = "f_bomb"
            return self._motion(me.moves["f_bomb"].extra["command"])
        if opp_seen["state"] == ATTACK and dist < 90 and r() < self.p["guard"]:
            self.last = "guard"
            return [(("back", "down") if opp_seen["low"] else ("back",), ())] * 12
        if dist <= 64:
            x = r()
            if x < self.p["aggro"]:
                self.last = "poke"
                return [((), (A if r() < 0.55 else B,))] + [((), ())] * 10
            self.last = "wait_guard"
            return [(("back",), ())] * 10
        self.last = "walk_in"
        return [(("fwd",), ())] * 14

    # ------------------------------------------------------------ 매 틱
    def __call__(self, n, me, opp):
        mv = getattr(opp, "move", None)
        self.seen.append({"state": opp.state, "x": opp.x,
                          "low": bool(mv is not None and getattr(mv, "low", False))})
        delay = self.p["reaction"]
        opp_seen = self.seen[0] if len(self.seen) <= delay else self.seen[-1 - delay]
        dist = abs(me.x - opp_seen["x"])

        self.n = n
        if not self.plan and n >= self.next_think:
            boss = me.data.get("boss", False)
            self._queue(self._decide_boss(me, opp_seen, dist) if boss else self._decide(me, opp_seen, dist))
            self.next_think = n + self.p["think"]
        held_rel, pressed = self.plan.popleft() if self.plan else ((), ())
        held = self._abs(me, held_rel) | set(pressed)
        return InputState(n, frozenset(held), frozenset(pressed), frozenset())
