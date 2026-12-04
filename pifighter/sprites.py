"""스프라이트 불러오기 + 동작별 프레임 고르기 (WBS 5.1, 5.2)

assets/sprites.json 과 시트 PNG 를 시작할 때 한 번만 읽어, 프레임을 잘라 두고 좌우 반전본까지
미리 만들어 둔다 (매 프레임 자르거나 뒤집지 않음). 그림은 tools/make_sprites.py 가 만든다.
"""
import json
import os

from PIL import Image

from .fighter import ACTIVE, ATTACK, CROUCH, DOWN, GUARD, HIT, IDLE, JUMP, RECOVERY, STARTUP, WALK

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")

# 기술 이름 -> 애니메이션 (없으면 이름에 punch/kick 이 들어 있는지로 고름)
MOVE_ANIM = {
    "punch": "punch", "kick": "kick", "crouch_punch": "crouch_punch", "crouch_kick": "crouch_kick",
    "overclock_upper": "upper", "solder_wave": "shoot", "breakpoint": "shoot",
    "stack_overflow": "dash", "full_reflow": "super", "kernel_panic": "super",
    "time_out": "super", "f_bomb": "shoot",
}
PHASE_INDEX = {STARTUP: 0, ACTIVE: 1, RECOVERY: 2}


class CharacterSprites:
    def __init__(self, meta, sheet, recolor=False):
        fw, fh = meta["frame_w"], meta["frame_h"]
        self.size = (fw, fh)
        self.anchor = tuple(meta["anchor"])
        self.anims = meta["anims"]
        self.right, self.left = {}, {}
        self._cache = {}
        if recolor:                                     # 미러전 2P 색 : 빨강·파랑 채널 바꾸기
            r, g, b, a = sheet.split()
            sheet = Image.merge("RGBA", (b, g, r, a))
        for name, (x, y) in meta["frames"].items():
            img = sheet.crop((x, y, x + fw, y + fh))
            self.right[name] = img
            self.left[name] = img.transpose(Image.FLIP_LEFT_RIGHT)   # 미리 반전

    def frame_name(self, s, tick):
        st = s["state"]
        if st == ATTACK and s["move"]:
            anim = self.anims.get(MOVE_ANIM.get(s["move"])) or self.anims[
                "kick" if "kick" in s["move"] else "punch"]
            return anim[min(PHASE_INDEX.get(s["phase"], 0), len(anim) - 1)]
        if st == WALK:
            walk = self.anims["walk"]
            i = (s["t"] // 6) % len(walk)
            if s.get("vx", 0) * s["facing"] < 0:        # 뒤로 걷기는 거꾸로
                i = len(walk) - 1 - i
            return walk[i]
        if st == JUMP:
            return self.anims["jump"][0]
        if st == CROUCH:
            return self.anims["crouch"][0]
        if st == GUARD:
            return self.anims["crouch_guard" if s["crouching"] else "guard"][0]
        if st == HIT:
            return self.anims["hit"][(s["t"] // 4) % len(self.anims["hit"])]
        if st == DOWN:
            if s["y"] > 4:                               # 띄워져 날아가는 중
                return self.anims["hit"][-1]
            return "down"
        idle = self.anims["idle"]
        return idle[(tick // 10) % len(idle)]

    def _variant(self, kind, name, flip):
        """하얀 번쩍임 / 반투명 잔상 프레임 (처음 쓸 때 한 번 만들어 둠)."""
        key = (kind, name, flip)
        if key not in self._cache:
            src = (self.left if flip else self.right)[name]
            alpha = src.split()[3]
            if kind == "flash":
                v = Image.new("RGBA", src.size, (255, 255, 255, 255))
                v.putalpha(alpha)
            else:                                        # ghost : 파랗고 반투명
                v = Image.new("RGBA", src.size, (120, 170, 255, 255))
                v.putalpha(alpha.point(lambda a: a * 90 // 255))
            self._cache[key] = v
        return self._cache[key]

    def draw(self, img, s, ground, tick, ox=0, oy=0, flash=False, ghost_dx=None):
        name = self.frame_name(s, tick)
        flip = s["facing"] < 0
        frame = (self.left if flip else self.right)[name]
        ax = self.size[0] - 1 - self.anchor[0] if flip else self.anchor[0]
        x = int(round(s["x"])) - ax + ox
        y = int(round(ground - s["y"])) - self.anchor[1] + oy
        if ghost_dx:                                     # 돌진 잔상 (뒤쪽에 두 개)
            g = self._variant("ghost", name, flip)
            for k in (2, 1):
                gx = x - s["facing"] * ghost_dx * k
                img.paste(g, (gx, y), g)
        if flash:
            frame = self._variant("flash", name, flip)
        img.paste(frame, (x, y), frame)


class SpriteBank:
    def __init__(self, path=ASSETS):
        with open(os.path.join(path, "sprites.json")) as f:
            manifest = json.load(f)
        self.characters = {}
        self._meta = {}
        self._alt = {}
        for cid, meta in manifest["characters"].items():
            sheet = Image.open(os.path.join(path, meta["sheet"])).convert("RGBA")
            self.characters[cid] = CharacterSprites(meta, sheet)
            self._meta[cid] = (meta, sheet)
        self.background = Image.open(os.path.join(path, manifest["background"])).convert("RGB")
        # 아케이드 화면용 (WBS 5.3) : 로고, 초상화, 엔딩 그림
        self.logo = Image.open(os.path.join(path, manifest["logo"])).convert("RGBA") if "logo" in manifest else None
        self.portraits = {cid: Image.open(os.path.join(path, f)).convert("RGBA")
                          for cid, f in manifest.get("portraits", {}).items()}
        self.endings = {cid: Image.open(os.path.join(path, f)).convert("RGB")
                        for cid, f in manifest.get("endings", {}).items()}
        fx = Image.open(os.path.join(path, manifest["effects"])).convert("RGBA")
        self.fx = {}
        for name, (x, y, w, h) in manifest["effects_meta"]["frames"].items():
            img = fx.crop((x, y, x + w, y + h))
            self.fx[name] = (img, img.transpose(Image.FLIP_LEFT_RIGHT))

    def has(self, cid):
        return cid in self.characters

    def alt(self, cid):
        """같은 캐릭터 대결용 다른 색 (처음 쓸 때 한 번 만듦)."""
        if cid not in self._alt:
            meta, sheet = self._meta[cid]
            self._alt[cid] = CharacterSprites(meta, sheet, recolor=True)
        return self._alt[cid]

    def draw_fx(self, img, name, cx, cy, facing=1):
        right, left = self.fx[name]
        frame = left if facing < 0 else right
        img.paste(frame, (int(cx) - frame.width // 2, int(cy) - frame.height // 2), frame)
