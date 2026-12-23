"""vecna.py - Vecna's powers.

  MIND TRACKING   he feels you: running, the server overload, every photograph you check for nothing.
                  He gets your direction (not the exact spot: SENSE_ERROR) and comes to look.
  SHADOW STEP     with a cooldown he dissolves into black smoke and steps out of the dark in another corner
                  or room near you - never closer than BLINK_RANGE[0], and he stands still for a moment.
  AURA            when he is near, lights flicker and the picture gets static and a ghost image: you know
                  it before you see him.
  CURSE PULL      very near and in sight: for a moment you can hardly move and are dragged toward him. He has
                  to stand still for it, and the cooldown is long - run or hide right after it.
  DOOR JAM        he holds one door shut for some seconds. Never for good.

He never comes to the first floor, not even after Ultron's death: the ground floor and the cellar are his
(VECNA_UPSTAIRS = True: after Ultron's death he walks the whole house).
"""
import math
import random

from panda3d.core import CardMaker, Point3, Texture, TransparencyAttrib, Vec3

# ---- settings -----------------------------------------------------------------------------------
POWERS = True
VECNA_UPSTAIRS = False       # True: after Ultron's death he may follow you to the first floor
SENSE_RUN_TIME = 1.2         # seconds of running until he feels it
SENSE_RUN_RANGE = 24.0       # metres (on his floor)
SENSE_EVERY = 8.0            # seconds between two signals
SENSE_ERROR = 3.0            # metres: he only knows about where you are
BLINK_EVERY = 20.0           # seconds between two shadow steps while he hunts you...
BLINK_ROAM = (32.0, 55.0)    # ...and while he only searches the house
BLINK_RANGE = (6.0, 11.0)    # metres from you where he may appear
BLINK_PAUSE = 0.9            # seconds he stands still after it (your chance)
FOLLOW_FLOOR = (12.0, 20.0)  # (only if VECNA_UPSTAIRS) seconds after you change floors until he may follow
AURA_RANGE = 9.0             # metres
AURA_BLUR = True             # the ghost image over the picture (False: only static and flicker)
CURSE_RANGE = (2.6, 5.5)     # metres
CURSE_WARNING = 0.45         # seconds you feel it coming (break his line of sight and it misses)
CURSE_TIME = 1.5             # seconds you are held
CURSE_SPEED = 0.12           # how much you can still move
CURSE_PULL = 0.7             # metres a second he drags you
CURSE_EVERY = 24.0
JAM_EVERY = 32.0
JAM_TIME = 6.0


class Smoke:
    """A burst of black smoke where he leaves and where he appears."""

    def __init__(self, app, pos):
        self.t = 0.0
        self.root = app.render.attachNewNode("shadow_step")
        self.root.setPos(pos)
        self.cards = []
        cm = CardMaker("smoke")
        cm.setFrame(-0.5, 0.5, -0.5, 0.5)
        for k in range(16):
            c = self.root.attachNewNode(cm.generate())
            c.setTexture(app.world.wisp_tex)
            c.setTransparency(TransparencyAttrib.MAlpha)
            c.setBillboardPointEye()
            c.setColor(0.012, 0.008, 0.012, 1)
            c.setLightOff(1)
            c.setFogOff(1)
            c.setShaderOff(1)
            c.setDepthWrite(False)
            c.setBin("fixed", 14)
            a = random.uniform(0, 6.283)
            self.cards.append((c, Vec3(math.cos(a) * random.uniform(0.2, 1.1), math.sin(a) * random.uniform(0.2, 1.1),
                                       random.uniform(0.1, 1.0)), random.uniform(0.1, 2.5), random.uniform(1.0, 2.0)))

    def update(self, dt):
        self.t += dt
        k = self.t / 1.1
        if k >= 1.0:
            self.root.removeNode()
            return False
        for c, v, z, s in self.cards:
            out = 1.0 - (1.0 - k) ** 2
            c.setPos(v.x * out * 0.8, v.y * out * 0.8, z + v.z * out * 0.6)
            c.setScale(s * (0.5 + 0.9 * out))
            c.setAlphaScale((1.0 - k) ** 1.2)
        return True


class Powers:
    def __init__(self, app, monster):
        self.app, self.m = app, monster
        self.puffs = []
        self.ghost = None
        self._told = set()
        self.new_day()

    def new_day(self):
        self.sense_cd = 4.0
        self.run_t = 0.0
        self.blink_cd = 8.0
        self.roam_cd = random.uniform(*BLINK_ROAM)
        self.follow_t = None
        self.curse_cd, self.jam_cd = 6.0, 12.0
        self.curse_wait = self.curse_t = 0.0
        self.aura = 0.0          # 0..1: how near he is
        self.dizzy = 0.0
        self.used = []
        for s in self.puffs:
            s.root.removeNode()
        self.puffs = []
        self._show_ghost(0.0)

    @property
    def speed_factor(self):
        return CURSE_SPEED if self.curse_t > 0.0 else 1.0

    def _everywhere(self):
        """May he leave the ground floor and the cellar?"""
        return VECNA_UPSTAIRS and self.app.world.ultron_killed

    def _say(self, key, text, seconds=2.4):
        """The first two times he uses a power a line explains it; later you know the feeling."""
        n = sum(1 for k in self._told if k[0] == key)
        if n < 2:
            self._told.add((key, n))
            self.app.show_message(text, seconds, (0.85, 0.40, 0.34, 1))

    # ---------------------------------------------------------------- he feels you
    def signal(self, pos, why, sure=False):
        """Something gave you away at pos."""
        m, app = self.m, self.app
        if not POWERS or m.dead or m.caught or app.hidden is not None:
            return False
        if not sure and self.sense_cd > 0.0:
            return False
        world = app.world
        if world.in_safe_zone(pos):
            return False
        level = world.level_of(pos)
        if level != m.level:
            if not self._everywhere():
                return False                 # you are upstairs: he can't feel you there, and never comes up
            self.follow_t = min(self.follow_t if self.follow_t is not None else 99.0, 4.0)   # he comes to your floor
        self.sense_cd = SENSE_EVERY
        a, r = random.uniform(0, 6.283), 0.0 if sure else random.uniform(0.3, 1.0) * SENSE_ERROR
        at = Vec3(pos.x + math.cos(a) * r, pos.y + math.sin(a) * r, pos.z)
        if level == m.level:
            m.wake()
            m.hear_noise(at)
        self.used.append(f"sense:{why}")
        app.sounds.play_ear("whisper", random.choice((-1, 1)), 0.5, 0.8)
        self._say("sense", {"run": "Your running feet... Vecna feels them.",
                            "photo": "The wrong one. Vecna felt you touch it."}.get(why, "Vecna feels where you are."))
        return True

    # ---------------------------------------------------------------- the shadow step
    def _corners(self, level):
        import furnish as FN
        import lockdown as LK
        rooms = dict(FN.UPPER_ROOMS) if level else {**FN.GROUND_ROOMS, "Server Room": LK.SERVER_ROOM, "Basement": FN.CELLAR}
        for x0, x1, y0, y1 in rooms.values():
            for x in (x0 + 1.5, (x0 + x1) * 0.5, x1 - 1.5):
                for y in (y0 + 1.5, (y0 + y1) * 0.5, y1 - 1.5):
                    yield x, y

    def blink(self, level, near, far):
        """Step out of the dark somewhere near..far metres from the player on that floor."""
        app, m, world = self.app, self.m, self.app.world
        if level != m.home_level and not self._everywhere():
            return False                     # the first floor is not his
        p = app.player.pos
        base = world.UPPER_Z if level else (world.BASEMENT_Z if p.z < 0.5 else 0.0)
        good = []
        for x, y in self._corners(level):
            z = world.floor_height(x, y, 4.2 if level else base)
            d = math.hypot(x - p.x, y - p.y)
            if not near <= d <= far or world._blocked(x, y, 0.75, level) or world.on_grand_stairs(x, y):
                continue
            if any(b[0] - 0.7 < x < b[1] + 0.7 and b[2] - 0.7 < y < b[3] + 0.7 for b in world.monster_blocks[level]):
                continue
            if not level and p.y < 17 and y > 17.3 and p.z > 0.5 and d < 14:
                pass
            good.append((x, y, z))
        if not good:
            return False
        x, y, z = random.choice(good)
        self.puffs.append(Smoke(app, Vec3(m.pos)))
        if m.level == min(1, world.level_of(p)):
            app.sounds.play_at("blink", Vec3(m.pos), p, 0.8, 1.1, voice="blink_a")
        m.may_leave_floor = self._everywhere()
        m.shift_to(Vec3(x, y, z), level, BLINK_PAUSE)
        self.puffs.append(Smoke(app, Vec3(x, y, z)))
        app.sounds.play_at("blink", Vec3(x, y, z + 1.5), p, 1.0, 0.95, voice="blink_b")
        self._say("blink", "Black smoke... Vecna steps through the shadows.")
        self.used.append("blink")
        return True

    # ---------------------------------------------------------------- every frame while you play
    def update(self, dt, quiet=False):
        app, m, world = self.app, self.m, self.app.world
        self.puffs = [s for s in self.puffs if s.update(dt)]
        if not POWERS or m.dead:
            return
        p = app.player.pos
        for n in ("sense_cd", "blink_cd", "curse_cd", "jam_cd"):
            setattr(self, n, getattr(self, n) - dt)
        self.dizzy = max(0.0, self.dizzy - dt * 0.6)
        hidden = app.hidden is not None
        safe = world.in_safe_zone(p)
        level = min(1, world.level_of(p))
        same = m.level == level and not safe
        d = math.hypot(m.pos.x - p.x, m.pos.y - p.y) + 2.0 * abs(m.pos.z - (p.z - 1.7))
        sees = same and world.clear_line(m.pos, p, m.level)

        # 1. mind tracking: running
        running = app.keys.get("shift") and app.player_speed > app.player.walk_speed * 1.05 and not hidden
        self.run_t = self.run_t + dt if running else max(0.0, self.run_t - dt * 2.0)
        if self.run_t >= SENSE_RUN_TIME and (d < SENSE_RUN_RANGE if same else self._everywhere()):
            if self.signal(p, "run"):
                self.run_t = 0.0

        # 2. the shadow step
        roam = self._everywhere()             # the whole house is his (VECNA_UPSTAIRS)
        if safe or hidden or quiet:
            pass
        elif same:
            self.follow_t = None
            if m.state == "Chase" and self.blink_cd <= 0.0 and d > BLINK_RANGE[0] + 2.0 and not sees:
                if self.blink(level, *BLINK_RANGE):
                    self.blink_cd = BLINK_EVERY
            elif m.state in ("Suspicious", "Patrol"):
                self.roam_cd -= dt * (2.0 if m.state == "Suspicious" else 1.0)
                if self.roam_cd <= 0.0 and self.blink_cd <= 0.0 and d > 12.0:
                    if self.blink(level, 8.0, 15.0):
                        self.blink_cd, self.roam_cd = BLINK_EVERY, random.uniform(*BLINK_ROAM)
        elif roam and m.state != "Dormant":
            if self.follow_t is None:
                self.follow_t = random.uniform(*FOLLOW_FLOOR)
            self.follow_t -= dt
            if self.follow_t <= 0.0 and self.blink(level, 9.0, 17.0):
                self.follow_t = None
                self.blink_cd = BLINK_EVERY * 0.6
                m.hear_noise(Vec3(p))

        # 3. the aura
        near = max(0.0, 1.0 - d / AURA_RANGE) if same and m.state != "Dormant" else 0.0
        self.aura += (near - self.aura) * min(1.0, dt * 3.0)
        a = self.aura
        if a > 0.05:
            if random.random() < dt * (1.5 + 7.0 * a):
                app.player._flicker_timer = random.uniform(0.04, 0.10 + 0.08 * a)
            if random.random() < dt * 5.0 * a:
                app.film.static_flash(True, random.uniform(0.05, 0.10 + 0.16 * a))
            else:
                app.film.static_flash(False, 0.0)
            app.film.grain_extra = 0.13 * a
            self._was_aura = True
        elif getattr(self, "_was_aura", False):
            self._was_aura = False
            app.film.static_flash(False, 0.0)
            app.film.grain_extra = 0.0
        self._show_ghost(min(0.6, 0.62 * a + 0.35 * self.dizzy))

        # 4. the curse
        if self.curse_wait > 0.0:
            self.curse_wait -= dt
            m.hold_t = max(m.hold_t, 0.1)
            if self.curse_wait <= 0.0:
                self.curse_wait = 0.0
                if sees and not hidden and not m.caught:
                    self.curse_t = CURSE_TIME
                    self.dizzy = 1.0
                    m.hold_t = CURSE_TIME + 0.5             # he stands still for it: run right after it
                    m.aim_cd = max(m.aim_cd, CURSE_TIME + 1.8)
                    app.player.trigger_shake(0.03, 0.7)
                    self._say("curse", "He has you... you can't move!", 1.6)
                    self.used.append("curse")
                else:
                    m.hold_t = 0.0
        elif self.curse_t > 0.0:
            self.curse_t -= dt
            if hidden or not same:
                self.curse_t = 0.0
            else:
                v = Vec3(m.pos.x - p.x, m.pos.y - p.y, 0)
                if v.length() > 2.45:                       # never into his hands
                    v.normalize()
                    p.x += v.x * CURSE_PULL * dt
                    p.y += v.y * CURSE_PULL * dt
                    world.resolve_circle_collision(p, 0.45)
        elif (m.state == "Chase" and self.curse_cd <= 0.0 and sees and not hidden and not quiet
              and CURSE_RANGE[0] <= d <= CURSE_RANGE[1]):
            self.curse_cd = CURSE_EVERY
            self.curse_wait = CURSE_WARNING
            app.sounds.play("curse", 0.9)
            self.dizzy = 0.6

        # 5. the door
        if self.jam_cd <= 0.0 and same and not hidden and not quiet and m.state in ("Chase", "Suspicious", "Search"):
            if self._jam(p, d, level):
                self.jam_cd = JAM_EVERY

    def _jam(self, p, d_monster, level):
        """A door near you (not one between him and you, and never while he is in a one-door room with you)."""
        world, m = self.app.world, self.m
        mine = world.get_current_section(p)
        doors = []
        for door in world.doors:
            if door.get("level", 0) != level or door.get("jam_t", 0.0) > 0.0 or door.get("auto"):
                continue
            c = door["center"]
            d = math.hypot(c.x - p.x, c.y - p.y)
            if not 1.7 <= d <= 9.0:
                continue
            ways = [n for n, r in world.DOOR_LINKS.items() if mine in r and n != door["name"]]
            if not ways and world.get_current_section(m.pos) == mine:
                continue
            doors.append((d, door))
        if not doors:
            return False
        door = min(doors, key=lambda q: q[0])[1]
        world.jam_door(door, JAM_TIME, "vecna")
        self._say("jam", "A door slams - something holds it shut for a moment.")
        self.used.append("jam")
        return True

    # ---------------------------------------------------------------- the ghost image (a cheap blur)
    def _show_ghost(self, k):
        """The last picture laid over the new one, a little bigger: everything smears."""
        app = self.app
        if self.ghost is None:
            if k <= 0.03 or not AURA_BLUR or app.win is None:
                return
            try:
                from panda3d.core import GraphicsOutput
                tex = Texture("last_picture")
                tex.setMinfilter(Texture.FTLinear)
                tex.setMagfilter(Texture.FTLinear)
                tex.setWrapU(Texture.WMClamp)
                tex.setWrapV(Texture.WMClamp)
                app.win.addRenderTexture(tex, GraphicsOutput.RTMCopyTexture)
                card = app.win.getTextureCard()
                card.setTexture(tex, 1)
                card.reparentTo(app.render2d)
                card.setTransparency(TransparencyAttrib.MAlpha)
                card.setBin("background", -3)       # under the HUD, the blood and the vignette
                self.ghost = card
            except Exception as e:
                print(f"[vecna] no blur: {e!r}")
                self.ghost = False
        if not self.ghost:
            return
        if k <= 0.03:
            self.ghost.hide()
            return
        self.ghost.show()
        self.ghost.setColorScale(1, 1, 1, k)
        s = 1.0 + 0.018 * k
        self.ghost.setScale(s, 1, s)
        self.ghost.setPos(random.uniform(-0.004, 0.004) * k, 0, random.uniform(-0.003, 0.003) * k)