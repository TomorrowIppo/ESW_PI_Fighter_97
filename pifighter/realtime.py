"""현실과 연결된 게임 요소 (차별점)

1. 진짜 마감 연동 보스 : 보스 '마감대마왕 데드라인'은 실제 과제 제출 마감(data/deadline.json)까지
   남은 시간이 줄어들수록 강해진다. 마감 ramp_hours 시간 전부터 체력·공격력이 오르기 시작해
   마감 순간 최대(체력 +50%, 공격력 +30%), 마감이 지나면 OVERDUE 로 더 강해진다(+70% / +40%).
2. CPU 온도 오버클럭 : 납땜왕 강철은 '오버클럭' 캐릭터라, 라즈베리파이 CPU 온도가 높을수록
   필살 게이지가 빨리 찬다 (45℃ 이하 x1.0 → 75℃ 이상 x1.5). 라운드 시작 때 한 번 읽어
   그 라운드 동안 고정한다 (판정 도중 값이 바뀌지 않도록).

둘 다 화면에 숫자로 보여 준다 (VS·WARNING 화면의 남은 시간, HUD 의 CPU 온도).
"""
import datetime
import functools
import json
import os

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "deadline.json")
THERMAL = "/sys/class/thermal/thermal_zone0/temp"


@functools.lru_cache(maxsize=4)          # 화면마다 파일을 다시 읽지 않도록
def load_deadline(path=DATA):
    try:
        with open(path) as f:
            cfg = json.load(f)
        return datetime.datetime.fromisoformat(cfg["deadline"]), cfg.get("label", ""), cfg.get("ramp_hours", 72)
    except (OSError, ValueError, KeyError):
        return None, "", 72


def deadline_info(now=None, path=DATA):
    """남은 시간과 보스 강화 정도. urgency 0(멀다) ~ 1(마감 순간), 마감 후 overdue."""
    dl, label, ramp = load_deadline(path)
    if dl is None:
        return {"left": None, "urgency": 0.0, "overdue": False, "text": "", "label": "",
                "hp_mult": 1.0, "dmg_mult": 1.0}
    now = now or datetime.datetime.now(dl.tzinfo)
    left = (dl - now).total_seconds()
    overdue = left <= 0
    urgency = 1.0 if overdue else max(0.0, min(1.0, 1.0 - left / (ramp * 3600.0)))
    if overdue:
        hp_mult, dmg_mult = 1.7, 1.4
        text = "OVERDUE!"
    else:
        hp_mult, dmg_mult = 1.0 + 0.5 * urgency, 1.0 + 0.3 * urgency
        h, rem = divmod(int(left), 3600)
        text = "%02d:%02d:%02d LEFT" % (h, rem // 60, rem % 60) if h < 100 else "%dH LEFT" % h
    return {"left": left, "urgency": urgency, "overdue": overdue, "text": text, "label": label,
            "hp_mult": round(hp_mult, 3), "dmg_mult": round(dmg_mult, 3)}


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
