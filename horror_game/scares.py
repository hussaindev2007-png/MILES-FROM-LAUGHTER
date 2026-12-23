"""scares.py - the jump scares behind the photographs (lockdown).

Not Vecna and not Ultron: strange, ruined faces (scare_pack.py: pictures + their screams) that fill the
WHOLE screen from one frame to the next, with a scream that starts in the same frame. A scare is
silence first (the alarm and every other noise dies), then everything at once for less than a second,
then black, a ringing in your ears - and it was never there. The kinds:

  lean     you lean in to look behind the photograph. Nothing. You relax... and then
  breath   something breathes into one ear, the light dies, your head is turned round
  strobe   total darkness. A face far away. Dark. Nearer. Dark. HERE.
  late     nothing at all: an ordinary photograph. You walk on. A few seconds later, without any warning

The face is never the same one twice until you have seen them all. They never hurt you, and the real
monsters stand still while a face is on the screen. Pacing: SCARE_* below.
"""
import base64
import math
import random

from panda3d.core import CardMaker, ColorBlendAttrib, PNMImage, Point3, StringStream, Texture, TransparencyAttrib, Vec3

# ---- settings -----------------------------------------------------------------------------------
PHOTOS_PER_FLOOR = 3         # photographs downstairs and upstairs (3 + 3 = 6): the lever is behind one of them
SCARES = True                # jump scares while you look behind the photographs
SCARE_FIRST = 0              # so many photographs are always quiet at first
SCARE_CALM = (10.0, 18.0)    # seconds of peace after every jump scare (at random between the two)
SCARE_QUIET_CHECKS = 0       # ...and at least so many quiet photographs
SCARE_CHANCE = (0.60, 0.25)  # then: the chance at the next one, and how much it grows with each quiet one
SCARE_LOUD = 1.0             # 0.5 = half as loud
SCARE_FACE_TIME = 0.95       # seconds the face is on the screen
SCARE_FLASHES = True         # False: no white flash and no flicker (for anyone who is sensitive to flashing light)
LATE_WAIT = (2.5, 5.5)       # "late": seconds after the photograph until it comes

# face -> its scream (scare_pack.SOUNDS)
VOICES = {"hag": "horror_scream1", "grin": "horror_scream3", "flay": "horror_scream2",
          "blind": "horror_scream2", "doll": "horror_scream3", "ghoul": "horror_scream1"}


def _ease(k):
    k = max(0.0, min(1.0, k))
    return k * k * (3.0 - 2.0 * k)


def keep_few(world, n=None):
    """lockdown.py hangs photographs in every corner of the house: only n downstairs and n upstairs stay (the
    one with the lever always does), each in another room if possible. main.py calls it all the time; when
    there are few enough already it does nothing."""
    n = max(1, PHOTOS_PER_FLOOR if n is None else n)
    photos = world.paintings
    keep = []
    for up in (False, True):
        here = [p for p in photos if (p["level"] == 1) == up]
        if len(here) <= n:
            keep += here
            continue
        random.shuffle(here)
        here.sort(key=lambda p: not p["lever"])          # the lever first, the rest at random
        few, rooms = [], set()
        for p in here:
            if len(few) < n and p["room"] not in rooms:
                few.append(p)
                rooms.add(p["room"])
        for p in here:                                   # fewer rooms than n: a second one in a room
            if len(few) < n and not any(p is q for q in few):
                few.append(p)
        keep += few
    if len(keep) == len(photos):
        return False
    stay = {id(p) for p in keep}
    for p in photos:
        if id(p) not in stay:
            for part in ("node", "hinge"):
                if p.get(part) is not None:
                    p[part].hide()
    photos[:] = [p for p in photos if id(p) in stay]     # the same list: nobody can look behind the others
    print(f"[lockdown] {len(photos)} photographs: " + ", ".join(str(p["room"]) for p in photos))
    return True


class Scares:
    """main.py calls checked(photo) after every photograph without the lever, update(dt) every frame, and
    apply_camera() at the very end of the frame (a scare takes your head for a moment)."""

    ALL = ("lean", "breath", "strobe", "late")

    def __init__(self, app):
        self.app = app
        self.bodies = {}         # (older code asks for it: there are no bodies any more)
        self.kind = None
        self.faces = {}          # name -> Texture
        self._ready = False
        self._bag = []           # the faces still to come
        self._make_screen()
        self.reset()

    # ---- the pictures and the screams
    def _make_screen(self):
        cm = CardMaker("scare_card")
        cm.setFrame(-1, 1, -1, 1)
        root = self.app.render2d.attachNewNode("scare_screen")
        root.setBin("fixed", 90)            # over the picture, the blood and the HUD
        root.setDepthTest(False)
        root.setDepthWrite(False)
        self.screen = root
        self.black = root.attachNewNode(cm.generate())
        self.black.setColor(0, 0, 0, 1)
        self.black.setBin("fixed", 90)
        self.face_np = root.attachNewNode(cm.generate())
        self.face_np.setBin("fixed", 91)
        self.ghost = root.attachNewNode(cm.generate())      # a second, red, shifted picture: it tears
        self.ghost.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd))
        self.ghost.setBin("fixed", 92)
        self.white = root.attachNewNode(cm.generate())
        self.white.setTransparency(TransparencyAttrib.MAlpha)
        self.white.setBin("fixed", 93)
        for n in (self.black, self.face_np, self.ghost, self.white):
            n.hide()

    def prepare(self):
        """Everything is loaded while a film runs (lockdown.DeathFilm), never in the middle of a scare."""
        if self._ready:
            return
        self._ready = True
        try:
            import scare_pack
        except Exception as e:
            print(f"[scares] scare_pack.py can't be used ({e!r}): put it next to scares.py. No jump scares.")
            return
        for name, text in scare_pack.FACES.items():
            img = PNMImage()
            if not img.read(StringStream(base64.b64decode(text)), "x.jpg"):
                print(f"[scares] the picture {name} can't be read")
                continue
            tex = Texture("scare_" + name)
            tex.load(img)
            tex.setWrapU(Texture.WMClamp)
            tex.setWrapV(Texture.WMClamp)
            tex.setMinfilter(Texture.FTLinearMipmapLinear)
            tex.setMagfilter(Texture.FTLinear)
            self.faces[name] = tex
            try:
                tex.prepare(self.app.win.getGsg().getPreparedObjects())     # on the graphics card already
            except Exception:
                pass
        self._load_sounds(scare_pack.SOUNDS)

    def _load_sounds(self, sounds):
        """The screams go into the game's own Sounds (like the ones from sound_pack.py)."""
        import os
        import tempfile
        from panda3d.core import Filename
        s = self.app.sounds
        if all(s.sfx.get(name) is not None for name in sounds):
            return                       # presentation.py has loaded them already
        here = os.path.dirname(os.path.abspath(__file__))
        for folder in (os.path.join(here, "assets", "sfx_pack"),
                       os.path.join(tempfile.gettempdir(), "miles_from_laughter_sounds")):
            try:
                os.makedirs(folder, exist_ok=True)
                for name, text in sounds.items():
                    data, path = base64.b64decode(text), os.path.join(folder, name + ".ogg")
                    if not os.path.exists(path) or os.path.getsize(path) != len(data):
                        with open(path, "wb") as f:
                            f.write(data)
                    s.paths[name] = path
                    s.sfx[name] = self.app.loader.loadSfx(Filename.fromOsSpecific(path).getFullpath())
                return
            except Exception as e:
                print(f"[scares] could not write the screams into {folder}: {e}")

    def warm_up(self, pos=None):
        """(lockdown.DeathFilm calls it: the pictures are loaded, there is nothing to stand anywhere)"""
        self.prepare()

    # ---- state
    def reset(self):
        self.stop()
        self.calm = 0.0
        self.quiet = 0           # photographs since the last scare
        self.count = 0
        self.last = None
        self.last_room = None
        self.first = True
        self.log = []

    def stop(self):
        was = self.kind
        self.kind = None
        self.t = 0.0
        self.step = 0
        self.hit = False
        self.t_hit = 0.0
        self.cam = None          # (pos, hpr) while the scare holds your head
        self.dark = 0.0          # 0..1: how dark the house is made
        self.silent = False      # main.py: the alarm is quiet now
        self.face = None
        for n in (self.black, self.face_np, self.ghost, self.white):
            n.hide()
        if was is not None:
            self.app.sounds.stop("horror_inhale")
            self.app.film.static_flash(False, 0.0)
            self.app.film.grain_extra = 0.0
            self.app.camLens.setFov(self.app._base_fov)

    @property
    def holding(self):
        """True while it has your head: you and the monsters stand still."""
        return self.kind is not None and self.cam is not None

    def _hunted(self):
        return self.app.fear > 0.5 or any(m.state in ("Chase", "Spotted", "Aim", "Lunge") for m in self.app.monsters)

    def checked(self, painting):
        """After every photograph. True: something is behind this one (main.py then says nothing)."""
        self.quiet += 1
        if not SCARES or self.kind is not None or self.calm > 0.0 or self._hunted():
            return False
        need = SCARE_FIRST if self.first else SCARE_QUIET_CHECKS
        if self.quiet <= need:
            return False
        chance = SCARE_CHANCE[0] + SCARE_CHANCE[1] * (self.quiet - need - 1)
        if painting["room"] == self.last_room:
            chance *= 0.5
        if random.random() > chance:
            return False
        kind = random.choice([k for k in self.ALL if k != self.last])
        return self.start(kind, painting) and kind != "late"     # "late" looks like an ordinary photograph

    def _next_face(self):
        if not self._bag:
            self._bag = list(self.faces)
            random.shuffle(self._bag)
            if len(self._bag) > 1 and self._bag[-1] == getattr(self, "_last_face", None):
                self._bag.reverse()
        self._last_face = self._bag.pop()
        return self._last_face

    def start(self, kind, painting):
        app = self.app
        self.prepare()
        if not self.faces:
            return False
        self.stop()
        self.kind, self.last, self.painting = kind, kind, painting
        self.face = self._next_face()
        self.last_room, self.first, self.quiet = painting["room"], False, 0
        self.calm = random.uniform(*SCARE_CALM)
        self.count += 1
        self.log.append(kind)
        self.side = random.choice((-1.0, 1.0))
        self.wait = random.uniform(*LATE_WAIT)
        self.hold = random.uniform(0.25, 0.75)      # the silence before it is never equally long
        # no whispers or knocks right after it: the relief must be real
        app._whisper_t = max(app._whisper_t, self.calm * 0.7)
        app._trick_t = max(app._trick_t, self.calm * 0.7)
        if kind == "late":
            return True
        self.from_pos = Vec3(app.camera.getPos(app.render))
        self.from_hpr = Vec3(app.camera.getHpr(app.render))
        self.cam = (Vec3(self.from_pos), Vec3(self.from_hpr))
        app.player._flicker_timer = 0.0
        if kind == "lean":
            app.sounds.play("horror_inhale", 0.45, 0.8)
        elif kind == "breath":
            app.sounds.play_ear("breath", self.side, 0.9, 0.85)
        elif kind == "strobe":
            self._hush()
            app.sounds.play("key_click", 0.9, 0.7)
        return True

    # ---- the quiet
    def _hush(self):
        """Every sound of the house dies: you only notice it when it is gone."""
        self.silent = True
        s = self.app.sounds
        if hasattr(s, "hush"):
            s.hush()
        else:                            # an older presentation.py
            s.stop("alarm")
            s.stop_all_voices()
        self.app._mon_snd = {}

    def _look(self, k, pos, hpr, shake=0.0):
        """Your head, k of the way from where it was to pos / hpr."""
        a = self.from_hpr
        turn = [((hpr[i] - a[i] + 180.0) % 360.0) - 180.0 for i in range(3)]
        self.cam = (self.from_pos + (Vec3(pos) - self.from_pos) * k,
                    Vec3(*(a[i] + turn[i] * k + random.uniform(-shake, shake) for i in range(3))))

    def _black(self, on):
        self.black.show() if on else self.black.hide()

    def apply_camera(self):
        if self.cam is not None:
            self.app.camera.setPos(self.app.render, Point3(self.cam[0]))
            self.app.camera.setHpr(self.app.render, self.cam[1])

    # ---- the loud moment
    def _bang(self):
        """The first frame: face and scream together, no fading in."""
        self.hit, self.t_hit = True, 0.0
        if self.cam is None:             # "late": it takes your head now
            self.cam = (Vec3(self.app.camera.getPos(self.app.render)), Vec3(self.app.camera.getHpr(self.app.render)))
        self._hush()
        s = self.app.sounds
        s.stop("horror_inhale")
        s.play(VOICES.get(self.face, "horror_scream1"), SCARE_LOUD, random.uniform(0.95, 1.06))
        self._black(True)
        self._draw_face(1.0)
        self.dark = 0.9

    def _draw_face(self, size, x=0.0, y=0.0, roll=0.0, light=1.0, tear=0.0):
        """size 1.0 = as high as the screen."""
        try:
            aspect = max(0.5, self.app.getAspectRatio())
        except Exception:
            aspect = 16.0 / 9.0
        tex = self.faces[self.face]
        # the picture is square: turned in square units, then squeezed to the screen
        for n, dx, show in ((self.face_np, 0.0, True), (self.ghost, tear, tear != 0.0)):
            if not show:
                n.hide()
                continue
            n.show()
            n.setTexture(tex, 1)
            n.setR(roll)
            n.setScale(size)
            n.setPos((x + dx), 0, y)
        self.screen.setScale(1.0 / aspect, 1, 1)
        for n in (self.black, self.white):
            n.setScale(aspect * 1.05, 1, 1.05)
        self.face_np.setColorScale(light, light, light, 1)
        self.ghost.setColorScale(0.55 * light, 0.03, 0.03, 1)

    def _attack(self, dt):
        """The face comes at you. Returns True when it is over."""
        u = self.t_hit
        self.t_hit += dt
        end = SCARE_FACE_TIME
        if u < end:
            fade = max(0.25, 1.0 - u / end)
            # there at once, then it lunges in two jerks: the mouth goes over the whole picture
            size = 1.05 + 0.75 * _ease(u / 0.10) + 0.25 * u / end + 1.5 * _ease((u - (end - 0.16)) / 0.16)
            j = 0.10 * fade
            light = 1.25
            if SCARE_FLASHES and 0.10 < u and random.random() < 0.10:
                light = 0.25
            self._draw_face(size, random.uniform(-j, j), random.uniform(-j, j) + 0.10 * (size - 1.0),
                            random.uniform(-7, 7) * fade, light, random.choice((-1, 1)) * random.uniform(0.02, 0.09) * fade)
            if SCARE_FLASHES and u < 0.035:
                self.white.show()
                self.white.setColor(1, 1, 1, 0.45)
            else:
                self.white.hide()
            return False
        # torn away: black, and nothing but the ringing
        self.face_np.hide()
        self.ghost.hide()
        self.white.hide()
        if self.step != 99:
            self.step = 99
            for name in ("horror_scream1", "horror_scream2", "horror_scream3"):
                self.app.sounds.stop(name)
            self.app.sounds.play("horror_ring", 0.6)
        return u > end + 0.55

    def _end(self, turned=None):
        app = self.app
        p = app.player
        if turned is not None:            # it turned you round: you stay turned
            p.heading, p.pitch = turned, 0.0
        self.stop()
        app.sounds.play("gasp", 0.9, 1.0)
        app._recenter_mouse()
        p.trigger_shake(0.02, 0.8)
        app.fear = max(app.fear, 0.95)    # your heart goes on for a while

    def update(self, dt):
        if self.kind is None:
            self.calm = max(0.0, self.calm - dt)
            return
        app = self.app
        self.t += dt
        t = self.t
        if self.hit:
            if self._attack(min(dt, 0.05)):
                self._end(self.turned if self.kind == "breath" else None)
        elif self.kind == "late":
            if app.hidden is not None or app.keypad.is_open or self._hunted():
                self.stop()               # not now: a real monster is after you
                self.calm = 8.0
                self.quiet = SCARE_QUIET_CHECKS
            elif t >= self.wait:
                self._bang()
        elif self.kind == "lean":
            self._lean(t)
        elif self.kind == "breath":
            self._breath(t)
        elif self.kind == "strobe":
            self._strobe(t)

    def _lean(self, t):
        """You lean toward the wall behind the photograph (1.0 s), nothing is there, you lean back... """
        app, ph = self.app, self.painting
        n = app.world._wall_normal(ph["hd"])
        at = Vec3(ph["x"], ph["y"], self.from_pos.z - 0.08)
        near = at + Vec3(n[0], n[1], 0) * 0.62
        aim = app._scare_aim
        aim.setPos(app.render, Point3(near))
        aim.lookAt(app.render, Point3(at))
        hpr = Vec3(aim.getHpr(app.render))
        if t < 1.0:
            self._look(_ease(t / 0.95), near, hpr)
            app.camLens.setFov(app._base_fov - 14.0 * _ease(t))
            self.dark = 0.75 * _ease(t)
        else:
            if self.step == 0:            # the breath stops dead: silence
                self.step = 1
                app.sounds.stop("horror_inhale")
                self._hush()
            back = _ease((t - 1.0 - self.hold) / 0.5)
            self._look(1.0 - 0.7 * back, near, hpr)      # "nothing..."
            app.camLens.setFov(app._base_fov - 14.0 * (1.0 - back))
            self.dark = 0.75 - 0.45 * back
            if t >= 1.0 + self.hold + 0.42:
                self._bang()

    def _breath(self, t):
        """Breath in one ear, the light dies, you turn to that side - it is there."""
        app = self.app
        self.turned = app.player.heading - 180.0 * self.side
        if t < 0.9:
            self._look(0.0, self.from_pos, self.from_hpr, 0.12)
            self.dark = 0.9 * _ease(t / 0.8)
        elif t < 1.25 + self.hold:        # slowly you look over your shoulder
            if self.step == 0:
                self.step = 1
                self._hush()
            k = _ease((t - 0.9) / (0.35 + self.hold))
            self.dark = 0.9
            self.cam = (Vec3(self.from_pos), Vec3(self.from_hpr.x - 150.0 * self.side * k, self.from_hpr.y * (1 - k), 0))
        else:
            self._bang()

    def _strobe(self, t):
        """Black. Far away. Black. Nearer. Black... and here."""
        app = self.app
        self.dark = 1.0
        self.cam = (Vec3(self.from_pos), Vec3(self.from_hpr))
        self._black(True)
        shows = ((0.80 + self.hold, 0.16, 0.16, 0.30), (1.45 + self.hold, 0.13, 0.34, 0.50), (1.95 + self.hold, 0.10, 0.62, 0.80))
        on = False
        for k, (start, long, size, light) in enumerate(shows):
            if start <= t < start + long:
                on = True
                self._draw_face(size, 0.0, 0.0, (4.0, -9.0, 14.0)[k] * self.side, light)
                if self.step == k:
                    self.step = k + 1
                    app.sounds.play("heartbeat", 0.7 + 0.15 * k, 1.0 + 0.1 * k)
        if not on:
            self.face_np.hide()
            self.ghost.hide()
        if t >= 2.35 + self.hold:
            self._bang()
