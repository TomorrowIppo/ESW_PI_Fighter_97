"""입력 버퍼 + 커맨드 인식 (WBS 2.5)

- 최근 BUFFER_TICKS(30틱, 0.5초) 동안의 조이스틱 방향을 틱마다 저장한다.
- 버튼이 눌린 순간, 버퍼 안에 정해진 방향 순서(예 : ↓↘→ = 2, 3, 6)가 **순서대로** 들어 있는지 검사한다.
  중간에 다른 방향이 섞여 있어도 순서만 맞으면 인정한다 (작은 조이스틱 보정).
- 방향은 저장할 때는 화면 기준(dx, dy)으로 두고, 검사할 때 캐릭터가 보는 쪽으로 바꿔 읽는다.
  그래서 좌우가 바뀐 직후 입력도 지금 보는 방향 기준으로 해석된다.
- 모으기 기술([4]6B) : 뒤 방향(1, 4, 7)을 연속으로 누른 틱 수를 따로 센다.
  CHARGE_TICKS(60틱) 이상 모은 뒤 CHARGE_GRACE 틱 안에 앞 + 버튼이면 발동.

커맨드 표기
    "236A"   ↓ ↘ → + A
    "623A"   → ↓ ↘ + A
    "[4]6B"  ← 모으기 → + B
"""
from collections import deque

BUFFER_TICKS = 30
CHARGE_TICKS = 60
CHARGE_GRACE = 10          # 뒤를 뗀 뒤에도 이 틱 동안은 모은 것으로 인정
FINAL_DIR_TICKS = 6        # 마지막 방향은 버튼을 누르기 직전 이 틱 안에 있어야 함

_NUMPAD = {(-1, -1): 1, (0, -1): 2, (1, -1): 3,
           (-1, 0): 4, (0, 0): 5, (1, 0): 6,
           (-1, 1): 7, (0, 1): 8, (1, 1): 9}
BACK = (1, 4, 7)


def parse(cmd):
    """'236A' -> ('motion', (2, 3, 6), 'A'),  '[4]6B' -> ('charge', (6,), 'B')."""
    button = cmd[-1]
    body = cmd[:-1]
    if body.startswith("["):
        close = body.index("]")
        return "charge", tuple(int(c) for c in body[close + 1:]), button
    return "motion", tuple(int(c) for c in body), button


class InputBuffer:
    def __init__(self, size=BUFFER_TICKS):
        self.dirs = deque(maxlen=size)   # (dx, dy) 화면 기준
        self.charge = 0                  # 뒤 방향 연속 틱 (facing 기준, 매 틱 갱신)
        self.charge_kept = 0             # 뒤를 뗀 뒤 남아 있는 모은 값
        self.since_release = 999

    def push(self, inp, facing):
        if inp is None:
            d = (0, 0)
        else:
            d = inp.direction
        self.dirs.append(d)
        nd = _NUMPAD[(d[0] * facing, d[1])]
        if nd in BACK:
            self.charge += 1
            self.since_release = 0
            self.charge_kept = self.charge
        else:
            if self.charge:
                self.since_release = 0
            self.charge = 0
            self.since_release += 1

    def numpads(self, facing):
        return [_NUMPAD[(dx * facing, dy)] for dx, dy in self.dirs]

    def motion(self, seq, facing):
        """seq 가 버퍼 안에 순서대로(사이에 다른 방향 허용) 있고, 마지막 방향이 최근인지."""
        dirs = self.numpads(facing)
        i = len(seq) - 1
        last_pos = None
        for pos in range(len(dirs) - 1, -1, -1):
            if dirs[pos] == seq[i]:
                if last_pos is None:
                    last_pos = pos
                i -= 1
                if i < 0:
                    break
        if i >= 0 or last_pos is None:
            return False
        return len(dirs) - 1 - last_pos < FINAL_DIR_TICKS

    def charged(self, facing, final):
        """모으기 완료 + 지금 final 방향(예 : 6)을 누르는 중."""
        held = self.charge_kept >= CHARGE_TICKS and self.since_release <= CHARGE_GRACE
        if not held or not self.dirs:
            return False
        dx, dy = self.dirs[-1]
        return _NUMPAD[(dx * facing, dy)] in final

    def consume_charge(self):
        self.charge = self.charge_kept = 0
        self.since_release = 999

    def match(self, cmd, facing, pressed):
        kind, seq, button = parse(cmd)
        if button not in pressed:
            return False
        if kind == "charge":
            return self.charged(facing, seq)
        return self.motion(seq, facing)
