"""입력 재생(리플레이) 디버그 (WBS 2.7)

양쪽 입력을 틱 단위로 기록하고 그대로 다시 넣어, 같은 입력이면 화면 FPS와 관계없이
같은 결과(카운터 여부, 체력, 위치)가 나오는지 확인한다.

파일 형식 (JSON Lines) : 첫 줄 = 메타, 이후 한 줄 = 한 틱
    {"version": 1, "p1": "kangcheol", "p2": "yuna"}
    [["RIGHT"], [], [], ["A"]]        # [P1 held, P1 pressed, P2 held, P2 pressed]

게임 로직은 틱 번호와 입력만으로 정해지도록 만들어 두었다 (시간·난수를 판정에 쓰지 않음).
그래서 렌더가 느려 프레임을 건너뛰어도 판정 결과는 바뀌지 않아야 한다.
"""
import hashlib
import json

from .input import InputState

_EMPTY = frozenset()


def _state(held, pressed, tick=0):
    return InputState(tick, frozenset(held), frozenset(pressed), _EMPTY)


class Recorder:
    def __init__(self, p1="kangcheol", p2="yuna"):
        self.meta = {"version": 1, "p1": p1, "p2": p2}
        self.frames = []

    def add(self, i1, i2):
        self.frames.append([sorted(i1.held), sorted(i1.pressed), sorted(i2.held), sorted(i2.pressed)])

    def save(self, path):
        with open(path, "w") as f:
            f.write(json.dumps(self.meta) + "\n")
            for fr in self.frames:
                f.write(json.dumps(fr, separators=(",", ":")) + "\n")
        return path


def load(path):
    with open(path) as f:
        meta = json.loads(f.readline())
        frames = [json.loads(line) for line in f if line.strip()]
    return meta, frames


class Replay:
    """기록된 입력을 틱마다 돌려준다. 끝나면 입력 없음."""

    def __init__(self, frames):
        self.frames = frames
        self.i = 0

    @property
    def done(self):
        return self.i >= len(self.frames)

    def next(self):
        if self.done:
            self.i += 1
            return _state((), ()), _state((), ())
        h1, p1, h2, p2 = self.frames[self.i]
        self.i += 1
        return _state(h1, p1, self.i), _state(h2, p2, self.i)


def state_digest(match):
    """판정 결과 요약 해시 : 위치(0.01px 반올림)·체력·게이지·상태·장풍."""
    parts = []
    for f in (match.p1, match.p2):
        parts.append("%s,%.2f,%.2f,%d,%d,%s,%d,%s" % (
            f.state, f.x, f.y, f.hp, f.gauge, f.move.name if f.move else "-", f.t, f.facing))
    for p in match.projectiles:
        parts.append("pr%d,%.2f" % (p.side, p.x))
    parts.append("t%d,h%d" % (match.time_left, match.hitstop))
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:12]
