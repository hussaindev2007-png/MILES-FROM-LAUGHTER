"""
intro_movie.py - the game intro, built completely from code (no video file needed).

Story of the scene (about 21 seconds, plays once before "DAY 1"):
    1. Night forest road. The man (our player) DRIVES an old station wagon through the jungle,
       headlights cutting the fog.
    2. The engine starts to sputter, the headlights flicker, the car rolls to a stop, steam comes out.
       The man hits the steering wheel in frustration.
    3. He gets out with his flashlight, opens the hood and starts to FIX the engine.
    4. His flashlight flickers. Behind him in the dark THE MONSTER appears, closer every time the light
       blinks, a HAMMER in its hand.
    5. It swings the hammer into his BACK. The flashlight flies out of his hand, he falls (knocked out).
    6. The flashlight lies glowing on the ground, the monster steps into the light, the camera tilts up
       to its face, the light dies -> black screen -> "DAY 1".

Same API as before, so main.py only needs `IntroMovie(base)`:
    movie = IntroMovie(base)
    if movie.start():                 # False = could not be built (the game just skips the intro)
        ...every frame:  if movie.update(dt): movie.stop()    # True = the intro has finished
    movie.skip() / movie.stop() ends it early.

Things you can change below: LENGTH, the T_* times, FALLBACK_MODELS, CREATURE_HEIGHT, CREATURE_MODEL_YAW,
and the SHOTS list inside _build_shots() for the camera. The monster's model and which way it faces
come from monster.py (GROUND_MONSTER_MODEL) or main.py (MONSTER_MODEL, MONSTER_TURN), so the intro shows
the same monster as the ground floor of the game. A monster with its own skeleton swings the hammer with
its own arm (monster.RiggedBody).
Optional sound: put assets/intro_ambience.ogg (or .wav / .mp3) and it plays during the intro.
"""
import math
import os
import random

from direct.gui.OnscreenText import OnscreenText
from panda3d.core import (
    AmbientLight,
    CardMaker,
    DirectionalLight,
    Filename,
    Fog,
    PerspectiveLens,
    Point3,
    PointLight,
    Spotlight,
    TextNode,
    TextureStage,
    TransparencyAttrib,
    Vec3,
)

from world import create_3d_box_node, _make_lathe, _make_soft_sheet

try:
    from monster import RiggedBody, find_monster_model, prepare_monster_look, rigged_model_for
except Exception:  # pragma: no cover
    RiggedBody = None
    rigged_model_for = None
    find_monster_model = None
    prepare_monster_look = None

try:
    from direct.actor.Actor import Actor
except Exception:  # pragma: no cover
    Actor = None


# The monster in the intro is the ground floor's monster (monster.py's GROUND_MONSTER_MODEL, else main.py's MONSTER_MODEL / the newest
# model in assets/). These old files are only used if that cannot be loaded.
FALLBACK_MODELS = (
    "assets/pennywise_clean.glb",
    "assets/pennywise_fixed.glb",
    "assets/pennywise_animated_low_poly.glb",
)
CREATURE_HEIGHT = 2.7          # how tall the monster is in the intro (metres)
CREATURE_MODEL_YAW = 180.0     # base turn; main.py's MONSTER_TURN is added to it
AMBIENT_FILES = ("assets/intro_ambience.ogg", "assets/intro_ambience.wav", "assets/intro_ambience.mp3")

ROOT_POS = (4000.0, 4000.0, 0.0)   # the scene is built far away from the haveli, so they never meet
LENGTH = 21.2                      # seconds

# ---- timeline (seconds)
T_PARK = 5.4          # the car has rolled to a stop (engine dead, steam starts)
T_OUT = 7.6           # the man gets out of the car
T_HOOD = 9.4          # he lifts the hood
T_P1 = 12.6           # the monster shows up for the first time (far away, while the flashlight blinks)
T_P2 = 13.4           # ... second time, much closer
T_RUN = 14.1          # it starts to walk up to him for real
T_IMPACT = 16.2       # the hammer hits his back
DRIVE_FROM = -48.0    # the car starts this far down the road (y)

# ---- layout of the scene (x right, y forward, z up; the car stops at the origin, nose toward +Y)
MAN = Point3(-2.0, 1.6, 0.0)                 # the man stands beside the open hood, facing the engine (+X)
ENGINE = Point3(0.0, 1.6, 0.95)
FDIR = Vec3(-0.97, -0.25, 0.0)               # from the man toward the dark forest BEHIND him (the monster comes from there)
FDIR.normalize()
RIGHT = Vec3(FDIR.y, -FDIR.x, 0.0)
FAR = MAN + FDIR * 11.0                      # the monster first shows up here, between the trees
NEAR_END = MAN + FDIR * 1.0                  # ... and hits him from here (right behind his back)
LAND = Point3(-2.6, 2.05, 0.05)              # the flashlight lands here
STAND2 = NEAR_END + (LAND - NEAR_END) * 0.45  # the monster takes a step toward the flashlight
RIG_NEAR = MAN + FDIR * 1.50                 # a monster with a skeleton has a longer reach: it stops here
RIG_STAND2 = RIG_NEAR + (LAND - RIG_NEAR) * 0.38


# ------------------------------------------------------------------ small helpers
def _clamp01(x):
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)


def _smooth(x):
    x = _clamp01(x)
    return x * x * (3.0 - 2.0 * x)


def _lerp(a, b, k):
    return a + (b - a) * k


def _lerp3(a, b, k):
    return Point3(_lerp(a[0], b[0], k), _lerp(a[1], b[1], k), _lerp(a[2], b[2], k))


def _lerp_ang(a, b, k):
    d = (b - a + 180.0) % 360.0 - 180.0
    return a + d * k


def _heading_to(frm, to):
    """Panda heading (degrees) that makes a node's +Y point from 'frm' toward 'to'."""
    return math.degrees(math.atan2(-(to[0] - frm[0]), to[1] - frm[1]))


def _dist_to_segment(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    ln = dx * dx + dy * dy
    k = 0.0 if ln < 1e-9 else _clamp01(((px - ax) * dx + (py - ay) * dy) / ln)
    return math.hypot(px - (ax + dx * k), py - (ay + dy * k))


def _car_y(t):
    """Where the car is on the road: fast at the start, then it coasts to a stop at y = 0."""
    if t >= T_PARK:
        return 0.0
    p = _clamp01(t / T_PARK)
    return DRIVE_FROM * (1.0 - p) ** 1.6


class IntroMovie:
    def __init__(self, base, path=None):  # 'path' is ignored (kept so old calls still work)
        self.base = base
        self.t = 0.0
        self.active = False
        self.root = None
        self.hint = None
        self.black = self.flash_card = self.bar_top = self.bar_bottom = None
        self.sound = None
        self._cam_saved = None
        self._fov_saved = None
        self._creature_actor = None
        self._creature_rig = None      # monster.RiggedBody (when the model has its own skeleton)
        self._rig_t = 0.0
        self._near, self._stand2 = NEAR_END, STAND2
        self._flash_free = False
        self._flash_start = Point3(0, 0, 1)
        self._steam = []
        self._shots = []

    # ------------------------------------------------------------------ public API
    def start(self):
        try:
            self._build()
            self.active = True
            return True
        except Exception as e:  # never block the game because of the intro
            print(f"[intro] cutscene skipped: {e}")
            self.stop()
            return False

    def update(self, dt):
        """True when the intro is over."""
        if not self.active:
            return True
        dt = min(dt, 0.05)   # a long first frame (loading) must not eat the start of the scene
        self.t += dt
        self._animate_scene(self.t)
        self._animate_camera(self.t)
        self._animate_overlays(self.t)
        return self.t >= LENGTH

    def skip(self):
        self.t = LENGTH + 1.0

    def stop(self):
        self.active = False
        base = self.base
        try:
            if self.sound is not None:
                self.sound.stop()
        except Exception:
            pass
        self.sound = None
        if self._creature_actor is not None:
            try:
                self._creature_rig = None
                self._creature_actor.cleanup()
                self._creature_actor.removeNode()
            except Exception:
                pass
            self._creature_actor = None
        for n in (self.root, self.black, self.flash_card, self.bar_top, self.bar_bottom):
            if n is not None:
                n.removeNode()
        self.root = self.black = self.flash_card = self.bar_top = self.bar_bottom = None
        if self.hint is not None:
            self.hint.destroy()
            self.hint = None
        if self._cam_saved is not None:   # give the camera back to the game
            try:
                base.camera.setPos(base.render, self._cam_saved[0])
                base.camera.setHpr(base.render, self._cam_saved[1])
                base.camLens.setFov(self._fov_saved)
            except Exception:
                pass
            self._cam_saved = None

    # ------------------------------------------------------------------ building the scene
    def _build(self):
        base = self.base
        self._cam_saved = (Point3(base.camera.getPos(base.render)), Vec3(base.camera.getHpr(base.render)))
        self._fov_saved = base.camLens.getFov()[0]
        base.camLens.setFov(68)

        root = base.render.attachNewNode("intro_scene")
        root.setPos(*ROOT_POS)
        root.setLightOff()   # ignore the haveli's lights and fog, the scene has its own
        fog = Fog("intro_fog")
        fog.setColor(0.03, 0.04, 0.07)
        fog.setExpDensity(0.040)
        root.setFog(fog)
        self.root = root

        self._build_lights()
        self._build_ground()
        self._build_trees()
        self._build_car()
        self._build_driver()
        self._build_man()
        self._build_creature()
        self._build_shots()
        self._build_overlays()
        self._start_sound()

        # final orientation of the flashlight lying on the ground: its beam points at the monster's legs
        tmp = root.attachNewNode("tmp_aim")
        tmp.setPos(LAND)
        tmp.lookAt(root, Point3(NEAR_END.x, NEAR_END.y, 0.7))
        self._flash_final_hpr = Vec3(tmp.getHpr())
        tmp.removeNode()

    def _spot(self, name, color, fov, exponent, atten):
        sl = Spotlight(name)
        sl.setColor(color)
        lens = PerspectiveLens()
        lens.setFov(fov)
        sl.setLens(lens)
        sl.setExponent(exponent)
        sl.setAttenuation(atten)
        return sl

    def _build_lights(self):
        root = self.root
        amb = AmbientLight("intro_ambient")
        amb.setColor((0.15, 0.17, 0.25, 1))
        root.setLight(root.attachNewNode(amb))
        moon = DirectionalLight("intro_moon")
        moon.setColor((0.22, 0.27, 0.45, 1))
        mn = root.attachNewNode(moon)
        mn.setHpr(-30, -50, 0)
        root.setLight(mn)

    def _build_ground(self):
        root = self.root
        world = getattr(self.base, "world", None)
        ground = create_3d_box_node("intro_ground", root, color=(1.0, 1.0, 1.05, 1))
        ground.setPos(0, 20, -0.1)
        ground.setScale(260, 260, 0.2)
        tex = getattr(world, "ground_tex", None)
        if tex is not None:
            ground.setTexture(tex)
            ground.setTexScale(TextureStage.getDefault(), 260 * 0.15, 260 * 0.15)
        else:
            ground.setColor(0.07, 0.09, 0.07, 1)
        road = create_3d_box_node("intro_road", root, color=(0.30, 0.26, 0.22, 1))
        road.setPos(0, 20, 0.0)
        road.setScale(5.0, 260, 0.06)
        for i in range(-12, 13):   # a few darker patches on the road so it is not a flat strip
            patch = create_3d_box_node("intro_road_patch", root, color=(0.20, 0.17, 0.14, 1))
            patch.setPos(random.Random(i).uniform(-1.8, 1.8), i * 4.3, 0.035)
            patch.setScale(random.Random(i + 99).uniform(0.6, 1.6), random.Random(i + 7).uniform(0.8, 2.2), 0.02)
        for y in range(-70, 40, 4):   # faded centre line: gives the feeling of speed while driving
            dash = create_3d_box_node("intro_road_dash", root, color=(0.45, 0.42, 0.30, 1))
            dash.setPos(0, y, 0.04)
            dash.setScale(0.12, 1.5, 0.02)

    def _build_trees(self):
        world = getattr(self.base, "world", None)
        pine, dead = getattr(world, "pine_tex", None), getattr(world, "dead_tree_tex", None)
        if pine is None:
            return
        rng = random.Random(77)
        cm = CardMaker("intro_tree")
        cm.setFrame(-0.5, 0.5, 0.0, 1.0)
        n, tries = 0, 0
        while n < 160 and tries < 2500:
            tries += 1
            x, y = rng.uniform(-55, 55), rng.uniform(-75, 70)
            if abs(x) < 3.6:
                continue                                   # keep the road free
            if _dist_to_segment(x, y, FAR.x, FAR.y, NEAR_END.x, NEAR_END.y) < 1.7:
                continue                                   # keep the monster's path free
            if math.hypot(x - FAR.x, y - FAR.y) < 2.2 or math.hypot(x - MAN.x, y - MAN.y) < 3.0:
                continue
            is_dead = dead is not None and rng.random() < 0.3
            h = rng.uniform(5.0, 8.5) if is_dead else rng.uniform(7.0, 13.0)
            tree = self.root.attachNewNode(cm.generate())
            tree.setPos(x, y, -0.05)
            tree.setScale(h * (0.62 if is_dead else 0.5), 1.0, h)
            tree.setBillboardAxis()
            tree.setTexture(dead if is_dead else pine)
            tree.setTransparency(TransparencyAttrib.MDual)
            tree.setLightOff()
            far = min(1.0, math.hypot(x, y) / 60.0)
            tree.setColorScale(0.75 + 0.5 * far, 0.85 + 0.55 * far, 1.0 + 0.7 * far, 1.0)
            n += 1

    def _box(self, name, parent, pos, size, color):
        node = create_3d_box_node(name, parent, color=color)
        node.setPos(*pos)
        node.setScale(*size)
        return node

    def _build_car(self):
        """Old rusty station wagon, nose toward +Y. Glass cabin (you can see the driver), closed hood
        that the man opens later, one dying headlight."""
        car = self.root.attachNewNode("intro_car")
        self.car = car
        paint = (0.16, 0.24, 0.19, 1)
        # body: low part + rear upper part + two fenders with an open engine bay between them
        self._box("car_lower", car, (0, 0, 0.5), (1.9, 4.6, 0.38), paint)
        self._box("car_rear_body", car, (0, -0.7, 0.81), (1.9, 3.2, 0.24), paint)
        for sx in (-1, 1):
            self._box("car_fender", car, (sx * 0.765, 1.6, 0.81), (0.37, 1.4, 0.24), paint)
        self._box("car_front_panel", car, (0, 2.25, 0.81), (1.16, 0.1, 0.24), paint)
        # cabin: glass box + pillars + roof
        glass = self._box("car_glass", car, (0, -0.55, 1.31), (1.76, 2.7, 0.76), (0.10, 0.14, 0.17, 1))
        glass.setColor(0.10, 0.14, 0.17, 0.22)
        glass.setTransparency(TransparencyAttrib.MAlpha)
        glass.setDepthWrite(False)
        glass.setLightOff()
        for sx in (-1, 1):
            for py in (-1.85, -0.55, 0.75):
                self._box("car_pillar", car, (sx * 0.87, py, 1.31), (0.07, 0.08, 0.76), paint)
        self._box("car_roof", car, (0, -0.55, 1.72), (1.86, 2.8, 0.06), paint)
        self._box("car_roof_rack", car, (0, -0.6, 1.77), (1.5, 2.2, 0.04), (0.10, 0.10, 0.11, 1))
        self._box("car_bumper_f", car, (0, 2.36, 0.40), (2.0, 0.2, 0.2), (0.18, 0.18, 0.2, 1))
        self._box("car_bumper_b", car, (0, -2.36, 0.40), (2.0, 0.2, 0.2), (0.18, 0.18, 0.2, 1))
        self._box("car_engine", car, (0, 1.55, 0.78), (1.1, 0.9, 0.35), (0.05, 0.05, 0.05, 1))
        glow = self._box("car_engine_hot", car, (0, 1.55, 0.97), (0.7, 0.5, 0.04), (1.0, 0.35, 0.08, 1))
        glow.setLightOff()
        glow.setColorScale(0.7, 0.7, 0.7, 1)
        glow.hide()   # shown when the hood opens
        self.engine_glow = glow
        hood = car.attachNewNode("car_hood_pivot")
        hood.setPos(0, 0.95, 0.96)
        hood.setP(0)    # closed; T_HOOD lifts the front edge (P = 52)
        self._box("car_hood", hood, (0, 0.7, 0), (1.76, 1.4, 0.05), paint)
        self.hood_pivot = hood
        tire = (0.035, 0.035, 0.04, 1)
        for sx in (-1, 1):
            for wy in (-1.45, 1.45):
                w = car.attachNewNode("car_wheel")
                w.setPos(sx * 0.93, wy, 0.36)
                _make_lathe("wheel", w, [(-0.13, 0.0, tire), (-0.13, 0.36, tire), (0.13, 0.36, tire), (0.13, 0.0, tire)], seg=14)
        for sx in (-1, 1):
            tl = self._box("car_taillight", car, (sx * 0.7, -2.31, 0.7), (0.25, 0.04, 0.12), (0.7, 0.03, 0.03, 1))
            tl.setLightOff()
            tl.setColorScale(0.4, 0.4, 0.4, 1)
        # one working headlight (it flickers), one dead
        self._box("car_headlight_dead", car, (-0.62, 2.31, 0.62), (0.3, 0.05, 0.18), (0.3, 0.3, 0.28, 1))
        self.headlight = self._box("car_headlight", car, (0.62, 2.31, 0.62), (0.3, 0.05, 0.18), (1.0, 0.95, 0.7, 1))
        self.headlight.setLightOff()
        sl = self._spot("car_beam", (0.7, 0.62, 0.38, 1), 55, 6, (1.0, 0.04, 0.012))
        self.car_beam = sl
        bnp = car.attachNewNode(sl)
        bnp.setPos(0.62, 2.4, 0.65)
        bnp.setHpr(0, -3, 0)
        self.root.setLight(bnp)
        self.car_beam_np = bnp
        # steam pouring out of the engine (starts when the car has stopped)
        tex = getattr(getattr(self.base, "world", None), "smoke_tex", None)
        if tex is not None:
            for i in range(7):
                pivot = self.root.attachNewNode(f"steam_{i}")
                pivot.setBillboardPointEye()
                sheet = _make_soft_sheet(f"steam_sheet_{i}", pivot, fade=0.35)
                sheet.setP(90)
                sheet.setTexture(tex)
                sheet.setTransparency(TransparencyAttrib.MAlpha)
                sheet.setTwoSided(True)
                sheet.setDepthWrite(False)
                sheet.setLightOff()
                self._steam.append((pivot, sheet, i / 7.0, random.Random(i).uniform(-0.25, 0.25)))

    def _build_driver(self):
        """The man sitting at the wheel (left seat), seen through the glass while the car drives."""
        d = self.car.attachNewNode("intro_driver")
        X, Y = -0.45, -0.2
        jacket, skin, hair = (0.22, 0.13, 0.08, 1), (0.74, 0.57, 0.45, 1), (0.05, 0.04, 0.035, 1)
        self._box("drv_torso", d, (X, Y, 1.08), (0.50, 0.28, 0.56), jacket)
        self._box("drv_collar", d, (X, Y, 1.35), (0.40, 0.28, 0.07), (0.12, 0.07, 0.05, 1))
        self._box("drv_neck", d, (X, Y, 1.40), (0.12, 0.12, 0.08), skin)
        head = d.attachNewNode("drv_head")
        head.setPos(X, Y, 1.45)
        self._box("drv_head_box", head, (0, 0, 0.09), (0.22, 0.24, 0.26), skin)
        self._box("drv_hair", head, (0, -0.01, 0.20), (0.24, 0.26, 0.06), hair)
        self._box("drv_nose", head, (0, 0.13, 0.07), (0.04, 0.05, 0.06), skin)
        rim = (0.03, 0.03, 0.035, 1)   # steering wheel (a square ring)
        self._box("drv_wheel_t", d, (X, 0.32, 1.28), (0.36, 0.04, 0.04), rim)
        self._box("drv_wheel_b", d, (X, 0.32, 0.96), (0.36, 0.04, 0.04), rim)
        self._box("drv_wheel_l", d, (X - 0.16, 0.32, 1.12), (0.04, 0.04, 0.36), rim)
        self._box("drv_wheel_r", d, (X + 0.16, 0.32, 1.12), (0.04, 0.04, 0.36), rim)
        for s in (-1, 1):
            self._box("drv_arm", d, (X + s * 0.27, 0.06, 1.17), (0.10, 0.52, 0.10), jacket)
            self._box("drv_hand", d, (X + s * 0.15, 0.32, 1.14), (0.09, 0.09, 0.09), skin)
        self.driver, self.driver_head = d, head

    def _build_man(self):
        """The man standing outside (the player in the intro): dark leather jacket, short dark hair,
        flashlight in the right hand. Hidden until he gets out of the car."""
        man = self.root.attachNewNode("intro_man")
        jacket, pants, skin = (0.22, 0.13, 0.08, 1), (0.10, 0.11, 0.14, 1), (0.74, 0.57, 0.45, 1)
        for sx in (-1, 1):
            self._box("man_leg", man, (sx * 0.12, 0, 0.45), (0.2, 0.24, 0.9), pants)
            self._box("man_boot", man, (sx * 0.12, 0.03, 0.07), (0.22, 0.32, 0.14), (0.05, 0.04, 0.04, 1))
        self._box("man_torso", man, (0, 0, 1.2), (0.52, 0.30, 0.66), jacket)
        self._box("man_collar", man, (0, 0, 1.5), (0.40, 0.30, 0.08), (0.12, 0.07, 0.05, 1))
        self._box("man_neck", man, (0, 0, 1.58), (0.12, 0.12, 0.1), skin)
        self._box("man_head", man, (0, 0, 1.74), (0.22, 0.24, 0.26), skin)
        self._box("man_hair", man, (0, -0.01, 1.88), (0.24, 0.26, 0.08), (0.05, 0.04, 0.035, 1))
        self._box("man_nose", man, (0, 0.13, 1.72), (0.04, 0.05, 0.06), skin)
        self._box("man_left_arm", man, (-0.34, 0, 1.18), (0.12, 0.14, 0.6), jacket)
        arm = man.attachNewNode("man_right_arm")
        arm.setPos(0.34, 0, 1.46)
        self._box("man_arm_mesh", arm, (0, 0.28, 0), (0.12, 0.56, 0.12), jacket)
        self._box("man_hand", arm, (0, 0.58, 0), (0.1, 0.1, 0.1), skin)
        flash = arm.attachNewNode("man_flashlight")
        flash.setPos(0, 0.62, 0)
        self._box("fl_body", flash, (0, 0.05, 0), (0.07, 0.22, 0.07), (0.2, 0.2, 0.22, 1))
        self.flash_lens = self._box("fl_lens", flash, (0, 0.17, 0), (0.09, 0.03, 0.09), (1.0, 0.95, 0.8, 1))
        self.flash_lens.setLightOff()
        sl = self._spot("intro_flashlight", (1.3, 1.2, 0.95, 1), 42, 14, (1.0, 0.02, 0.008))
        self.flash_light = sl
        fnp = flash.attachNewNode(sl)
        fnp.setPos(0, 0.19, 0)
        self.root.setLight(fnp)
        self.man, self.man_arm, self.flash = man, arm, flash
        man.hide()

    def _load_creature_model(self):
        """Same monster as in the game; if that file will not load, the old model files."""
        first = rigged_model_for(0) if rigged_model_for is not None else None   # monster.py's setting
        if first is None:
            first = getattr(self.base, "monster_model_path", None)  # the game's monster (set in main.py)
        if first is None and find_monster_model is not None:
            first = find_monster_model()
        paths = []
        for p in [first] + list(FALLBACK_MODELS):
            if p and os.path.exists(p) and os.path.abspath(p) not in paths:
                paths.append(os.path.abspath(p))
        for path in paths:
            model = self._load_one_model(path)
            if model is not None:
                self._creature_path = path
                return model
        return None

    def _load_one_model(self, path):
        fn = Filename.fromOsSpecific(path)
        if Actor is not None:
            try:
                actor = Actor(fn)
                names = list(actor.getAnimNames())
                if names:
                    pick = next((n for n in names if any(k in n.lower() for k in ("walk", "run"))), names[0])
                    actor.loop(pick)
                    self._creature_actor = actor
                    return actor
                actor.cleanup()
                actor.removeNode()
            except Exception as e:
                print(f"[intro] monster as Actor failed ({e}), trying a plain model")
        try:
            m = self.base.loader.loadModel(fn)
            return None if (m is None or m.isEmpty()) else m
        except Exception as e:
            print(f"[intro] monster model failed ({e}), trying the next one")
            return None

    def _build_creature(self):
        holder = self.root.attachNewNode("intro_creature")
        body = self._load_creature_model()
        if body is not None:
            if prepare_monster_look is not None:
                prepare_monster_look(body)  # same look as in the game
            rigged = (RiggedBody is not None and body is self._creature_actor and RiggedBody.fits(body))
            front = holder.attachNewNode("creature_front")
            if rigged:      # these models look along -Y, the holder's front is +Y
                front.setH(180)
                body.reparentTo(front)
            else:
                body.reparentTo(holder)
                body.setH(CREATURE_MODEL_YAW + getattr(self.base, "monster_turn", 0.0))
            body.setScale(1.0)
            body.setZ(0)
            bounds = body.getTightBounds()
            if bounds:
                bmin, bmax = bounds
                height = bmax.z - bmin.z
                if height > 1e-6:
                    s = CREATURE_HEIGHT / height
                    body.setScale(s)
                    body.setZ(-bmin.z * s)
            self._creature_head = CREATURE_HEIGHT * 0.9
            if rigged:
                self._creature_rig = RiggedBody(body, self._creature_path, front)
                self._creature_rig.play("Idle_Hammer")
                self._near, self._stand2 = RIG_NEAR, RIG_STAND2
        else:
            self._build_creature_fallback(holder)
            self._creature_head = 2.3
        self._build_creature_hammer(holder)
        # a red glow around its head lights up what is near it
        pl = PointLight("intro_creature_glow")
        pl.setColor((1.5, 0.16, 0.12, 1))
        pl.setAttenuation((1.0, 0.18, 0.09))
        self.creature_glow = pl
        pnp = holder.attachNewNode(pl)
        pnp.setPos(0, 0.3 if self._creature_rig is None else 0.85, self._creature_head)   # in front of the face
        self.root.setLight(pnp)
        holder.hide()
        self.creature = holder

    def _build_creature_hammer(self, holder):
        """The hammer in the monster's right hand. The pivot sits at the hand, the handle points up (+Z)
        when P = 0; P = 75 is 'raised behind the head', P = -125 is 'swung forward and down'."""
        piv = holder.attachNewNode("creature_hammer_pivot")
        piv.setPos(0.55, 0.2, 1.85)
        self._box("ph_handle", piv, (0, 0, 0.33), (0.06, 0.06, 0.66), (0.30, 0.18, 0.08, 1))
        self._box("ph_head", piv, (0, 0, 0.70), (0.11, 0.30, 0.12), (0.30, 0.30, 0.33, 1))
        self._box("ph_claw", piv, (0, -0.19, 0.70), (0.07, 0.10, 0.07), (0.30, 0.30, 0.33, 1))
        self._box("ph_blood", piv, (0, 0.15, 0.70), (0.115, 0.06, 0.125), (0.35, 0.02, 0.02, 1))
        piv.setP(25)
        self.creature_hammer = piv
        if self._creature_rig is not None:     # into its fist: the handle runs along the hand's +Y
            grip = self._creature_rig.node.attachNewNode("creature_hammer_grip")
            piv.reparentTo(grip)
            piv.setPosHpr(0, -0.06, 0, 0, -90, 0)
            self._creature_rig.hold(grip)

    def _build_creature_fallback(self, holder):
        """Simple dark creature (used only when no model file can be loaded)."""
        bark, dark = (0.18, 0.05, 0.04, 1), (0.08, 0.03, 0.03, 1)
        for sx in (-1, 1):
            self._box("c_leg", holder, (sx * 0.16, 0, 0.6), (0.12, 0.14, 1.2), dark)
            self._box("c_arm", holder, (sx * 0.45, 0.1, 1.15), (0.10, 0.12, 1.3), bark)
        self._box("c_torso", holder, (0, 0, 1.6), (0.45, 0.25, 0.85), bark)
        self._box("c_head", holder, (0, 0, 2.25), (0.34, 0.32, 0.38), dark)
        teeth = self._box("c_teeth", holder, (0, 0.17, 2.18), (0.22, 0.03, 0.06), (0.95, 0.92, 0.85, 1))
        teeth.setLightOff()

    # ------------------------------------------------------------------ camera shots
    def _build_shots(self):
        car_at = lambda dx, dy, dz: (lambda: Point3(self.car.getPos(self.root)) + Vec3(dx, dy, dz))
        drv_head = car_at(-0.45, -0.2, 1.5)
        man_head = lambda: Point3(self.man.getPos(self.root)) + Vec3(0, 0, 1.5)
        creature_head = lambda: Point3(self.creature.getPos(self.root)) + Vec3(0, 0, self._creature_head)
        mid_fight = lambda: _lerp3(Point3(self.man.getPos(self.root)) + Vec3(0, 0, 1.2), creature_head(), 0.5)
        # over the open hood, looking at the man's face with the dark forest (and the monster) behind him
        cam3 = Point3(-0.6, 2.1, 1.75)
        cam3b = cam3 + Vec3(-0.15, 0.10, -0.05)
        cam4 = cam3b + Vec3(0.10, 0.25, -0.08)
        look_forest = Point3(-5.5, 1.0, 1.45)
        c6a, c6b = Point3(-3.2, 3.8, 0.30), Point3(-3.1, 3.5, 0.22)
        c7b = Point3(-3.05, 3.05, 0.26)
        look_fl = LAND + Vec3(0, 0, 0.12)
        look_fl2 = LAND + Vec3(0, 0, 0.20)
        cam_a = Point3(5.5, -10.0, 1.1)
        # (start, end, cam_start, cam_end, look_start, look_end, shake)
        self._shots = [
            # 1. the car drives past us on the foggy road
            (0.0, 3.4, cam_a, cam_a, car_at(0, 0, 0.8), car_at(0, 0, 0.8), 0.004),
            # 2. in front of the car, looking at the driver through the glass: engine sputters, car dies
            (3.4, T_PARK, car_at(-2.8, 3.4, 1.25), car_at(-2.2, 2.6, 1.3), drv_head, drv_head, 0.006),
            # 3. close on the driver: he is angry, hits the wheel
            (T_PARK, T_OUT, car_at(-2.1, 0.8, 1.45), car_at(-1.55, 0.3, 1.45), drv_head, drv_head, 0.003),
            # 4. he gets out, walks to the front, opens the hood
            (T_OUT, 9.8, Point3(-5.2, -2.0, 1.5), Point3(-4.8, -0.4, 1.5), man_head, man_head, 0.004),
            # 5. he works on the engine, the dark forest is behind him
            (9.8, T_RUN, cam3, cam3b, look_forest, look_forest, 0.004),
            # 6. the monster walks up behind him; the camera slowly finds it
            (T_RUN, T_IMPACT, cam3b, cam4, look_forest, creature_head, 0.010),
            # 7. the hit
            (T_IMPACT, T_IMPACT + 0.7, cam4, cam4, mid_fight, mid_fight, 0.07),
            # 8. the flashlight on the ground, the monster steps into the light
            (T_IMPACT + 0.7, T_IMPACT + 2.7, c6a, c6b, look_fl, look_fl2, 0.003),
            # 9. tilt up to its face, the light dies
            (T_IMPACT + 2.7, LENGTH + 1.0, c6b, c7b, look_fl2, creature_head, 0.006),
        ]

    def _animate_camera(self, t):
        shot = self._shots[-1]
        for s in self._shots:
            if s[0] <= t < s[1]:
                shot = s
                break
        t0, t1, p0, p1, l0, l1, shake = shot
        ev = lambda v: v() if callable(v) else v
        k = _smooth((t - t0) / (t1 - t0))
        pos = _lerp3(ev(p0), ev(p1), k)
        look = _lerp3(ev(l0), ev(l1), k)
        pos = pos + Vec3(math.sin(t * 13.1) * shake, math.sin(t * 17.3 + 1.0) * shake, math.sin(t * 11.7 + 2.0) * shake * 0.6)
        cam = self.base.camera
        cam.setPos(self.root, pos)
        cam.lookAt(self.root, look)

    # ------------------------------------------------------------------ screen overlays
    def _build_overlays(self):
        base = self.base
        cm = CardMaker("intro_bar")
        cm.setFrame(-1, 1, 0.84, 1)
        self.bar_top = base.render2d.attachNewNode(cm.generate())
        cm = CardMaker("intro_bar")
        cm.setFrame(-1, 1, -1, -0.84)
        self.bar_bottom = base.render2d.attachNewNode(cm.generate())
        for bar in (self.bar_top, self.bar_bottom):
            bar.setColor(0, 0, 0, 1)
            bar.setBin("fixed", 41)
        cm = CardMaker("intro_flash")
        cm.setFrame(-1, 1, -1, 1)
        self.flash_card = base.render2d.attachNewNode(cm.generate())
        self.flash_card.setTransparency(TransparencyAttrib.MAlpha)
        self.flash_card.setColor(0.7, 0.0, 0.02, 0.0)
        self.flash_card.setBin("fixed", 42)
        cm = CardMaker("intro_black")
        cm.setFrame(-1, 1, -1, 1)
        self.black = base.render2d.attachNewNode(cm.generate())
        self.black.setTransparency(TransparencyAttrib.MAlpha)
        self.black.setColor(0, 0, 0, 1.0)
        self.black.setBin("fixed", 45)
        self.hint = OnscreenText(
            text="SPACE / ENTER  skip", parent=base.aspect2d, pos=(1.2, -0.94), scale=0.04,
            fg=(0.8, 0.8, 0.8, 0.7), align=TextNode.ARight, mayChange=False,
        )
        self.hint.setBin("fixed", 43)

    def _animate_overlays(self, t):
        fade_in = 1.0 - _smooth(t / 1.2)
        fade_out = _smooth((t - (LENGTH - 0.9)) / 0.8)
        self.black.setColor(0, 0, 0, max(fade_in, fade_out))
        hit = _clamp01(1.0 - (t - T_IMPACT) / 0.6) if t >= T_IMPACT else 0.0
        self.flash_card.setColor(0.7, 0.0, 0.02, 0.85 * hit * hit)

    def _start_sound(self):
        path = next((p for p in AMBIENT_FILES if os.path.exists(p)), None)
        if path is None:
            return
        try:
            self.sound = self.base.loader.loadSfx(Filename.fromOsSpecific(os.path.abspath(path)))
            self.sound.play()
        except Exception:
            self.sound = None

    # ------------------------------------------------------------------ the story
    def _lamp_level(self, t):
        """Car headlight: strong while driving, flickers and weakens when the engine dies."""
        if t < 3.8:
            return 1.5
        if t < T_PARK:
            frac = (t - 3.8) / (T_PARK - 3.8)
            return 1.5 if math.sin(t * 26.0) > (-0.2 + 1.2 * frac) else 0.12
        return 0.5 + 0.08 * math.sin(t * 2.3)

    def _flash_level(self, t):
        """Brightness of the man's flashlight: off in the car, blinks out while the monster gets closer,
        dies at the very end."""
        if t < T_OUT:
            return 0.0
        for a, b in ((T_P1, T_P1 + 0.3), (T_P2, T_P2 + 0.3)):
            if a <= t < b:
                return 0.0
        if T_P1 - 0.9 <= t < T_P1:
            return 1.0 if math.sin(t * 47.0) > -0.35 else 0.25
        if T_P2 - 0.5 <= t < T_P2:
            return 1.0 if math.sin(t * 41.0) > -0.3 else 0.25
        if T_RUN <= t < T_IMPACT:
            return 1.0 if math.sin(t * 31.0) > -0.6 else 0.35
        if t >= T_IMPACT + 2.6:
            return (1.0 if math.sin(t * 29.0) > -0.1 else 0.12) * (1.0 - _smooth((t - (T_IMPACT + 3.0)) / 1.0))
        return 1.0

    def _creature_state(self, t):
        """(position, visible, walking)"""
        near, stand2 = self._near, self._stand2
        path = lambda k: _lerp3(FAR, near, k)
        if t < T_P1:
            return path(0.0), False, False
        if t < T_P1 + 0.3:
            return path(0.0), True, False
        if t < T_P2:
            return path(0.0), False, False
        if t < T_P2 + 0.3:
            return path(0.45), True, False
        if t < T_RUN:
            return path(0.45), False, False
        if t < T_IMPACT:
            u = (t - T_RUN) / (T_IMPACT - T_RUN)
            return path(0.62 + 0.38 * (0.4 * u + 0.6 * u * u)), True, True
        if t < T_IMPACT + 1.0:
            return near, True, False
        k = _smooth((t - (T_IMPACT + 1.0)) / 1.5)
        return _lerp3(near, stand2, k), True, 0.0 < k < 0.95

    def _animate_rig(self, t, walking):
        """The monster with its own skeleton: it comes, lifts the hammer over its head and strikes."""
        rig = self._creature_rig
        dt = max(0.0, min(0.1, t - self._rig_t))
        self._rig_t = t
        a, b = T_IMPACT - 0.75, T_IMPACT - 0.12
        if a <= t < b:
            rig.pose("Attack_Hammer", 19.0 * _smooth((t - a) / (b - a)))            # slowly up over its head
        elif b <= t < T_IMPACT + 1.0:
            rig.pose("Attack_Hammer", 19.0 + 10.0 * _clamp01((t - b) / (T_IMPACT - b)))   # the blow
        elif walking:
            rig.play("Walk_Hammer", 1.1)
        else:
            rig.play("Idle_Hammer")
        rig.update(dt)

    def _hammer_pitch(self, t):
        carry = 25.0
        a = T_IMPACT - 0.75
        b = T_IMPACT - 0.12
        if t < a:
            return carry
        if t < b:
            return _lerp(carry, 75.0, _smooth((t - a) / (b - a)))        # slowly raised behind the head
        if t < T_IMPACT:
            return _lerp(75.0, -125.0, _smooth((t - b) / (T_IMPACT - b)))  # the swing: fast
        if t < T_IMPACT + 1.2:
            return -125.0
        return _lerp(-125.0, carry, _smooth((t - (T_IMPACT + 1.2)) / 1.2))

    def _animate_scene(self, t):
        root = self.root

        # --- the car: drives in, sputters, rolls to a stop
        jerk = 0.0
        if 3.8 <= t < T_PARK + 0.3:
            jerk = _clamp01((t - 3.8) / 0.4) * (1.0 - _smooth((t - T_PARK) / 0.3))
        sway = 0.08 * math.sin(t * 1.3) * (1.0 - _smooth((t - 4.5) / 0.9))
        bump = 0.006 * math.sin(t * 31.0) * (1.0 - _smooth((t - 3.6) / 1.8)) if t < T_PARK else 0.0
        self.car.setPos(sway, _car_y(t), bump + 0.012 * jerk * math.sin(t * 38.0))
        self.car.setP(1.4 * jerk * math.sin(t * 21.0))

        lamp = self._lamp_level(t)
        self.car_beam.setColor((0.7 * lamp, 0.62 * lamp, 0.38 * lamp, 1))
        g = min(1.0, lamp) + 0.3
        self.headlight.setColorScale(g, g, g, 1)

        # the hood goes up, the hot engine glows, steam comes out after the stop
        self.hood_pivot.setP(52.0 * _smooth((t - T_HOOD) / 0.9))
        if t > T_HOOD + 0.4:
            self.engine_glow.show()
        else:
            self.engine_glow.hide()
        steam_a = _smooth((t - T_PARK) / 1.2)
        for pivot, sheet, phase, drift in self._steam:
            p = (t * 0.33 + phase) % 1.0
            pivot.setPos(drift * p * 2.0, 1.6 + 0.4 * p, 1.05 + 2.4 * p)
            pivot.setScale(0.5 + 1.9 * p)
            sheet.setColorScale(0.75, 0.80, 0.90, 0.5 * math.sin(math.pi * p) * steam_a)

        # --- the driver (inside the car until T_OUT)
        if t < T_OUT:
            self.driver.show()
            gauge = _clamp01((t - 4.2) / 0.3) * (1.0 - _clamp01((t - 5.9) / 0.3))   # looks around at the dashboard
            head_h = 16.0 * math.sin(t * 5.5) * gauge
            nod = -24.0 * _smooth((t - 6.5) / 0.5) * (1.0 - _smooth((t - 7.2) / 0.3))   # head drops on the wheel
            self.driver_head.setHpr(head_h, nod, 0)
        else:
            self.driver.hide()

        # --- the monster
        ppos, visible, walking = self._creature_state(t)
        if visible:
            self.creature.show()
        else:
            self.creature.hide()
        bob = abs(math.sin(t * 6.0)) * 0.05 if walking else 0.03 * math.sin(t * 1.7)
        self.creature.setPos(ppos.x, ppos.y, bob)
        face_to = LAND if t >= T_IMPACT + 0.9 else self.man.getPos(root)
        self.creature.setH(_heading_to(ppos, face_to))
        if self._creature_rig is not None:
            self._animate_rig(t, walking)
        else:
            self.creature.setP(-5.0 if walking else 0.0)
            self.creature_hammer.setP(self._hammer_pitch(t))
        glow = 1.0 + 0.25 * math.sin(t * 23.0)
        self.creature_glow.setColor((1.5 * glow, 0.16, 0.12, 1))

        # --- the man (outside): steps out of the car, walks to the hood, works on the engine, gets hit
        if t < T_OUT:
            self.man.hide()
        else:
            self.man.show()
        start = Point3(-1.5, -0.2, 0.0)
        walk_k = _smooth((t - T_OUT) / 2.0)
        walking_man = T_OUT <= t and walk_k < 0.98
        mpos = _lerp3(start, MAN, walk_k)
        h_engine, h_walk = _heading_to(MAN, ENGINE), _heading_to(start, MAN)
        h = _lerp_ang(h_walk, h_engine, _smooth((walk_k - 0.6) / 0.4))
        fall = _smooth((t - T_IMPACT) / 0.8)
        h = _lerp_ang(h, 0.0, fall)   # the blow twists him round as he goes down
        lean = -14.0 * _smooth((t - T_HOOD - 0.8) / 0.8)   # leans over the engine
        pitch = _lerp(lean, -85.0, fall)
        arm_p = _lerp(-10.0, -28.0, walk_k)
        lift = _smooth((t - (T_HOOD - 0.1)) / 0.5) * (1.0 - _smooth((t - (T_HOOD + 0.9)) / 0.5))
        arm_p += 85.0 * lift                                # he lifts the hood
        if T_HOOD + 1.4 <= t < T_IMPACT:
            arm_p += 3.0 * math.sin(t * 3.1)                # fiddling with the engine
        if t >= T_IMPACT:
            arm_p = _lerp(arm_p, 60.0, fall)
        step = 0.03 * abs(math.sin(t * 8.0)) if walking_man else 0.0
        self.man.setPos(mpos.x, mpos.y, step + 0.12 * fall)
        self.man.setHpr(h, pitch, 0)
        self.man_arm.setP(arm_p)

        # --- the flashlight: in his hand, then it flies out and lands on the ground
        level = self._flash_level(t)
        self.flash_light.setColor((1.3 * level, 1.2 * level, 0.95 * level, 1))
        self.flash_lens.setColorScale(level, level, level, 1)
        if t >= T_IMPACT and not self._flash_free:
            self.flash.wrtReparentTo(root)
            self._flash_start = Point3(self.flash.getPos(root))
            self._flash_free = True
        if self._flash_free:
            k = _clamp01((t - T_IMPACT) / 0.65)
            pos = _lerp3(self._flash_start, LAND, k)
            pos.z += 1.1 * 4.0 * k * (1.0 - k)
            if t > T_IMPACT + 0.65:
                q = _clamp01((t - T_IMPACT - 0.65) / 0.25)
                pos.z = LAND.z + 0.10 * 4.0 * q * (1.0 - q)
            fh, fp, fr = self._flash_final_hpr
            self.flash.setPos(pos)
            self.flash.setHpr(fh + 300.0 * (1.0 - k), fp + 900.0 * (1.0 - k), fr)