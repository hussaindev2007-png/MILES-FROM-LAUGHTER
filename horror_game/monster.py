from panda3d.core import (
    CardMaker,
    ColorBlendAttrib,
    Filename,
    Mat3,
    PNMImage,
    PointLight,
    Quat,
    Texture,
    Vec3,
)
import math
import os
import random
import tempfile
from world import create_3d_box_node
import weapons

# ---- which monster lives on which floor ---------------------------------------------------------
# main.py sets these two from its MONSTER_MODEL / UPPER_MONSTER_MODEL: change them there.
GROUND_MONSTER_MODEL = "assets/ground_monster.glb"   # ground floor + cellar, the intro, the title screen
UPPER_MONSTER_MODEL = "assets/machine_monster.glb"   # first floor: Ultron (with skeleton + animations)
# Both models are also inside monster_pack.py (like your sounds in sound_pack.py), so they are always
# there, even when the .glb files are not in the assets folder.
MODEL_ALIASES = {"ultron": "machine_monster.glb"}    # "ultron_prime.glb" has no animations: this is the same
                                                     # model with a clean skeleton, walk, chase, aim and hammer blow
UPSTAIRS_WAKE = 4.0       # the first-floor monster wakes this many seconds after you come upstairs

# ---- the shotgun (the monster holding it stops, aims and fires; see Monster._shotgun) ----------
SHOTGUN_RANGE = 8.0       # it only shoots when you are this close (metres) with nothing in between
SHOTGUN_AIM_NEAR = 0.55   # seconds it aims before it fires when you are close...
SHOTGUN_AIM_FAR = 1.15    # ...and when you are at the edge of its range (time to duck out of sight!)
SHOTGUN_POINT_BLANK = 0.35  # when you run right into it
SHOTGUN_RELOAD = 1.8      # after a miss it pumps a new shell in, then it may aim again
SHOTGUN_HIT_SLACK = 1.8   # the gun follows you while it aims: running away does NOT dodge the shot (you are
                          # hit if you are still within range x this and in sight). Only cover or hiding saves you.
SHOTGUN_FLASH = 0.20      # how long the muzzle flash shows (seconds)

# ---- the hammer (the monster holding it catches you, then swings it at you ITSELF) -------------
HAMMER_REACH = 1.55       # it stops this far from your face and swings (the hammer must reach you)
HAMMER_DELAY = 0.20       # after it caught you: a moment to see its face...
HAMMER_WINDUP = 0.55      # ...then it lifts the hammer over its head...
HAMMER_STRIKE = 0.13      # ...and brings it down on you (main.py cuts to black just after the hit)

try:
    from direct.actor.Actor import Actor
except Exception:  # pragma: no cover
    Actor = None


# ---- glb fix --------------------------------------------------------------------------------
def _fix_gltf_strided_buffers():
    """Work around a panda3d-gltf bug (applied when the game starts; the plugin's files are not changed).

    Some glb files (e.g. verity_rigged_with_animation.glb) store their animation / skin data with a
    "byteStride". For such data the plugin takes every N-th byte instead of every element ->
    "BufferError: memoryview: underlying buffer is not C-contiguous" and the model does not load.
    Here only that kind of data is read element by element; everything else still uses the
    plugin's own code."""
    try:
        import struct
        import gltf._converter as conv
    except Exception:
        return  # panda3d-gltf is not installed: nothing to fix
    converter = getattr(conv, "Converter", None)
    needed = ("COMPONENT_FORMT_STR_MAP", "COMPONENT_NUM_MAP", "COMPONENT_SIZE_MAP")
    if converter is None or getattr(converter, "_strided_fix", False) or not all(hasattr(conv, n) for n in needed):
        return
    original = converter.get_buffer_from_accessor
    p3d = conv.p3d

    def get_buffer_from_accessor(self, gltf_data, accid, unpack=True):
        acc = gltf_data["accessors"][accid]
        view = gltf_data["bufferViews"][acc["bufferView"]] if "bufferView" in acc else None
        stride = view.get("byteStride", 0) if view is not None else 0
        if not stride:
            return original(self, gltf_data, accid, unpack)  # tightly packed data: the plugin's code is fine
        num = conv.COMPONENT_NUM_MAP[acc["type"]]
        fmt = "<" + conv.COMPONENT_FORMT_STR_MAP[acc["componentType"]] * num
        size = conv.COMPONENT_SIZE_MAP[acc["componentType"]] * num
        buff = memoryview(self.buffers[view["buffer"]])
        start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        data = b"".join(bytes(buff[start + i * stride:start + i * stride + size]) for i in range(acc["count"]))
        if not unpack:
            return data
        kind = acc["type"]
        if kind == "SCALAR":
            return [v[0] for v in struct.iter_unpack(fmt, data)]
        make = {"VEC2": p3d.LVector2, "VEC3": p3d.LVector3, "VEC4": p3d.LVector4}.get(kind)
        values = struct.iter_unpack(fmt, data)
        return [make(*v) for v in values] if make else list(values)

    converter.get_buffer_from_accessor = get_buffer_from_accessor
    converter._strided_fix = True


_fix_gltf_strided_buffers()


# ---- The monster's model -------------------------------------------------------------------
MODEL_FOLDER = "assets"
MODEL_EXTS = (".glb", ".gltf", ".bam", ".egg")
# Old model files: used only when there is no newer model (in this order)
OLD_MODEL_FILES = (
    "pennywise_clean.glb",
    "pennywise_fixed.glb",
    "pennywise_animated_low_poly.glb",
)


# Some models are built with their face pointing sideways or backwards. Part of the file name ->
# how far to turn it (degrees). Used when main.py's MONSTER_TURN is None (game + intro).
MODEL_TURNS = {
    "mimicer": -90.0,   # gmod_drgbase__pill_pack_uprooted_mimicer.glb: its face points along the model's +X
}


# Where the face is, as a share of the model's height (the camera looks there when you are
# caught). Most models: 0.86. The Mimicer's mouth is right at the top.
MODEL_FACE_HEIGHT = {
    "mimicer": 0.95,
}


def face_height_for(path):
    name = os.path.basename(path or "").lower()
    for key, frac in MODEL_FACE_HEIGHT.items():
        if key in name:
            return frac
    return 0.86


def model_turn_for(path):
    """How far to turn this model so its face looks at the player (from MODEL_TURNS)."""
    name = os.path.basename(path or "").lower()
    for key, turn in MODEL_TURNS.items():
        if key in name:
            return turn
    return 0.0


def prepare_monster_look(model):
    """Some glb models (e.g. from Tripo / Sketchfab) have a 'metal' (metallic) material. With the
    game's lighting such a material swallows the texture colours and the model looks grey / black,
    so the metallic part is removed to bring the real colours back."""
    if model is None:
        return
    try:
        materials = model.findAllMaterials()
    except Exception:
        return
    for mat in materials:
        try:
            if mat.hasMetallic() and mat.getMetallic() > 0.3:
                mat.setMetallic(0.0)
                mat.setRoughness(max(0.75, mat.getRoughness() if mat.hasRoughness() else 0.75))
        except Exception:
            pass


def _abs_if_exists(path):
    """Look for the path in the current folder or next to this file. Full path, or None."""
    if not path:
        return None
    if os.path.isabs(path):
        return path if os.path.exists(path) else None
    for base_dir in (os.getcwd(), os.path.dirname(os.path.abspath(__file__))):
        full = os.path.join(base_dir, path)
        if os.path.exists(full):
            return os.path.abspath(full)
    return None


def _model_folder():
    for base_dir in (os.getcwd(), os.path.dirname(os.path.abspath(__file__))):
        folder = os.path.join(base_dir, MODEL_FOLDER)
        if os.path.isdir(folder):
            return folder
    return None


_unpacked = {}   # model file name -> full path (written once per start)


def _from_pack(name):
    """A model out of monster_pack.py, written to assets/monster_pack/ (or a temp folder). Full path, or
    None when monster_pack.py is not there or does not hold this model."""
    if name in _unpacked:
        return _unpacked[name]
    path = None
    try:
        import base64
        import monster_pack
        data = base64.b64decode(monster_pack.MODELS[name]) if name in monster_pack.MODELS else None
    except Exception as exc:
        print(f"[Monster] monster_pack.py can't be used ({exc!r}): put it next to monster.py.")
        data = None
    if data is not None:
        here = os.path.dirname(os.path.abspath(__file__))
        for folder in (os.path.join(here, MODEL_FOLDER, "monster_pack"),
                       os.path.join(tempfile.gettempdir(), "miles_from_laughter_monsters")):
            try:
                os.makedirs(folder, exist_ok=True)
                full = os.path.join(folder, name)
                if not os.path.exists(full) or os.path.getsize(full) != len(data):
                    with open(full, "wb") as f:
                        f.write(data)
                path = full
                break
            except OSError as exc:
                print(f"[Monster] could not write {folder}: {exc}")
    _unpacked[name] = path
    return path


def _look_for(*parts):
    """A model file whose name contains one of these parts ("machine_monster (1).glb", "ultron_prime.glb")
    in the assets folder or next to this file."""
    here = os.path.dirname(os.path.abspath(__file__))
    for part in parts:
        for folder in (_model_folder(), here, os.getcwd()):
            if folder is None or not os.path.isdir(folder):
                continue
            for name in sorted(os.listdir(folder)):
                if part in name.lower() and name.lower().endswith(MODEL_EXTS):
                    return os.path.abspath(os.path.join(folder, name))
    return None


def rigged_model_for(level=0):
    """The model chosen at the top of this file for a floor (0 = ground, 1 = first floor), full path:
    from monster_pack.py, else from the assets folder. None when it is switched off or nowhere."""
    wanted = UPPER_MONSTER_MODEL if level else GROUND_MONSTER_MODEL
    if not wanted:
        return None
    name = os.path.basename(wanted)
    name = next((real for part, real in MODEL_ALIASES.items() if part in name.lower()), name)
    found = _from_pack(name) or _abs_if_exists(os.path.join(MODEL_FOLDER, name)) or _abs_if_exists(wanted)
    if found is None:
        found = _look_for(os.path.splitext(name)[0], *(p for p, real in MODEL_ALIASES.items() if real == name))
    if found is None:
        print(f"[Monster] '{wanted}' not found and no monster_pack.py. Using the old monster instead.")
    return found


def find_monster_model(preferred=None):
    """Choose the monster's model (used by main.py and intro_movie.py):
    0) GROUND_MONSTER_MODEL at the top of this file (if the file exists)
    1) preferred: main.py's MONSTER_MODEL (if the file exists)
    2) the NEWEST model in the assets folder that is not one of the old files in OLD_MODEL_FILES
    3) the old model files
    Nothing found -> None (the monster is built from simple boxes)."""
    own = rigged_model_for(0)
    if own:
        return own
    if preferred:
        found = _abs_if_exists(preferred)
        if found:
            return found
        print(f"[Monster] MONSTER_MODEL '{preferred}' not found, looking in the assets folder instead.")
    folder = _model_folder()
    if folder is None:
        return None
    old = {n.lower() for n in OLD_MODEL_FILES}
    new_models = []
    for name in os.listdir(folder):
        full = os.path.join(folder, name)
        if os.path.isfile(full) and name.lower().endswith(MODEL_EXTS) and name.lower() not in old:
            new_models.append((os.path.getmtime(full), full))
    if new_models:
        new_models.sort(reverse=True)  # newest first
        return new_models[0][1]
    for name in OLD_MODEL_FILES:
        full = os.path.join(folder, name)
        if os.path.exists(full):
            return full
    return None


def find_old_model(exclude=None):
    """Backup: one of the old model files (used if the chosen model cannot be loaded)."""
    folder = _model_folder()
    if folder is None:
        return None
    for name in OLD_MODEL_FILES:
        full = os.path.join(folder, name)
        if os.path.exists(full) and (exclude is None or os.path.abspath(full) != os.path.abspath(exclude)):
            return full
    return None


# ---- monsters with a skeleton and their own animations -----------------------------------------
# Both files have the same set of animations, one per weapon ("_Hammer" / "_Gun"):
#   Idle, Walk, Chase, Spot (it has just seen you), Attack_Hammer (frames 0-19 lift, 19-29 strike),
#   Aim_Gun (frame f = the barrels point 10 - 2f degrees up).
# The bones weapon_hand / weapon_tip / weapon_side say where the weapon is and which way it points.
RIG_INFO = {
    # part of the file name: bone of the head, how far above it the face is and how high the gun is when
    # it aims (metres in the model), walking / running speed the animation was made for (None = it floats),
    # fire = colour of the flames on its head, aura = colour of the light that comes out of its body
    "ground_monster": dict(head="Head_01", face_up=0.08, gun_z=2.07, walk=None, chase=None),
    "rider_monster": dict(head="Head", face_up=0.05, gun_z=1.40, walk=2.02, chase=4.20, fire=(0.16, 0.45, 1.0)),
    "machine_monster": dict(head="Head", face_up=0.04, gun_z=1.40, walk=2.00, chase=4.20, aura=(1.0, 0.10, 0.06)),
}
RIG_FADE = 0.18   # seconds to blend from one animation into the next


def _soft_texture(name, flame):
    """Small soft light spot (flame=False) or a flame tongue (True), white + brightness, made once."""
    cache = _soft_texture.__dict__.setdefault("cache", {})
    if name not in cache:
        w, h = (48, 96) if flame else (64, 64)
        img = PNMImage(w, h, 3)
        for y in range(h):
            for x in range(w):
                u = (x + 0.5) / w * 2.0 - 1.0
                v = 1.0 - (y + 0.5) / h                      # 0 at the bottom, 1 at the top
                if flame:
                    half = 0.72 * (v / 0.28) ** 0.5 if v < 0.28 else 0.72 * (1.0 - (v - 0.28) / 0.72) ** 1.25
                    sway = 0.16 * math.sin(v * 5.0) * v
                    d = abs(u - sway) / max(half, 1e-3)
                    a = max(0.0, 1.0 - d * d) * min(1.0, v / 0.10) * (1.0 - v * v * 0.6) if half > 0.01 else 0.0
                else:
                    r = min(1.0, math.hypot(u, v * 2.0 - 1.0))
                    a = (1.0 - r) ** 2
                img.setXel(x, y, a, a, a)
        tex = Texture(name)
        tex.load(img)
        tex.setWrapU(Texture.WMClamp)
        tex.setWrapV(Texture.WMClamp)
        cache[name] = tex
    return cache[name]


def _glowing(np, sort=10):
    """Drawn as pure light: added to the picture, not darkened by the dark house."""
    np.setLightOff(1)
    np.setFogOff(1)
    np.setShaderOff(1)     # plain drawing, the same on every graphics card
    np.setDepthWrite(False)
    np.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd))
    np.setBin("fixed", sort)


class RiggedBody:
    """A monster model with a skeleton: plays and blends its animations, holds the weapon in its
    hand and (the rider) burns. Used by Monster below and by intro_movie.py."""

    def __init__(self, actor, path, node):
        """actor: already scaled and placed under node (the monster's own node, its front is -Y)."""
        self.actor = actor
        self.node = node
        name = os.path.basename(path or "").lower()
        self.info = next((v for k, v in RIG_INFO.items() if k in name), RIG_INFO["ground_monster"])
        self.scale = actor.getScale(node).x
        self.hand = actor.exposeJoint(None, "modelRoot", "weapon_hand")
        self.tip = actor.exposeJoint(None, "modelRoot", "weapon_tip")
        self.side = actor.exposeJoint(None, "modelRoot", "weapon_side")
        self.head = actor.exposeJoint(None, "modelRoot", self.info["head"])
        self.weights = {}
        self.current = None
        self._held = None
        self._held_scale = 1.0
        self._held_roll = False
        self._flames = []
        self._fire_root = None
        self._t = random.uniform(0.0, 10.0)
        self.power = 1.0          # how strong its own light is (Ultron after his return: more)
        self.blend = False
        try:
            actor.setBlend(animBlend=True, frameBlend=True)
            self.blend = True
        except Exception:
            pass
        for tex in actor.findAllTextures():
            if tex.getFormat() == Texture.F_srgb:   # same brightness as the house's own textures
                tex.setFormat(Texture.F_rgb)
            tex.setAnisotropicDegree(8)
        self._glows = []
        for glow in actor.findAllMatches("**/*glow*"):
            _glowing(glow, 5)
            glow.setDepthOffset(1)
            self._glows.append((glow, 0.75 if "eyes" in glow.getName() else 0.45))
        if self.info.get("fire") or self.info.get("aura"):
            self._light_fire(self.info.get("fire") or self.info["aura"], flames=bool(self.info.get("fire")))

    @staticmethod
    def fits(actor):
        try:
            names = set(actor.getAnimNames())
        except Exception:
            return False
        return {"Idle_Hammer", "Walk_Hammer", "Attack_Hammer", "Aim_Gun"} <= names

    # ---- animations
    def play(self, clip, rate=1.0):
        """Keep this animation running (blends over from the last one)."""
        if clip != self.current:
            self._switch(clip)
            self.actor.loop(clip)
        self.actor.setPlayRate(rate, clip)

    def pose(self, clip, frame):
        """Hold one moment of an animation (the swing and the aiming are driven from outside)."""
        if clip != self.current:
            self._switch(clip)
        last = self.actor.getNumFrames(clip) - 1
        frame = max(0.0, min(float(last), frame))
        self.actor.pose(clip, frame if self.blend else int(round(frame)))

    def _switch(self, clip):
        if not self.blend:
            self.actor.stop()
        self.current = clip
        self.weights.setdefault(clip, 0.0 if self.weights else 1.0)
        if self.blend:
            self.actor.setControlEffect(clip, self.weights[clip])

    def update(self, dt):
        if self.blend and len(self.weights) > 1:
            step = dt / RIG_FADE
            for clip, w in list(self.weights.items()):
                w = min(1.0, w + step) if clip == self.current else w - step
                if w <= 0.0:
                    del self.weights[clip]
                    self.actor.setControlEffect(clip, 0.0)
                    self.actor.stop(clip)
                    continue
                self.weights[clip] = w
                self.actor.setControlEffect(clip, w)
        self.actor.update()      # the bones are where they belong now (the weapon follows the hand)
        self._place_weapon()
        self._burn(dt)

    # ---- the weapon in its fist
    def hold(self, weapon_np):
        """Put the weapon (weapons.attach made it) into the hand. Safe to call every frame."""
        if weapon_np is None or weapon_np.isEmpty():
            self._held = None
            return
        if self._held is not None and not self._held.isEmpty() and self._held == weapon_np \
                and weapon_np.getParent() == self.hand:
            return
        self._held_scale = weapon_np.getScale(self.node).x / max(1e-6, self.scale)
        self._held_roll = False
        bounds = weapon_np.getTightBounds(weapon_np)
        if bounds and bounds[0] is not None:   # a hammer head that lies across: turn it into the swing
            size = bounds[1] - bounds[0]
            # (only a hammer: the gun is wide too, but it is held the right way up)
            self._held_roll = size.x > size.z * 1.3 and weapon_np.find("**/weapon_shotgun").isEmpty()
        weapon_np.reparentTo(self.hand)
        self._held = weapon_np
        self._place_weapon()

    def _place_weapon(self, kick=0.0):
        np = self._held
        if np is None or np.isEmpty():
            return
        y = Vec3(self.tip.getPos(self.hand))
        z = -Vec3(self.side.getPos(self.hand))
        if y.length() < 1e-6:
            return
        y.normalize()
        x = y.cross(z)
        if x.length() < 1e-6:
            return
        x.normalize()
        z = x.cross(y)
        if self._held_roll:
            x, z = -z, x
        q = Quat()
        q.setFromMatrix(Mat3(x.x, x.y, x.z, y.x, y.y, y.z, z.x, z.y, z.z))
        np.setPosQuatScale(y * (-kick / max(1e-6, self.scale)), q, self._held_scale)

    def kick(self, amount):
        """The shotgun jumps back in its hands after a shot (metres)."""
        self._place_weapon(amount)

    # ---- where things are
    def face_pos(self, render):
        p = self.head.getPos(render)
        return Vec3(p.x, p.y, p.z + self.info["face_up"] * self.scale)

    def dim(self, k):
        """How much of its own light is left: 1 = all, 0 = dead."""
        for glow, base in self._glows:
            v = (base + 0.35) * k
            glow.setColorScale(v, v, v, 1)
        if self._fire_root is not None:
            r, g, b = self._fire_color
            self._halo.setColorScale(r * 0.3 * k, g * 0.3 * k, b * 0.3 * k, 1)
            self._fire_light.setColor((r * 1.6 * k, g * 1.6 * k, b * 1.6 * k, 1))

    # ---- its own light: a halo and a light on its own body (the machine: red, pulsing like a heart);
    # the rider also burns: flames that rise from the skull
    def _light_fire(self, color, flames=True):
        root = self.node.attachNewNode("monster_fire")
        self._fire_root = root
        self._fire_color = color
        cm = CardMaker("flame")
        cm.setFrame(-0.5, 0.5, 0.0, 1.0)
        for k in range(14 if flames else 0):
            card = root.attachNewNode(cm.generate())
            card.setTexture(_soft_texture("monster_flame", True))
            card.setBillboardAxis()
            _glowing(card, 12)
            self._flames.append([card, k / 14.0, 0.0, 0.0, None])
        cm = CardMaker("halo")
        cm.setFrame(-0.5, 0.5, -0.5, 0.5)
        halo = root.attachNewNode(cm.generate())
        halo.setTexture(_soft_texture("monster_halo", False))
        halo.setBillboardPointEye()
        halo.setScale(2.3 if flames else 1.7)
        _glowing(halo, 11)
        self._halo = halo
        light = PointLight("monster_fire_light")
        light.setColor((color[0] * 1.6, color[1] * 1.6, color[2] * 1.6, 1))
        light.setAttenuation((1.0, 0.5, 0.9))
        self._fire_light = light
        lnp = root.attachNewNode(light)
        lnp.setPos(0, -0.25, 0.25) if flames else lnp.setPos(0, -0.75, -0.55)
        self.actor.setLight(lnp)      # only on itself: costs almost nothing
        self._burn(0.0)

    def _burn(self, dt):
        if self._fire_root is None:
            return
        self._t += dt
        t = self._t
        self._fire_root.setPos(self.head.getPos(self.node))
        r, g, b = self._fire_color
        if self._flames:
            flick = 0.82 + 0.18 * math.sin(t * 17.0) * math.sin(t * 7.3 + 1.0)
        else:                                    # two quick beats, then a pause
            beat = t % 1.5
            flick = 0.45 + 0.35 * math.exp(-beat * 7.0) + (0.28 * math.exp(-(beat - 0.28) * 7.0) if beat > 0.28 else 0.0)
            for glow, base in self._glows:
                glow.setColorScale(base + flick * 0.75, base + flick * 0.75, base + flick * 0.75, 1)
        for fl in self._flames:
            card, phase, ox, oy, turn = fl
            p = t * 1.5 + phase
            k = p - math.floor(p)
            if int(p) != turn:            # a new flame, somewhere else on the skull
                fl[2], fl[3], fl[4] = ox, oy, _ = random.uniform(-1, 1), random.uniform(-1, 1), int(p)
            s = self.scale / 1.436
            card.setPos(ox * 0.13 * s + 0.05 * math.sin(t * 9.0 + phase * 20.0) * k, 0.10 * s + oy * 0.09 * s,
                        (-0.04 + 0.36 * k) * s)
            card.setScale((0.36 - 0.20 * k) * s, 1.0, (0.44 + 0.22 * k) * s)
            a = min(1.0, k / 0.15) * (1.0 - k) ** 1.3 * 0.70
            card.setColorScale(r * a * (1.6 - k), g * a * (1.5 - 0.5 * k), b * a, 1)
        flick *= self.power
        self._halo.setColorScale(r * 0.30 * flick, g * 0.30 * flick, b * 0.34 * flick, 1)
        self._fire_light.setColor((r * 1.6 * flick, g * 1.6 * flick, b * 1.6 * flick, 1))


class Monster:
    def __init__(
        self,
        base,
        # None = pick the newest model in the assets folder (find_monster_model).
        # If it cannot be loaded an old model file is used (fallback), then simple boxes.
        model_path=None,
        fallback_model_path=None,
        model_scale=1.0,         # only used when auto_fit is off
        model_yaw=0.0,           # extra turn (plus the 180 in _build_character)
        target_height=2.7,       # monster height in metres (2.0 small, 3.5 very big)
        auto_fit=True,           # True: scale the model to target_height
        anim_name=None,          # name of the dance animation inside the glb (None = auto)
        use_embedded_anim=True,  # True: play the glb's own animations (if it has any)
        intro_dance_time=3.5,    # dances this long when it first sees you, then chases (0 = off)
        debug_dance=False,       # True: stands still and dances forever (for testing)
        dance_while_moving=False,  # True: jerky dance while walking too
        world=None,              # the World: random start room, walks through doors
        start_delay=60.0,        # waits this many seconds at the start (Dormant)
        level=0,                 # 0 = ground floor + cellar, 1 = first floor (never leaves it)
        procedural=None,         # "mannequin": body built in code (used when there is no model file)
        name="the monster",
    ):
        self.base = base
        self.level = level
        self.rig = None            # RiggedBody when the model has its own skeleton + animations
        self._rig_aim = None       # elevation (degrees) its shotgun points at while it aims
        own = rigged_model_for(level)      # GROUND_MONSTER_MODEL / UPPER_MONSTER_MODEL
        self._procedural_backup = procedural   # the Mannequin, if the first floor's model will not load
        if own is not None:
            model_path = own
            if procedural is not None:
                procedural = None
                fallback_model_path = own      # no old model upstairs: the Mannequin is the backup
        self.procedural = procedural
        self.name = name
        if procedural is None:
            if model_path is None:
                model_path = find_monster_model()
            if fallback_model_path is None:
                fallback_model_path = find_old_model(exclude=model_path)
        self.model_path = model_path
        self.fallback_model_path = fallback_model_path
        self.model_scale = model_scale
        self.model_yaw = model_yaw
        self.target_height = target_height
        self.auto_fit = auto_fit
        self.anim_name = anim_name
        self.use_embedded_anim = use_embedded_anim
        self.intro_dance_time = intro_dance_time
        self.debug_dance = debug_dance
        self.dance_while_moving = dance_while_moving
        self._walk_anim = None
        self.world = world
        self.start_delay = start_delay

        self.pos = Vec3(0, 12, 0.0)
        self.state = "Patrol"
        self.patrol_points = [
            Vec3(0, 8, 0.0),
            Vec3(-14, 8, 0.0),
            Vec3(14, 8, 0.0),
            Vec3(0, -10, 0.0),
            Vec3(0, 24, 0.0),
        ]
        self.patrol_idx = 0
        self.investigate_pos = None
        self.search_timer = 0.0
        self.caught = False
        self._anim_time = 0.0
        self._using_external_model = False
        self._anims = None
        self._current_anim = None
        self._dance_anim = None
        self._intro_timer = 0.0
        self._intro_cd = 0.0

        # Slower than before (was 3.2 / 4.6 / 6.2). The player's speed is unchanged.
        self.patrol_speed = 2.2
        self.suspicious_speed = 3.1
        self.chase_speed = 4.3
        # Safety: never faster than 85% of the player's fastest measured speed
        self.max_speed_vs_player = 0.85
        self._player_top_speed = 0.0
        self._last_player_pos = None

        # A bit further away, so a big model does not go into the camera
        self.catch_distance = 2.0
        # When it catches you it lunges and stops this far from your face
        self.face_distance = 1.15
        self.lunge_speed = 9.0
        self.collision_radius = 0.6

        self.node = None
        self.mesh_np = None
        # the weapon (main.py deals "hammer" / "shotgun" every new day: weapons.attach)
        self.weapon = None
        self.weapon_np = None
        self.weapon_model = None
        self._weapon_rest = None
        self._aim_pitch = None
        self.kill_by = None        # how it killed you: "hammer", "shotgun" or None (bare hands)
        self.sound_events = []     # (sound, position, volume) for main.py to play
        self.aim_t = 0.0
        self.aim_cd = 0.0
        self.shot = None           # "hit" / "miss" right after it fired (main.py reads and clears it)
        self._flash_t = 0.0
        self._pump_t = 0.0
        self._recoil = 0.0         # the shotgun's kick after a shot (1 -> 0)
        # the hammer kill: the monster swings its own hammer (main.py reads these to play the sounds)
        self.swing_t = 0.0         # seconds since it caught you
        self.swing_started = False  # the swing is nearly at its peak (main plays the whoosh)
        self.swing_hit = False     # the hammer has landed on you (main plays the smash + cuts to black)
        self._swing = None         # (windup, strike) 0..1, read by mannequin.animate
        self._swing_aim = -16.0    # elevation (degrees) from its shoulder to your face (mannequin)
        self._swing_rest = None    # the Mimicer's hammer at rest (position, head position)
        self.body_pivot = None
        self.head_node = None
        self.left_arm = None
        self.right_arm = None
        self.left_leg = None
        self.right_leg = None

        self.home_level = level    # its own floor: it starts here every day and never leaves it...
        self.may_leave_floor = False   # ...unless vecna.py allows it (VECNA_UPSTAIRS)
        self.hold_t = 0.0          # stands still for so many seconds (after a shadow step, during the curse)
        self.upgraded = False      # Ultron after his return
        self.aim_k = self.detect_k = 1.0   # how fast it aims / how far it sees (1 = normal)
        self.dead = False          # Ultron after the overload (lockdown.py): it never gets up again

        self._init_ai()
        self._build_character()

    # ------------------------------------------------------------------ spawn / AI state
    def _init_ai(self):
        """Every new day: random room, waits at the start (Dormant), new patrol."""
        if self.world is not None and hasattr(self.world, "pick_monster_spawn"):
            try:
                self.spawn_room, self.pos = self.world.pick_monster_spawn(self.level)
            except TypeError:  # an older World without levels
                self.spawn_room, self.pos = self.world.pick_monster_spawn()
        else:
            self.spawn_room, self.pos = "Living Room", Vec3(0, 12, 0.0)
        print(f"[Monster] {self.name} starts in: {self.spawn_room}")
        self.state = "Dormant" if self.start_delay > 0 else "Patrol"
        self.dormant_timer = self.start_delay
        self._path = []
        self._path_goal = None
        self._path_timer = 0.0
        self.patrol_target = None
        self._patrol_room = self.spawn_room
        self._last_patrol_room = None
        self._since_basement = 0
        self._last_player_pos = None
        self._lunge_t = 0.0
        self.player_hidden_at = None   # the point in front of the hiding place (or None)
        self.hidden_seen = False       # saw you hide -> it drags you out
        self.pull_out = False          # True: it reached the hiding place -> main drags the player out

    def set_player_hidden(self, front_point, seen):
        """The player hid. seen=True: the monster saw it and comes straight to drag him out."""
        self.player_hidden_at = Vec3(front_point.x, front_point.y, 0.0)
        self.hidden_seen = bool(seen)
        self.pull_out = False
        self._path = []  # plan a fresh way (to the hiding place, or to search near it)

    def clear_player_hidden(self):
        self.player_hidden_at = None
        self.hidden_seen = False
        self.pull_out = False

    def wake(self):
        """Wake the monster up at once (e.g. when the player picks up the first item)."""
        if self.state == "Dormant":
            self.state = "Patrol"
            self.dormant_timer = 0.0

    # ------------------------------------------------------------------ loading
    def _resolve_model_file(self, rel_path):
        """Full path of the model file (current folder or next to this file), or None."""
        if not rel_path:
            return None
        path = rel_path
        if not os.path.isabs(path) and not os.path.exists(path):
            here = os.path.dirname(os.path.abspath(__file__))
            candidate = os.path.join(here, rel_path)
            if os.path.exists(candidate):
                path = candidate
        path = os.path.abspath(path)
        return path if os.path.exists(path) else None

    def _try_load_external_model(self):
        """First the chosen model, then the fallback (an old model file), then None (boxes)."""
        tried = []
        for rel in (self.model_path, self.fallback_model_path):
            abs_path = self._resolve_model_file(rel)
            if abs_path is None or abs_path in tried:
                continue
            tried.append(abs_path)
            if len(tried) > 1:
                print(f"[Monster] the model did not load, trying the old file: {abs_path}")
            loaded = self._load_model_file(abs_path)
            if loaded is not None:
                self._face_frac = face_height_for(abs_path)
                self._loaded_path = abs_path
                return loaded
        if not tried and self.procedural is None:
            print(f"[Monster] Model file not found: {self.model_path} (using fallback boxes)")
        return None

    def _load_model_file(self, abs_path):
        print(f"[Monster] loading model: {abs_path}")
        panda_path = Filename.fromOsSpecific(abs_path)

        # 1) First as an Actor, so the glb's own animations can be used
        if self.use_embedded_anim and Actor is not None:
            try:
                actor = Actor(panda_path)
                names = list(actor.getAnimNames())
                if names:
                    print(f"[Monster] Embedded animations found: {names}")
                    self._anims = actor
                    return actor
                print("[Monster] the glb has no animations, the code dance is used.")
                actor.cleanup()
                actor.removeNode()
            except Exception as exc:
                print(f"[Monster] Actor load failed ({exc}), trying it as a plain model.")

        # 2) Plain model
        try:
            loaded = self.base.loader.loadModel(panda_path)
            if loaded is None or loaded.isEmpty():
                print(
                    f"[Monster] Could not parse '{abs_path}' (isEmpty). "
                    "Ensure 'panda3d-gltf' is installed: pip install panda3d-gltf"
                )
                return None
            return loaded
        except BufferError:
            print(
                f"[Monster] BufferError in '{abs_path}' (non-contiguous glTF buffer). "
                "Skipping this model."
            )
            return None
        except Exception as exc:
            print(f"[Monster] Error loading '{abs_path}': {exc}")
            return None

    def _setup_model_animations(self, model_np):
        self._current_anim = None
        self._dance_anim = None
        self._walk_anim = None
        if self._anims is None:
            return model_np

        names = list(self._anims.getAnimNames())

        def find(*keys):
            for n in names:
                low = n.lower()
                if any(k in low for k in keys):
                    return n
            return None

        # Dance animation: anim_name, or one with "dance" in its name. None if there is none
        if self.anim_name and self.anim_name in names:
            self._dance_anim = self.anim_name
        else:
            self._dance_anim = find("dance")

        # Walking: a walk/run animation, else the first one
        self._walk_anim = find("walk", "run", "move") or names[0]

        print(f"[Monster] Walk anim: '{self._walk_anim}' | Dance anim: '{self._dance_anim}'")
        if self._dance_anim is None:
            print("[Monster] no dance animation: when it spots you the walk anim + the code jerk dance are used.")
        return model_np

    def _fit_model_height(self, model_np, target_height):
        """Measure the model's real height, scale it to target_height and put its feet on the
        floor (z = 0)."""
        # reset scale / Z first so the measurement is right
        model_np.setScale(1.0)
        model_np.setZ(0)

        bounds = model_np.getTightBounds()
        if not bounds:
            print("[Monster] no bounds found, using model_scale.")
            model_np.setScale(self.model_scale)
            return

        bmin, bmax = bounds
        height = bmax.z - bmin.z
        print(f"[Monster] Model bounds min={bmin} max={bmax} height={height:.3f}")

        if height > 1e-6:
            scale = target_height / height
            model_np.setScale(scale)
            model_np.setZ(-bmin.z * scale)
            print(f"[Monster] Auto scale = {scale:.4f} -> height {target_height}")
        else:
            model_np.setScale(self.model_scale)

    def _build_character(self):
        self._build_body()
        if getattr(self, "weapon", None):
            weapons.attach(self, self.weapon)   # a new day rebuilds the body: the weapon goes back in its hand
            if self.rig is not None:
                self._animate_rig(0.0, 0.0, False)

    def _build_body(self):
        if self._anims is not None and hasattr(self._anims, "cleanup"):
            try:
                self._anims.cleanup()
            except Exception:
                pass
            self._anims = None

        self.rig = None
        if self.node:
            self.node.removeNode()

        self.node = self.base.render.attachNewNode("monster_character")
        self.node.setPos(self.pos)

        loaded = self._try_load_external_model()
        if loaded is not None:
            prepare_monster_look(loaded)  # metallic material -> real colours
            self._using_external_model = True
            self.mesh_np = self.node.attachNewNode("external_mesh")
            rigged = self._anims is not None and RiggedBody.fits(self._anims)
            renderable = loaded if rigged else self._setup_model_animations(loaded)
            renderable.reparentTo(self.mesh_np)
            if rigged:
                self._fit_model_height(renderable, self.target_height)   # (these models face the front already)
                self.rig = RiggedBody(renderable, self._loaded_path, self.node)
                if self._procedural_backup == "mannequin":
                    self._mannequin_joints()
                self._animate_rig(0.0, 0.0, False)
                return
            # turn 180 (+ model_yaw) so the face looks at the player
            renderable.setH(self.model_yaw + 180.0)
            if self.auto_fit:
                self._fit_model_height(renderable, self.target_height)
            else:
                renderable.setScale(self.model_scale)
            return

        self._using_external_model = False
        self.mesh_np = None
        self.procedural = self._procedural_backup
        if self.procedural == "mannequin":
            import mannequin
            mannequin.build(self)
            return
        self.body_pivot = self.node.attachNewNode("body_pivot")
        self.body_pivot.setPos(0, 0, 1.05)

        torso = create_3d_box_node("torso", self.body_pivot, color=(0.16, 0.05, 0.06, 1))
        torso.setScale(0.68, 0.36, 1.05)
        torso.setPos(0, 0, 0.25)

        self.head_node = create_3d_box_node("head", self.body_pivot, color=(0.24, 0.07, 0.08, 1))
        self.head_node.setScale(0.46, 0.44, 0.48)
        self.head_node.setPos(0, 0, 1.02)

        eyes = create_3d_box_node("eyes", self.head_node, color=(0.95, 0.12, 0.12, 1))
        eyes.setScale(0.72, 0.20, 0.22)
        eyes.setPos(0, -0.45, 0.08)

        self.left_arm = self.body_pivot.attachNewNode("left_arm_pivot")
        self.left_arm.setPos(-0.46, 0, 0.62)
        l_arm_mesh = create_3d_box_node("l_arm", self.left_arm, color=(0.20, 0.06, 0.07, 1))
        l_arm_mesh.setScale(0.20, 0.20, 0.95)
        l_arm_mesh.setPos(0, 0, -0.42)

        self.right_arm = self.body_pivot.attachNewNode("right_arm_pivot")
        self.right_arm.setPos(0.46, 0, 0.62)
        r_arm_mesh = create_3d_box_node("r_arm", self.right_arm, color=(0.20, 0.06, 0.07, 1))
        r_arm_mesh.setScale(0.20, 0.20, 0.95)
        r_arm_mesh.setPos(0, 0, -0.42)

        self.left_leg = self.node.attachNewNode("left_leg_pivot")
        self.left_leg.setPos(-0.18, 0, 1.05)
        l_leg_mesh = create_3d_box_node("l_leg", self.left_leg, color=(0.12, 0.04, 0.05, 1))
        l_leg_mesh.setScale(0.22, 0.24, 1.05)
        l_leg_mesh.setPos(0, 0, -0.525)

        self.right_leg = self.node.attachNewNode("right_leg_pivot")
        self.right_leg.setPos(0.18, 0, 1.05)
        r_leg_mesh = create_3d_box_node("r_leg", self.right_leg, color=(0.12, 0.04, 0.05, 1))
        r_leg_mesh.setScale(0.22, 0.24, 1.05)
        r_leg_mesh.setPos(0, 0, -0.525)

    def reset(self, world=None):
        if world is not None:
            self.world = world
        self.dead = False
        self.level = self.home_level
        self.hold_t = 0.0
        self._init_ai()
        self.patrol_idx = 0
        self.investigate_pos = None
        self.search_timer = 0.0
        self.caught = False
        self._anim_time = 0.0
        self._intro_timer = 0.0
        self._intro_cd = 0.0
        self.kill_by = None
        self.shot = None
        self.aim_t = self.aim_cd = self._flash_t = self._pump_t = 0.0
        self._aim_pitch = None
        self._recoil = 0.0
        self.swing_t = 0.0
        self.swing_started = self.swing_hit = False
        self._swing = None
        self._swing_rest = None
        self._rig_aim = None
        self.sound_events = []
        clear = getattr(weapons, "clear_bullets", None)
        if clear is not None:
            clear(self)   # no red bullets left in the air on a new day
        self._build_character()
        if self.upgraded:
            self._upgraded_look()

    # ------------------------------------------------------------------ death (Ultron: its core is burnt out)
    def die(self):
        """It is finished: it never moves, sees, hears or shoots again (until a new game)."""
        self.dead = True
        self.state = "Dead"
        self.caught = False
        self.investigate_pos = None
        self._path = []
        self.sound_events.clear()
        self._gun_down()
        weapons.show_flash(self, False)
        clear = getattr(weapons, "clear_bullets", None)
        if clear is not None:
            clear(self)

    def power_down(self, off, fall):
        """The film of its death (lockdown.DeathFilm): off 0..1 = its lights go out, fall 0..1 = it falls
        on its face, stiff like a machine without power."""
        flick = 0.0 if off >= 1.0 else (1.0 - off) * (1.0 if random.random() > off * 0.8 else 0.1)
        if self.rig is not None:
            self.rig.dim(flick)
        k = fall * fall
        bounce = 3.0 * math.sin(math.pi * (fall - 0.88) / 0.12) if fall > 0.88 else 0.0
        self.node.setP(86.0 * k - bounce)
        self.node.setZ(self.pos.z + 0.20 * k)
        if off < 1.0:
            self.node.setR(random.uniform(-1.5, 1.5) * off)
        else:
            self.node.setR(0)

    # ------------------------------------------------------------------ Ultron comes back, stronger
    def power_up(self, on, rise):
        """The film of his return (tech_floor.RebirthFilm): on 0..1 = his lights, rise 0..1 = he stands up."""
        if self.rig is not None:
            self.rig.dim(on * (1.0 if on >= 1.0 or random.random() < 0.7 else 0.2) * 1.5)
        self.node.setP(86.0 * (1.0 - rise))
        self.node.setR(0)
        self.node.setZ(self.pos.z + 0.20 * (1.0 - rise))

    def upgrade(self):
        """Faster, sees farther, aims quicker, hardly wastes time looking at you."""
        self.upgraded = True
        self.patrol_speed, self.suspicious_speed, self.chase_speed = 2.9, 4.3, 5.2
        self.max_speed_vs_player = 0.90
        self.aim_k, self.detect_k = 0.72, 1.3
        self.intro_dance_time = 1.0
        self._upgraded_look()

    def downgrade(self):
        """A new game: the first Ultron again."""
        self.upgraded = False
        self.patrol_speed, self.suspicious_speed, self.chase_speed = 2.2, 3.1, 4.3
        self.max_speed_vs_player = 0.85
        self.aim_k = self.detect_k = 1.0
        self.intro_dance_time = 3.5

    def _upgraded_look(self):
        if self.rig is not None and self.rig._fire_root is not None:
            self.rig.power = 1.7
            self.rig._halo.setScale(2.6)

    def revive(self, wait=4.0):
        self.dead = False
        self.state = "Dormant"
        self.dormant_timer = wait
        self.start_delay = wait
        self.patrol_target = None
        self._intro_cd = 0.0
        self.node.setPosHpr(self.pos, Vec3(self.node.getH(), 0, 0))
        self.node.show()
        self.upgrade()

    def shift_to(self, pos, level, pause):
        """Vecna's shadow step: gone here, there now. False: that floor is not his, nothing happens."""
        if level != self.home_level and not self.may_leave_floor:
            return False
        self.pos = Vec3(pos)
        self.level = level
        self._path, self._path_goal = [], None
        self.patrol_target = None
        self._last_patrol_room = None
        self.hold_t = max(self.hold_t, pause)
        if self.state in ("Aim", "Spotted"):
            self.state = "Chase"
            self._gun_down()
        self.node.setPos(self.pos)
        return True

    def hear_noise(self, noise_pos):
        if noise_pos is None or self.caught or self.dead:
            return
        self.investigate_pos = Vec3(noise_pos.x, noise_pos.y, self.pos.z)
        if self.state not in ("Chase", "Spotted", "Lunge", "Caught"):
            self.state = "Suspicious"

    def _face_toward(self, target):
        dx = target.x - self.pos.x
        dy = target.y - self.pos.y
        if dx * dx + dy * dy > 1e-6:
            angle_deg = math.degrees(math.atan2(dx, -dy))
            self.node.setH(angle_deg)

    # ------------------------------------------------------------------ dance
    def _dance_pose(self, t, intensity):
        """Jerky stutter dance: stop-start motion, knee lifts, side kicks, twisting.
        The side changes on every beat."""
        tq = math.floor(t * 12.0) / 12.0          # 12 fps stutter (not smooth)
        beat_rate = 2.6 + 0.9 * intensity
        phase = tq * beat_rate
        beat = int(math.floor(phase))
        f = phase - math.floor(phase)

        side = -1.0 if (beat % 2 == 0) else 1.0   # left/right alternate
        snap = max(0.0, 1.0 - f * 2.2)            # sharp jerk at the start of the beat
        lift = (1.0 - f) ** 2                     # lift up, then drop
        return side, snap, lift

    def _jerk_mesh(self, intensity):
        """Jerk the whole model (stutter dance): hop up and lean forward."""
        if not self.mesh_np:
            return
        side, snap, lift = self._dance_pose(self._anim_time, intensity)
        I = intensity
        # no left/right swaying: only hopping up and down and a small forward lean
        self.mesh_np.setPos(0, -0.10 * I * snap, 0.30 * I * lift)
        self.mesh_np.setHpr(
            0,                                            # H: no twisting
            9.0 * I * snap,                               # P: lean forward
            0,                                            # R: no side sway
        )

    def _animate_character(self, dt, speed, intensity=None, dancing=None):
        moving = speed > 0.05
        self._anim_time += dt

        is_chase = self.state == "Chase"
        if intensity is None:
            intensity = 1.35 if is_chase else 0.9

        # when to dance: in the Spotted state (or test mode / dance_while_moving)
        if dancing is None:
            dancing = (self.state == "Spotted") or (self.dance_while_moving and moving)

        if self.rig is not None:
            self._animate_rig(dt, speed, dancing)
            return

        # --- the glb's own animations: walk while walking, dance while dancing ---
        if self._using_external_model and self._anims is not None and self._walk_anim:
            wanted = self._dance_anim if (dancing and self._dance_anim) else self._walk_anim
            if self._current_anim != wanted:
                try:
                    self._anims.stop()
                except Exception:
                    pass
                self._anims.loop(wanted)
                self._current_anim = wanted
            try:
                self._anims.setPlayRate(1.0 + 0.5 * (intensity - 0.9), wanted)
            except Exception:
                pass

            if self.mesh_np:
                if dancing and not self._dance_anim:
                    # no dance in the glb: the jerk dance on top of the walk animation
                    self._jerk_mesh(intensity)
                else:
                    self.mesh_np.setPos(0, 0, 0)
                    self.mesh_np.setHpr(0, 0, 0)
            return

        if self._using_external_model:
            # the model is one piece (no skeleton), so the whole body is jerked
            self._jerk_mesh(intensity)
            return

        if self.procedural == "mannequin":
            import mannequin
            mannequin.animate(self, dt, speed, intensity, dancing)
            return

        # --- fallback box rig: legs, arms and head all move ---
        if self.body_pivot is None:
            return
        side, snap, lift = self._dance_pose(self._anim_time, intensity)
        I = intensity

        self.body_pivot.setZ(1.02 + 0.22 * I * lift)
        self.body_pivot.setP(8.0 * I * snap)
        self.body_pivot.setR(0)

        kick = -62.0 * I * snap
        self.left_leg.setP(kick if side > 0 else 8.0)
        self.right_leg.setP(kick if side < 0 else 8.0)

        flail = side * 55.0 * I * snap
        self.left_arm.setP(-40.0 - flail)
        self.right_arm.setP(-40.0 + flail)

        self.head_node.setH(0)
        self.head_node.setR(0)
        self.head_node.setP(10.0 * I * snap)

    def _mannequin_joints(self):
        """Empty, invisible joints with the Mannequin's names: code written for the Mannequin (the
        endings, weapons.py) can still turn them without an error when another monster is upstairs."""
        def joint(parent, name, *pos):
            np = parent.attachNewNode(name)
            np.setPos(*pos)
            return np
        self.body_pivot = joint(self.node, "body_pivot", 0, 0, 1.30)
        self.head_node = joint(self.body_pivot, "head", 0, 0, 1.24)
        st = {"phase": 0.0, "twitch_t": 2.0, "tilt": 0.0, "tilt_goal": 0.0, "reach": 0.0}
        for side, k in (("left", -1), ("right", 1)):
            leg = joint(self.node, f"{side}_leg_pivot", 0.13 * k, 0, 1.30)
            arm = joint(self.body_pivot, f"{side}_arm_pivot", 0.27 * k, 0, 0.86)
            st[f"{side}_knee"] = joint(leg, f"{side}_knee", 0, 0, -0.64)
            st[f"{side}_elbow"] = joint(arm, f"{side}_elbow", 0, 0, -0.52)
            joint(st[f"{side}_elbow"], "hand", 0, 0, -0.50)
            setattr(self, f"{side}_leg", leg)
            setattr(self, f"{side}_arm", arm)
        self._mq = st

    def _animate_rig(self, dt, speed, dancing):
        """The monsters with a skeleton: pick the animation for what it is doing now."""
        rig = self.rig
        rig.hold(self.weapon_np if self.weapon else None)
        gun = self.weapon == "shotgun"
        kind = "Gun" if gun else "Hammer"
        info = rig.info
        if self._swing is not None and not gun:
            wind, strike = self._swing
            ease = wind * wind * (3.0 - 2.0 * wind)
            rig.pose("Attack_Hammer", 19.0 * ease if strike <= 0.0 else 19.0 + 10.0 * strike)
        elif gun and self._rig_aim is not None and self.state in ("Aim", "Caught"):
            rig.pose("Aim_Gun", (10.0 - self._rig_aim) * 0.5 - 5.0 * self._recoil)
        elif dancing:
            rig.play("Spot_" + kind)
        elif speed > 0.05:
            hunting = self.state in ("Chase", "Lunge")
            made_for = info["chase"] if hunting else info["walk"]
            if made_for:                                # feet on the floor: no sliding
                rate = max(0.45, min(1.7, speed / made_for))
            else:                                       # it floats
                rate = 0.75 + 0.14 * speed
            rig.play(("Chase_" if hunting else "Walk_") + kind, rate)
        else:
            rig.play("Idle_" + kind)
        rig.update(dt)
        if gun and self._recoil > 0.0:
            rig.kick(0.16 * self._recoil)

    def hold_weapon(self):
        """Call after weapons.attach: the weapon goes into the fist at once (not only when it moves)."""
        if self.rig is not None:
            self._animate_rig(0.0, 0.0, False)

    def title_pose(self):
        """For the title screen: it stands there with the hammer arm raised. Returns where the hammer is,
        (grip, head) in the monster's own frame, or None for a monster without a skeleton."""
        if self.rig is None:
            return None
        rig = self.rig
        rig.play("Chase_Hammer", 0.4)
        rig.update(10.0)                      # no blending: in the pose at once
        grip = rig.hand.getPos(self.node)
        along = rig.tip.getPos(self.node) - grip
        along.normalize()
        return tuple(grip), tuple(grip + along * 0.78)

    def glow_point(self):
        """Where main.py puts the faint light at its face: just in front of it."""
        p = self.face_point()
        if self.rig is None:
            return p
        return p + self.node.getQuat(self.base.render).xform(Vec3(0, -0.55, 0.0))

    # ---- the weapon: monsters with a skeleton move it with their own arms, the others use weapons.py
    def _weapon_aim(self, target):
        if self.rig is None:
            weapons.aim(self, target)
            return
        dz = target.z - (self.pos.z + self.rig.info["gun_z"] * self.rig.scale)
        flat = math.hypot(target.x - self.pos.x, target.y - self.pos.y)
        self._rig_aim = math.degrees(math.atan2(dz, max(0.4, flat)))

    def _gun_down(self):
        if self.rig is None:
            weapons.rest(self)
        self._rig_aim = None

    # ------------------------------------------------------------------ movement
    def _move_toward(self, target, speed, dt, world=None):
        flat_target = Vec3(target.x, target.y, self.pos.z)
        diff = flat_target - self.pos
        dist = diff.length()
        if dist > 0.15:
            self._face_toward(flat_target)
            direction = diff.normalized()
            if getattr(self, "_side_t", 0.0) > 0.0:
                # stuck behind a pillar / furniture: step sideways round it for a moment
                self._side_t -= dt
                direction = direction + Vec3(-direction.y, direction.x, 0.0) * (1.6 * self._side_dir)
                direction.normalize()
            before = Vec3(self.pos)
            self.pos += direction * speed * dt
            if world is not None:
                self._collide(world)
                moved = (self.pos - before).length()
                if moved < speed * dt * 0.3:
                    self._blocked_t = getattr(self, "_blocked_t", 0.0) + dt
                else:
                    self._blocked_t = max(0.0, getattr(self, "_blocked_t", 0.0) - dt * 2.0)
                if self._blocked_t > 0.35 and getattr(self, "_side_t", 0.0) <= 0.0:
                    self._side_t = 0.9
                    self._side_dir = random.choice((-1.0, 1.0))
                    self._blocked_t = 0.0
                if hasattr(world, "floor_height"):  # stairs / cellar: feet on the floor
                    self.pos.z = self._floor(world, self.pos.x, self.pos.y)
            self._animate_character(dt, speed)
        else:
            self._animate_character(dt, 0.0)
        self.node.setPos(self.pos)
        return dist

    def _collide(self, world):
        try:
            world.resolve_circle_collision(self.pos, radius=self.collision_radius, monster=True)
        except TypeError:  # an older World without levels
            world.resolve_circle_collision(self.pos, radius=self.collision_radius)

    def _floor(self, world, x, y):
        """Floor height on this monster's own level."""
        try:
            return world.floor_height(x, y, 4.2 if self.level else self.pos.z)
        except TypeError:
            return world.floor_height(x, y)

    def sees_level_of(self, player_pos, world=None):
        """True when the player is on this monster's floor (it can't see / reach other floors)."""
        world = world or self.world
        if world is None or not hasattr(world, "level_of"):
            return True
        if hasattr(world, "in_safe_zone") and world.in_safe_zone(player_pos):
            return False  # the roof and the lawn: they never come there
        return world.level_of(player_pos) == self.level

    # ------------------------------------------------------------------ door-aware walking
    def _capped(self, speed):
        """Never faster than the player: capped at 85% of the player's top speed."""
        if self._player_top_speed > 0.5:
            return min(speed, self._player_top_speed * self.max_speed_vs_player)
        return speed

    def _go_to(self, target, speed, dt, world=None):
        """Walk to the target through the doorways (opens closed doors itself).
        Returns the distance still left to the target."""
        goal = Vec3(target.x, target.y, self.pos.z)
        if world is None or not hasattr(world, "find_path"):
            return self._move_toward(target, speed, dt, world)

        self._path_timer -= dt
        crossing = bool(self._path) and self._path[0][1] == "far"  # inside a doorway: don't re-plan
        if not crossing and (
            not self._path
            or self._path_goal is None
            or (goal - self._path_goal).length() > 1.0
            or self._path_timer <= 0.0
        ):
            self._path = list(world.find_path(Vec3(self.pos.x, self.pos.y, self.pos.z), goal) or [])
            self._path_goal = goal
            self._path_timer = 0.7

        # no path found (empty list): don't crash, walk straight to the target
        if not self._path:
            self._move_toward(target, speed, dt, world)
            return (Vec3(goal.x, goal.y, self.pos.z) - self.pos).length()

        # drop the waypoints already reached
        while len(self._path) > 1:
            wp, kind, door = self._path[0]
            if (Vec3(wp.x, wp.y, self.pos.z) - self.pos).length() < 0.5:
                self._path.pop(0)
                continue
            break

        wp, kind, door = self._path[0]
        if kind == "near" and door is not None:
            d = world._find_door(door) if hasattr(world, "_find_door") else None
            if d is not None and not d["is_open"] and (Vec3(wp.x, wp.y, self.pos.z) - self.pos).length() < 1.6:
                world.open_door(door)  # creak... the monster opens the door

        self._move_toward(wp, speed, dt, world)
        return (Vec3(goal.x, goal.y, self.pos.z) - self.pos).length()

    def _pick_patrol_target(self, world=None):
        """Next room at random. After every 3 rooms it visits the Basement (near the gate)."""
        self.patrol_target = None
        if world is None or not hasattr(world, "room_point"):
            self.patrol_target = self.patrol_points[self.patrol_idx]
            self.patrol_idx = (self.patrol_idx + 1) % len(self.patrol_points)
            return
        current = world.get_current_section(self.pos)
        all_rooms = world.rooms_on_level(self.level) if hasattr(world, "rooms_on_level") else list(world.sections)
        if self._since_basement >= 3 and current != "Basement" and "Basement" in all_rooms:
            room = "Basement"
        else:
            rooms = [r for r in all_rooms if r not in (current, self._last_patrol_room)]
            if not rooms:  # nothing left after the filter: don't crash
                rooms = [r for r in all_rooms if r != current] or list(all_rooms)
            room = random.choice(rooms)
        self._since_basement = 0 if room == "Basement" else self._since_basement + 1
        self._last_patrol_room = current
        self._patrol_room = room
        self.patrol_target = world.room_point(room)

    # ------------------------------------------------------------------ jumpscare
    def face_point(self):
        """Where the monster's face is (the camera looks at it when you are caught)."""
        if self.rig is not None:
            return self.rig.face_pos(self.base.render)
        if self._using_external_model and self.auto_fit:
            frac = getattr(self, "_face_frac", 0.86)
            return Vec3(self.pos.x, self.pos.y, self.pos.z + self.target_height * frac)
        if self.procedural == "mannequin" and self.head_node is not None:
            return self.head_node.getPos(self.base.render)
        return Vec3(self.pos.x, self.pos.y, self.pos.z + 2.1)  # head of the box fallback

    def _lunge(self, dt, player_pos, world=None):
        """Catching: the monster rushes in and stops right in front of the player's face."""
        self._lunge_t += dt
        flat_p = Vec3(player_pos.x, player_pos.y, self.pos.z)
        away = self.pos - flat_p
        away.z = 0.0
        if away.length() < 1e-3:
            away = Vec3(0, 1, 0)
        away.normalize()
        stop = flat_p + away * (HAMMER_REACH if self.weapon == "hammer" else self.face_distance)
        diff = stop - self.pos
        diff.z = 0.0
        d = diff.length()
        step = self.lunge_speed * dt
        if d > step:
            self.pos += diff / d * step
        else:
            self.pos = Vec3(stop.x, stop.y, self.pos.z)
        if world is not None and hasattr(world, "floor_height"):
            self.pos.z = self._floor(world, self.pos.x, self.pos.y)
        self._face_toward(player_pos)
        self.node.setPos(self.pos)
        self._animate_character(dt, 0.0, intensity=1.9, dancing=True)
        if d <= step or self._lunge_t > 0.45:
            self.caught = True
            self.state = "Caught"
            self.kill_by = self.weapon

    def _hammer_attack(self, dt, player_pos):
        """The hammer kill. It has caught you (it stands HAMMER_REACH from your face): a beat, then it
        lifts its OWN hammer over its head and brings it down on you. main.py only plays the sounds
        (swing_started / swing_hit) and cuts to black a moment after the hit."""
        self.swing_t += dt
        t = self.swing_t - HAMMER_DELAY
        wind = max(0.0, min(1.0, t / HAMMER_WINDUP))
        strike = max(0.0, min(1.0, (t - HAMMER_WINDUP) / HAMMER_STRIKE))
        if t >= HAMMER_WINDUP * 0.7:
            self.swing_started = True
        if strike >= 1.0:
            self.swing_hit = True
        eye = Vec3(player_pos.x, player_pos.y, player_pos.z)
        if self.rig is not None:
            self._swing = (wind, strike)                        # its own arm does it (Attack_Hammer)
            self._animate_character(dt, 0.0, intensity=1.0, dancing=False)
            return
        weapons.prepare_swing(self, wind, strike, eye)          # arm pose for mannequin.animate
        self._animate_character(dt, 0.0, intensity=1.0, dancing=False)
        weapons.swing(self, wind, strike, eye)                  # the Mimicer's hammer (one stiff model)

    def _clear_shot(self, player_pos, world):
        if world is None or not hasattr(world, "clear_line"):
            return True
        return world.clear_line(self.pos, player_pos, self.level)

    def _shotgun(self, dt, player_pos, dist, world):
        """The shotgun: when it chases you and has a clear line within SHOTGUN_RANGE it stops, pumps
        the gun (you hear it), aims and fires. Out of sight or out of range when it fires = a miss
        (then it pumps a new shell in). Returns True when it took this frame."""
        target = Vec3(player_pos.x, player_pos.y, player_pos.z - 0.45)   # your chest
        if self.state == "Aim":
            if dist > SHOTGUN_RANGE * 1.8:   # you got right away (or up / down the stairs): it stops aiming
                self.state = "Search"
                self.search_timer = 4.0
                self.investigate_pos = Vec3(player_pos.x, player_pos.y, self.pos.z)
                self._gun_down()
                return False
            self._face_toward(player_pos)
            self._animate_character(dt, 0.0, intensity=0.5, dancing=False)
            self._weapon_aim(target)
            self.node.setPos(self.pos)
            self.aim_t -= dt
            if self.aim_t <= 0.0:
                hit = dist <= SHOTGUN_RANGE * SHOTGUN_HIT_SLACK and self._clear_shot(player_pos, world)
                self.sound_events.append(("gunshot", Vec3(self.pos.x, self.pos.y, self.pos.z + 1.5), 1.0))
                weapons.show_flash(self, True)
                self._flash_t = SHOTGUN_FLASH
                self._recoil = 1.0
                fire = getattr(weapons, "fire", None)
                if fire is not None:
                    fire(self, target, hit)   # red bullets out of the barrels (THE PAN FLUTE)
                self.shot = "hit" if hit else "miss"
                if hit:
                    self.caught = True
                    self.state = "Caught"
                    self.kill_by = "shotgun"
                else:
                    self.state = "Chase"
                    self.aim_cd = SHOTGUN_RELOAD
                    self._pump_t = 0.55       # a new shell, a moment after the bang
                    self._gun_down()
            return True
        if self.aim_cd > 0.0 or dist > SHOTGUN_RANGE:
            return False
        close = dist < self.catch_distance
        if self.state != "Chase" and not (close and self.state not in ("Dormant",)):
            return False
        if world is not None and hasattr(world, "in_safe_zone") and world.in_safe_zone(player_pos):
            return False
        if not self._clear_shot(player_pos, world):
            return False
        self.state = "Aim"
        if close:
            self.aim_t = SHOTGUN_POINT_BLANK
        else:
            self.aim_t = SHOTGUN_AIM_NEAR + (SHOTGUN_AIM_FAR - SHOTGUN_AIM_NEAR) * min(1.0, dist / SHOTGUN_RANGE)
        self.aim_t *= self.aim_k
        self.sound_events.append(("shotgun_pump", Vec3(self.pos.x, self.pos.y, self.pos.z + 1.2), 1.0))
        self._face_toward(player_pos)
        if self.rig is not None:
            self._weapon_aim(target)
        return True

    def _weapon_timers(self, dt):
        self.aim_cd = max(0.0, self.aim_cd - dt)
        bullets = getattr(weapons, "update_bullets", None)
        if bullets is not None:
            bullets(self, dt)   # the red bullets in the air
        if self._recoil > 0.0:
            self._recoil = max(0.0, self._recoil - dt * 4.5)
            if self.rig is None:
                weapons.recoil(self, self._recoil)   # the gun kicks back and the barrels climb
        if self._flash_t > 0.0:
            self._flash_t -= dt
            if self._flash_t <= 0.0:
                weapons.show_flash(self, False)
        if self._pump_t > 0.0:
            self._pump_t -= dt
            if self._pump_t <= 0.0:
                self.sound_events.append(("shotgun_pump", Vec3(self.pos.x, self.pos.y, self.pos.z + 1.2), 0.9))

    def update(self, dt, player_pos, flashlight_on, world=None):
        if self.dead:
            return
        if world is None:
            world = self.world
        self._weapon_timers(dt)
        if self.hold_t > 0.0 and not self.caught and self.state != "Lunge":
            self.hold_t -= dt
            if self.sees_level_of(player_pos, world) and self.player_hidden_at is None:
                self._face_toward(player_pos)
            self._animate_character(dt, 0.0, dancing=False)
            self.node.setPos(self.pos)
            return
        if self.caught:
            # after catching you it keeps twitching in front of you (the game does not freeze);
            # the one that shot you stays where it is, the gun still on you
            self._face_toward(player_pos)
            if self.kill_by == "shotgun":
                self._animate_character(dt, 0.0, intensity=0.4, dancing=False)
                self._weapon_aim(Vec3(player_pos.x, player_pos.y, player_pos.z - 0.45))
            elif self.kill_by == "hammer" and self.weapon_np is not None:
                self._hammer_attack(dt, player_pos)
            else:
                self._animate_character(dt, 0.0, intensity=2.0, dancing=True)
            self.node.setPos(self.pos)
            return
        if self.state == "Lunge":
            if self.player_hidden_at is not None and not self.hidden_seen:
                self.state = "Chase"  # you hid in time: below this turns into searching the spot
            else:
                self._lunge(dt, player_pos, world)
                return

        # test mode: stands still and only dances
        if self.debug_dance:
            self._animate_character(dt, 0.0, intensity=1.5, dancing=True)
            self.node.setPos(self.pos)
            return

        # measure the player's real speed (so the monster is never faster)
        flat_player = Vec3(player_pos.x, player_pos.y, 0.0)
        if self._last_player_pos is not None and dt > 1e-4:
            v = (flat_player - self._last_player_pos).length() / dt
            if 0.3 < v < 15.0:  # more = teleport / restart, ignore it
                self._player_top_speed = max(self._player_top_speed, v)
        self._last_player_pos = flat_player

        self._intro_cd = max(0.0, self._intro_cd - dt)

        dist_to_player = (Vec3(player_pos.x, player_pos.y, self.pos.z) - self.pos).length()
        detect_range = (13.0 if flashlight_on else 7.5) * self.detect_k
        if not self.sees_level_of(player_pos, world):
            dist_to_player = 1e9  # the player is on another floor: out of sight, out of reach

        # The player is hiding: the monster cannot see or find him. Only if it saw him hide does it
        # go straight to the hiding place and drag him out.
        if self.player_hidden_at is not None:
            spot = self.player_hidden_at
            if self.hidden_seen:
                self.state = "Chase"
                rem = self._go_to(spot, self._capped(self.chase_speed), dt, world)
                if rem < 1.2:
                    self.pull_out = True
                return
            if self.state in ("Chase", "Spotted", "Aim"):
                # last seen here: search around this place
                self._gun_down()
                self.state = "Search"
                self.search_timer = 6.0
                self.investigate_pos = Vec3(spot.x, spot.y, self.pos.z)
            dist_to_player = 1e9

        if self.weapon == "shotgun" and self._shotgun(dt, player_pos, dist_to_player, world):
            return

        if dist_to_player < self.catch_distance:
            self.state = "Lunge"
            self._lunge_t = 0.0
            self._lunge(dt, player_pos, world)
            return

        # a short dance after spotting the player, before the chase
        if self.state == "Spotted":
            self._face_toward(player_pos)
            self._intro_timer -= dt
            self._animate_character(dt, 0.0, intensity=1.7, dancing=True)
            self.node.setPos(self.pos)
            if self._intro_timer <= 0:
                self.state = "Chase"
            return

        if self.state == "Dormant" and self.level and self.sees_level_of(player_pos, world):
            self.dormant_timer = min(self.dormant_timer, UPSTAIRS_WAKE)   # you are on its floor now

        # At the start the monster waits where it is (until the time runs out, the player comes
        # close, there is a noise or the player picks up the first item)
        if self.state == "Dormant" and dist_to_player > detect_range:
            self.dormant_timer -= dt
            self._animate_character(dt, 0.0)
            self.node.setPos(self.pos)
            if self.dormant_timer <= 0:
                self.state = "Patrol"
            return

        if dist_to_player <= detect_range:
            if self.state != "Chase" and self.intro_dance_time > 0 and self._intro_cd <= 0:
                self.state = "Spotted"
                self._intro_timer = self.intro_dance_time
                self._intro_cd = self.intro_dance_time + 12.0
                self._face_toward(player_pos)
                return
            self.state = "Chase"
            self._go_to(player_pos, self._capped(self.chase_speed), dt, world)
            return

        if self.state == "Chase":
            self.state = "Search"
            self.search_timer = 4.0
            self.investigate_pos = Vec3(player_pos.x, player_pos.y, self.pos.z)

        if self.state == "Suspicious":
            if self.investigate_pos is not None:
                rem = self._go_to(self.investigate_pos, self._capped(self.suspicious_speed), dt, world)
                if rem < 1.2:
                    self.state = "Search"
                    self.search_timer = 3.0
            else:
                self.state = "Patrol"

        elif self.state == "Search":
            self.search_timer -= dt
            if self.investigate_pos is not None:
                self._go_to(self.investigate_pos, self._capped(self.patrol_speed * 0.85), dt, world)
            if self.search_timer <= 0:
                self.investigate_pos = None
                self.patrol_target = None
                self.state = "Patrol"

        else:
            self.state = "Patrol"
            if self.patrol_target is None:
                self._pick_patrol_target(world)
            rem = self._go_to(self.patrol_target, self._capped(self.patrol_speed), dt, world)
            if rem < 1.2:
                self._pick_patrol_target(world)