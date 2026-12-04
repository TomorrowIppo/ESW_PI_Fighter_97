"""히트박스 판정 + 펀치/킥 + 가드 (WBS 2.2)

- 공격 판정 박스(hitbox)는 공격의 지속(ACTIVE) 구간 틱에만 켜진다.
- 상대의 피격 판정 박스(hurtbox, 몸 크기 / 앉으면 낮아짐)와 겹치면 맞은 것.
- 공격 하나는 한 번만 맞는다 (지속 3틱 동안 3번 맞지 않음).
- 가드 중이면 데미지를 guard_damage_ratio 만큼만 받고 뒤로 더 밀린다.
  하단기(low)는 서서 가드로 못 막고 앉아 가드(↙)로만 막힌다. 공중에서는 가드 불가.
- 매 틱 양쪽 공격을 **먼저 모두 검사한 뒤 결과를 한꺼번에 적용**한다.
  P1을 먼저 처리해서 P1이 유리해지는 순서 문제가 없다.

카운터·상쇄·히트스톱 (WBS 2.4)
- 카운터 : 맞은 쪽이 공격의 발생(STARTUP) 구간이었으면 COUNTER!
  데미지 1.25배, 경직 +COUNTER_STUN 틱, 맞힌 쪽 게이지 추가 충전.
- 상쇄 : 같은 틱에 서로의 공격이 닿으면 둘 다 데미지 없이 튕겨난다 (CLASH).
- 히트스톱 : 맞거나 막은 순간 몇 틱 동안 양쪽을 멈춰 타격감을 준다.
  멈추는 틱 수는 결과에 담아 Match 가 처리한다 (판정 틱 자체는 계속 센다).

좌표는 화면 기준 x(오른쪽 +), 땅에서의 높이 y(위 +). 박스는 (x0, y0, x1, y1).
"""
from .fighter import ACTIVE, DOWN, JUMP, STARTUP

GUARD_PUSH_MULT = 1.5      # 가드하면 맞을 때보다 더 밀려남

COUNTER_DAMAGE = 1.25      # 카운터 데미지 배율
COUNTER_STUN = 6           # 카운터 시 경직 추가 틱
COUNTER_GAUGE = 8          # 카운터 시 맞힌 쪽 게이지 추가
CLASH_PUSH = 10.0          # 상쇄 시 서로 튕겨나는 거리(px)
CLASH_STUN = 10            # 상쇄 후 양쪽 경직 틱

HITSTOP_HIT = 6            # 히트스톱 (틱)
HITSTOP_BLOCK = 4
HITSTOP_COUNTER = 10
HITSTOP_CLASH = 8
HITSTOP_KO = 30

# 필살 게이지 충전 (데미지 대비 비율). 맞힌 쪽이 더 많이, 맞은 쪽도 조금 찬다.
GAUGE_ON_HIT = 1 / 6.0
GAUGE_ON_BEING_HIT = 1 / 10.0
GAUGE_ON_BLOCK = 1 / 12.0  # 가드시킨 쪽 / 가드한 쪽 모두 (원래 데미지 기준)


def hurtbox(f):
    w = f.data["width"]
    h = f.data["crouch_height"] if f.crouching else f.data["height"]
    if f.state == DOWN or f.invincible:
        return None                    # 쓰러진 동안·무적 구간은 맞지 않음
    return (f.x - w / 2.0, f.y, f.x + w / 2.0, f.y + h)


def hitbox(f):
    if f.attack_phase != ACTIVE or f.move_hit:
        return None
    bx, by, bw, bh = f.move.box
    if bw <= 0 or bh <= 0:
        return None                    # 장풍 기술 등 몸에 판정이 없는 기술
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


def check_projectile(proj, defender):
    """장풍 판정. 근접 공격과 같은 규칙(가드·카운터)을 쓰고, 맞힌 쪽은 장풍 주인."""
    if not proj.alive or not overlap(proj.box(), hurtbox(defender)):
        return None
    owner, mv = proj.owner, proj.move
    blocked = can_block(defender, mv)
    counter = (not blocked) and defender.attack_phase == STARTUP
    if blocked:
        dmg = max(1, int(round(mv.damage * owner.data.get("guard_damage_ratio", 0.0))))
    elif counter:
        dmg = int(round(mv.damage * COUNTER_DAMAGE))
    else:
        dmg = mv.damage
    return {"attacker": owner, "defender": defender, "move": mv, "projectile": proj,
            "blocked": blocked, "counter": counter, "clash": False, "damage": dmg,
            "hitstop": HITSTOP_BLOCK if blocked else (HITSTOP_COUNTER if counter else HITSTOP_HIT)}


def check(attacker, defender):
    """attacker 의 공격이 이번 틱 defender 에게 닿는지. 닿으면 결과 dict, 아니면 None.
    아직 아무것도 바꾸지 않는다 (양쪽 검사가 끝난 뒤 apply)."""
    if not overlap(hitbox(attacker), hurtbox(defender)):
        return None
    mv = attacker.move
    blocked = can_block(defender, mv)
    counter = (not blocked) and defender.attack_phase == STARTUP
    if blocked:
        dmg = int(round(mv.damage * attacker.data.get("guard_damage_ratio", 0.0)))
        if dmg == 0 and mv.damage > 0:
            dmg = 1
    elif counter:
        dmg = int(round(mv.damage * COUNTER_DAMAGE))
    else:
        dmg = mv.damage
    stop = HITSTOP_BLOCK if blocked else max(HITSTOP_COUNTER if counter else HITSTOP_HIT,
                                             mv.extra.get("hitstop", 0))
    return {"attacker": attacker, "defender": defender, "move": mv,
            "blocked": blocked, "counter": counter, "clash": False, "damage": dmg,
            "hitstop": stop}


def apply(result):
    a, d, mv = result["attacker"], result["defender"], result["move"]
    if result.get("projectile") is not None:
        result["projectile"].alive = False
    else:
        a.move_hit = True
    d.hp = max(0, d.hp - result["damage"])
    if result["blocked"]:
        a.add_gauge(int(mv.damage * GAUGE_ON_BLOCK))
        d.add_gauge(int(mv.damage * GAUGE_ON_BLOCK))
        d.block(mv.blockstun)
        push = mv.push * GUARD_PUSH_MULT
        d.events.append("block:%s:%d" % (mv.name, result["damage"]))
    else:
        stun = mv.hitstun + (COUNTER_STUN if result["counter"] else 0)
        a.add_gauge(int(mv.damage * GAUGE_ON_HIT) + (COUNTER_GAUGE if result["counter"] else 0)
                    + mv.extra.get("gauge_bonus", 0))
        d.add_gauge(int(mv.damage * GAUGE_ON_BEING_HIT))
        launch = mv.extra.get("launch")
        if launch is None and d.hp == 0:
            launch = (1.8, 4.5)              # K.O. 는 날아가며 쓰러짐
        elif launch is None and not d.grounded:
            launch = (1.2, 2.0)              # 공중에서 맞으면 살짝 튕겨 떨어짐
        knock = mv.knockdown or d.hp == 0 or not d.grounded
        direction = result["projectile"].facing if result.get("projectile") else a.facing
        d.take_hit(stun, knockdown=knock, launch=launch if (knock or launch) else None, direction=direction)
        push = mv.push
        d.events.append("%s:%s:%d" % ("counter" if result["counter"] else "hit", mv.name, result["damage"]))
    d.x += push * (result["projectile"].facing if result.get("projectile") else a.facing)
    a.events.append(("blocked:" if result["blocked"] else "landed:") + mv.name)
    if d.hp == 0:
        d.events.append("ko")
        result["hitstop"] = HITSTOP_KO


def clash(p1, p2):
    """같은 틱 상호 히트 : 데미지 없이 둘 다 튕겨남."""
    m1, m2 = p1.move, p2.move
    for f in (p1, p2):
        f.move_hit = True
        f.take_hit(CLASH_STUN)
        f.events.append("clash")
    p1.x -= CLASH_PUSH / 2 * p1.facing
    p2.x -= CLASH_PUSH / 2 * p2.facing
    return {"attacker": p1, "defender": p2, "move": m1, "move2": m2, "blocked": False,
            "counter": False, "clash": True, "damage": 0, "hitstop": HITSTOP_CLASH}


def resolve(p1, p2, projectiles=()):
    """한 틱의 판정. 근접 공격과 장풍을 먼저 다 검사하고 나서 적용한다.
    근접 공격끼리 서로 맞으면(둘 다 가드가 아니면) 상쇄, 장풍끼리 부딪히면 둘 다 사라짐."""
    live = [p for p in projectiles if p.alive]
    for i, a in enumerate(live):                       # 장풍끼리 상쇄 (떨어지는 폭탄은 제외)
        for b in live[i + 1:]:
            if a.fall or b.fall:
                continue
            if a.side != b.side and a.alive and b.alive and overlap(a.box(), b.box()):
                a.alive = b.alive = False
    r1, r2 = check(p1, p2), check(p2, p1)
    pr = []
    for p in live:
        if p.alive:
            target = p2 if p.side == 1 else p1
            r = check_projectile(p, target)
            if r:
                pr.append(r)
    if r1 and r2 and not r1["blocked"] and not r2["blocked"]:
        results = [clash(p1, p2)]
        for r in pr:
            apply(r)
        return results + pr
    results = [r for r in (r1, r2) if r is not None] + pr
    for r in results:
        apply(r)
    return results
