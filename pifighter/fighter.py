"""캐릭터 상태 머신 (WBS 2.1)

캐릭터는 한 순간에 하나의 상태만 가진다.

    IDLE(대기) WALK(이동) JUMP(점프) CROUCH(앉기) ATTACK(공격)
    GUARD(가드) HIT(피격 경직) DOWN(다운)

상태마다 할 수 있는 행동이 정해져 있다.

| 상태    | 입력 처리                                                       |
|---------|-----------------------------------------------------------------|
| IDLE    | 이동·점프·앉기·공격·가드 모두 가능                              |
| WALK    | IDLE 과 같음 (방향을 떼면 IDLE)                                 |
| CROUCH  | 앉은 공격, ↙ 앉아 가드, ↓ 떼면 일어섬. 이동·점프 불가            |
| JUMP    | 공중에서는 입력 무시, 착지하면 IDLE                             |
| ATTACK  | 이동·점프 불가. 발생→지속→후딜레이가 끝나야 다음 행동           |
| GUARD   | 가드 경직(blockstun) 동안 입력 무시, 끝나면 다시 판단           |
| HIT     | 피격 경직 동안 입력 무시                                        |
| DOWN    | 쓰러져 있는 동안 + 일어나는 동안 입력 무시                      |

가드 : 상대 반대 방향(뒤, 숫자패드 4)을 누르고 있으면 서서 가드, ↙(1)은 앉아서 가드.
상대가 공격 중이 아니면 뒤로 걷고, 상대가 공격을 시작하면 그 자리에서 GUARD 자세가 된다.
방향은 항상 "캐릭터가 보는 쪽 = 앞(6)" 기준으로 해석하므로, 좌우가 바뀌어도 조작 감각이 같다.
좌우 방향(facing)은 땅에 서 있고 자유롭게 움직일 수 있는 상태에서만 상대 쪽으로 바뀐다.
"""
import json
import os

from .command import InputBuffer

IDLE, WALK, JUMP, CROUCH, ATTACK, GUARD, HIT, DOWN = (
    "IDLE", "WALK", "JUMP", "CROUCH", "ATTACK", "GUARD", "HIT", "DOWN")
STATES = (IDLE, WALK, JUMP, CROUCH, ATTACK, GUARD, HIT, DOWN)

# 공격 구간
STARTUP, ACTIVE, RECOVERY = "startup", "active", "recovery"

GAUGE_MAX = 100                        # 필살 게이지 최대치 (MAX 시 초필살기, WBS 2.6)
STAGE_LEFT, STAGE_RIGHT = 12, 228      # 캐릭터 중심 x 가 움직일 수 있는 범위
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "characters")

_FREE = (IDLE, WALK, CROUCH)           # 새 행동을 고를 수 있는 상태
# 경직 규칙 : stun = N 이면 맞은 다음 틱부터 N틱 동안 행동 불가, N+1번째 틱에 바로 행동 가능.
# 공격도 마찬가지로 후딜레이 마지막 틱 다음 틱에 바로 다음 행동을 받는다.


REQUIRED_STATS = ("hp", "walk_forward", "walk_back", "jump_vy", "jump_vx", "gravity",
                  "width", "height", "crouch_height", "down_ticks", "wakeup_ticks")
REQUIRED_MOVE = ("startup", "active", "recovery", "damage", "hitstun", "blockstun", "box")


def validate_character(data, source="?"):
    """캐릭터 데이터 검사. 잘못된 값은 게임 도중이 아니라 불러올 때 바로 알린다."""
    errors = []
    for k in REQUIRED_STATS:
        if k not in data:
            errors.append("%s: '%s' 없음" % (source, k))
    for name, mv in data.get("moves", {}).items():
        for k in REQUIRED_MOVE:
            if k not in mv:
                errors.append("%s: %s.%s 없음" % (source, name, k))
        for k in ("startup", "active"):
            if k in mv and (not isinstance(mv[k], int) or mv[k] < 1):
                errors.append("%s: %s.%s 는 1 이상 정수 (%r)" % (source, name, k, mv[k]))
        for k in ("recovery", "damage", "hitstun", "blockstun"):
            if k in mv and (not isinstance(mv[k], int) or mv[k] < 0):
                errors.append("%s: %s.%s 는 0 이상 정수 (%r)" % (source, name, k, mv[k]))
        if "box" in mv and len(mv["box"]) != 4:
            errors.append("%s: %s.box 는 [x, y, 폭, 높이]" % (source, name))
    if errors:
        raise ValueError("캐릭터 데이터 오류\n  " + "\n  ".join(errors))
    return data


def load_character(char_id):
    path = os.path.join(DATA_DIR, char_id + ".json")
    with open(path, encoding="utf-8") as f:
        return validate_character(json.load(f), os.path.basename(path))


def list_characters():
    return sorted(f[:-5] for f in os.listdir(DATA_DIR) if f.endswith(".json"))


class Move:
    """기술 하나의 프레임 데이터 (틱 단위)."""

    def __init__(self, name, startup, active, recovery, damage=0, hitstun=0, blockstun=0,
                 box=(0, 0, 0, 0), low=False, push=0.0, knockdown=False, **extra):
        self.name = name
        self.startup = startup
        self.active = active
        self.recovery = recovery
        self.total = startup + active + recovery
        self.damage = damage
        self.hitstun = hitstun         # 맞은 쪽 경직 틱
        self.blockstun = blockstun     # 가드한 쪽 경직 틱
        self.box = tuple(box)          # 공격 판정 [앞쪽 x, 땅에서 y, 폭, 높이] (캐릭터 중심 기준)
        self.low = low                 # 하단기 : 앉아 가드로만 막힘
        self.push = push               # 맞거나 막은 쪽이 밀려나는 거리(px)
        self.knockdown = knockdown
        self.extra = extra

    def advantage(self):
        """첫 지속 틱에 맞았을 때 (맞힌 쪽이 먼저 움직일 수 있는 틱 수 : 히트, 가드).
        공격자는 남은 지속 (active-1) + 후딜레이 동안 못 움직이고, 맞은 쪽은 경직 틱만큼 못 움직인다.
        +면 공격자 유리, -면 반격당할 수 있음."""
        remain = self.active - 1 + self.recovery
        return self.hitstun - remain, self.blockstun - remain

    def phase(self, t):
        """t : 공격 시작 후 지난 틱 (1부터). 발생 1~startup, 지속, 후딜레이."""
        if t <= self.startup:
            return STARTUP
        if t <= self.startup + self.active:
            return ACTIVE
        return RECOVERY


class Fighter:
    def __init__(self, data, x, facing=1):
        self.data = data
        self.name = data.get("name", data.get("id", "?"))
        self.moves = {k: Move(k, **v) for k, v in data.get("moves", {}).items()}
        # 커맨드 기술은 JSON 에 적힌 순서대로 검사한다 (겹치는 커맨드는 앞에 둔 것이 우선)
        self.specials = [m for m in self.moves.values() if m.extra.get("command")]
        self.buffer = InputBuffer()
        self.super_move = next((m for m in self.moves.values() if m.extra.get("super")), None)
        self.projectile_alive = False   # 내 장풍이 화면에 있는지 (Match 가 매 틱 알려 줌)
        self.pending_spawn = None       # 이번 틱에 만들 장풍 기술 (Match 가 가져감)
        self.max_hp = data["hp"]
        self.hp = self.max_hp
        self.gauge = 0
        self.gauge_mult = 1.0            # 게이지 충전 배율 (강철 CPU 온도 오버클럭)
        self.x = float(x)
        self.y = 0.0                   # 땅 위 높이 (0 = 땅)
        self.vx = 0.0
        self.vy = 0.0
        self.facing = facing           # 1 = 오른쪽을 봄, -1 = 왼쪽
        self.state = IDLE
        self.t = 0                     # 현재 상태에 들어온 뒤 지난 틱
        self.move = None               # ATTACK 중인 기술
        self.move_hit = False          # 이번 공격이 이미 맞았는지 (한 번만 맞게)
        self.stun = 0                  # HIT / GUARD 경직 남은 틱
        self.guard_low = False         # 앉아 가드 중인지
        self.holding_back = False      # 이번 틱에 뒤 방향을 누르고 있는지
        self.events = []               # 이번 틱에 일어난 일 (디버그·연출용)

    # ------------------------------------------------------------ 조회
    @property
    def grounded(self):
        return self.y <= 0.0

    @property
    def crouching(self):
        return self.state == CROUCH or (self.state == GUARD and self.guard_low) or (
            self.state == ATTACK and self.move is not None and self.move.name.startswith("crouch"))

    @property
    def attack_phase(self):
        return self.move.phase(self.t) if self.state == ATTACK and self.move else None

    @property
    def flip(self):
        """스프라이트 좌우 반전 여부 (원본 그림은 오른쪽을 본다)."""
        return self.facing < 0

    @property
    def invincible(self):
        """무적 구간 (예 : 오버클럭 어퍼 발생 6틱)."""
        inv = self.move.extra.get("invincible", 0) if self.state == ATTACK and self.move else 0
        return inv > 0 and self.t <= inv

    def is_guarding(self):
        """지금 공격을 받으면 막을 수 있는지. 2.2 판정에서 사용."""
        if self.state == GUARD:
            return True
        return self.holding_back and self.state in (IDLE, WALK, CROUCH)

    # ------------------------------------------------------------ 상태 전환
    def _enter(self, state):
        if state != self.state:
            self.events.append("%s->%s" % (self.state, state))
        self.state = state
        self.t = 0

    def start_attack(self, name):
        self.move = self.moves[name]
        self.move_hit = False
        self.vx = 0.0
        self._enter(ATTACK)
        self.events.append("attack:" + name)

    def add_gauge(self, amount):
        self.gauge = min(GAUGE_MAX, self.gauge + int(round(amount * self.gauge_mult)))

    def power_up(self, hp_mult=1.0, dmg_mult=1.0):
        """보스 강화 (진짜 마감 연동) : 최대 체력과 모든 기술 데미지를 배율만큼."""
        self.max_hp = int(round(self.data["hp"] * hp_mult))
        self.hp = self.max_hp
        for name, mv in self.moves.items():
            mv.damage = int(round(self.data["moves"][name]["damage"] * dmg_mult))

    def take_hit(self, stun_ticks, knockdown=False, launch=None, direction=1):
        """피격 처리 (2.2에서 호출). 데미지 계산은 판정 쪽에서.
        launch=(vx, vy) 면 공중으로 띄워서 날려 보낸 뒤 쓰러진다 (어퍼·초필살기)."""
        self.move = None
        self.vx = 0.0
        if launch:
            self.vx = launch[0] * direction
            self.vy = launch[1]
            self.y = max(self.y, 0.5)
            self._enter(DOWN)
        elif knockdown:
            self.y = self.vy = 0.0         # 띄우지 않는 다운기는 그 자리에 쓰러짐
            self._enter(DOWN)
        else:
            self.stun = stun_ticks
            self._enter(HIT)

    def block(self, stun_ticks):
        """가드 성공 처리 (2.2에서 호출)."""
        self.move = None
        self.vx = 0.0
        self.guard_low = self.crouching
        self.stun = stun_ticks
        self._enter(GUARD)

    # ------------------------------------------------------------ 틱 처리
    def face(self, opponent_x):
        if self.state in _FREE + (GUARD,) and self.grounded and opponent_x != self.x:
            new = 1 if opponent_x > self.x else -1
            if new != self.facing:
                self.facing = new
                self.events.append("turn")

    def update(self, inp, opponent=None):
        """1틱 진행. inp : InputState, opponent : 상대 Fighter (방향·가드 판단용)."""
        self.events = []
        self.t += 1
        threat = opponent is not None and opponent.state == ATTACK
        if opponent is not None:
            self.face(opponent.x)
        d = inp.numpad(self.facing) if inp is not None else 5
        self.holding_back = d in (4, 1)
        self.buffer.push(inp, self.facing)    # 경직·공격 중에도 기록 (미리 입력 가능)

        st = self.state
        if st in (HIT, GUARD) and self.stun > 0:
            self.stun -= 1                  # 피격·가드 경직 : 입력 무시
        elif st == DOWN and (self.t <= self.data["down_ticks"] + self.data["wakeup_ticks"] or self.y > 0):
            if self.y > 0:                  # 띄워진 상태 : 포물선으로 날아가 떨어짐
                self.vy -= self.data["gravity"]
        elif st == JUMP:
            self.vy -= self.data["gravity"]
        elif st == ATTACK and self.t <= self.move.total:
            # 발생·지속·후딜레이 : 이동·점프·다른 공격 불가. 돌진기만 발생~지속 동안 앞으로 이동
            dash = self.move.extra.get("dash")
            self.vx = dash * self.facing if dash and self.t <= self.move.startup + self.move.active else 0.0
            if "projectile" in self.move.extra and self.t == self.move.startup + 1:
                self.pending_spawn = self.move          # 첫 지속 틱에 장풍 발사 (WBS 2.6)
        else:
            if st == ATTACK:
                self.move = None
            self._free_input(inp, d, threat)

        self._physics()

    def _free_input(self, inp, d, threat):
        pressed_a = inp is not None and inp.pressed_any("A")
        pressed_b = inp is not None and inp.pressed_any("B")
        down = d in (1, 2, 3)
        if (pressed_a or pressed_b) and self.super_move is not None and self.gauge >= GAUGE_MAX \
                and inp.is_held("A") and inp.is_held("B"):
            self.gauge = 0                                 # 초필살기 : 게이지 MAX + A+B (WBS 2.6)
            self.start_attack(self.super_move.name)
            self.events.append("super:" + self.super_move.name)
            return
        if pressed_a or pressed_b:
            for mv in self.specials:                       # 커맨드 기술 먼저 (WBS 2.5)
                if "projectile" in mv.extra and self.projectile_alive:
                    continue                               # 장풍은 화면에 하나만
                if self.buffer.match(mv.extra["command"], self.facing, inp.pressed):
                    if mv.extra["command"].startswith("["):
                        self.buffer.consume_charge()
                    self.start_attack(mv.name)
                    self.events.append("special:" + mv.name)
                    return
        if pressed_a or pressed_b:
            name = ("crouch_" if down else "") + ("punch" if pressed_a else "kick")
            if name in self.moves:
                self.start_attack(name)
                return
        if d in (7, 8, 9):
            self.vy = self.data["jump_vy"]
            self.vx = {7: -1, 8: 0, 9: 1}[d] * self.data["jump_vx"] * self.facing
            self.y = 0.01
            self._enter(JUMP)
            return
        if down:
            self.vx = 0.0
            if d == 1 and threat:
                self.guard_low = True
                self._enter_if(GUARD)
            else:
                self._enter_if(CROUCH)
            return
        if d == 4 and threat:
            self.vx = 0.0
            self.guard_low = False
            self._enter_if(GUARD)
            return
        if d in (4, 6):
            speed = self.data["walk_forward"] if d == 6 else -self.data["walk_back"]
            self.vx = speed * self.facing
            self._enter_if(WALK)
            return
        self.vx = 0.0
        self._enter_if(IDLE)

    def _enter_if(self, state):
        if self.state != state:
            self._enter(state)

    def _physics(self):
        self.x = min(STAGE_RIGHT, max(STAGE_LEFT, self.x + self.vx))
        if self.state == DOWN and (self.y > 0 or self.vy > 0):
            self.y += self.vy
            if self.y <= 0.0:
                self.y = 0.0
                self.vx = self.vy = 0.0
                self.t = 0                  # 땅에 떨어진 뒤부터 다운 시간 계산
                self.events.append("down_land")
        elif self.state == JUMP:
            self.y += self.vy
            if self.y <= 0.0:
                self.y = 0.0
                self.vx = self.vy = 0.0
                self._enter(IDLE)
                self.events.append("land")

    # ------------------------------------------------------------ 렌더용
    def snapshot(self):
        return {"name": self.name, "id": self.data.get("id"), "vx": self.vx,
                "name_en": self.data.get("name_en", self.name), "x": self.x, "y": self.y, "facing": self.facing,
                "state": self.state, "t": self.t, "hp": self.hp, "max_hp": self.max_hp,
                "gauge": self.gauge,
                "crouching": self.crouching, "phase": self.attack_phase,
                "move": self.move.name if self.move else None,
                "width": self.data["width"],
                "height": self.data["crouch_height"] if self.crouching else self.data["height"]}


def push_apart(a, b):
    """두 캐릭터 몸이 겹치면 반씩 밀어낸다 (공중에 있는 쪽은 넘어갈 수 있게 땅끼리만)."""
    if not (a.grounded and b.grounded):
        return
    min_gap = (a.data["width"] + b.data["width"]) / 2.0
    gap = b.x - a.x
    if abs(gap) >= min_gap:
        return
    sign = 1 if gap > 0 or (gap == 0 and a.facing > 0) else -1
    over = (min_gap - abs(gap)) / 2.0
    a.x -= sign * over
    b.x += sign * over
    for f in (a, b):                  # 벽에 막히면 반대쪽이 마저 밀림
        f.x = min(STAGE_RIGHT, max(STAGE_LEFT, f.x))
    gap = b.x - a.x
    if abs(gap) < min_gap:
        if a.x <= STAGE_LEFT or a.x >= STAGE_RIGHT:
            b.x = a.x + sign * min_gap
        else:
            a.x = b.x - sign * min_gap
