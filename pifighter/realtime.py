"""현실과 연결된 게임 요소 (차별점)

1. 진짜 마감 연동 보스 : 보스 '마감대마왕 데드라인'은 실제 과제 제출 마감(data/deadline.json)과 연결된다.
   - 제출 전 : 마감이 다가올수록 강해진다 (ramp_hours 전부터 올라 마감 순간 체력 x1.5, 공격력 x1.3)
   - 실제로 제출하면 약해진다 : 마감 전에 냈으면 SUBMITTED ON TIME! (x0.8 / x0.85)
   - 늦게 냈으면 SUBMITTED LATE (x1.2 / x1.1), 안 내고 마감이 지나면 OVERDUE! (x1.7 / x1.4)
   제출 여부는 저장소의 `submitted` 태그로 판단한다 (태그가 가리키는 커밋 시각 = 제출 시각).
   파이에서는 `git pull --tags` 만 하면 반영된다. deadline.json 의 "submitted_at" 으로 직접 줄 수도 있다.
2. CPU 온도 오버클럭 : 납땜왕 강철은 '오버클럭' 캐릭터라, 라즈베리파이 CPU 온도가 높을수록
   필살 게이지가 빨리 찬다 (45℃ 이하 x1.0 → 75℃ 이상 x1.5). 라운드 시작 때 한 번 읽어
   그 라운드 동안 고정한다 (판정 도중 값이 바뀌지 않도록).

둘 다 화면에 숫자로 보여 준다 (VS·WARNING 화면의 남은 시간, HUD 의 CPU 온도).
"""
import datetime
import functools
import json
import os
import subprocess
import time

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA = os.path.join(ROOT, "data", "deadline.json")
SUBMIT_TAG = "submitted"
_submit_cache = {"t": -1e9, "value": None}
THERMAL = "/sys/class/thermal/thermal_zone0/temp"


@functools.lru_cache(maxsize=4)          # 화면마다 파일을 다시 읽지 않도록
def load_deadline(path=DATA):
    try:
        with open(path) as f:
            cfg = json.load(f)
        return datetime.datetime.fromisoformat(cfg["deadline"]), cfg.get("label", ""), cfg.get("ramp_hours", 72)
    except (OSError, ValueError, KeyError):
        return None, "", 72


def submitted_at(root=ROOT, ttl=30.0):
    """제출 시각 : deadline.json 의 submitted_at, 없으면 git 태그 `submitted` 의 커밋 시각.
    git 을 매번 부르지 않도록 ttl 초 동안 기억한다. 제출 전이면 None."""
    now = time.monotonic()
    if now - _submit_cache["t"] < ttl:
        return _submit_cache["value"]
    value = None
    try:
        with open(os.path.join(root, "data", "deadline.json")) as f:
            raw = json.load(f).get("submitted_at")
        if raw:
            value = datetime.datetime.fromisoformat(raw)
    except (OSError, ValueError):
        pass
    if value is None:
        try:
            out = subprocess.run(["git", "-C", root, "log", "-1", "--format=%cI", SUBMIT_TAG],
                                 capture_output=True, text=True, timeout=2)
            if out.returncode == 0 and out.stdout.strip():
                value = datetime.datetime.fromisoformat(out.stdout.strip())
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    _submit_cache.update(t=now, value=value)
    return value


def deadline_info(now=None, path=DATA, submitted="auto"):
    """보스 상태. state : pressure(제출 전) / on_time / late / overdue(안 내고 마감 지남).
    submitted : 제출 시각(datetime), None(미제출), "auto"(저장소 태그로 확인)."""
    dl, label, ramp = load_deadline(path)
    if dl is None:
        return {"left": None, "urgency": 0.0, "overdue": False, "text": "", "label": "",
                "state": "none", "hp_mult": 1.0, "dmg_mult": 1.0}
    now = now or datetime.datetime.now(dl.tzinfo)
    sub = submitted_at() if submitted == "auto" else submitted
    left = (dl - now).total_seconds()
    overdue = left <= 0
    urgency = 1.0 if overdue else max(0.0, min(1.0, 1.0 - left / (ramp * 3600.0)))
    if sub is not None and sub <= dl:
        state, hp_mult, dmg_mult, text = "on_time", 0.8, 0.85, "SUBMITTED ON TIME!"
    elif sub is not None:
        state, hp_mult, dmg_mult, text = "late", 1.2, 1.1, "SUBMITTED LATE"
    elif overdue:
        state, hp_mult, dmg_mult, text = "overdue", 1.7, 1.4, "OVERDUE!"
    else:
        state = "pressure"
        hp_mult, dmg_mult = 1.0 + 0.5 * urgency, 1.0 + 0.3 * urgency
        h, rem = divmod(int(left), 3600)
        text = "%02d:%02d:%02d LEFT" % (h, rem // 60, rem % 60) if h < 100 else "%dH LEFT" % h
    return {"left": left, "urgency": urgency, "overdue": overdue, "text": text, "label": label,
            "state": state, "hp_mult": round(hp_mult, 3), "dmg_mult": round(dmg_mult, 3)}


def cpu_temp(path=THERMAL):
    """라즈베리파이 CPU 온도(℃). 읽을 수 없으면 None (PC 등)."""
    try:
        with open(path) as f:
            return int(f.read().strip()) / 1000.0
    except (OSError, ValueError):
        return None


def overclock_mult(temp):
    """CPU 온도 -> 게이지 충전 배율 (45℃ 이하 1.0, 75℃ 이상 1.5)."""
    if temp is None:
        return 1.0
    return round(1.0 + max(0.0, min(0.5, (temp - 45.0) / 60.0)), 2)
