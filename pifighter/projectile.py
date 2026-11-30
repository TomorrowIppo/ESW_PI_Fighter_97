"""투사체 (장풍, WBS 2.6)

기술 데이터의 "projectile" 항목으로 정의한다.
    {"x": 20, "y": 34, "w": 14, "h": 12, "speed": 3.2, "ttl": 90, "freeze": false}
- 기술의 첫 지속 틱에 캐릭터 앞 x, 높이 y 위치에서 생긴다.
- 매 틱 speed 만큼 보는 방향으로 날아가고, ttl 틱이 지나거나 화면 밖으로 나가면 사라진다.
- 한 사람당 화면에 하나만 (이미 있으면 장풍 커맨드가 나가지 않는다).
- 서로의 장풍이 부딪히면 둘 다 사라진다 (상쇄).
- freeze : 맞으면 상대가 오래 멈춤 (브레이크포인트). 경직 틱은 기술의 hitstun 으로 정한다.
"""
from .display import W


class Projectile:
    def __init__(self, owner, move, side):
        spec = move.extra["projectile"]
        self.owner = owner
        self.side = side                # 1 = P1, 2 = P2
        self.move = move
        self.facing = owner.facing
        self.w, self.h = spec["w"], spec["h"]
        self.x = owner.x + spec["x"] * owner.facing
        self.y = owner.y + spec["y"]
        self.vx = spec["speed"] * owner.facing
        self.ttl = spec["ttl"]
        self.freeze = spec.get("freeze", False)
        self.alive = True
        self.age = 0

    def update(self):
        self.x += self.vx
        self.age += 1
        if self.age >= self.ttl or self.x < -self.w or self.x > W + self.w:
            self.alive = False

    def box(self):
        return (self.x - self.w / 2.0, self.y, self.x + self.w / 2.0, self.y + self.h)

    def snapshot(self):
        return {"x": self.x, "y": self.y, "w": self.w, "h": self.h, "side": self.side,
                "freeze": self.freeze, "age": self.age, "facing": self.facing,
                "move": self.move.name}
