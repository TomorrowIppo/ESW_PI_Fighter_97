"""히트박스 판정 + 펀치/킥 + 가드 (WBS 2.2)

- 공격 판정 박스(hitbox)는 공격의 지속(ACTIVE) 구간 틱에만 켜진다.
- 상대의 피격 판정 박스(hurtbox, 몸 크기 / 앉으면 낮아짐)와 겹치면 맞은 것.
- 공격 하나는 한 번만 맞는다 (지속 3틱 동안 3번 맞지 않음).
- 가드 중이면 데미지를 guard_damage_ratio 만큼만 받고 뒤로 더 밀린다.
  하단기(low)는 서서 가드로 못 막고 앉아 가드(↙)로만 막힌다. 공중에서는 가드 불가.
- 매 틱 양쪽 공격을 **먼저 모두 검사한 뒤 결과를 한꺼번에 적용**한다.
  P1을 먼저 처리해서 P1이 유리해지는 순서 문제가 없다.
  (같은 틱 서로 맞는 상쇄, 카운터는 WBS 2.4 에서 추가)

좌표는 화면 기준 x(오른쪽 +), 땅에서의 높이 y(위 +). 박스는 (x0, y0, x1, y1).
"""
from .fighter import ACTIVE, DOWN, JUMP

GUARD_PUSH_MULT = 1.5      # 가드하면 맞을 때보다 더 밀려남

# 필살 게이지 충전 (데미지 대비 비율). 맞힌 쪽이 더 많이, 맞은 쪽도 조금 찬다.
GAUGE_ON_HIT = 1 / 6.0
GAUGE_ON_BEING_HIT = 1 / 10.0
GAUGE_ON_BLOCK = 1 / 12.0  # 가드시킨 쪽 / 가드한 쪽 모두 (원래 데미지 기준)


def hurtbox(f):
    w = f.data["width"]
    h = f.data["crouch_height"] if f.crouching else f.data["height"]
    if f.state == DOWN:
        return None                    # 쓰러진 동안은 맞지 않음
    return (f.x - w / 2.0, f.y, f.x + w / 2.0, f.y + h)


def hitbox(f):
    if f.attack_phase != ACTIVE or f.move_hit:
        return None
    bx, by, bw, bh = f.move.box
    if f.facing > 0:
        x0 = f.x + bx
        x1 = x0 + bw
    else:
        x1 = f.x - bx
        x0 = x1 - bw
    return (x0, f.y + by, x1, f.y + by + bh)


def overlap(a, b):
    return a is not None and b is not None and a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def can_block(defender, move):
    if defender.state == JUMP or not defender.grounded:
        return False
    if not defender.is_guarding():
        return False
    if move.low and not defender.crouching:
        return False
    return True


def check(attacker, defender):
    """attacker 의 공격이 이번 틱 defender 에게 닿는지. 닿으면 결과 dict, 아니면 None."""
    if not overlap(hitbox(attacker), hurtbox(defender)):
        return None
    mv = attacker.move
    blocked = can_block(defender, mv)
    if blocked:
        dmg = int(round(mv.damage * attacker.data.get("guard_damage_ratio", 0.0)))
        if dmg == 0 and mv.damage > 0:
            dmg = 1
    else:
        dmg = mv.damage
    return {"attacker": attacker, "defender": defender, "move": mv,
            "blocked": blocked, "damage": dmg}


def apply(result):
    a, d, mv = result["attacker"], result["defender"], result["move"]
    a.move_hit = True
    d.hp = max(0, d.hp - result["damage"])
    if result["blocked"]:
        a.add_gauge(int(mv.damage * GAUGE_ON_BLOCK))
        d.add_gauge(int(mv.damage * GAUGE_ON_BLOCK))
        d.block(mv.blockstun)
        push = mv.push * GUARD_PUSH_MULT
        d.events.append("block:%s:%d" % (mv.name, result["damage"]))
    else:
        a.add_gauge(int(mv.damage * GAUGE_ON_HIT))
        d.add_gauge(int(mv.damage * GAUGE_ON_BEING_HIT))
        d.take_hit(mv.hitstun, knockdown=mv.knockdown or d.hp == 0 or not d.grounded)
        push = mv.push
        d.events.append("hit:%s:%d" % (mv.name, result["damage"]))
    d.x += push * a.facing
    a.events.append(("blocked:" if result["blocked"] else "landed:") + mv.name)
    if d.hp == 0:
        d.events.append("ko")


def resolve(p1, p2):
    """한 틱의 판정. 양쪽을 먼저 다 검사하고 나서 적용한다."""
    results = [r for r in (check(p1, p2), check(p2, p1)) if r is not None]
    for r in results:
        apply(r)
    return results
