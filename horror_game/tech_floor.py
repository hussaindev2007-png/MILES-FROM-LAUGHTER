"""tech_floor.py - Ultron comes back, and the first floor is his.

upgrade(world)   every room upstairs is rebuilt in steel: panelled walls, plate floors, light strips, machines in
                 place of the old furniture (the same places, so every way stays free), screens with a red eye
                 that follows you, automatic doors.
House            what he does with it while you are up there (settings below): he seals the room you are in,
                 switches the light off, puts current on the floor, and scans the room for you.
RebirthFilm      the short film of his return.
"""
import math
import random

from panda3d.core import (AmbientLight, CardMaker, ColorAttrib, Point3, RenderState, TextureAttrib, TextureStage,
                          Vec3)

import house_look as HL
import lockdown as LK

# ---- settings -----------------------------------------------------------------------------------
TRICKS = True
TRICK_EVERY = (11.0, 19.0)   # seconds between two of his tricks while you are on his floor
SEAL_TIME = 5.0              # seconds a door stays sealed
DARK_TIME = 4.0
SHOCK_WARNING = 1.25         # seconds the plates glow before the current comes: get off them
SHOCK_SLOW = 1.4             # seconds your legs are numb after it
SCAN_SPEED = 5.0             # metres a second: hide from it, or have something solid between you and it
AUTO_OPEN = 2.6              # metres: the doors open by themselves

CYAN, RED = (0.25, 0.85, 1.0), (1.0, 0.08, 0.05)


def texture(name, repeat=True):
    cache = texture.__dict__.setdefault("cache", {})
    if name not in cache:
        tex = None
        try:
            import fx_pack
            from world import _finish_texture
            from panda3d.core import Texture
            img = fx_pack.image(name)
            if img is not None:
                tex = Texture(name)
                tex.load(img)
                _finish_texture(tex, *([Texture.WMRepeat] * 2 if repeat else [Texture.WMClamp] * 2))
        except Exception as e:
            print(f"[tech] fx_pack.py: {e}")
        cache[name] = tex
    return cache[name]


# =================================================================================================
# the rebuilding
# =================================================================================================
OLD = ("wall_spatter", "cobweb", "blood_", "floor_blood", "hanging_bulb", "wall_wire", "wall_switch", "window", "toy_block",
       "chair", "art_", "furniture_", "master_bed", "dresser", "crib", "toy_chest", "bookshelf", "desk", "bathtub", "sink",
       "gallery_runner", "sideboard", "clock", "tiles", "floor_mark")


def _restyle(root, tex, tint, only=None):
    """Another texture (and one plain tint) on everything under root; only: words in the texture's name."""
    attr = TextureAttrib.make(tex) if tex is not None else None
    for np in root.findAllMatches("**/+GeomNode"):
        node = np.node()
        for i in range(node.getNumGeoms()):
            st = np.getNetState().compose(node.getGeomState(i)).getAttrib(TextureAttrib)
            name = st.getTexture().getName() if st is not None and st.getTexture() is not None else ""
            c = tint
            if only is not None:
                hit = next((v for k, v in only.items() if any(w in name for w in k)), None)
                if hit is None:
                    if name:
                        continue
                    hit = (None, (0.30, 0.33, 0.36, 1))      # plain coloured wood: plain steel
                    if not any(w in np.getName() for w in ("rail", "newel", "baluster", "slab", "wall", "trim", "pillar", "beam",
                                                           "jamb", "lintel", "cup", "bed", "rs")):
                        continue
                t, c = hit
                attr = TextureAttrib.make(t) if t is not None else None
            s = RenderState.make(ColorAttrib.makeFlat(c), 20)
            s = s.addAttrib(attr if attr is not None else TextureAttrib.makeOff(), 20)
            node.setGeomState(i, node.getGeomState(i).compose(s))


def upgrade(world):
    """Rebuild the first floor (once; it stays until a new game)."""
    if world.tech is not None:
        return
    wall, floor, ceil = texture("tech_wall"), texture("tech_floor"), texture("tech_ceiling")
    up = world.upper_root
    for c in list(up.getChildren()):
        if any(c.getName().startswith(w) for w in OLD):
            c.hide()
        elif c.getName() == "slab" and abs(c.getZ()) < 0.01:
            c.setZ(0.02)             # the pillars and beams of the ground floor end exactly at the old boards
    if wall is not None:
        white = (0.95, 0.98, 1.0, 1)
        _restyle(up, None, white, {("plaster", "grunge", "stone"): (wall, white), ("floor", "tile", "rug"): (floor, white),
                                   ("ceiling", "beam", "roof", "planks"): (ceil, white),
                                   ("wood", "paint", "door", "fabric"): (floor, (0.62, 0.68, 0.74, 1))})
        for spot in world.hide_spots:                        # the hiding places are steel pods now
            if spot.get("level", 0) == 1:
                _restyle(spot["root"], floor, (0.72, 0.78, 0.84, 1))
    root = up.attachNewNode("tech_floor")
    amb = AmbientLight("tech_light")                         # a cold light of its own up here
    amb.setColor((0.10, 0.15, 0.19, 1))
    up.setLight(root.attachNewNode(amb))
    world.tech = dict(root=root, amb=amb, t=0.0, eyes=[], doors=[], alarm=0.0, dark=0.0)
    _strips(world, root)
    _machines(world, root)
    _eyes(world, root)
    for d in world.doors:
        if d.get("level", 0) == 1:
            _auto_door(world, d)
    for p in world.paintings:                                # the photographs are in steel frames
        if p["level"] == 1:
            f = p["hinge"].find("**/frame")
            if not f.isEmpty():
                f.setTextureOff(1)
                f.setColor(0.42, 0.46, 0.50, 1)
                f.setColorScale(1, 1, 1, 1)


def _edges(world):
    """The wall lines of every room upstairs without the doorways: (x0, y0, x1, y1, normal)."""
    import furnish as FN
    for room, (x0, x1, y0, y1) in FN.UPPER_ROOMS.items():
        for side, plane, a, b in (("N", y1, x0, x1), ("S", y0, x0, x1), ("W", x0, y0, y1), ("E", x1, y0, y1)):
            cuts = []
            for d in world.UPPER_DOORWAYS.values():
                if (d["orientation"] == "h") == (side in "NS"):
                    along, across = (d["cx"], d["cy"]) if side in "NS" else (d["cy"], d["cx"])
                    if abs(across - plane) < 0.6 and a < along < b:
                        cuts.append((along - d["width"] * 0.5 - 0.25, along + d["width"] * 0.5 + 0.25))
            t = a
            for c0, c1 in sorted(cuts) + [(b, b)]:
                if c0 - t > 0.3:
                    yield room, side, plane, t, c0
                t = c1


def _strips(world, root):
    """Light strips along the foot of the walls and under the ceiling, long lamps in the middle."""
    low, lamps = root.attachNewNode("strips"), root.attachNewNode("lamps")
    trim = root.attachNewNode("trim")
    box = lambda par, pos, size: HL._box(world, par, "strip", Vec3(*pos), size, (1, 1, 1, 1))
    for _room, side, plane, a, b in _edges(world):
        n = {"N": -1, "S": 1, "W": 1, "E": -1}[side]
        for z, h in ((0.13, 0.035), (3.62, 0.05)):
            for par, dz, hh, dep in ((low, 0, h, 0.045), (trim, 0.055, 0.05, 0.06), (trim, -0.055, 0.05, 0.06)):
                c, off = (a + b) * 0.5, plane + n * dep * 0.5
                box(par, (c, off, z + dz) if side in "NS" else (off, c, z + dz),
                    (b - a, dep, hh) if side in "NS" else (dep, b - a, hh))
    for x, y, w, d in ((-15, -12.5, 7, .16), (-15, -6, 7, .16), (-15, 6, 7, .16), (-15, 12.8, 7, .16), (15, 6, 7, .16), (15, 12.8, 7, .16),
                       (15, -12.5, 7, .16), (15, -6, 7, .16), (-2.4, -12, .16, 8), (-4.8, 6.0, .16, 8), (4.8, 6.0, .16, 8)):
        box(lamps, (x, y, 3.86), (w, d, 0.05))
        box(trim, (x, y, 3.92), (w + .2, d + .2, 0.08))
    trim.setColor(0.10, 0.11, 0.12, 1)
    trim.flattenStrong()
    low.flattenStrong()
    lamps.flattenStrong()
    LK._glow(low, (*CYAN, 1))
    LK._glow(lamps, (0.75, 0.92, 1.0, 1))
    world.tech.update(low=low, lamps=lamps)


def _machines(world, root):
    """On the footprint of every old piece of furniture stands a machine (its collision box stays)."""
    import furnish as FN
    metal = texture("tech_floor")
    screen = texture("tech_screen", False)
    geo, glow = root.attachNewNode("machines"), root.attachNewNode("machine_lights")
    shots = root.attachNewNode("machine_screens")
    rng = random.Random(31)

    def box(par, x, y, z, w, d, h, c, tex=None):
        n = HL._box(world, par, "m", Vec3(x, y, z), (w, d, h), c)
        if tex is not None:
            n.setTexture(tex)
            n.setTexScale(TextureStage.getDefault(), max(w, d) * 0.6, h * 0.6)
        return n

    steel, dark = (0.70, 0.75, 0.80, 1), (0.10, 0.11, 0.13, 1)
    hides = [s["root"].getPos(up) for up in (world.upper_root,) for s in world.hide_spots if s.get("level", 0) == 1]
    for x0, x1, y0, y1 in world.upper_furniture:
        x, y, w, d = (x0 + x1) * 0.5, (y0 + y1) * 0.5, x1 - x0, y1 - y0
        if any(math.hypot(h.x - x, h.y - y) < 0.4 for h in hides):
            continue
        room = next((r for r in FN.UPPER_ROOMS.values() if r[0] <= x <= r[1] and r[2] <= y <= r[3]), None)
        if room is None:
            continue
        gaps = {"W": x0 - room[0], "E": room[1] - x1, "S": y0 - room[2], "N": room[3] - y1}
        back = min(gaps, key=gaps.get)
        nx, ny = {"W": (1, 0), "E": (-1, 0), "S": (0, 1), "N": (0, -1)}[back]     # its front looks into the room
        node = root.attachNewNode("m")
        node.setPos(x, y, 0)
        node.setH({"S": 180, "N": 0, "W": 90, "E": -90}[back])                      # local -Y = front
        wide, deep = (w, d) if back in "NS" else (d, w)
        g, l, s = (node.attachNewNode(k) for k in "gls")
        kind = rng.random()
        if gaps[back] > 0.7 or min(wide, deep) > 1.25:       # in the open: a low reactor table with a glowing core
            box(g, 0, 0, 0.32, wide, deep, 0.64, steel, metal)
            box(g, 0, 0, 0.68, wide * 0.92, deep * 0.92, 0.06, dark)
            HL._vlathe(g, "core", [(0.7, 0.30), (0.78, 0.30), (0.78, 0.22), (1.35, 0.22), (1.35, 0.28), (1.45, 0.28), (1.45, 0.0)],
                       (0.16, 0.18, 0.2, 1), seg=16)
            HL._vlathe(l, "tube", [(0.8, 0.232), (1.33, 0.232)], (1, 1, 1, 1), seg=16)
        elif wide < 0.75:                                    # a slim pylon
            box(g, 0, 0, 1.05, wide * 0.8, deep * 0.8, 2.1, steel, metal)
            for z in (0.5, 1.0, 1.5, 1.95):
                box(l, 0, -deep * 0.4 - 0.005, z, wide * 0.5, 0.02, 0.03, (1, 1, 1, 1))
        elif kind < 0.40:                                    # a console with a screen
            box(g, 0, 0, 0.44, wide, deep, 0.88, steel, metal)
            box(g, 0, -deep * 0.12, 0.90, wide, deep * 0.7, 0.05, dark)
            sw = min(wide * 0.9, 1.5)
            box(g, 0, deep * 0.30, 1.42, sw + 0.1, 0.07, sw * 0.62 + 0.1, dark)
            cm = CardMaker("screen")
            cm.setFrame(-sw * 0.5, sw * 0.5, -sw * 0.31, sw * 0.31)
            c = s.attachNewNode(cm.generate())
            c.setPos(0, deep * 0.30 - 0.04, 1.42)
            box(l, 0, -deep * 0.5 - 0.004, 0.76, wide * 0.8, 0.012, 0.025, (1, 1, 1, 1))
        elif kind < 0.72:                                    # server cabinets
            n = max(1, int(wide / 0.7))
            for k in range(n):
                cx = -wide * 0.5 + (k + 0.5) * wide / n
                box(g, cx, 0, 1.05, wide / n - 0.04, deep, 2.1, dark)
                for j in range(8):
                    box(g, cx, -deep * 0.5 - 0.004, 0.25 + j * 0.23, wide / n - 0.12, 0.012, 0.17, (0.2, 0.22, 0.25, 1))
                    for q in range(4):
                        if rng.random() < 0.6:
                            box(l, cx - 0.2 + q * 0.06, -deep * 0.5 - 0.012, 0.25 + j * 0.23, 0.03, 0.008, 0.03, (1, 1, 1, 1))
        else:                                                # glass tanks with something in them
            n = max(1, int(wide / 0.85))
            for k in range(n):
                cx = -wide * 0.5 + (k + 0.5) * wide / n
                t = node.attachNewNode("t")
                t.setX(cx)
                r = min(wide / n, deep) * 0.44
                HL._vlathe(t, "foot", [(0.0, r + 0.04), (0.35, r + 0.04), (0.40, r), (0.40, 0.0)], (0.45, 0.5, 0.55, 1), seg=16)
                HL._vlathe(t, "cap", [(2.0, 0.0), (2.0, r), (2.05, r + 0.04), (2.3, r + 0.04), (2.3, 0.0)], (0.45, 0.5, 0.55, 1), seg=16)
                HL._vlathe(t, "body", [(0.5, 0.05), (0.9, 0.10), (1.35, 0.14), (1.45, 0.05), (1.55, 0.09), (1.7, 0.08), (1.78, 0.0)],
                           (0.10, 0.12, 0.13, 1), seg=8)
                t.wrtReparentTo(g)
                tube = LK._halo(root, (0, 0, 0), 1.0, (0.05, 0.35, 0.40, 1))
                p = node.getMat(root).xformPoint(Point3(cx, 0, 1.2))
                tube.setPos(p)
                tube.setScale(1.3, 1, 2.3)
        g.wrtReparentTo(geo)
        l.wrtReparentTo(glow)
        s.wrtReparentTo(shots)
        node.removeNode()
    geo.flattenStrong()
    glow.flattenStrong()
    LK._glow(glow, (*CYAN, 1))
    if screen is not None:
        shots.setTexture(screen, 1)
    shots.flattenStrong()
    LK._glow(shots, (0.85, 0.9, 1.0, 1))
    world.tech.update(glow=glow, screens=shots)


def _eyes(world, root):
    """One black screen high on a wall of every room: his eye, and it follows you."""
    for x, y, hd in ((-15.0, 16.65, 0), (0.0, 16.65, 0), (12.0, 16.65, 0), (-12.5, -18.6, 180), (-3.6, -18.6, 180), (14.5, -18.6, 180)):
        n = world._wall_normal(hd)
        e = root.attachNewNode("eye")
        e.setPos(x + n[0] * 0.05, y + n[1] * 0.05, 3.05)
        e.setH(hd)
        HL._box(world, e, "eye_frame", Vec3(0, 0, 0), (1.9, 0.08, 0.86), (0.10, 0.11, 0.12, 1))
        LK._glow(HL._box(world, e, "eye_glass", Vec3(0, -0.045, 0), (1.76, 0.01, 0.72), (1, 1, 1, 1)), (0.05, 0.005, 0.005, 1))
        iris = LK._halo(e, (0, -0.10, 0), 0.85, (0.9, 0.05, 0.03, 1))
        pupil = LK._halo(e, (0, -0.14, 0), 0.24, (1.0, 0.75, 0.6, 1))
        world.tech["eyes"].append(dict(node=e, iris=iris, pupil=pupil, pos=Vec3(x, y, world.UPPER_Z + 3.05), hd=hd))


def _auto_door(world, d):
    """The wooden leaf is gone: two steel leaves slide into the walls when somebody comes."""
    d["hinge"].hide()
    dr = d["root"]
    width, height = d["closed_box"][1] - d["closed_box"][0], world.DOOR_H
    if abs(dr.getH()) > 1:
        width = d["closed_box"][3] - d["closed_box"][2]
    leaves = []
    seam = dr.attachNewNode("seams")
    for sgn in (-1, 1):
        leaf = dr.attachNewNode("tech_leaf")
        w = width * 0.5
        b = HL._box(world, leaf, "leaf", Vec3(sgn * w * 0.5, 0, height * 0.5), (w, 0.14, height), (0.72, 0.77, 0.82, 1))
        if texture("tech_wall") is not None:
            b.setTexture(texture("tech_wall"))
            b.setTexScale(TextureStage.getDefault(), 0.25, 1.0)
        line = leaf.attachNewNode("line")
        for f in (-1, 1):
            HL._box(world, line, "l", Vec3(sgn * 0.05, f * 0.075, height * 0.5), (0.03, 0.01, height * 0.92), (1, 1, 1, 1))
            HL._box(world, line, "l", Vec3(sgn * w * 0.5, f * 0.075, 1.25), (w * 0.55, 0.01, 0.05), (1, 1, 1, 1))
        LK._glow(line, (*CYAN, 1))
        leaves.append((leaf, sgn, w, line))
    seam.removeNode()
    d.update(auto=True, leaves=leaves, slide=1.0 if d["is_open"] else 0.0)


# =================================================================================================
# every frame (World.update_doors)
# =================================================================================================
def update(world, dt):
    te = world.tech
    if te is None:
        return
    te["t"] += dt
    t = te["t"]
    red = te["alarm"] = max(0.0, te["alarm"] - dt)
    dark = te["dark"] = max(0.0, te["dark"] - dt)
    k = 0.03 if dark > 0.0 else 1.0
    if dark > 0.0 and dark < 0.6:
        k = random.choice((0.05, 1.0))
    if red > 0.0:
        p = (0.55 + 0.45 * math.sin(t * 9.0)) * k
        low, lamp = (RED[0] * p, RED[1] * p, RED[2] * p, 1), (0.9 * p, 0.10 * p, 0.08 * p, 1)
    else:
        p = (0.80 + 0.20 * math.sin(t * 1.4)) * k
        low, lamp = (CYAN[0] * p, CYAN[1] * p, CYAN[2] * p, 1), (0.75 * k, 0.92 * k, 1.0 * k, 1)
    te["low"].setColorScale(*low)
    te["lamps"].setColorScale(*lamp)
    te["glow"].setColorScale(*low)
    te["screens"].setColorScale(0.9 * k, 0.9 * k, 0.95 * k, 1)
    te["amb"].setColor((0.16 * k, 0.03 * k, 0.03 * k, 1) if red > 0.0 else (0.10 * k, 0.15 * k, 0.19 * k, 1))
    who = world.lk.get("eyes_on")            # main.py: where you are
    for e in te["eyes"]:
        if who is not None:
            n = world._wall_normal(e["hd"])
            right = Vec3(-n[1], n[0], 0)
            v = who - e["pos"]
            f = max(0.6, v.x * n[0] + v.y * n[1])
            s = (v.x * right.x + v.y * right.y) / f
            gx, gz = max(-0.62, min(0.62, 0.35 * s)), max(-0.14, min(0.14, 0.35 * v.z / f))
            x = e["iris"].getX() + (gx - e["iris"].getX()) * min(1.0, dt * 5.0)
            e["iris"].setX(x)
            e["pupil"].setX(x * 1.05)
            e["iris"].setZ(gz)
            e["pupil"].setZ(gz)
    # the automatic doors: open for anybody, shut behind them; a sealed one stays shut (red)
    bodies = world.lk.get("bodies") or ()
    for d in world.doors:
        if not d.get("auto"):
            continue
        c = d["center"]
        near = min((math.hypot(c.x - b.x, c.y - b.y) for b in bodies if abs(b.z - world.UPPER_Z) < 2.6), default=99.0)
        sealed = d.get("jam_t", 0.0) > 0.0
        if sealed:
            pass
        elif near < AUTO_OPEN and not d["is_open"]:
            world.open_door(d)
        elif near > AUTO_OPEN + 0.9 and d["is_open"]:
            world.close_door(d)
        goal = 1.0 if d["is_open"] else 0.0
        if d["slide"] != goal:
            step = dt * (6.0 if sealed else 2.8)
            d["slide"] = min(goal, d["slide"] + step) if goal > d["slide"] else max(goal, d["slide"] - step)
        for leaf, sgn, w, line in d["leaves"]:
            leaf.setX(sgn * (w - 0.10) * d["slide"])
            line.setColorScale(*((RED[0], RED[1], RED[2], 1) if sealed else (CYAN[0] * k, CYAN[1] * k, CYAN[2] * k, 1)))


# =================================================================================================
# Ultron plays with you
# =================================================================================================
class House:
    SAYS = {"seal": ("DOOR SEALED. STAY A WHILE.", "I CONTROL EVERY LOCK IN THIS HOUSE."),
            "dark": ("YOU DO NOT NEED LIGHT. I DO NOT.", "LIGHTS OFF."),
            "shock": ("MIND THE FLOOR.", "THE FLOOR IS MINE TOO."),
            "scan": ("SCANNING...", "SHOW ME WHERE YOU ARE.")}

    def __init__(self, app):
        self.app = app
        self.zones = []
        self.beam = None
        self.new_day()

    def new_day(self):
        self.cd = 6.0
        self.numb = self.flash_t = 0.0
        self.last = None
        self.used = []
        self.clear()

    def clear(self):
        for z in self.zones:
            z["node"].removeNode()
        self.zones = []
        if self.beam is not None:
            self.beam["node"].removeNode()
            self.beam = None

    @property
    def speed_factor(self):
        return 0.4 if self.numb > 0.0 else 1.0

    def _say(self, kind):
        self.app.show_message("ULTRON:  " + random.choice(self.SAYS[kind]), 2.8, (1.0, 0.42, 0.36, 1))
        self.app.sounds.play("glitch", 0.5, random.uniform(0.85, 1.1))

    def update(self, dt, quiet=False):
        app, w = self.app, self.app.world
        self.numb = max(0.0, self.numb - dt)
        if self.flash_t > 0.0:
            self.flash_t -= dt
            if self.flash_t <= 0.0:
                app.film.static_flash(False, 0.0)
        if w.tech is None or not w.ultron_returned:
            return
        p = app.player.pos
        up = w.level_of(p) == 1
        self._zones(dt, p, up)
        self._beam(dt, p, up)
        u = app.monster2
        if u.state in ("Chase", "Aim", "Lunge") and up:
            w.tech["alarm"] = max(w.tech["alarm"], 0.6)
        if not TRICKS or not up or quiet or app.hidden is not None or u.dead:
            return
        self.cd -= dt
        if self.cd > 0.0:
            return
        kinds = [k for k in ("seal", "dark", "shock", "scan") if k != self.last]
        if u.state in ("Chase", "Aim", "Spotted", "Lunge"):
            kinds = [k for k in kinds if k in ("dark", "shock")]    # never a sealed room with him in it
        random.shuffle(kinds)
        for k in kinds:
            if self.do(k):
                self.last = k
                self.cd = random.uniform(*TRICK_EVERY)
                return
        self.cd = 2.0

    def do(self, kind):
        app, w = self.app, self.app.world
        p = app.player.pos
        room = w.get_current_section(p)
        if kind == "seal":
            if any(m.level == 1 and not m.dead and w.get_current_section(m.pos) == room for m in app.monsters):
                return False
            doors = [d for d in w.doors if d.get("auto") and room in w.DOOR_LINKS.get(d["name"], ())
                     and math.hypot(d["center"].x - p.x, d["center"].y - p.y) > 1.3]
            if not doors:
                return False
            for d in doors:
                w.jam_door(d, SEAL_TIME, "ultron")
            w.tech["alarm"] = SEAL_TIME
        elif kind == "dark":
            w.tech["dark"] = DARK_TIME
            app.sounds.play("impact", 0.45, 0.7)
        elif kind == "shock":
            ahead = Vec3(app.player_vel) * 1.0
            for k, (ox, oy) in enumerate(((0, 0), (ahead.x, ahead.y), (random.uniform(-3, 3), random.uniform(-3, 3)))):
                x, y = round((p.x + ox) / 1.8) * 1.8, round((p.y + oy) / 1.8) * 1.8
                if w._blocked(x, y, 0.3, 1) or w.on_grand_stairs(x, y) or any(z["x"] == x and z["y"] == y for z in self.zones):
                    continue
                n = w.root.attachNewNode("shock")
                n.setPos(x, y, w.UPPER_Z + 0.035)
                HL._box(w, n, "plate", Vec3(0, 0, 0), (2.3, 2.3, 0.01), (1, 1, 1, 1))
                n.setTransparency(True)
                n.setBin("fixed", 2)
                LK._glow(n, (1, 0.1, 0.05, 0.0))
                self.zones.append(dict(node=n, x=x, y=y, t=0.0, hit=False, on=False))
            if not self.zones:
                return False
            app.sounds.play("lock", 0.5, 1.4)
        elif kind == "scan":
            import furnish as FN
            r = FN.UPPER_ROOMS.get(room)
            if r is None or self.beam is not None:
                return False
            n = w.root.attachNewNode("scan")
            n.setPos(0, 0, w.UPPER_Z)
            HL._box(w, n, "line", Vec3((r[0] + r[1]) * 0.5, 0, 0.03), (r[1] - r[0], 0.06, 0.02), (1, 1, 1, 1))
            HL._box(w, n, "line", Vec3((r[0] + r[1]) * 0.5, 0, 3.8), (r[1] - r[0], 0.06, 0.02), (1, 1, 1, 1))
            wall = HL._box(w, n, "sheet", Vec3((r[0] + r[1]) * 0.5, 0, 1.9), (r[1] - r[0], 0.01, 3.8), (1, 1, 1, 1))
            wall.setTransparency(True)
            wall.setAlphaScale(0.16)
            n.setBin("fixed", 9)
            n.setDepthWrite(False)
            LK._glow(n, (1.0, 0.06, 0.04, 1))
            up = p.y < (r[2] + r[3]) * 0.5
            self.beam = dict(node=n, y=r[3] if up else r[2], v=-SCAN_SPEED if up else SCAN_SPEED, y0=r[2], y1=r[3], room=room, hit=False)
            app.sounds.play("servo", 0.7, 0.6)
        self._say(kind)
        self.used.append(kind)
        return True

    def _zones(self, dt, p, up):
        app = self.app
        keep = []
        for z in self.zones:
            z["t"] += dt
            t = z["t"]
            if t < SHOCK_WARNING:
                a = 0.10 + 0.30 * (t / SHOCK_WARNING) * (0.5 + 0.5 * math.sin(t * t * 22.0))
                z["node"].setColorScale(1.0, 0.10, 0.05, a)
            elif t < SHOCK_WARNING + 0.55:
                if not z["on"]:
                    z["on"] = True
                    app.sounds.play_at("shock", Vec3(z["x"], z["y"], app.world.UPPER_Z), p, 1.0, 1.0, voice=f"shock{int(z['x'])}")
                z["node"].setColorScale(0.6, 0.85, 1.0, random.uniform(0.15, 0.85))
                if up and not z["hit"] and app.hidden is None and abs(p.x - z["x"]) < 1.2 and abs(p.y - z["y"]) < 1.2:
                    z["hit"] = True
                    self.numb = SHOCK_SLOW
                    app.player.trigger_shake(0.06, 0.7)
                    app.film.static_flash(True, 0.3)
                    self.flash_t = 0.22
                    app.monster2.wake()
                    app.monster2.hear_noise(Vec3(p))
                    app.show_message("The current goes through your legs!", 2.0, (1.0, 0.42, 0.36, 1))
            else:
                z["node"].removeNode()
                continue
            keep.append(z)
        self.zones = keep

    def _beam(self, dt, p, up):
        b, app = self.beam, self.app
        if b is None:
            return
        old = b["y"]
        b["y"] += b["v"] * dt
        b["node"].setY(b["y"])
        if up and not b["hit"] and app.hidden is None and (old - p.y) * (b["y"] - p.y) <= 0.0 \
                and app.world.get_current_section(p) == b["room"]:
            b["hit"] = True                      # solid cover between you and where it comes from saves you
            start = Vec3(p.x, p.y - math.copysign(3.0, b["v"]), p.z)
            if app.world.clear_line(start, p, 1):
                app.monster2.wake()
                app.monster2.hear_noise(Vec3(p))
                app.world.tech["alarm"] = 3.0
                app.sounds.play("lock", 0.8, 1.6)
                app.show_message("ULTRON:  FOUND YOU.", 2.5, (1.0, 0.42, 0.36, 1))
            else:
                app.show_message("The red light passes over your cover...", 2.0)
        if not b["y0"] - 0.1 <= b["y"] <= b["y1"] + 0.1:
            b["node"].removeNode()
            self.beam = None


# =================================================================================================
# the film of his return
# =================================================================================================
class RebirthFilm:
    """His eyes light up, he stands up, and the light runs through the floor. SPACE skips it."""
    RISE, FLOOR, END = 1.5, 3.9, 7.4

    def __init__(self, app, world, ultron):
        self.app, self.world, self.m = app, world, ultron
        self.t = 0.0
        self.done_floor = False
        self.fov = app.camLens.getFov()[0]
        app.camLens.setFov(66)
        app.sounds.play("reboot", 1.0)
        z = world.UPPER_Z
        a = math.radians(ultron.node.getH())
        self.fall = Vec3(math.sin(a), -math.cos(a), 0)
        best = (0.0, Vec3(-self.fall.y, self.fall.x, 0) * 1.5)
        for k in range(24):
            b = a + math.radians(k * 15.0)
            v = Vec3(math.sin(b), -math.cos(b), 0)
            side = 1.0 - abs(abs(v.dot(self.fall)) - 0.45)
            d = 0.0
            while d < 3.4 and not world._blocked(ultron.pos.x + v.x * (d + 0.3), ultron.pos.y + v.y * (d + 0.3), 0.25, 1):
                d += 0.3
            if d * side > best[0]:
                best = (d * side, v * d)
        self.cam = Vec3(ultron.pos.x + best[1].x, ultron.pos.y + best[1].y, z + 1.35)

    def update(self, dt):
        self.t += dt
        t, app, m, cam = self.t, self.app, self.m, self.app.camera
        if t < self.FLOOR:
            up = LK._smooth((t - self.RISE) / 1.3)
            m.power_up(min(1.0, t / 1.2), up)
            if t < 2.6 and random.random() < dt * 9.0:
                self.world._spawn_sparks(Point3(m.pos + Vec3(random.uniform(-.4, .4), random.uniform(-.4, .4), 0.5 + 1.2 * up)), Vec3(0, 0, 0.6), 8)
            shake = 0.004 + 0.02 * up * (t < 3.0)
            cam.setPos(app.render, self.cam + Vec3(*(random.uniform(-shake, shake) for _ in range(3))))
            at = m.pos + self.fall * (1.5 * (1 - up)) + Vec3(0, 0, 0.35 + 1.45 * up)
            cam.lookAt(app.render, Point3(at))
            return False
        z = self.world.UPPER_Z
        if not self.done_floor:                      # white: and the floor is another one
            self.done_floor = True
            m.power_up(1.0, 1.0)
            m.node.hide()
            upgrade(self.world)
            app.sounds.play("impact", 1.0)
            app.sounds.play("glitch", 0.8)
        u = t - self.FLOOR
        app.film.static_flash(True, max(0.0, 0.9 - u * 3.0) if u < 0.3 else (0.25 if 0.55 < u < 0.62 else 0.0))
        self.world.tech["dark"] = 0.0 if u > 0.75 else 0.3
        self.world.tech["alarm"] = 0.0 if u < 2.2 else 0.5
        cam.setPos(app.render, 4.9 - 0.25 * u, 1.2 + 0.5 * u, z + 1.75)
        cam.lookAt(app.render, Point3(-3.0, 12.0, z + 1.9))
        return t >= self.END

    def stop(self):
        app = self.app
        if not self.done_floor:
            upgrade(self.world)
        self.world.tech["dark"] = self.world.tech["alarm"] = 0.0
        app.film.static_flash(False, 0.0)
        app.camLens.setFov(self.fov)
        self.m.power_up(1.0, 1.0)
        self.m.node.show()
