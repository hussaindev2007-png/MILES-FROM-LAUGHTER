from panda3d.core import (
    loadPrcFileData,
    AmbientLight,
    DirectionalLight,
    PointLight,
    Fog,
    PNMImage,
    TextNode,
    Texture,
    TransparencyAttrib,
    Vec3,
    Vec4,
    Point3,
    CardMaker,
    AntialiasAttrib,
    ModifierButtons,
    Camera,
    DynamicTextFont,
    Filename,
    NodePath,
    OrthographicLens,
)
from direct.showbase.ShowBase import ShowBase
from direct.gui.OnscreenText import OnscreenText
import math
import os
import random
import sys
import time
from player import Player
from world import World
import world as world_module
from monster import Monster, find_monster_model, model_turn_for
import monster as monster_module
import weapons
import rooftop as RT   # the helicopter ending
import cablecar as CC  # the cable car ending
import lockdown as LK  # the Server Room, Ultron's death, the lockdown, the paintings + jump scares
import tech_floor as TF  # Ultron's return and what he does with the first floor
from scares import Scares, keep_few, PHOTOS_PER_FLOOR  # the jump scares behind the photographs
import vecna as VC
from vecna import Powers  # what Vecna can do (settings in vecna.py)
from character import Character
from intro_movie import IntroMovie
from safe_keypad import SafeKeypad
from presentation import FilmFX, MinimalHUD, Sounds, load_font, spaced, TITLE_FONTS, UI_FONTS, BLOOD_TEXT

loadPrcFileData(
    "",
    "window-title Miles From Laughter\n"
    "win-size 1280 720\n"
)

# ---- Picture quality ("HD") ---------------------------------------------------------------
FULLSCREEN = True            # fullscreen at your screen's own resolution: on a 4K screen = 4K
WINDOW_SIZE = (1920, 1080)   # the window size when FULLSCREEN is False (e.g. (3840, 2160) for 4K)
ANTIALIAS_SAMPLES = 8        # smooth edges, no jaggies (multisampling): 0 = off, 4, 8 or 16
ANISOTROPIC = 16             # floors and walls stay sharp when you look along them (1 = off)
TEXTURE_DETAIL = 2           # 1 = like before; 2 = textures twice as detailed (a few seconds more at start)
SHOW_FPS = False             # True: frames per second in the corner (to see if your PC keeps up)
PIXEL_LIGHTING = True        # light worked out for every pixel on the graphics card: a round, sharp torch
                             # beam and clean light on walls and floors (like Granny). False = the old light.
                             # If the console keeps printing "Could not load program", set it to False.
FILM_GRAIN = False           # the old-film grain over the picture. False = a clean, sharp HD picture
CLEAR_VIEW = True            # a little less fog and a little more light: you see the rooms clearly
ROOM_BRIGHTNESS = 1.7        # how much light fills the rooms (1.0 = the old, very dark house; Granny's house
                             # is about 1.6-1.8). Lower it for a darker, scarier game


def _screen_size():
    """Your screen's resolution (3840 x 2160 on a 4K screen), or 1920 x 1080 if it can't be read."""
    try:
        from panda3d.core import GraphicsPipeSelection
        pipe = GraphicsPipeSelection.getGlobalPtr().makeDefaultPipe()
        w, h = pipe.getDisplayWidth(), pipe.getDisplayHeight()
        if w >= 640 and h >= 480:
            return w, h
    except Exception:
        pass
    return 1920, 1080


def apply_picture_settings():
    """Before the window opens: size / fullscreen, multisampling, sharp text and textures."""
    w, h = _screen_size() if FULLSCREEN else WINDOW_SIZE
    lines = [f"win-size {w} {h}", f"fullscreen {1 if FULLSCREEN else 0}",
             f"texture-anisotropic-degree {max(1, ANISOTROPIC)}", "text-pixels-per-unit 96"]
    if ANTIALIAS_SAMPLES > 0:
        lines += ["framebuffer-multisample 1", f"multisamples {ANTIALIAS_SAMPLES}"]
    if SHOW_FPS:
        lines.append("show-frame-rate-meter 1")
    loadPrcFileData("picture", "\n".join(lines) + "\n")

EYE_HEIGHT = 1.7
# ---- Title screen (menu.py) -------------------------------------------------------------------
LOADING_SCREEN = True        # while the game builds the haveli at the start: the name and what is being made
                             # (instead of a black screen). The console prints how long each part took.
TITLE_SCREEN = True          # the title screen first (PLAY / HOW TO PLAY / QUIT), then the intro, then Day 1
GAME_TITLE = ("MILES", "from", "LAUGHTER")   # the name on the title screen, one line each: a line in
                             # small letters is drawn small ("from"), the last line is red
PLAY_INTRO_VIDEO = True      # play the intro video once when the game starts (SPACE / ENTER skips it)
INTRO_VIDEO_FILES = ("assets/intro.mp4", "assets/intro.ogv", "assets/intro.avi", "intro.mp4", "intro.ogv")
THIRD_PERSON_DEFAULT = False  # False: first person like Granny. True: see your character from behind. V switches the view
# ---- The two monsters ----------------------------------------------------------------------
# Each one stays on its own floor. The names are used in the game's messages ("ULTRON GOT YOU").
# The models lie in the assets folder. Both have their own skeleton and animations (walk, chase, aim,
# hammer blow): monster.RiggedBody. A file that is missing = the old monster instead.
MONSTER_NAME = "Vecna"                               # ground floor + cellar, the intro, the title screen
MONSTER_MODEL = "assets/ground_monster.glb"          # None = the newest model file in assets/
MONSTER_HEIGHT = 2.7                                 # how tall it is (metres): the model is scaled to this

UPPER_MONSTER_NAME = "Ultron"                        # first floor
UPPER_MONSTER_MODEL = "assets/machine_monster.glb"   # or "assets/rider_monster.glb"; None = the Mannequin
UPPER_MONSTER_HEIGHT = 2.7

# Only for OTHER model files, without these animations, that show you their back or side: 0, 90, 180 or -90.
# (None = automatic: monster.MODEL_TURNS)
MONSTER_TURN = None
UPPER_MONSTER_TURN = 0.0
# How far the monster hears a world noise of loudness 1.0 (hammer hit). Quieter noises carry less far:
# gate creak 0.8, fuse sparks 0.5, safe / key 0.3.
HEARING_RANGE = 30.0

# ---- Days (like Granny) -------------------------------------------------------------------
MAX_DAYS = 5
SCARE_DURATION = 3.0               # caught: face + black screen together last this long, then the next day
SCARE_CUT = 1.5                    # ...the monster is in your face this long, then a hard cut to black
KEEP_PROGRESS_BETWEEN_DAYS = True  # True: opened locks / found items stay (like Granny). False: fresh house every day
MONSTER_WAIT_FIRST_DAY = 60.0      # the monster stays put this long at the start of Day 1...
MONSTER_WAIT_LATER_DAYS = 40.0     # ...and this long on the next days (or until it sees / hears you)

# ---- The monsters' weapons -----------------------------------------------------------------
WEAPONS = True             # one monster carries a hammer (it must catch you), the other a shotgun (it shoots)
WEAPON_SWAP_CHANCE = 0.5   # each time you die they may swap weapons: 0.5 = random, 1.0 = every time, 0 = never

# ---- Sound: left / right (best with headphones) ----------------------------------------------
# Every sound comes from where it is: a door on your left is in your left ear, turn round and it is
# in the right one. Your own steps, breath and heartbeat stay in the middle.
MONSTER_STEPS = True          # the monsters' heavy footsteps from where they walk (faintly through the floor too)
MONSTER_BREATH_DIST = 7.0     # closer than this (metres) you hear its breathing / growl from its side (0 = off)
MONSTER_DRAG = True           # the ground floor's monster drags its feet while it walks (not when it runs)
WHISPERS_IN_ONE_EAR = True    # the whispers in the dark: right beside one ear (left or right, at random)
SOUND_TRICKS = True           # now and then knocking or footsteps on the OTHER side from where a monster really is
SOUND_TRICK_EVERY = (35.0, 75.0)   # seconds between two of those (at random)
SHOW_WEAPONS_ON_WAKE = True  # when you wake up, a line tells you who has which weapon today
SHOTGUN_RANGE = 8.0        # the shotgun one fires when you are this close and nothing stands in between
SHOTGUN_AIM_TIME = (0.55, 1.15)  # seconds it aims first (close, far): the pump click warns you - duck out
                           # of sight (a wall, a door, furniture) or hide before the bang

# ---- Hiding (like Granny) -----------------------------------------------------------------
HIDING_ALWAYS_SAFE = True  # True: a hiding place always saves you, even with a monster right behind you
SEEN_HIDING_RANGE = 9.0    # (only if HIDING_ALWAYS_SAFE = False) chasing you this close when you hide = it saw
                           # you, and it drags you out

# ---- Look ---------------------------------------------------------------------------------
SHOW_DEBUG_HUD = False     # True: also show the monster's state (Patrol / Chase...) for testing
INFINITE_TORCH = True      # True: no batteries - the torch never runs out (F switches it on / off)

# ---- The way out ------------------------------------------------------------------------
# The locks on the cellar gate to the back lawn (both ways out are behind it):
#   "fuse"    = electric lock: find the Power Fuse (downstairs) and put it in the fuse box
#   "key"     = key lock: the Gate Key is in the locker (safe) upstairs; its code is written in
#               blood on a random wall, upstairs or downstairs
#   "padlock" = chained padlock: smash it with the hammer (3 hits) - off by default
# ()  = no locks: the gate stands open
GATE_LOCKS = ("fuse", "key")
CABLE_CAR_ESCAPE = True    # True: a second way out - the cable car on the cliff behind the lawn. It runs on
                           # the helicopter's battery (the helicopter key opens its box) + a lever handle.

# ---- Items you carry ----------------------------------------------------------------------
INVENTORY_SLOTS = 1        # how many things you can carry at once. 1 = like Granny: one thing in your hand,
                           # picking up another leaves it right there (swap). 6 = every item in the game fits
THROW_RANGE = 7.0          # metres: the farthest a thrown item flies [G] (look up to throw farther)
THROW_NOISE = 0.7          # how loud a thrown item lands: the monster on that floor comes to look
HEAVY_THROW = {"engine": 1.4, "petrol": 4.0, "heli_battery": 1.4}   # heavy things don't fly as far (metres)
HEAVY_ITEMS = ("engine", "heli_battery")   # carrying one of these slows you down
WALK_SPEED = 5.0           # metres a second
RUN_SPEED = 6.5            # with Shift (it was 8.5: far too fast). The monsters chase at about 4.2
HEAVY_WALK = 0.6           # carrying the engine or the helicopter battery: you walk at 60%...
HEAVY_RUN = 0.7            # ...and Shift makes you even SLOWER (70% of that): too heavy to run with

# ---- Paranormal activity, hallucinations, your mind (paranormal.py) ---------------------------
PARANORMAL = False           # True: MIND bar, paranormal activity, hallucinations (paranormal.py) - off
PARANORMAL_INTENSITY = 1.0   # how fast MIND drains and how often things happen (0.5 calmer, 2.0 brutal)


def _cap(text):
    """First letter upper case (for MONSTER_NAME at the start of a sentence)."""
    return text[:1].upper() + text[1:]


def _lerp_angle(a, b, k):
    d = (b - a + 180.0) % 360.0 - 180.0
    return a + d * k


def _smooth01(t):
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return t * t * (3.0 - 2.0 * t)


# ---- procedural screen textures --------------------------------------------------------------
SCREEN_TEX = 1   # +1 after changing one of these _make_ functions (they are kept in assets/world_tex_cache)


def _make_blood_textures(levels=4, w=512, h=256, seed=1313):
    """Blood splatters on the screen (RGBA). One texture per level (Day 2..5); each level keeps the
    blood of the levels before it and adds more, so the screen gets bloodier every day."""
    rng = random.Random(seed)
    alpha = [0.0] * (w * h)
    edge = [0.0] * (w * h)

    def put(x, y, a, e):
        if 0 <= x < w and 0 <= y < h:
            i = y * w + x
            if a > alpha[i]:
                alpha[i] = a
                edge[i] = e

    def blob(cx, cy, r):
        k1, k2 = rng.uniform(0.0, 6.28), rng.uniform(0.0, 6.28)
        a1, a2 = rng.uniform(0.15, 0.3), rng.uniform(0.08, 0.16)
        ir = int(r * 1.5) + 2
        for y in range(int(cy) - ir, int(cy) + ir + 1):
            if not 0 <= y < h:
                continue
            for x in range(int(cx) - ir, int(cx) + ir + 1):
                if not 0 <= x < w:
                    continue
                dx, dy = x - cx, y - cy
                d = math.hypot(dx, dy)
                th = math.atan2(dy, dx)
                rr = r * (1.0 + a1 * math.sin(3.0 * th + k1) + a2 * math.sin(7.0 * th + k2))
                a = (rr - d) * 0.5
                if a > 0.0:
                    put(x, y, min(1.0, a), d / max(rr, 1e-3))

    def drip(x0, y0, width, length):
        x = x0
        for k in range(int(length)):
            x += rng.uniform(-0.25, 0.25)
            wd = width * (1.0 - 0.35 * k / length)
            for xx in range(int(x - wd), int(x + wd) + 1):
                put(xx, int(y0 + k), min(1.0, wd - abs(xx - x) + 0.5), 0.35)
        blob(x, y0 + length, width * 1.6)  # drop at the end of the run

    def place():
        side = rng.random()
        if side < 0.3:
            return rng.uniform(0, w * 0.2), rng.uniform(0, h)
        if side < 0.6:
            return rng.uniform(w * 0.8, w), rng.uniform(0, h)
        if side < 0.85:
            return rng.uniform(0, w), rng.uniform(0, h * 0.22)
        return rng.uniform(0, w), rng.uniform(h * 0.8, h)

    textures = []
    for level in range(1, levels + 1):
        for _ in range((3, 4, 5, 7)[min(level, 4) - 1]):
            cx, cy = place()
            r = rng.uniform(10.0, 26.0) * (1.0 + 0.18 * level)
            blob(cx, cy, r)
            for _ in range(rng.randint(5, 12)):  # small spatters around it
                ang, dist = rng.uniform(0.0, 6.283), r * rng.uniform(1.2, 2.4)
                blob(cx + math.cos(ang) * dist, cy + math.sin(ang) * dist, rng.uniform(1.5, 4.5))
            for _ in range(rng.randint(1, 3)):  # runs dripping down the screen
                drip(cx + rng.uniform(-r * 0.6, r * 0.6), cy + r * 0.5, rng.uniform(1.5, 3.5),
                     rng.uniform(15.0, 40.0 + 25.0 * level))
        img = PNMImage(w, h, 4)
        img.fill(0.3, 0.0, 0.02)
        img.alphaFill(0.0)
        for i, a in enumerate(alpha):
            if a > 0.0:
                red = 0.44 - 0.2 * edge[i]  # wet bright middle, dark dried rim
                img.setXelA(i % w, i // w, red, 0.0, 0.02, min(0.93, a * 0.93))
        tex = Texture(f"screen_blood_{level}")
        tex.load(img)
        tex.setWrapU(Texture.WMClamp)
        tex.setWrapV(Texture.WMClamp)
        textures.append(tex)
    return textures


def _make_vignette_texture(w=128, h=64):
    """Dark red edges of the screen."""
    img = PNMImage(w, h, 4)
    for y in range(h):
        v = y / (h - 1) * 2.0 - 1.0
        for x in range(w):
            u = x / (w - 1) * 2.0 - 1.0
            r = math.sqrt(u * u + v * v * 0.85)
            img.setXelA(x, y, 0.09, 0.0, 0.0, _smooth01((r - 0.55) / 0.6))
    tex = Texture("screen_vignette")
    tex.load(img)
    tex.setWrapU(Texture.WMClamp)
    tex.setWrapV(Texture.WMClamp)
    return tex


def _make_lid_texture(w=256, h=64):
    """Eyelid: opaque above an arch, so the eye opens in the middle first (almond shape)."""
    img = PNMImage(w, h, 4)
    img.fill(1.0)
    for y in range(h):
        v = 1.0 - y / (h - 1)
        for x in range(w):
            u = x / (w - 1)
            arch = 0.25 * (1.0 - (2.0 * u - 1.0) ** 2)
            img.setAlpha(x, y, _smooth01((v - arch + 0.03) / 0.06))
    tex = Texture("eyelid")
    tex.load(img)
    tex.setWrapU(Texture.WMClamp)
    tex.setWrapV(Texture.WMClamp)
    return tex


def _make_hide_view_texture(kind, w=256, h=256):
    """What you see from inside a hiding place: louvred doors, the dark underside of a bed,
    or the thin crack under a coffin lid."""
    img = PNMImage(w, h, 4)
    img.fill(0.03, 0.022, 0.018)
    for y in range(h):
        v = y / (h - 1)  # 0 = top of the screen
        for x in range(w):
            u = x / (w - 1)
            side = abs(2.0 * u - 1.0)
            if kind == "slats":
                k = (y % 26) / 26.0
                slit = _smooth01((k - 0.30) / 0.06) * (1.0 - _smooth01((k - 0.62) / 0.06))
                if abs(x - w * 0.5) < 4 or u < 0.03 or u > 0.97 or v < 0.04 or v > 0.96:
                    slit = 0.0  # frame and the gap between the two doors
                a = 1.0 - slit * (0.97 - 0.35 * side ** 3)
            elif kind == "coffin":
                half = 0.09 * (1.0 - 0.55 * side ** 2)
                gap = _smooth01((half - abs(v - 0.5)) / 0.03)
                a = 1.0 - gap * 0.96
            else:  # under the bed
                top = 1.0 - _smooth01((v - 0.30) / 0.14)
                a = max(top, 0.55 * _smooth01((side - 0.7) / 0.3), 0.35 * _smooth01((v - 0.85) / 0.15))
            img.setAlpha(x, y, max(0.0, min(1.0, a)))
    tex = Texture(f"hide_view_{kind}")
    tex.load(img)
    tex.setWrapU(Texture.WMClamp)
    tex.setWrapV(Texture.WMClamp)
    return tex


class ScreenFX:
    """Full-screen effects: blood on the screen (more every day), a black screen with the DAY text,
    eyelids that blink open when you wake up, and the end screens."""

    TEXT_TIME = 2.3  # seconds of black screen with "DAY N"
    LID_KEYS = ((0.0, 0.0), (0.45, 0.28), (0.75, 0.04), (1.25, 0.55), (1.55, 0.38), (2.2, 1.0))

    def __init__(self, base, title_font=None, ui_font=None):
        self.base = base
        cm = CardMaker("fx_fullscreen")
        cm.setFrame(-1, 1, -1, 1)

        # The screen textures are the same every game: made once, then read back from
        # assets/world_tex_cache (world.cached_textures). +1 SCREEN_TEX after changing a _make_ below.
        keep = getattr(world_module, "cached_textures", None)

        def cached(names, make):
            names = [f"screen_{n}_s{SCREEN_TEX}" for n in names]
            return keep(names, make) if keep is not None else list(make())

        # blood + red vignette, drawn under the HUD
        self.blood_texs = cached([f"blood_{i}" for i in range(4)], lambda: _make_blood_textures(4))
        self.vignette = base.render2d.attachNewNode(cm.generate())
        self.vignette.setTexture(cached(["vignette"], lambda: [_make_vignette_texture()])[0])
        self.vignette.setTransparency(TransparencyAttrib.MAlpha)
        self.vignette.setBin("background", 0)
        self.vignette.hide()
        self.blood = base.render2d.attachNewNode(cm.generate())
        self.blood.setTransparency(TransparencyAttrib.MAlpha)
        self.blood.setBin("background", 1)
        self.blood.hide()

        # view from inside a hiding place (under the blood)
        kinds = ("slats", "bed", "coffin")
        self.hide_texs = dict(zip(kinds, cached([f"hide_{k}" for k in kinds],
                                                lambda: [_make_hide_view_texture(k) for k in kinds])))
        self.hide_view = base.render2d.attachNewNode(cm.generate())
        self.hide_view.setTransparency(TransparencyAttrib.MAlpha)
        self.hide_view.setBin("background", -1)
        self.hide_view.hide()

        # black screen, eyelids and big text, drawn over everything
        self.black = base.render2d.attachNewNode(cm.generate())
        self.black.setColor(0, 0, 0, 1)
        self.black.setTransparency(TransparencyAttrib.MAlpha)
        self.black.setBin("fixed", 20)
        self.black.hide()
        lid_tex = cached(["eyelid"], lambda: [_make_lid_texture()])[0]
        lm = CardMaker("eyelid")
        lm.setFrame(-1.05, 1.05, 0.0, 1.6)
        self.lid_top = base.render2d.attachNewNode(lm.generate())
        self.lid_bottom = base.render2d.attachNewNode(lm.generate())
        self.lid_bottom.setR(180)  # mirrored: the lower lid
        for lid in (self.lid_top, self.lid_bottom):
            lid.setTexture(lid_tex)
            lid.setColor(0, 0, 0, 1)
            lid.setTransparency(TransparencyAttrib.MAlpha)
            lid.setBin("fixed", 21)
            lid.hide()
        self.title = OnscreenText(text="", pos=(0, 0.03), scale=0.10, fg=(0.85, 0.82, 0.78, 1),
                                  font=title_font, mayChange=True)
        self.subtitle = OnscreenText(text="", pos=(0, -0.09), scale=0.040, fg=(0.55, 0.53, 0.50, 1),
                                     font=ui_font or title_font, mayChange=True)
        for t in (self.title, self.subtitle):
            t.setBin("fixed", 30)
            t.setAlphaScale(0.0)
        self.mode = None
        self.t = 0.0
        self._end_from_black = False

    def set_blood_level(self, level):
        """0 = clean screen (Day 1) ... 4 = Day 5."""
        if level <= 0:
            self.blood.hide()
            self.vignette.hide()
            return
        level = min(level, len(self.blood_texs))
        self.blood.setTexture(self.blood_texs[level - 1], 1)
        self.blood.show()
        self.vignette.setAlphaScale((0.3, 0.45, 0.6, 0.78)[min(level, 4) - 1])
        self.vignette.show()

    def set_hide_view(self, kind):
        if kind is None:
            self.hide_view.hide()
            return
        self.hide_view.setTexture(self.hide_texs.get(kind, self.hide_texs["slats"]), 1)
        self.hide_view.show()

    def start_wake(self, day, max_days):
        self.mode, self.t = "wake", 0.0
        self.black.setAlphaScale(1.0)
        self.black.show()
        self.title.setFg((0.85, 0.82, 0.78, 1) if day < max_days else BLOOD_TEXT)
        self.title.setText(spaced(f"DAY {day}"))
        if day == 1:
            self.subtitle.setText(f"you have {max_days} days to get out")
        elif day == max_days:
            self.subtitle.setText("the last day")
        else:
            self.subtitle.setText(f"{max_days - day + 1} days left")
        self.title.setAlphaScale(0.0)
        self.subtitle.setAlphaScale(0.0)
        self._set_lids(0.0)
        self.lid_top.hide()
        self.lid_bottom.hide()

    def start_fade_out(self):
        self.mode, self.t = "fade", 0.0
        self.black.setAlphaScale(0.0)
        self.black.show()

    def show_end(self, title, subtitle, color, from_black):
        self.mode, self.t = "end", 0.0
        self._end_from_black = from_black
        self.black.setAlphaScale(1.0 if from_black else 0.0)
        self.black.show()
        self.title.setText(spaced(title))
        self.title.setFg(color)
        self.subtitle.setText(subtitle)
        self.title.setAlphaScale(0.0)
        self.subtitle.setAlphaScale(0.0)

    def show_caught(self, title, subtitle=""):
        """Hard cut to black after the jumpscare, the name slowly appears in dark red."""
        self.mode, self.t = "caught", 0.0
        self.black.setAlphaScale(1.0)
        self.black.show()
        self.title.setText(spaced(title))
        self.title.setFg(BLOOD_TEXT)
        self.subtitle.setText(subtitle)
        self.title.setAlphaScale(0.0)
        self.subtitle.setAlphaScale(0.0)

    def _set_lids(self, o):
        self.lid_top.setZ(-0.42 + o * 1.62)
        self.lid_bottom.setZ(0.42 - o * 1.62)

    def _lid_open(self, t):
        keys = self.LID_KEYS
        for (t0, o0), (t1, o1) in zip(keys, keys[1:]):
            if t <= t1:
                return o0 + (o1 - o0) * _smooth01((t - t0) / (t1 - t0))
        return 1.0

    def update(self, dt):
        """Returns "woke" when the eyes are fully open, "faded" when the screen has gone black."""
        if self.mode is None:
            return None
        self.t += dt
        t = self.t
        if self.mode == "wake":
            if t < self.TEXT_TIME:
                a = _smooth01(t / 0.5) * (1.0 - _smooth01((t - (self.TEXT_TIME - 0.5)) / 0.5))
                self.title.setAlphaScale(a)
                self.subtitle.setAlphaScale(a)
                return None
            if not self.black.isHidden():
                self.title.setAlphaScale(0.0)
                self.subtitle.setAlphaScale(0.0)
                self.black.hide()
                self.lid_top.show()
                self.lid_bottom.show()
            o = self._lid_open(t - self.TEXT_TIME)
            self._set_lids(o)
            if o >= 1.0:
                self.lid_top.hide()
                self.lid_bottom.hide()
                self.mode = None
                return "woke"
            return None
        if self.mode == "fade":
            a = min(1.0, t / 0.9)
            self.black.setAlphaScale(a)
            if a >= 1.0:
                self.mode = None
                return "faded"
            return None
        if self.mode == "caught":
            a = _smooth01((t - 0.25) / 0.6)
            self.title.setAlphaScale(a)
            self.subtitle.setAlphaScale(a)
            return None
        if self.mode == "end":
            if not self._end_from_black:
                self.black.setAlphaScale(min(0.9, t / 1.2))
            a = _smooth01((t - 0.5) / 0.8)
            self.title.setAlphaScale(a)
            self.subtitle.setAlphaScale(a)
        return None


class HorrorGame(ShowBase):
    def __init__(self):
        super().__init__()
        self.setBackgroundColor(0.02, 0.019, 0.018, 1)
        self._start_loading()   # the loading screen, at once

        # Cold, dark fog and light: the warm torch beam is the only warm thing in the house
        fog = Fog("dark_fog")
        fog.setColor(0.02, 0.019, 0.018)
        fog.setExpDensity((0.024 if CLEAR_VIEW else 0.032) / max(1.0, ROOM_BRIGHTNESS) ** 0.6)
        self.render.setFog(fog)

        lift = (1.2 if CLEAR_VIEW else 1.0) * ROOM_BRIGHTNESS   # CLEAR_VIEW: a bit more light in the rooms
        alight = AmbientLight("ambient")
        alight.setColor(Vec4(0.19 * lift, 0.185 * lift, 0.18 * lift, 1))
        self._alight = (alight, Vec4(alight.getColor()))      # dimmed by the scares, Vecna's aura, Ultron
        self.render.setLight(self.render.attachNewNode(alight))

        dlight = DirectionalLight("horror_rim")
        dlight.setColor(Vec4(0.20 * lift, 0.195 * lift, 0.19 * lift, 1))
        self._dlight = (dlight, Vec4(dlight.getColor()))
        self._house_k = 1.0
        dlight_np = self.render.attachNewNode(dlight)
        dlight_np.setHpr(40, -35, 0)
        self.render.setLight(dlight_np)

        # A faint dark-red glow right around the monster's head (it no longer floods the rooms red)
        self.monster_light = PointLight("monster_glow")
        self.monster_light.setColor(Vec4(0.55, 0.06, 0.05, 1))
        self.monster_light.setAttenuation((1.0, 0.7, 1.2))
        self.monster_light_np = self.render.attachNewNode(self.monster_light)
        self.render.setLight(self.monster_light_np)

        self.alarm_light = LK.make_alarm_light(self.render)   # red while the lockdown runs, black before

        self._light_time = 0.0

        World.GATE_LOCKS = tuple(GATE_LOCKS)
        World.TEX_SCALE = max(1, int(TEXTURE_DETAIL))
        world_module.ANISOTROPIC = max(1, int(ANISOTROPIC))
        World.CABLE_CAR = CABLE_CAR_ESCAPE
        if ANTIALIAS_SAMPLES > 0:
            self.render.setAntialias(AntialiasAttrib.MMultisample)   # smooth edges
        if PIXEL_LIGHTING and self.win is not None and self.win.getGsg().getSupportsBasicShaders():
            self.render.setShaderAuto()   # per-pixel light (the graphics card does the work)
            print("[picture] per-pixel lighting ON (PIXEL_LIGHTING = False in main.py turns it off)")
        World.ON_PROGRESS = self._loading_step     # the house tells the loading screen what it builds
        try:
            self.world = World(self)
        finally:
            World.ON_PROGRESS = None
        self._loading_step("You and your torch...")
        self.player = Player(self, bounds=self.world.bounds)
        self.player.reset(self._start_pos())  # wake up on the Entrance Hall floor
        self.character = Character(self, third_person=THIRD_PERSON_DEFAULT)  # the player as a real person
        held_table = getattr(self.character, "HELD", None)
        if isinstance(held_table, dict):  # the new items in the hand (character.py's own list stays as it is)
            self.character.HELD = dict(held_table)
            self.character.HELD.setdefault("cellar_key", ("_make_key", 2.2, -0.12, -0.07))
            self.character.HELD.setdefault("engine", ("_make_engine_model", 0.55, 0.0, -0.16))
            self.character.HELD.setdefault("petrol", ("_make_petrol_model", 0.75, 0.0, -0.36))
            self.character.HELD.setdefault("heli_key", ("_make_heli_key_model", 2.2, -0.1, -0.07))
            self.character.HELD.setdefault("tail_rotor", ("_make_tail_rotor_model", 0.45, 0.0, -0.05))
            for kind, held in CC.HELD.items():  # helicopter battery, lever handle
                self.character.HELD.setdefault(kind, held)
        self._walk_speeds = (WALK_SPEED, RUN_SPEED)
        self.player.walk_speed, self.player.sprint_speed = WALK_SPEED, RUN_SPEED
        self._told_heavy_run = False   # "too heavy to run" said once
        if INFINITE_TORCH:
            self.player.drain_rate = 0.0   # player.py drains the battery with this: 0 = never empty
            self.player.battery = 100.0
        self.takeoff = None
        self._ending = "heli"          # which way out: "heli" or "cable"
        self._hum_on = False           # the cable car machine's hum is playing
        self._seen_lawn = self._seen_roof = self._seen_station = self._seen_server = False
        self._lost_ultron = False      # an ending took the dead Ultron out of the picture
        # the monster can come really close (face-to-face), so don't clip it away
        # with the cable car the valley reaches ~800 m away: see that far (things the far plane cuts break up)
        self.camLens.setNearFar(0.1, 1400.0 if CABLE_CAR_ESCAPE else 500.0)

        self._loading_step("Waking the monsters...")
        # The monsters' models (see MONSTER_MODEL / UPPER_MONSTER_MODEL at the top).
        # The intro movie shows the ground floor's monster.
        monster_module.GROUND_MONSTER_MODEL = MONSTER_MODEL
        monster_module.UPPER_MONSTER_MODEL = UPPER_MONSTER_MODEL
        self.monster_model_path = find_monster_model(MONSTER_MODEL)
        self.monster_turn = MONSTER_TURN if MONSTER_TURN is not None else model_turn_for(self.monster_model_path)
        print(f"[Monster] model: {self.monster_model_path or 'none found (simple boxes)'}  (turn {self.monster_turn:+.0f})")

        self.monster = Monster(
            self,
            model_path=self.monster_model_path,
            model_scale=0.48,
            model_yaw=180.0 + self.monster_turn,
            target_height=MONSTER_HEIGHT,
            world=self.world,                   # starts in a random room every day
            start_delay=MONSTER_WAIT_FIRST_DAY,  # waits at first (or until the first item is picked up)
            level=0,                            # ground floor + cellar only
            name=MONSTER_NAME,
        )
        self.monster2 = Monster(
            self,
            model_path=UPPER_MONSTER_MODEL,
            model_yaw=180.0 + UPPER_MONSTER_TURN,
            target_height=UPPER_MONSTER_HEIGHT,
            world=self.world,
            start_delay=MONSTER_WAIT_FIRST_DAY,
            level=1,                            # first floor only
            procedural="mannequin",             # the backup, built in code, when there is no model file
            name=UPPER_MONSTER_NAME,
        )
        self.monsters = (self.monster, self.monster2)
        self.powers = Powers(self, self.monster)   # Vecna's powers (vecna.py)
        self.house = TF.House(self)                # what Ultron does with the first floor after his return
        self.player_speed, self.player_vel = 0.0, Vec3(0, 0, 0)
        self._pos_before = None
        self.film_ultron = None                    # the film of Ultron's death while it runs
        self._fov_moved = False
        self._weapons = None
        self._weapons_swapped = False
        self._deal_weapons(new_game=True)
        self.inventory = []  # everything you carry, in the order you picked it up
        self.sel = 0         # which one is in your hand (Q / mouse wheel / 1-6 switch)
        self._thrown = []    # items flying through the air after [G]
        self.hidden = None  # the hiding spot you are in (or None)
        self._hide_t = 0.0
        self._still_keys = {}
        self.last_noise_pos = None
        self._caught_shaken = False
        self.escaped = False

        # Jumpscare: red flash over the screen + a helper node to aim the camera at the monster's face
        cm = CardMaker("scare_flash")
        cm.setFrame(-1, 1, -1, 1)
        self.scare_flash = self.render2d.attachNewNode(cm.generate())
        self.scare_flash.setTransparency(True)
        self.scare_flash.setColor(0.6, 0.0, 0.02, 0.0)
        self.scare_flash.setBin("fixed", 0)
        self.scare_flash.hide()
        self._scare_aim = self.render.attachNewNode("scare_aim")
        self._scare_t = None
        self._scare_from = None
        self.view_hammer = weapons.make_view_hammer(self.camera)   # comes down at your face (hammer kill)
        self._view_hammer_pivot = None
        monster_module.SHOTGUN_RANGE = SHOTGUN_RANGE
        monster_module.SHOTGUN_AIM_NEAR, monster_module.SHOTGUN_AIM_FAR = SHOTGUN_AIM_TIME

        # On-screen keypad for the safe. Tab closes it (Escape quits the game).
        self.keypad = SafeKeypad(
            self,
            check_code=self.world.try_safe_code,
            close_key="tab",
            on_result=self._on_keypad_result,
            on_close=self._recenter_mouse,
        )

        # Key states
        self.keys = {"w": False, "a": False, "s": False, "d": False, "shift": False}
        for k in ["w", "a", "s", "d"]:
            self.accept(k, self._set_key, [k, True])
            self.accept(f"{k}-up", self._set_key, [k, False])

        # Shift = run. Panda normally turns Shift+W into another key ("shift-w"), so W was not seen
        # when you pressed Shift first (or you kept walking after you let go of W): switched off here.
        for watcher in (getattr(self, "mouseWatcherNode", None), *(t.node() for t in getattr(self, "buttonThrowers", ()) or ())):
            try:
                watcher.setModifierButtons(ModifierButtons())
            except Exception:
                pass
        for name in ("shift", "lshift", "rshift"):
            self.accept(name, self._set_key, ["shift", True])
            self.accept(f"{name}-up", self._set_key, ["shift", False])
        self.accept("f", self.player.toggle_flashlight)
        self.accept("e", self.interact)
        if not INFINITE_TORCH:
            self.accept("r", self.use_crank)  # the wind-up crank only matters with batteries
        self.accept("g", self.throw_held)
        self.accept("q", self.cycle_item, [1])            # next item in your hand
        self.accept("wheel_up", self.cycle_item, [-1])
        self.accept("wheel_down", self.cycle_item, [1])
        for n in range(1, INVENTORY_SLOTS + 1):
            self.accept(str(n), self.select_item, [n - 1])
        self.accept("v", self.toggle_view)
        self.accept("space", self._on_space)         # skip the intro / start again after the end
        self.accept("enter", self.restart_if_ended)
        self.accept("escape", sys.exit)

        self._loading_step("Sounds and the screen...")
        self.title_font = load_font(self, TITLE_FONTS, 96)
        self.ui_font = load_font(self, UI_FONTS, 64)
        self._setup_dark_ui()
        self.fx = ScreenFX(self, self.title_font, self.ui_font)
        self.film = FilmFX(self)          # grain + dark vignette + fear pulse
        self.film.set_visible(True)
        self.film.grain_on = FILM_GRAIN
        self.sounds = Sounds(self)        # sounds made in code (assets/sfx/*.wav)
        self.fear = 0.0
        self._step_dist = 0.0                         # footsteps: metres walked since the last step
        self._last_step_pos = None
        self._whisper_t = random.uniform(35.0, 70.0)  # seconds until the next whisper in the dark
        self._mon_snd = {}                            # per monster: last position, metres since its last step
        self._trick_t = random.uniform(*SOUND_TRICK_EVERY)
        self._trick_queue = []                        # [seconds, sound, position, volume, rate]
        self._base_fov = self.camLens.getFov()[0]
        self._scare_cut = False
        self.scares = Scares(self)                 # the jump scares behind the paintings
        self.accept("h", self._show_help, [True])
        self.accept("h-up", self._show_help, [False])

        # Day 1 starts with a black screen, "DAY 1", then the eyes blink open
        self.day = 1
        self.phase = "intro"  # intro -> play -> (caught) fade -> next day intro ... / game_over / escaped
        self.movie = None
        self.menu = None
        self._loading_step("The title screen...")
        if TITLE_SCREEN and self._start_title_menu():
            self.phase = "menu"           # the title screen first: PLAY starts the intro
            self.hud_root.hide()
        elif PLAY_INTRO_VIDEO and self._start_intro_movie():
            self.phase = "movie"          # the intro video plays first, then the DAY 1 wake-up
            self.hud_root.hide()
        else:
            self._begin_day(reset_world=False, reset_actors=False)
        self.paranormal = None
        if PARANORMAL:
            import paranormal as PN  # only then: paranormal.py can be deleted when it is off
            self.paranormal = PN.Paranormal(self, PARANORMAL_INTENSITY)
        self._end_loading()
        self.taskMgr.add(self.update, "game_loop")

    # ------------------------------------------------------------------ the loading screen
    LOAD_STEPS = 15   # about how many steps the start has (for the bar)

    def _start_loading(self):
        """The name of the game, what is being built and a thin bar, shown at once (building the haveli
        takes a while). It is drawn in its own layer over everything, and the 3D view is switched off
        meanwhile, so the half-built house is never drawn and the start is not slower."""
        self._load_t0 = self._load_t = time.perf_counter()
        self._load_times = []
        self._load_what = "Opening the window"
        self._loading = None
        if not LOADING_SCREEN or self.win is None:
            return
        try:
            layer = self.win.makeDisplayRegion()
            layer.setSort(1000)                       # over the game's own pictures
            layer.setClearColorActive(True)
            layer.setClearColor((0.02, 0.019, 0.018, 1))
            layer.setClearDepthActive(True)
            root = NodePath("loading_screen")
            root.setDepthTest(False)
            root.setDepthWrite(False)
            lens = OrthographicLens()
            lens.setFilmSize(2, 2)
            lens.setNearFar(-100, 100)
            eye = Camera("loading_camera")
            eye.setLens(lens)
            layer.setCamera(root.attachNewNode(eye))
            screen = root.attachNewNode("loading_aspect")
            screen.setScale(1.0 / max(0.5, self.getAspectRatio()), 1, 1)
            font = self._loading_font()
            OnscreenText(parent=screen, text=spaced("MILES FROM LAUGHTER"), pos=(0, 0.06), scale=0.075,
                         fg=(0.85, 0.82, 0.78, 1), font=font)
            self._loading_text = OnscreenText(parent=screen, text="", pos=(0, -0.07), scale=0.034,
                                              fg=(0.55, 0.53, 0.50, 1), font=font, mayChange=True)
            cm = CardMaker("loading_bar")
            cm.setFrame(0.0, 1.0, -0.5, 0.5)
            back = screen.attachNewNode(cm.generate())
            back.setColor(0.16, 0.15, 0.14, 1)
            back.setPos(-0.45, 0, -0.14)
            back.setScale(0.9, 1, 0.006)
            back.setBin("fixed", 0)                 # always first...
            self._loading_bar = screen.attachNewNode(cm.generate())
            self._loading_bar.setColor(*BLOOD_TEXT)
            self._loading_bar.setPos(-0.45, 0, -0.14)
            self._loading_bar.setScale(0.001, 1, 0.006)
            self._loading_bar.setBin("fixed", 10)    # ...the red bar always on top of it (without this the
            # order was random at every start: sometimes the grey line covered the red one)
            self._loading = (layer, root)
            self.cam.node().setActive(False)   # nothing 3D is drawn until it is all built
        except Exception as exc:
            print(f"[start] no loading screen: {exc!r}")
            self._loading = None
            return
        self._loading_step("Starting...")

    @staticmethod
    def _loading_font():
        """Its own copy of the title font (the game's copy is loaded later; sharing one spoils it)."""
        here = os.path.dirname(os.path.abspath(__file__))
        for path in TITLE_FONTS:
            full = path if os.path.isabs(path) else os.path.join(here, path)
            if os.path.exists(full):
                try:
                    font = DynamicTextFont(Filename.fromOsSpecific(full))
                    if font.isValid():
                        font.setPixelsPerUnit(96)
                        return font
                except Exception:
                    pass
        return None   # Panda's own font

    def _loading_step(self, what, draw=True):
        """Next step of the start: remember how long the last one took and show the new one."""
        now = time.perf_counter()
        self._load_times.append((self._load_what, now - self._load_t))
        self._load_what, self._load_t = what, now
        if self._loading is None or not draw:
            return
        self._loading_text.setText(what)
        k = min(1.0, len(self._load_times) / self.LOAD_STEPS)
        self._loading_bar.setScale(max(0.001, 0.9 * k), 1, 0.006)
        self._draw_now()

    def _draw_now(self):
        try:   # draw one picture and show it at once (also keeps Windows from calling the game
            self.graphicsEngine.renderFrame()   # "Not responding" while it builds)
            self.graphicsEngine.flipFrame()
        except Exception:
            pass

    def _end_loading(self):
        if self._loading is not None:
            # the first pictures of the house are slow (the graphics card gets every texture and light
            # ready): they are made behind the loading screen, so the title screen then runs smoothly
            self._loading_step("Lighting the candles...")
            try:
                self.cam.node().setActive(True)
            except Exception:
                pass
            self._draw_now()
        self._loading_step("ready", draw=False)
        total = time.perf_counter() - self._load_t0
        parts = ",  ".join(f"{what.rstrip('.')} {t:.1f} s" for what, t in self._load_times if t >= 0.05)
        print(f"[start] ready after {total:.1f} s:  {parts}")
        if self._loading is not None:
            layer, root = self._loading
            self.win.removeDisplayRegion(layer)
            root.removeNode()
            self._loading = None
        try:
            self.cam.node().setActive(True)
        except Exception:
            pass

    def _start_title_menu(self):
        try:
            import menu as MENU
        except Exception as e:
            print(f"[menu] menu.py not found or broken ({e}): no title screen")
            return False
        from presentation import HELP_LINES
        self._pose_for_title(MENU)
        self.menu = MENU.TitleMenu(self, title=GAME_TITLE, tagline=f"{MAX_DAYS} days to get out",
                                   goal_lines=self._goal_lines(), help_lines=HELP_LINES,
                                   title_font=self.title_font, ui_font=self.ui_font)
        if not self.menu.start():
            self.menu = None
            return False
        return True

    def _pose_for_title(self, MENU):
        """The title screen shows the ground floor's monster with a hammer of its own (menu.HAMMER = the
        grip, menu.HAMMER_HEAD = the head, in the monster's frame): raised, and in this monster's fist."""
        spots = self.monster.title_pose()
        old = [getattr(MENU, n, None) for n in ("HAMMER", "HAMMER_HEAD")]
        try:
            if spots and all(len(p) == 3 for p in old):
                MENU.HAMMER, MENU.HAMMER_HEAD = (v if isinstance(p, (tuple, list)) else type(p)(*v)
                                                 for p, v in zip(old, spots))
        except TypeError:   # a menu.py without these two settings
            pass

    def _goal_lines(self):
        """The HOW TO PLAY text on the title screen (follows GATE_LOCKS and CABLE_CAR_ESCAPE)."""
        lines = [f"Get out of the haveli before your {MAX_DAYS} days are over.",
                 "The way out is the cellar gate to the back lawn." if GATE_LOCKS
                 else "The cellar gate to the back lawn stands open."]
        if "fuse" in GATE_LOCKS:
            lines.append("Its power lock needs the Power Fuse in the fuse box.")
        if "key" in GATE_LOCKS:
            lines.append("Its key is in the locker upstairs - the code is written in blood on a wall.")
        if "padlock" in GATE_LOCKS:
            lines.append("Smash its padlock with the hammer.")
        lines.append("Outside, fix the helicopter on the roof" + (" - or run the cable car." if CABLE_CAR_ESCAPE else "."))
        lines.append(f"Nothing leaves while {UPPER_MONSTER_NAME} lives: overload its core in the Server Room.")
        lines.append("Then both exits lock down. One hidden lever opens them: behind one of "
                     f"{2 * PHOTOS_PER_FLOOR} photographs, {PHOTOS_PER_FLOOR} downstairs and {PHOTOS_PER_FLOOR} upstairs.")
        lines.append(f"{UPPER_MONSTER_NAME} comes back after {int(LK.ULTRON_RETURNS // 60)} minutes - stronger. Be quick.")
        lines.append("They hear you. Hide when they come. Caught = the next day begins.")
        return lines

    def _menu_play(self):
        """PLAY on the title screen (the screen is black now): the intro, then Day 1."""
        if self.menu is not None:
            self.menu.stop()
            self.menu = None
        for k in self.keys:
            self.keys[k] = False
        self._recenter_mouse()
        if PLAY_INTRO_VIDEO and self._start_intro_movie():
            self.phase = "movie"
            self.hud_root.hide()
        else:
            self.phase = "intro"
            self._begin_day(reset_world=False, reset_actors=False)

    def _start_intro_movie(self):
        # intro_movie.py builds the whole scene in code, so no video file is needed any more
        path = next((p for p in INTRO_VIDEO_FILES if os.path.exists(p)), None)
        self.movie = IntroMovie(self, path)
        if not self.movie.start():
            self.movie = None
            return False
        return True

    def _finish_movie(self):
        """Intro video over (or skipped): black screen, "DAY 1", eyes open."""
        if self.menu is not None:   # never leave the title screen's camera and lights behind
            self.menu.stop()
            self.menu = None
            self._recenter_mouse()
        if self.movie is not None:
            self.movie.stop()
            self.movie = None
        self._begin_day(reset_world=False, reset_actors=False)

    def _start_pos(self):
        s = self.world.player_start
        return Vec3(s.x, s.y, EYE_HEIGHT)

    def _make_hud_panel(self, pos, scale_x, scale_y, color=(0.04, 0.04, 0.055, 0.78)):
        cm = CardMaker("hud_panel")
        cm.setFrame(-0.5, 0.5, -0.5, 0.5)
        card = self.hud_root.attachNewNode(cm.generate())
        card.setTransparency(True)
        card.setColor(color)
        card.setScale(scale_x, 1, scale_y)
        card.setPos(pos[0], 0, pos[1])
        return card

    def _setup_dark_ui(self):
        """Minimal HUD (presentation.MinimalHUD). Everything hangs under hud_root, so it can be
        hidden on the black screens."""
        self.hud_root = self.aspect2d.attachNewNode("hud")
        import presentation as PR
        if INVENTORY_SLOTS <= 1:   # one thing at a time: nothing to switch between
            PR.HELP_LINES = tuple(line for line in PR.HELP_LINES if line[1] != "switch item")
        self.hud = MinimalHUD(self, self.hud_root, self.ui_font, self.title_font)
        self.hud_prompt = self.hud.prompt      # main sets the interaction prompt every frame
        self.hud_message = self.hud.message
        self.hud_debug = None
        if SHOW_DEBUG_HUD:
            self.hud_debug = OnscreenText(parent=self.hud_root, text="", pos=(-1.48, 0.90), scale=0.03,
                                          fg=(0.8, 0.3, 0.3, 1), align=TextNode.ALeft, mayChange=True)

    def _show_help(self, on):
        if self.phase == "play":
            self.hud.show_help(hold=on)

    def show_message(self, text, seconds=4.0, color=(0.86, 0.84, 0.80, 1)):
        self.hud.show_message(text, seconds, color)

    def _set_key(self, key, state):
        self.keys[key] = state

    # ------------------------------------------------------------------ days
    def _begin_day(self, reset_world, reset_actors=True):
        """Black screen + "DAY N", then wake up on the Entrance Hall floor."""
        for k in self.keys:
            self.keys[k] = False
        self.keypad.close()
        self._leave_hiding_quietly()
        if self.takeoff is not None and hasattr(self.takeoff, "cleanup"):
            self.takeoff.cleanup()    # the cable car ride put lights on the monsters
        if getattr(self, "paranormal", None) is not None:
            self.paranormal.new_day(full=reset_world)
        for name in ("hum", "wind", "rotor"):
            self.sounds.stop(name)
        self.sounds.stop_all_voices()   # no monster breath / drag / fake knock left over
        self.sounds.stop("alarm")
        self._mon_snd = {}
        self._trick_queue = []
        self._hum_on = False
        self.scares.stop()
        self.scares.calm = max(self.scares.calm, 15.0)
        self.powers.new_day()
        self.house.new_day()
        self.film_ultron = None
        LK.cancel_overload(self.world)    # caught while the core burned: start it again
        for m in self.monsters:
            m.node.show()
        if reset_world:
            self.world.reset()
            self.scares.reset()
            self.monster2.downgrade()
            self.inventory = []
            self.sel = 0
            self._thrown = []
            self._seen_lawn = self._seen_roof = self._seen_station = self._seen_server = False
            self._lost_ultron = False
        self.takeoff = None
        if hasattr(self.character, "root"):
            self.character.root.show()
        self.world.pop_noise_events()
        if reset_actors:
            self.player.reset(self._start_pos())
            for m in self.monsters:
                if m.dead and not reset_world:
                    if self._lost_ultron:      # an ending moved it: lie down again where it died
                        m.node.setPos(m.pos)
                    continue                   # dead is dead: it lies where it fell
                m.start_delay = MONSTER_WAIT_FIRST_DAY if self.day == 1 else MONSTER_WAIT_LATER_DAYS
                m.reset()  # new random room for each monster (on its own floor)
            self._deal_weapons(new_game=self.day == 1)   # you died: they may have swapped weapons
        self.view_hammer.hide()
        self.last_noise_pos = None
        self._caught_shaken = False
        self.escaped = False
        self._scare_t = None
        self._scare_cut = False
        self.scare_flash.hide()
        self.film.static_flash(False, 0.0)
        self.film.grain_extra = 0.0
        self.fear = 0.0
        self.camLens.setFov(self._base_fov)
        self.hud.reset_room()
        if self.day == 1:
            self.sounds.play("boom", 0.55)
        self.character.release_camera(self.player.pos)  # camera back at the eyes for the wake-up
        self.character.reset()
        self.hud_prompt.setText("")
        self.show_message("", 0.0)
        self.fx.set_blood_level(self.day - 1)
        self.hud.set_day(self.day, MAX_DAYS)
        self.phase = "intro"
        self.hud_root.hide()
        self.fx.start_wake(self.day, MAX_DAYS)

    def _on_woke(self):
        self.phase = "play"
        self.hud_root.show()
        self._recenter_mouse()  # mouse moved during the black screen must not spin the view
        if self.day == 1:
            text = "You wake up on the cold floor of the haveli... find a way out."
            if WEAPONS and SHOW_WEAPONS_ON_WAKE and self._weapons:
                text += "  " + self._weapons_text()
            lost = [path for path, m in zip((MONSTER_MODEL, UPPER_MONSTER_MODEL), self.monsters)
                    if path and not os.path.basename(getattr(m, "_loaded_path", "") or "") == os.path.basename(path)]
            if lost:   # an old monster walks around instead: say why
                text = "MODEL NOT LOADED: " + ", ".join(lost) + "  - put the file there (see the console)."
            self.show_message(text, 12.0 if lost else (7.0 if WEAPONS else 5.0))
            self.hud.show_help(seconds=12.0)
        else:
            self.sounds.play("gasp", 0.8)
            W = self.world
            if W.ultron_returned:
                where = "the whole house" if VC.VECNA_UPSTAIRS else "the ground floor and the cellar"
                text = f"Day {self.day}. {MONSTER_NAME} walks {where}. {UPPER_MONSTER_NAME} owns the first floor."
                text += "  Find the lever." if W.lockdowns_active else "  Both ways out are open!"
            elif W.ultron_killed:
                text = f"Day {self.day}. Your head is pounding... {MONSTER_NAME} is still down here."
                text += "  The lockdown holds: find the lever." if W.lockdowns_active else "  Both ways out are open!"
            else:
                text = (f"Day {self.day}. Your head is pounding... {MONSTER_NAME} is still down here, "
                        f"{UPPER_MONSTER_NAME} upstairs.")
            st = W.get_lock_status()
            locks_done = any(st[k] for lock, k in (("padlock", "padlock_broken"), ("fuse", "power_on"),
                                                    ("key", "key_lock_open")) if lock in GATE_LOCKS)
            cable = CABLE_CAR_ESCAPE and (W.cc_powered or W.cc_handle or not W.heli_battery)
            if KEEP_PROGRESS_BETWEEN_DAYS and (locks_done or cable or W.heli_engine or W.heli_fuel or W.heli_key):
                text += "  Everything you found is still here."
            if WEAPONS and SHOW_WEAPONS_ON_WAKE and self._weapons:
                text += "\n" + self._weapons_text()
            self.show_message(text, 8.0)

    def _end_of_day(self):
        """Called when the screen has faded to black after the monster caught you."""
        self.scare_flash.hide()
        if self.day >= MAX_DAYS:
            self.phase = "game_over"
            self.hud_root.hide()
            self.fx.show_end(
                "GAME OVER",
                f"They caught you {MAX_DAYS} times. The haveli keeps you forever.\n\n"
                "SPACE   start again          ESC   quit",
                BLOOD_TEXT,
                from_black=True,
            )
            self.hud_prompt.setText("")
            return
        # like Granny: everything you carried falls where the monster caught you
        if KEEP_PROGRESS_BETWEEN_DAYS:
            p = self.player.pos
            level = self.world.level_of(p)
            for i, kind in enumerate(self.inventory):
                x, y = (p.x, p.y) if i == 0 else self.world.drop_point(p, i * 360.0 / len(self.inventory), 0.9)
                self.world.spawn_pickup(kind, x, y, level=level)
        self.inventory = []
        self.sel = 0
        self.day += 1
        self._begin_day(reset_world=not KEEP_PROGRESS_BETWEEN_DAYS)

    # ------------------------------------------------------------------ the monsters' weapons
    def _deal_weapons(self, new_game):
        """The hammer and the shotgun go to the two monsters. A new game: at random. After you die:
        they swap with WEAPON_SWAP_CHANCE."""
        if not WEAPONS:
            for m in self.monsters:
                weapons.attach(m, None)
            self._weapons = None
            return
        self._weapons_swapped = False
        if self.world.ultron_killed:   # nobody left to swap with: Vecna keeps what he has
            return
        if new_game or not self._weapons:
            kinds = ["hammer", "shotgun"]
            random.shuffle(kinds)
        else:
            kinds = list(self._weapons)
            if random.random() < WEAPON_SWAP_CHANCE:
                kinds.reverse()
                self._weapons_swapped = True
        self._weapons = tuple(kinds)
        for m, kind in zip(self.monsters, kinds):
            weapons.attach(m, kind)
            m.hold_weapon()   # into its fist
        print(f"[Weapons] {self.monster.name}: {kinds[0]}, {self.monster2.name}: {kinds[1]}"
              + ("  (swapped)" if self._weapons_swapped else ""))

    def _weapons_text(self):
        a, b = self.monster.name, self.monster2.name
        if self.world.ultron_killed:
            word = getattr(weapons, "label", lambda kind: kind)
            if self.world.ultron_returned:
                return f"{_cap(a)} has the {word(self._weapons[0])}, {b} the {word(self._weapons[1])}."
            return f"{_cap(a)} still has the {word(self._weapons[0])}. {_cap(b)} is dead."
        word = getattr(weapons, "label", lambda kind: kind)   # "gun" for THE PAN FLUTE
        wa, wb = (word(k) for k in self._weapons)
        if self._weapons_swapped:
            return f"They have swapped weapons: {a} now has the {wa}, {b} the {wb}."
        if self.day == 1:
            return f"{a[0].upper() + a[1:]} carries a {wa} downstairs... {b} has a {wb} upstairs."
        return f"{a[0].upper() + a[1:]} still has the {wa}, {b} the {wb}."

    def _play_monster_sounds(self):
        ear = Vec3(self.player.pos)
        for m in self.monsters:
            for name, pos, vol in m.sound_events:
                if m.level == min(1, self.world.level_of(ear)) or name == "gunshot":
                    self.sounds.play_at(name, pos, ear, vol, random.uniform(0.96, 1.04))
            m.sound_events.clear()

    def _update_shot_death(self, dt, m):
        """Shot: a white flash and the bang, you are thrown back and fall to the floor, the screen
        goes red, the one that shot you still aiming... then a hard cut to black."""
        if self._scare_t is None:
            self._scare_t = 0.0
            self._scare_cut = False
            self.keypad.close()
            self.show_message("", 0.0)
            self.hud.set_prompt("")
            self.hud_root.hide()
            self.scare_flash.show()
            self._scare_from = self.camera.getHpr(self.render)
            self._shot_from = Vec3(self.camera.getPos(self.render))
            away = Vec3(self._shot_from.x - m.pos.x, self._shot_from.y - m.pos.y, 0.0)
            if away.length() < 1e-3:
                away = Vec3(0, -1, 0)
            away.normalize()
            self._shot_away = away
            p = self.player.pos
            self._shot_floor = self.world.floor_height(p.x, p.y, p.z - EYE_HEIGHT)
            self._shot_landed = False
        self._scare_t += dt
        t = self._scare_t
        if self._scare_cut:
            return
        # the flash: white for a moment, then blood red
        if t < 0.07:
            self.scare_flash.setColor(1.0, 0.95, 0.85, 0.9)
        else:
            self.scare_flash.setColor(0.40, 0.0, 0.01, min(0.42, 0.15 + 0.35 * t))
        # thrown back, then down to the floor, rolled onto your side
        kb = _smooth01(min(1.0, t / 0.25))
        kf = _smooth01(max(0.0, min(1.0, (t - 0.22) / 0.55)))   # a moment to see it, then you go down
        pos = self._shot_from + self._shot_away * (0.55 * kb)
        pos.z = self._shot_from.z + (self._shot_floor + 0.22 - self._shot_from.z) * kf
        self.camera.setPos(self.render, pos)
        self._scare_aim.setPos(pos)
        self._scare_aim.lookAt(self.render, Point3(m.face_point() - Vec3(0, 0, 0.4)))   # its face AND the gun
        look = self._scare_aim.getHpr(self.render)
        shake = 4.0 * max(0.0, 1.0 - t / 0.4)
        self.camera.setHpr(self.render, look.x + random.uniform(-shake, shake),
                           look.y + 3.0 * kb * (1.0 - kf) + random.uniform(-shake, shake), 78.0 * kf)
        if t >= 0.6 and not self._shot_landed:
            self._shot_landed = True
            self.sounds.play("heavy_fall", 0.7, 0.8)   # you hit the floor
        self.film.static_flash(t < 0.12, 0.4 if t < 0.12 else 0.0)
        self.film.fear = 1.0
        self.film.grain_extra = 0.04
        if t >= SCARE_CUT * 0.85:   # hard cut to black
            self._scare_cut = True
            self.film.static_flash(False, 0.0)
            self.film.grain_extra = 0.0
            self.scare_flash.hide()
            self.camLens.setFov(self._base_fov)
            self.hud_root.hide()
            self.sounds.play("boom", 1.0)
            last = self.day >= MAX_DAYS
            self.fx.show_caught(f"{m.name.upper()} SHOT YOU", "for the last time" if last else "")

    def _update_view_hammer(self, t, m):
        """Hammer kill: the monster swings its OWN hammer at you (monster._hammer_attack moves the
        hammer / its arm). Here we only play the whoosh and the smash at the right moments."""
        if not m.swing_started:
            return False
        if not self._view_hammer_pivot:
            self._view_hammer_pivot = True
            self.sounds.play("hammer_swing", 1.0)
        if m.swing_hit and not self._hammer_landed:
            self._hammer_landed = True
            self._hammer_hit_t = t
            self.sounds.play("hammer_smash", 1.0)
            self.scare_flash.setColor(0.45, 0.0, 0.01, 0.9)
            self.film.static_flash(True, 0.6)
        return True

    # ------------------------------------------------------------------ hiding
    def _on_space(self):
        if self.phase == "movie":
            self._finish_movie()
        elif self.phase == "film":
            self._end_film()
        elif self.phase in ("game_over", "escaped"):
            self.restart_if_ended()

    def _enter_hiding(self, spot):
        m = self._here_monster()
        chased = (not self._away(m) and m.state in ("Chase", "Spotted", "Lunge", "Aim")
                  and (Vec3(m.pos.x, m.pos.y, 0) - spot["front"]).length() < SEEN_HIDING_RANGE)
        seen = chased and not HIDING_ALWAYS_SAFE
        self.hidden = spot
        self._hide_t = 0.0
        self._still_keys = {k: False for k in self.keys}
        # turn the player round: inside you look out into the room (player.update keeps using these)
        self.player.heading = s_h = spot["cam_hpr"].x
        self.player.pitch = spot["cam_hpr"].y
        self.camera.setHpr(self.render, s_h, spot["cam_hpr"].y, 0)
        for k in self.keys:
            self.keys[k] = False
        for n in spot["hide_nodes"]:
            n.hide()
        for other in self.monsters:
            other.set_player_hidden(spot["front"], seen and other is m)
        p = self.player.pos
        p.x, p.y = spot["front"].x, spot["front"].y
        spot_z = self.world.level_z(spot.get("level", 0))
        p.z = self.world.floor_height(p.x, p.y, spot_z) + EYE_HEIGHT
        self.fx.set_hide_view(spot["view"])
        floor = self.world.floor_height(spot["front"].x, spot["front"].y, spot_z)
        self.world.noise_events.append((Vec3(spot["front"].x, spot["front"].y, floor + 0.5), 0.25))
        if seen:
            self.show_message(f"You hide {spot['prompt']}... but {m.name} saw you!", 3.5, (0.85, 0.35, 0.30, 1))
        elif chased:
            self.show_message(f"You hide {spot['prompt']}... just in time. Don't move. {_cap(m.name)} is right outside.", 4.0)
        else:
            self.show_message(f"You hide {spot['prompt']}... stay here until {m.name} is gone.", 4.0)

    def _exit_hiding(self, dragged=False):
        s = self.hidden
        self._leave_hiding_quietly()
        if s is None:
            return
        p = self.player.pos
        p.x, p.y = s["front"].x, s["front"].y
        p.z = self.world.floor_height(p.x, p.y, self.world.level_z(s.get("level", 0))) + EYE_HEIGHT
        self.camera.setPos(self.render, p)
        # you come out looking where you were looking from inside
        self.player.pitch = 0.0
        self.camera.setHpr(self.render, self.player.heading, 0, 0)
        if dragged:
            self.show_message("", 0.0)
            self.sounds.play("gasp", 1.0, 1.1)
        else:
            floor = self.world.floor_height(p.x, p.y, p.z - EYE_HEIGHT)
            self.world.noise_events.append((Vec3(p.x, p.y, floor + 0.5), 0.2))
            self.show_message("You slip out of your hiding place...", 2.0)

    def _leave_hiding_quietly(self):
        if self.hidden is not None:
            for n in self.hidden["hide_nodes"]:
                n.show()
        self.hidden = None
        for m in self.monsters:
            m.clear_player_hidden()
        self.fx.set_hide_view(None)

    def _update_hiding(self, dt):
        s = self.hidden
        self._hide_t += dt

        # your eyes stay inside the hiding place: slow breathing, a shiver when it is close
        here = self._here_monster()
        d = (Vec3(here.pos.x, here.pos.y, 0) - s["front"]).length()
        fear = 0.0 if self._away(here) else max(0.0, 1.0 - d / 6.0)
        bob = 0.012 * math.sin(self._hide_t * 2.2)
        # mouse look (player.update moves player.heading / pitch) turns your head a little,
        # but never turns you round inside the hiding place
        base_h, base_p = s["cam_hpr"].x, s["cam_hpr"].y
        lim_h, lim_p = {"slats": (35.0, 14.0), "bed": (50.0, 6.0), "coffin": (30.0, 6.0)}.get(s["view"], (35.0, 10.0))
        dh = (self.player.heading - base_h + 180.0) % 360.0 - 180.0
        dh = max(-lim_h, min(lim_h, dh))
        dp = max(-lim_p, min(lim_p, self.player.pitch - base_p))
        self.player.heading, self.player.pitch = base_h + dh, base_p + dp
        self.camera.setPos(self.render, s["cam_pos"] + Vec3(0, 0, bob))
        j = 0.6 * fear
        self.camera.setHpr(self.render, base_h + dh + random.uniform(-j, j), base_p + dp + random.uniform(-j, j), 0)

        if here.pull_out:  # it found you: it drags you out...
            here.pull_out = False
            self._exit_hiding(dragged=True)

    def toggle_view(self):
        """[V] Switch between seeing your character from behind and looking through his eyes."""
        if self.phase != "play" or self._caught() or self.hidden is not None:
            return
        third = self.character.toggle_view()
        self.show_message("Third-person view  (press V for first person)" if third
                          else "First-person view  (press V for third person)", 2.0)

    def restart_if_ended(self):
        if self.phase == "movie":
            self._finish_movie()
            return
        if self.phase not in ("game_over", "escaped"):
            return
        self.day = 1
        self._begin_day(reset_world=True)

    # ------------------------------------------------------------------ actions
    def use_crank(self):
        if self.phase != "play" or self._caught() or self.keypad.is_open or self.hidden is not None:
            return
        self.last_noise_pos = self.player.pos
        self._here_monster().hear_noise(self.last_noise_pos)
        self.player.trigger_shake(0.025, 0.22)
        self.sounds.play("crank", 0.9)
        self.show_message("The crank rattles... it can be heard far away.", 2.5)

    def interact(self):
        if self.phase != "play" or self._caught() or self.keypad.is_open or self.scares.holding:
            return
        if self.hidden is not None:
            self._exit_hiding()
            return
        p = self.player.pos

        # 1. Nearest pickup. Batteries go straight into the flashlight; anything else goes with
        #    the rest of your things and into your hand. When you carry INVENTORY_SLOTS things
        #    already (with 1: whenever your hand is full), the one in your hand is left right there
        #    (swap, like Granny).
        item = self._pickup_for_e(p)
        if item is not None:
            x, y = item["pos"].x, item["pos"].y
            self.world.remove_pickup(item)
            self.sounds.play("item_drop", 0.35, 1.35)
            if item["kind"] == "battery":
                self.player.battery = min(100.0, self.player.battery + 45.0)
                self.show_message(f"Picked up: {item['label']}")
            else:
                left = self._carry(item["kind"])
                if left is not None:
                    self.world.spawn_pickup(left, x, y, level=item.get("level", 0))
                    if INVENTORY_SLOTS <= 1:
                        self.show_message(f"Picked up: {item['label']}   (left the {self.world.item_label(left)} here)")
                    else:
                        self.show_message(f"Picked up: {item['label']}   (no room: left the {self.world.item_label(left)} here)")
                else:
                    self.show_message(f"Picked up: {item['label']}")
            self._here_monster().wake()  # the first pickup on a floor wakes that floor's monster
            return

        # 2. Doors, the 3 gate locks, fuse box, safe and the writing on the wall
        #    (everything you carry counts, not only the thing in your hand)
        res = self.world.interact(p, self._hand())
        if not res:
            return
        if res["consume"] and res["consume"] in self.inventory:
            self._lose(res["consume"])
        if res["give"]:
            left = self._carry(res["give"])
            if left is not None:  # no room: the one in your hand goes down at your feet
                x, y = self.world.drop_point(self.player.pos, self.camera.getH(self.render))
                self.world.spawn_pickup(left, x, y, level=self.world.level_of(self.player.pos))
        if res["event"] == "open_keypad":
            self.keypad.open()
            return
        if res["event"] in ("takeoff", "cable_ride"):    # the last gate: never while Ultron lives / locked down
            block = LK.escape_block(self.world)
            if block:
                self.show_message(block, 6.0)
                return
        if res["event"] == "takeoff":
            self._start_takeoff()
            return
        if res["event"] == "cable_ride":
            self._start_cable_ride()
            return
        if res["event"] == "cc_power":
            self.player.trigger_shake(0.03, 0.6)
        if res["event"] == "hide":
            self._enter_hiding(res["spot"])
            return
        if res["event"] in ("hammer_hit", "padlock_broken"):
            self.player.trigger_shake(0.035, 0.25)
        if res["gate_opening"]:
            self.player.trigger_shake(0.02, 1.2)
        if res["event"] in ("breaker", "lever"):
            self.player.trigger_shake(0.03, 0.4)
        if res["event"] == "painting" and not res["painting"]["lever"]:
            if self.scares.checked(res["painting"]):
                self.show_message("", 0.0)
                return    # something else is behind this one...
            self.powers.signal(self.player.pos, "photo")   # the wrong one: he felt it
        if res["event"] == "overload":      # the whole house hears the core: Vecna comes, wherever he is
            self.monster.wake()
            if not self.powers.signal(Vec3(LK.TERMINAL[0] - 1.5, LK.TERMINAL[1], 1.7), "overload", sure=True):
                self.monster.hear_noise(Vec3(LK.TERMINAL[0] - 1.5, LK.TERMINAL[1], 0.0))
        if res["event"] in ("panel", "overload", "escape_blocked", "lever"):
            self.show_message(res["message"], 7.0)
            return
        if res["message"]:
            self.show_message(res["message"], 7.0 if res["event"] == "read_code" else 4.0)

    # ------------------------------------------------------------------ the things you carry
    @property
    def held(self):
        """The item in your hand (shown in the hand and in the HUD), or None."""
        if not self.inventory:
            return None
        return self.inventory[min(self.sel, len(self.inventory) - 1)]

    def _carry(self, kind):
        """Add an item to what you carry and put it in your hand. Returns the item that had to be
        left behind because you could not carry any more (or None)."""
        left = None
        if len(self.inventory) >= INVENTORY_SLOTS:
            left = self.held
            self._lose(left)
        self.inventory.append(kind)
        self.sel = len(self.inventory) - 1
        return left

    def _lose(self, kind):
        """Take one item away from what you carry (used up, thrown or dropped)."""
        if kind not in self.inventory:
            return
        i = self.inventory.index(kind)
        self.inventory.pop(i)
        if i < self.sel or self.sel >= len(self.inventory):
            self.sel = max(0, self.sel - 1)

    def _can_switch(self):
        return self.phase == "play" and not self._caught() and not self.keypad.is_open

    def cycle_item(self, step):
        """[Q] / mouse wheel: the next (or previous) thing you carry goes into your hand."""
        if len(self.inventory) < 2 or not self._can_switch():
            return
        self.sel = (self.sel + step) % len(self.inventory)
        self.sounds.play("item_drop", 0.12, 1.8)

    def select_item(self, i):
        """[1]..[6]: put that item in your hand."""
        if i >= len(self.inventory) or i == self.sel or not self._can_switch():
            return
        self.sel = i
        self.sounds.play("item_drop", 0.12, 1.8)

    def _hand(self):
        return set(self.inventory)

    def _pickup_for_e(self, p):
        """The item [E] picks up, or None. When the thing in your hand is what the spot you stand at
        needs (the spanner at the battery box, the battery at the cable car machine, the fuse at the
        fuse box...), [E] uses it there instead of swapping it for something lying nearby."""
        item = self._nearest_pickup(p)
        if item is not None:   # right in front of a painting / the lever / a breaker: that first
            d = math.hypot(item["pos"].x - p.x, item["pos"].y - p.y)
            if any(math.hypot(t[1].x - p.x, t[1].y - p.y) <= min(t[2], d) for t in LK.targets(self.world, p)):
                return None
        if item is None or item["kind"] == "battery" or not self.inventory:
            return item
        with_hand = self.world.get_interact_prompt(p, self._hand())
        if with_hand and with_hand != self.world.get_interact_prompt(p, set()):
            return None
        return item

    def _nearest_pickup(self, p, reach=3.0):
        best, best_d = None, reach
        level = self.world.level_of(p)
        for item in self.world.pickups:
            if item.get("level", 0) != level or item.get("flying"):
                continue  # never through the floor / ceiling, never in mid-air
            d = (item["pos"] - p).length()
            if d < best_d:
                best, best_d = item, d
        return best

    def throw_held(self):
        """[G] Throw the item in your hand. It flies in an arc (look up to throw it farther), lands on
        the floor and can be picked up again. The clatter brings the monster on that floor to the
        spot where it landed - so you can also throw something to lure the monster away."""
        kind = self.held
        if (kind is None or self.phase != "play" or self._caught() or self.keypad.is_open
                or self.hidden is not None):
            return
        level = self.world.level_of(self.player.pos)
        heading = self.camera.getH(self.render)
        pitch = self.camera.getP(self.render)
        reach = THROW_RANGE * max(0.35, min(1.0, 0.6 + pitch / 50.0))
        reach = min(reach, HEAVY_THROW.get(kind, THROW_RANGE))
        x, y = self.world.throw_point(self.player.pos, heading, reach)
        self._lose(kind)
        item = self.world.spawn_pickup(kind, x, y, level=level)
        node = item["node"]
        end_pos, end_hpr = node.getPos(self.render), node.getHpr()
        q = self.camera.getQuat(self.render)
        start = self.camera.getPos(self.render) + q.getForward() * 0.45 + q.getRight() * 0.18 - Vec3(0, 0, 0.3)
        dist = (Vec3(end_pos.x, end_pos.y, 0) - Vec3(start.x, start.y, 0)).length()
        item["flying"] = True
        if item.get("glint") is not None:
            item["glint"].hide()
        node.setPos(self.render, start)
        self._thrown.append({
            "item": item, "start": Vec3(start), "end": Vec3(end_pos), "hpr": Vec3(end_hpr),
            "t": 0.0, "dur": 0.2 + dist / 11.0, "arc": 0.25 + dist * 0.12,
            "spin": random.choice((-1, 1)) * random.uniform(500.0, 800.0) * (0.3 if kind == "engine" else 1.0),
            "level": level,
        })
        self.sounds.play("item_drop", 0.18, 1.9)  # a soft swish as it leaves your hand
        self.player.trigger_shake(0.008, 0.12)

    def _update_thrown(self, dt):
        """Move the thrown items along their arc; when one lands it clatters (the monster hears it)."""
        still = []
        for fly in self._thrown:
            item = fly["item"]
            node = item["node"]
            if node.isEmpty() or item not in self.world.pickups:
                continue  # the world was reset under it
            fly["t"] += dt
            k = min(1.0, fly["t"] / fly["dur"])
            pos = fly["start"] + (fly["end"] - fly["start"]) * k
            pos.z += fly["arc"] * 4.0 * k * (1.0 - k)
            node.setPos(self.render, pos)
            if k < 1.0:
                node.setHpr(fly["hpr"].x + fly["spin"] * fly["t"], fly["hpr"].y + fly["spin"] * 0.6 * fly["t"], 0)
                still.append(fly)
                continue
            # landed
            node.setHpr(fly["hpr"])
            item["flying"] = False
            if item.get("glint") is not None:
                item["glint"].show()
            heavy = item["kind"] in HEAVY_THROW
            if self.sounds.sfx.get("heavy_fall") is not None:   # the falling sound (assets/sfx/heavy_fall.wav)
                self.sounds.play_at("heavy_fall", fly["end"], self.player.pos, 1.0 if heavy else 0.55,
                                    random.uniform(0.92, 1.0) if heavy else random.uniform(1.25, 1.45))
            else:
                self.sounds.play_at("item_drop", fly["end"], self.player.pos, 1.0, 0.75 if heavy else random.uniform(0.9, 1.1))
            self.world.noise_events.append((Vec3(fly["end"].x, fly["end"].y, fly["end"].z + 0.3),
                                            THROW_NOISE * (1.2 if heavy else 1.0)))
        self._thrown = still

    def _on_keypad_result(self, ok):
        if ok:
            self.show_message("CLICK! The safe door swings open.", 3.0, (0.55, 1.0, 0.6, 1))
        else:
            self.player.trigger_shake(0.015, 0.2)
            self.show_message("Wrong code...", 2.0, (1.0, 0.35, 0.3, 1))

    def _recenter_mouse(self):
        # so the camera doesn't jump when mouse-look starts again after the keypad
        if self.win is not None and hasattr(self.win, "movePointer"):
            self.win.movePointer(0, self.win.getXSize() // 2, self.win.getYSize() // 2)

    def _hear_world_noises(self):
        """Hammer hits, the gate, sparks... the monster hears them if it is close enough."""
        for pos, loudness in self.world.pop_noise_events():
            p = Vec3(pos)
            if self.world.in_safe_zone(p) or self.world.level_of(p) > 1:
                continue  # nothing hears you on the roof or out in the lawn
            for m in self.monsters:  # only a monster on that floor hears it
                if m.level == self.world.level_of(p) and (Vec3(pos) - m.pos).length() <= HEARING_RANGE * loudness:
                    self.last_noise_pos = Vec3(pos)
                    m.hear_noise(self.last_noise_pos)

    # ------------------------------------------------------------------ the ending: the helicopter
    def _start_takeoff(self):
        self.phase = "takeoff"
        self.hud_root.hide()
        self.keypad.close()
        self.film.fear = 0.0
        self.fear = 0.0
        self.camLens.setFov(self._base_fov)
        if hasattr(self.character, "root"):
            self.character.root.hide()  # you are inside the helicopter now
        self._ending = "heli"
        if self.paranormal is not None:
            self.paranormal.suspend()
        self.sounds.stop_all_voices()
        self._bury_ultron()
        self.takeoff = RT.Takeoff(self, self.world, self.monsters, self.sounds)

    def _start_cable_ride(self):
        """The lever is pulled: the cable car ending (cablecar.Ride)."""
        self.phase = "takeoff"
        self.hud_root.hide()
        self.keypad.close()
        self.film.fear = 0.0
        self.fear = 0.0
        self.camLens.setFov(self._base_fov)
        if hasattr(self.character, "root"):
            self.character.root.hide()  # the camera takes over
        self._ending = "cable"
        if self.paranormal is not None:
            self.paranormal.suspend()
        self.sounds.stop_all_voices()
        self._bury_ultron()
        # Ultron is dead: the one that leaps after the gondola is Vecna now
        order = (self.monster2, self.monster) if self.monster2.dead else self.monsters
        if self.monster2.dead and self.monster.left_arm is None:
            self.monster._mannequin_joints()     # the ride turns the arms of the one that leaps
        self.takeoff = CC.Ride(self, self.world, order, self.sounds, self.player)

    def _bury_ultron(self):
        """The endings were made for two living monsters: the dead one is not in them."""
        self.scares.stop()
        self.sounds.stop("alarm")
        self._lost_ultron = self.monster2.dead
        self.house.clear()
        self.powers._show_ghost(0.0)
        self._house_light(1.0)
        self.film.static_flash(False, 0.0)
        self.film.grain_extra = 0.0
        if self.monster2.dead:
            self.monster2.node.setHpr(0, 0, 0)
            self.monster2.node.hide()

    # ------------------------------------------------------------------ Ultron dies: a short film, then the lockdown
    def _start_film(self):
        """Everything stands still while a short film runs."""
        self.phase = "film"
        self.hud_root.hide()
        self.keypad.close()
        self.scares.stop()
        self.house.clear()
        self.powers._show_ghost(0.0)
        self.fear = self.film.fear = 0.0
        self.film.grain_extra = 0.0
        self.camLens.setFov(self._base_fov)
        self.fx.set_hide_view(None)
        if hasattr(self.character, "root"):
            self.character.root.hide()
        self.sounds.stop_all_voices()
        self._mon_snd = {}
        self._house_light(1.0)

    def _reboot(self, dt):
        """The clock to Ultron's return: only while you play; never in the middle of something."""
        W = self.world
        if W.ultron_timer is None or W.ultron_returned or not self.monster2.dead:
            return
        before = W.ultron_timer
        W.ultron_timer = max(0.0, before - dt)
        for mark, text in ((60.0, "Far above you something hums. ULTRON IS REBOOTING - one minute."), (10.0, "ULTRON:  SYSTEM  RESTORED  90 %...")):
            if before > mark >= W.ultron_timer:
                self.sounds.play("glitch", 0.6)
                self.show_message(text, 4.0, (1.0, 0.42, 0.36, 1))
        if W.ultron_timer > 0.0 or self.scares.kind is not None or self.keypad.is_open or self.world.gate_state == "opening":
            return
        W.ultron_returned = True
        self._start_film()
        self.film_ultron = TF.RebirthFilm(self, W, self.monster2)

    def _ultron_back(self):
        u = self.monster2
        weapons.attach(u, "shotgun")            # stronger: always the gun now
        self._weapons = (self._weapons[0], "shotgun") if self._weapons else None
        u.revive()
        u.hold_weapon()
        self.house.new_day()
        self.show_message(f"{UPPER_MONSTER_NAME.upper()} IS BACK - stronger. The first floor obeys him: doors, light, floor.\n"
                          "The ways out don't need his death any more. Find the lever and get out.", 9.0)

    def _house_light(self, k):
        """How much of the house's own faint light is left (1 = all)."""
        if abs(k - self._house_k) < 0.004:
            return
        self._house_k = k
        for light, c in (self._alight, self._dlight):
            light.setColor(Vec4(c.x * k, c.y * k, c.z * k, 1))

    def _update_house_light(self):
        k = 1.0
        a = self.powers.aura
        if a > 0.05 and random.random() < 0.5 * a:
            k = 1.0 - 0.75 * a * random.random()
        te = self.world.tech
        if te is not None and te["dark"] > 0.0 and self.world.level_of(self.player.pos) == 1:
            k = min(k, 0.12)
        if self.scares.kind is not None:
            k = min(k, 1.0 - 0.97 * self.scares.dark)
        self._house_light(k)

    def _story(self):
        for event in self.world.story_events:
            if event == "ultron_killed":
                self.monster2.die()
                self._start_film()
                self.scares.reset()
                self.film_ultron = LK.DeathFilm(self, self.world, self.monster2)
                break
            elif event == "lockdown_lifted":
                self.sounds.stop("alarm")
                self.scares.stop()
        self.world.story_events.clear()

    def _end_film(self):
        """Back to your own eyes in the Server Room."""
        if self.film_ultron is None:
            return
        back = isinstance(self.film_ultron, TF.RebirthFilm)
        self.film_ultron.stop()
        self.film_ultron = None
        self.phase = "play"
        self.hud_root.show()
        if hasattr(self.character, "root"):
            self.character.root.show()
        if self.hidden is not None:
            self.fx.set_hide_view(self.hidden["view"])
        self.character.release_camera(self.player.pos)
        self._recenter_mouse()
        if back:
            self._ultron_back()
            return
        self.world.lk["t"] = 0.0      # the alarm is loud from now on
        self.show_message(f"{UPPER_MONSTER_NAME.upper()} IS DEAD.  But the house locks down: helicopter and cable car are "
                          "sealed.\nFollow the red arrows to the Basement.", 9.0)

    def _update_lockdown(self, dt):
        """The alarm: red light and a siren from the panel in the Basement (you hear where it is)."""
        W = self.world
        on = W.lockdowns_active
        keep_few(W)              # only 3 photographs on each floor (scares.PHOTOS_PER_FLOOR)
        k = LK.alarm_light(W) if on and not W.in_safe_zone(self.player.pos) else 0.0
        self.alarm_light.setColor((0.42 * k, 0.012 * k, 0.008 * k, 1))
        at = Vec3(LK.PANEL[0], LK.PANEL[1], W.BASEMENT_Z + 2.0)
        if on:
            vol = 0.34 if W.lk["t"] < LK.ALARM_LOUD else 0.05
            if self.scares.kind is not None:
                vol *= 0.0 if self.scares.silent else 0.3     # dead silence before the face
            if not self.sounds.looping("alarm"):
                self.sounds.loop("alarm", vol, 1.0, pos=at)
            self.sounds.set_loop("alarm", vol, 1.0, pos=at)

    def _finish_takeoff(self):
        self.escaped = True
        self.phase = "escaped"
        if self._ending == "cable":
            text = (f"You crossed the valley by cable car on day {self.day}...\n"
                    f"{MONSTER_NAME if self.monster2.dead else UPPER_MONSTER_NAME} followed you, and the valley took him.")
        else:
            text = f"You flew away from the haveli on day {self.day}... and {MONSTER_NAME if self.monster2.dead else 'they'} could only watch."
        self.fx.show_end("YOU ESCAPED", text + "\n\nSPACE   play again          ESC   quit",
                         (0.88, 0.85, 0.80, 1), from_black=False)

    def _update_places(self):
        """First time in the lawn / on the roof: a hint. The engine is heavy: you walk slower."""
        p = self.player.pos
        sec = self.world.get_current_section(p)
        if not self._seen_lawn and sec in ("Lawn", "Lawn Store Room"):
            self._seen_lawn = True
            self.show_message("Cold air... the back lawn. They never come out here. Something sits in that store room.", 6.0)
        if not self._seen_station and sec == "Cable Car Station":
            self._seen_station = True
            self.show_message("An old cable car station on the edge of the cliff! The machine is dead and the "
                              "lever has no handle.", 6.0)
        if not self._seen_roof and sec == "Roof":
            self._seen_roof = True
            missing = self.world.heli_missing()
            text = "A helicopter on the roof!"
            if missing:
                text += " But it has no " + ", no ".join(m.replace("an ", "").replace("a ", "") for m in missing) + "."
            self.show_message(text + " Up here they can't get you.", 6.0)
        walk, sprint = self._walk_speeds
        heavy = [k for k in HEAVY_ITEMS if k in self.inventory]   # heavy even when not in your hand
        if heavy:   # you can't run with it: Shift only makes you stagger slower
            walk *= HEAVY_WALK
            sprint = walk * HEAVY_RUN
            if self.keys.get("shift") and (self.keys.get("w") or self.keys.get("a") or self.keys.get("s")
                                           or self.keys.get("d")) and not self._told_heavy_run:
                self._told_heavy_run = True
                what = "The engine is" if "engine" in heavy else "The battery is"
                self.show_message(f"{what} too heavy to run with - you can only stagger along.", 4.0)
        if self.paranormal is not None:
            k = self.paranormal.speed_factor   # MIND very low: heavy legs
            walk, sprint = walk * k, sprint * k
        k = self.powers.speed_factor * self.house.speed_factor   # Vecna's curse, Ultron's floor
        self.player.walk_speed, self.player.sprint_speed = walk * k, sprint * k
        inside = sec == "Server Room"
        self.world.lk["in_room"] = inside and not self._caught()   # caught: the core stops burning
        if inside and not self._seen_server:
            self._seen_server = True
            if not self.world.ultron_killed:
                self.show_message(f"The Server Room. {UPPER_MONSTER_NAME} lives in these machines: 3 breakers protect its core. "
                                  "Switch them off, then overload the core.", 7.0)

    def _update_station_hum(self):
        """The cable car machine hums while the battery is in it (louder the closer you are)."""
        on = CABLE_CAR_ESCAPE and self.world.cc_powered
        machine = Vec3(CC.MACHINE[0], CC.MACHINE[1], 1.0)
        if on and not self._hum_on:
            self.sounds.loop("hum", 0.0, 1.0, pos=machine)
        elif not on and self._hum_on:
            self.sounds.stop("hum")
        self._hum_on = on
        if on:
            d = (Vec3(CC.MACHINE[0], CC.MACHINE[1], 1.0) - self.player.pos).length()
            self.sounds.set_loop("hum", max(0.0, 0.55 * (1.0 - d / 30.0)), 1.0, pos=machine)

    # ------------------------------------------------------------------ the two monsters
    def _caught(self):
        return any(m.caught for m in self.monsters)

    def _catcher(self):
        """The monster that caught you (or the one on your floor)."""
        for m in self.monsters:
            if m.caught:
                return m
        return self._here_monster()

    def _here_monster(self):
        """The monster on the player's floor (two of them: the one that hunts you, else the nearer one)."""
        level = min(1, self.world.level_of(self.player.pos))
        here = [m for m in self.monsters if m.level == level and not m.dead]
        if here:
            return min(here, key=lambda m: (m.state not in ("Chase", "Spotted", "Aim", "Lunge", "Caught"), (m.pos - self.player.pos).length()))
        return self.monsters[level]

    def _away(self, m):
        """Dead, or on the other floor now: no fear, no glow, no shaking because of this one."""
        return m.dead or m.level != min(1, self.world.level_of(self.player.pos))

    # ------------------------------------------------------------------ sounds
    def _play_world_sounds(self):
        """Doors (yours and the ones the monster opens), hammer, fuse, keys, the gate."""
        ear = Vec3(self.player.pos)
        for name, pos, vol, rate in self.world.pop_sound_events():
            self.sounds.play_at(name, Vec3(pos), ear, vol, rate)

    def _update_footsteps(self, dt, moved):
        p = Vec3(self.player.pos.x, self.player.pos.y, 0.0)
        last, self._last_step_pos = self._last_step_pos, p
        if not moved or last is None or self.hidden is not None or dt <= 0.0:
            self._step_dist = 0.0
            return
        d = (p - last).length()
        if d > 2.0:  # teleported (new day, hiding...), not a step
            return
        heavy = any(k in self.inventory for k in HEAVY_ITEMS)
        running = not heavy and d / dt > WALK_SPEED * 1.12
        self._step_dist += d
        if self._step_dist >= (2.1 if running else (1.3 if heavy else 1.7)):
            self._step_dist = 0.0
            if running:
                self.sounds.play("footstep_run", random.uniform(0.45, 0.6), random.uniform(0.92, 1.08))
            elif heavy:   # slow, heavy steps under the load
                self.sounds.play("footstep_walk", random.uniform(0.4, 0.5), random.uniform(0.78, 0.88))
            else:
                self.sounds.play("footstep_walk", random.uniform(0.28, 0.4), random.uniform(0.9, 1.1))

    def _update_monster_sounds(self, dt):
        """Left / right: the monsters' heavy footsteps from where they walk (faintly through the floor
        from the other storey), their breathing / growl when one is close, the ground floor's monster
        dragging its feet. You can tell where it is with your eyes shut."""
        if dt <= 0.0 or not hasattr(self.sounds, "play_ear"):
            return
        ear = Vec3(self.player.pos)
        mine = min(1, self.world.level_of(ear))
        for m in self.monsters:
            if m.dead:
                continue
            key = id(m)
            p = Vec3(m.pos)
            st = self._mon_snd.get(key)
            if st is None:
                st = self._mon_snd[key] = {"last": p, "dist": 0.0}
            moved = math.hypot(p.x - st["last"].x, p.y - st["last"].y)
            st["last"] = p
            if moved > 2.0 or m.node.isHidden():   # a new day put it somewhere else / not in the game now
                moved = 0.0
            speed = moved / dt
            same = m.level == mine
            flat = math.hypot(p.x - ear.x, p.y - ear.y)
            # footsteps: a heavy step every stride; running: quicker, lighter ones
            if MONSTER_STEPS and speed > 0.3:
                st["dist"] += moved
                run = speed > 3.0
                if st["dist"] >= (1.5 if run else 1.25):
                    st["dist"] = 0.0
                    deep = 0.85 if m is self.monster2 else 1.0          # the machine upstairs: deeper, metal
                    vol, rate = 0.0, deep
                    if same:
                        vol = 0.95
                    elif flat < 14.0:                             # the other storey: through the floor
                        vol, rate = 0.35, deep * 0.8
                    if vol > 0.0:
                        self.sounds.play_at("monster_run" if run else "monster_step", p + Vec3(0, 0, 0.05), ear, vol,
                                            rate * random.uniform(0.94, 1.06), voice=f"step{key}")
            else:
                st["dist"] = 0.0
            # breathing / growling: only close by, from its side (quieter while it sleeps)
            breath = 0.0
            if MONSTER_BREATH_DIST > 0.0 and same and flat < MONSTER_BREATH_DIST and not m.node.isHidden():
                breath = 0.9 * (1.0 - flat / MONSTER_BREATH_DIST) ** 1.2 * (0.55 if m.state == "Dormant" else 1.0)
            self._monster_loop("breath", key, breath, m.face_point(), 0.9 if m is self.monster2 else 1.0)
            # dragging its feet: the ground floor's monster while it walks
            drag = 0.0
            if MONSTER_DRAG and m is self.monster and same and 0.3 < speed < 3.0 and flat < 18.0:
                drag = 0.5 * (1.0 - flat / 18.0) ** 2
            self._monster_loop("drag", key, drag, p + Vec3(0, 0, 0.1), 1.0)

    def _monster_loop(self, name, key, volume, pos, rate):
        voice = f"{name}{key}"
        playing = self.sounds.looping(name, voice)
        if volume > 0.01:
            if playing:
                self.sounds.set_loop(name, volume, rate, pos=pos, voice=voice)
            else:
                self.sounds.loop(name, volume, rate, pos=pos, voice=voice)
        elif playing:
            self.sounds.stop(name, voice=voice)

    def _update_sound_tricks(self, dt):
        """Now and then knocking, or footsteps walking past, on the OTHER side from where a monster
        really is (so you can't be sure which one is real). Not while one hunts you."""
        ear = Vec3(self.player.pos)
        for item in list(self._trick_queue):   # the steps of a fake walk come one after the other
            item[0] -= dt
            if item[0] <= 0.0:
                self._trick_queue.remove(item)
                self.sounds.play_at(item[1], item[2], ear, item[3], item[4], voice="trick")
        if not SOUND_TRICKS or self.phase != "play" or self._caught() or not hasattr(self.sounds, "play_ear"):
            return
        self._trick_t -= dt
        if self._trick_t > 0.0:
            return
        self._trick_t = random.uniform(*SOUND_TRICK_EVERY)
        mine = min(1, self.world.level_of(ear))
        if self.fear > 0.5 or any(m.state in ("Chase", "Spotted", "Aim", "Lunge") for m in self.monsters):
            return
        floor = ear.z - EYE_HEIGHT
        real = [m for m in self.monsters if m.level == mine and m.state not in ("Dormant", "Dead")]
        if real:   # the other side from the real one (more or less)
            m = min(real, key=lambda mm: (mm.pos - ear).length())
            ang = math.atan2(ear.y - m.pos.y, ear.x - m.pos.x) + math.radians(random.uniform(-40.0, 40.0))
        else:
            ang = random.uniform(0.0, 2.0 * math.pi)
        d = random.uniform(4.5, 8.0)
        x0, x1, y0, y1 = self.world.bounds
        pos = Vec3(max(x0, min(x1, ear.x + math.cos(ang) * d)), max(y0, min(y1, ear.y + math.sin(ang) * d)), floor)
        if random.random() < 0.55:   # knocking on a door / wall over there
            self._trick_queue.append([0.0, "knock", pos + Vec3(0, 0, 1.3), 0.75, random.uniform(0.92, 1.06)])
            if random.random() < 0.4:
                self._trick_queue.append([1.7, "knock", pos + Vec3(0, 0, 1.3), 0.6, random.uniform(0.9, 1.0)])
        else:                        # footsteps walking past over there
            side = Vec3(-math.sin(ang), math.cos(ang), 0.0) * random.choice((-0.75, 0.75))
            for k in range(random.randint(4, 6)):
                self._trick_queue.append([k * 0.62, "monster_step", pos + side * k, 0.55, random.uniform(1.0, 1.1)])

    def _update_whispers(self, dt):
        """Now and then something whispers in the dark (not while it is chasing you)."""
        if self.phase != "play" or self._caught():
            return
        self._whisper_t -= dt
        if self._whisper_t <= 0.0:
            self._whisper_t = random.uniform(40.0, 90.0)
            if self.fear < 0.35:
                rate = random.uniform(0.88, 1.04)
                if not WHISPERS_IN_ONE_EAR or not hasattr(self.sounds, "play_ear"):
                    self.sounds.play("whisper", random.uniform(0.3, 0.5), rate)
                elif random.random() < 0.7:     # right beside one ear; turn round: nothing there
                    self.sounds.play_ear("whisper", random.choice((-1, 1)), random.uniform(0.35, 0.55), rate)
                else:                           # or something breathing into one ear
                    self.sounds.play_ear("breath", random.choice((-1, 1)), random.uniform(0.3, 0.45), rate)

    def _measure(self, dt):
        """How fast you really move (walls count), and where you are, for the doors and the eyes upstairs."""
        p = Vec3(self.player.pos)
        if self._pos_before is not None and dt > 1e-4:
            v = (p - self._pos_before) / dt
            v.z = 0.0
            self.player_vel = v if v.length() < 12.0 else Vec3(0, 0, 0)
            self.player_speed += (self.player_vel.length() - self.player_speed) * min(1.0, dt * 8.0)
        self._pos_before = p
        self.world.lk["eyes_on"] = p
        self.world.lk["bodies"] = [p] + [m.pos for m in self.monsters if not m.dead]

    def _apply_floor_height(self):
        """Keep the player's eyes EYE_HEIGHT above the floor (stairs down to the cellar)."""
        p = self.player.pos
        target = self.world.floor_height(p.x, p.y, p.z - EYE_HEIGHT) + EYE_HEIGHT
        dz = target - p.z
        if abs(dz) > 1e-4:
            p.z = target
            self.camera.setZ(self.render, self.camera.getZ(self.render) + dz)

    def _update_jumpscare(self, dt):
        """Caught: the camera whips to the monster's face and zooms in, static flickers, a
        scream... then a hard cut to black with its name (see SCARE_CUT / SCARE_DURATION).
        The shotgun one shoots you instead (_update_shot_death); the hammer one smashes you."""
        catcher = self._catcher()
        if catcher.kill_by == "shotgun":
            self._update_shot_death(dt, catcher)
            return
        if self._scare_t is None:
            self._view_hammer_pivot = None
            self._hammer_landed = False
            self._hammer_hit_t = 0.0
            self._scare_t = 0.0
            self._scare_from = self.camera.getHpr(self.render)
            self._scare_cut = False
            self.scare_flash.show()
            self.keypad.close()
            self.show_message("", 0.0)
            self.hud.set_prompt("")
            self.hud_root.hide()  # nothing on screen but its face
            self.sounds.play("sting", 1.0)
        self._scare_t += dt
        t = self._scare_t
        if self._scare_cut:
            return

        shake = 0.16 * max(0.0, 1.0 - t / 1.2) + 0.02
        face = self._catcher().face_point() + Vec3(
            random.uniform(-shake, shake), random.uniform(-shake, shake), random.uniform(-shake, shake)
        )
        self._scare_aim.setPos(self.camera.getPos(self.render))
        self._scare_aim.lookAt(self.render, face)
        goal = self._scare_aim.getHpr(self.render)
        k = min(1.0, t / 0.12)  # whip round to it in 0.12 s
        hpr = Vec3(*(_lerp_angle(self._scare_from[i], goal[i], k) for i in range(3)))
        self.camera.setHpr(self.render, hpr)
        self.camLens.setFov(self._base_fov - 22.0 * _smooth01(t / 0.25))  # punch in on the face

        if t < 0.2:  # a few frames of bright static / black, like the picture tears
            frame = int(t * 30.0)
            self.film.static_flash(frame % 2 == 0, 0.35 if frame % 2 == 0 else 0.5)
        elif random.random() < 0.05:  # now and then the picture drops out for a frame
            self.film.static_flash(False, 0.55)
        else:
            self.film.static_flash(False, 0.0)
        self.film.grain_extra = 0.05
        self.film.fear = 1.0
        alpha = 0.14 * max(0.0, 1.0 - t / 0.3) + 0.05 * (0.5 + 0.5 * math.sin(t * 9.0))
        self.scare_flash.setColor(0.30, 0.0, 0.01, alpha)
        hammer = catcher.kill_by == "hammer" and self._update_view_hammer(t, catcher)
        if hammer and self._hammer_landed:
            self.scare_flash.setColor(0.45, 0.0, 0.01, 0.9)

        cut_at = SCARE_CUT
        if catcher.kill_by == "hammer":
            # cut to black a moment after ITS hammer lands (1.5 s at the latest, if something goes wrong)
            cut_at = self._hammer_hit_t + 0.22 if self._hammer_landed else 1.5
        if t >= cut_at:  # hard cut to black
            self._scare_cut = True
            self.film.static_flash(False, 0.0)
            self.film.grain_extra = 0.0
            self.scare_flash.hide()
            self.camLens.setFov(self._base_fov)
            self.hud_root.hide()
            self.view_hammer.hide()
            self.sounds.play("boom", 1.0)
            last = self.day >= MAX_DAYS
            self.fx.show_caught(f"{self._catcher().name.upper()} GOT YOU", "for the last time" if last else "")

    def _update_fear(self, dt, dist):
        m = self._catcher() if self._caught() else self._here_monster()
        target = 0.0
        if self._away(m):
            pass
        elif m.state in ("Chase", "Spotted", "Lunge", "Aim"):
            target = max(0.0, min(1.0, 1.0 - dist / 16.0)) * 0.6 + 0.4
        elif m.state not in ("Dormant", "Dead"):
            target = max(0.0, min(1.0, 1.0 - dist / 9.0)) * 0.7
        if self.hidden is not None and not self._away(m):
            d = (Vec3(m.pos.x, m.pos.y, 0) - self.hidden["front"]).length()
            target = max(target, max(0.0, min(1.0, 1.0 - d / 7.0)))
        if self.world.in_safe_zone(self.player.pos):
            target = 0.0
        if self.paranormal is not None and self.phase == "play":
            target = max(target, self.paranormal.fake_fear)   # a chase that isn't there
        if self.phase != "play" or m.caught:
            target = 0.0 if not m.caught else 1.0
        self.fear += (target - self.fear) * min(1.0, dt * 2.0)
        self.film.fear = self.fear
        self.film.beat = self.sounds.update_heartbeat(dt, self.fear if self.phase == "play" and not m.caught else 0.0)
        # the torch stutters when it is close
        if (self.fear > 0.45 and self.player.flashlight_on and hasattr(self.player, "_flicker_timer")
                and random.random() < self.fear * dt * 1.5):
            self.player._flicker_timer = random.uniform(0.05, 0.14)

    def _update_horror_lighting(self, dt):
        if self._caught() and self._scare_t is not None:
            # jumpscare: a cold flickering light right in front of its face, so you SEE it
            cam = self.camera.getPos(self.render)
            face = self._catcher().face_point()
            self.monster_light_np.setPos(cam + (face - cam) * 0.35)
            k = 0.0 if self._scare_cut else (0.55 + 0.45 * random.random())
            self.monster_light.setColor(Vec4(1.5 * k, 1.35 * k, 1.25 * k, 1))
            return
        here = self._here_monster()
        if self._away(here):
            self.monster_light.setColor((0, 0, 0, 1))
            return
        is_chase = here.state == "Chase"
        pulse_speed = 9.5 if is_chase else 3.2
        self._light_time += dt * pulse_speed

        pulse = 0.82 + 0.18 * math.sin(self._light_time)
        intensity = (1.45 if is_chase else 0.85) * pulse

        self.monster_light.setColor(Vec4(0.45 * intensity, 0.05 * pulse, 0.04 * pulse, 1))
        self.monster_light_np.setPos(here.glow_point())   # in front of its face, so you see it in the dark

    def update(self, task):
        dt = globalClock.getDt()
        listen = getattr(self.sounds, "update_listener", None)   # left / right from where you look
        if listen is not None:
            listen(self.camera, self.render)
        self.film.update(dt)
        if self.phase == "menu":    # title screen: nothing else runs until PLAY
            if self.menu is None or self.menu.update(dt) == "play":
                self._menu_play()
            return task.cont
        if self.phase == "movie":   # intro video: nothing else runs until it ends
            if self.movie is None or self.movie.update(dt):
                self._finish_movie()
            return task.cont
        event = self.fx.update(dt)
        if event == "woke":
            self._on_woke()
        elif event == "faded":
            self._end_of_day()
        self._update_thrown(dt)  # things you threw keep flying whatever happens

        if self.phase == "takeoff" or (self.phase == "escaped" and self.takeoff is not None):
            # the ending: nobody plays, the helicopter leaves (and keeps flying under the end screen)
            self.world.update_doors(dt)
            done = self.takeoff is None or self.takeoff.update(dt)
            if self.monster2.dead:
                self.monster2.node.hide()      # dead: not in the ending
            if self.phase == "takeoff" and done:
                self._finish_takeoff()
            return task.cont

        if self.phase == "film":     # Ultron's death: the house stands still for a moment
            self.world.update_doors(dt)
            self._play_world_sounds()
            self.world.pop_noise_events()
            self._update_lockdown(dt)
            self.monster_light.setColor((0, 0, 0, 1))
            if self.film_ultron is None or self.film_ultron.update(dt):
                self._end_film()
            self.scares.stop() if self.scares.kind else None
            return task.cont

        # Waking up / game over: nobody moves, the house just breathes
        if self.phase in ("intro", "game_over"):
            self.character.update(dt, self.player, self.world, held=self.held, drive_camera=False)
            self.world.update_doors(dt)
            self.world.update_smoke(dt)
            self._update_horror_lighting(dt)
            return task.cont

        # while the keypad is open the player stands still (mouse is needed for the buttons),
        # but the monster keeps moving...
        player_moved = False
        if self._caught():
            self.character.release_camera(self.player.pos)  # the monster must be right in front of YOUR eyes
            self._update_jumpscare(dt)  # the player can't move any more: the monster is in your face
            if self.phase == "play" and self._scare_t >= SCARE_DURATION:
                self._end_of_day()  # the screen is already black (hard cut)
                return task.cont
        elif self.hidden is not None:
            # the player can't walk, but the mouse still looks around a little (see _update_hiding)
            self.player.update(dt, self._still_keys, self.world)
            self._update_hiding(dt)  # camera stays inside the hiding place
        elif self.scares.holding:
            pass                    # for a second you can do nothing but look at it
        elif not self.keypad.is_open and self.phase == "play":
            self.player.update(dt, self.keys, self.world)
            player_moved = True
        if self.hidden is None:
            self._apply_floor_height()
        # the person: legs walk, flashlight arm aims, item in the left hand; also the third-person camera
        self.world._build_z = self.player.pos.z - EYE_HEIGHT  # world queries without a height: the player's floor
        self.character.update(
            dt, self.player, self.world, held=self.held,
            hidden=self.hidden is not None,
            drive_camera=not self._caught(),   # jumpscare uses the first-person camera
            camera_fresh=player_moved,              # camera was just set by player.update()
        )
        self._measure(dt)
        if self.phase != "escaped" and not self.scares.holding:
            for m in self.monsters:  # each one only notices you on its own floor
                m.update(dt, self.player.pos, self.player.flashlight_on, self.world)
            self._play_monster_sounds()   # the shotgun's pump and bang
            self._update_monster_sounds(dt)   # their steps, breath and dragging, left / right
        self.world.update_doors(dt)
        self.world.update_smoke(dt)
        self._hear_world_noises()
        self._play_world_sounds()
        self._story()
        if self.phase == "film":
            return task.cont
        self._update_lockdown(dt)
        if self.phase == "play":
            if self._caught():
                self.scares.stop()
                self.house.clear()
                self.powers._show_ghost(0.0)
                self._house_light(1.0)
            else:
                if not self.keypad.is_open:
                    quiet = self.scares.kind is not None
                    self.powers.update(dt, quiet=quiet)
                    self.house.update(dt, quiet=quiet)
                self._reboot(dt)
                if self.phase == "film":
                    return task.cont
                self.scares.update(dt)
                self._update_house_light()
                dizzy = self.powers.dizzy
                if (dizzy > 0.01 or self._fov_moved) and self.scares.kind is None:     # Vecna in your head: the picture breathes
                    self.camLens.setFov(self._base_fov + 7.0 * dizzy * math.sin(self._light_time * 1.7))
                    self._fov_moved = dizzy > 0.01
                    if not self._fov_moved:
                        self.camLens.setFov(self._base_fov)
                self.film.fear = max(self.film.fear, dizzy)
            self.hud.set_objective(LK.objective(self.world))
            self._update_places()
            self._update_station_hum()
        self._update_footsteps(dt, player_moved)
        self._update_whispers(dt)
        self._update_sound_tricks(dt)
        self._update_horror_lighting(dt)

        if self.phase == "play" and not self._caught() and self.world.is_at_exit(self.player.pos):
            self.escaped = True
            self.phase = "escaped"
            self.hud_root.hide()
            self.keypad.close()
            self.fx.show_end(
                "YOU ESCAPED",
                f"You got out of the haveli on day {self.day}.\n\n"
                "SPACE   play again          ESC   quit",
                (0.88, 0.85, 0.80, 1),
                from_black=False,
            )

        self.hud.update(dt)

        # Fear: the monster near or chasing -> darker edges, heartbeat, the torch flickers
        here = self._here_monster()
        dist_monster = (Vec3(self.player.pos.x, self.player.pos.y, here.pos.z) - here.pos).length()
        self._update_fear(dt, dist_monster)
        if self.paranormal is not None:
            if self.phase == "play" and not self._caught() and not self.keypad.is_open:
                self.paranormal.update(dt)
            else:
                self.paranormal.suspend()
        if self._caught():
            self._caught_shaken = True
        elif here.state == "Chase" and not self._away(here):
            proximity = max(0.0, min(1.0, 1.0 - (dist_monster / 9.0)))
            self.player.trigger_shake(0.004 + proximity * 0.016, 0.12)

        self.hud.set_room(self.world.get_current_section(self.player.pos))
        if INFINITE_TORCH:
            self.player.battery = 100.0
            self.hud.set_torch(self.player.flashlight_on)
        else:
            self.hud.set_battery(self.player.battery, self.player.flashlight_on)
        self.hud.set_inventory([self.world.item_label(k) for k in self.inventory], self.sel)
        self.hud.set_mind(self.paranormal.sanity if self.paranormal is not None and self.phase == "play" else None)
        if self.hud_debug is not None:
            self.hud_debug.setText(f"{here.name}: {here.state}  {dist_monster:.1f} m   (other: {self.monsters[1 - here.level].state})")

        if self._caught():
            self.hud_prompt.setText("")
            return task.cont

        if self.phase == "escaped":
            self.hud_prompt.setText("")
            return task.cont

        self.hud_prompt.setFg((0.93, 0.89, 0.80, 1))
        nearby = ""
        if self.hidden is not None:
            nearby = "[E] Come out"
        elif not self.keypad.is_open:
            item = self._pickup_for_e(self.player.pos)
            if item is not None:
                if len(self.inventory) >= INVENTORY_SLOTS and item["kind"] != "battery":
                    nearby = f"Press [E] to swap your {self.world.item_label(self.held)} for the {item['label']}"
                else:
                    nearby = f"Press [E] to pick up {item['label']}"
            if not nearby:
                nearby = self.world.get_interact_prompt(self.player.pos, self._hand())

        if self.scares.holding:
            nearby = ""
        if self.phase == "play":           # nothing on the screen while it is in front of you
            self.hud_root.hide() if self.scares.holding else self.hud_root.show()
        self.hud_prompt.setText(nearby)
        self.scares.apply_camera()          # a scare holds your head: the very last word on the camera
        return task.cont


if __name__ == "__main__":
    apply_picture_settings()
    app = HorrorGame()
    app.run()
