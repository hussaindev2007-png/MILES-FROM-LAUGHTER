"""lockdown.py - Ultron's Server Room, the double lockdown, the paintings and the hidden lever.

The flow (all of it lives on the World, so a new day keeps it and a new game starts it again):

  1. world.ultron_killed == False: NO way out works, however much of it you have prepared.
  2. Server Room (ground floor, the door in the Entrance Hall's east wall): switch off the 3 breakers,
     then overload the core at the main terminal. It runs OVERLOAD_TIME seconds and only while you are
     in the room. At 100% Ultron loses its power and dies (world.ultron_killed = True).
  3. At that same moment both ways out are sealed (world.lockdowns: "helicopter", "cable_car"): a steel
     shutter at the foot of the roof stairs and one in the cellar gateway. Red light, an alarm and
     arrows on the floor lead down to the lockdown panel in the Basement.
  4. Paintings hang in every corner of every room now (2 or more each). ONE of them hides the lever.
     Looking behind them brings jump scares (scares.py), always with a calm stretch in between.
     ULTRON_RETURNS seconds after his death Ultron is back, stronger, and rebuilds the first floor.
  5. The lever lifts BOTH lockdowns at once (world.lockdowns_active == False): get out.

world.py calls init_state / build / update / targets / prompt / interact; main.py runs the film of
Ultron's death (DeathFilm) and of his return (tech_floor.RebirthFilm).
"""
import math
import random

from panda3d.core import (AmbientLight, CardMaker, ColorBlendAttrib, PNMImage, Point3, TextNode, Texture,
                          TransparencyAttrib, Vec3)

import house_look as HL

# ---- settings -----------------------------------------------------------------------------------
OVERLOAD_TIME = 14.0         # seconds the core needs to burn out (it stops while you are out of the room)
PAINTINGS_PER_CORNER = 2     # one on each wall of the corner
PANEL_TELLS_FLOOR = True     # the panel in the Basement says on which floor the lever is (False: no help)
ALARM_LOUD = 25.0            # the alarm is loud for so many seconds, then it stays quiet in the distance

ULTRON_RETURNS = 240.0       # seconds after his death until Ultron comes back, stronger (0 = never); only the time
                             # you really play counts. Then the first floor is his (tech_floor.py)

KINDS = ("lk_breaker", "lk_terminal", "lk_panel", "lk_painting", "lk_lever")
SERVER_ROOM = (7.35, 22.6, -18.6, -1.35)
TERMINAL = (20.6, -10.0)
BREAKERS = ((14.2, -1.35, 0), (16.0, -18.6, 180), (22.6, -4.2, -90))   # x, y on the wall, heading
PANEL = (0.0, 27.16)         # on the south face of the post at the foot of the cellar stairs
UP = Vec3(0, 0, 1)

GREEN, RED, OFF = (0.2, 1.0, 0.35, 1), (1.0, 0.06, 0.04, 1), (0.10, 0.10, 0.11, 1)


# =================================================================================================
# state
# =================================================================================================
def init_state(world):
    world.ultron_killed = False
    world.lockdowns = {"helicopter": False, "cable_car": False}
    world.breakers_off = [False] * len(BREAKERS)
    world.overload = None          # None, or 0..1 while the core burns out
    world.ultron_returned = False  # he came back (ultron_killed stays True: that gate is behind you)
    world.ultron_timer = None      # seconds until he comes back
    world.tech = None              # the rebuilt first floor (tech_floor.py)
    world.paintings = []
    world.story_events = []        # "ultron_killed", "lockdown_lifted": main.py takes them
    world.lk = {"t": 0.0, "panel_read": False, "chevrons": [], "beacons": [], "in_room": False, "warned": 0.0}


def escape_block(world):
    """Why the helicopter / cable car can't leave now (None: the way is free)."""
    if not world.ultron_killed:
        return ("Ultron controls every machine here: nothing leaves while it lives. "
                "Kill it - overload the core in the Server Room.")
    if world.lockdowns_active:
        return "LOCKDOWN. Everything is sealed until you pull the lever hidden behind one of the photographs."
    return None


def cancel_overload(world):
    """You were caught while the core burned: it cools down again (the breakers stay off)."""
    if world.overload is not None and not world.ultron_killed:
        world.overload = None
        _terminal_text(world)


def reboot_clock(world):
    t = world.ultron_timer
    return "" if t is None or world.ultron_returned else f"ULTRON REBOOTS IN {int(t) // 60}:{int(t) % 60:02d}"


def objective(world):
    """The short lines in the corner of the screen ("" = none)."""
    clock = reboot_clock(world)
    return _objective(world) + ("\n" + clock if clock else "")


def _objective(world):
    if world.ultron_killed:
        if not world.lockdowns_active:
            return "Both ways out are open. ESCAPE."
        looked = sum(p["open"] for p in world.paintings)
        if not world.lk["panel_read"]:
            return "LOCKDOWN - follow the red arrows down to the Basement"
        where = f" ({_floor_name(world)})" if PANEL_TELLS_FLOOR else ""
        return f"Find the lever behind a photograph{where} - {looked} checked"
    if world.overload is not None:
        return f"Core overload {int(world.overload * 100)}% - stay in the Server Room"
    if any(world.breakers_off):
        n = sum(world.breakers_off)
        return f"Breakers off: {n} / {len(BREAKERS)}" if n < len(BREAKERS) else "Overload the core at the main terminal"
    return ""


def _lever_painting(world):
    return next((p for p in world.paintings if p["lever"]), None)


def _floor_name(world):
    p = _lever_painting(world)
    if p is None:
        return ""
    return "first floor" if p["level"] else ("Basement" if p["room"] == "Basement" else "ground floor")


def _code_floor(world):
    """Where the safe code is written in blood ("" = there is no code in this game)."""
    c = getattr(world, "code_spot", None)
    if c is None:
        return ""
    return "first floor" if c.get("level") else ("Basement" if c["room"] == "Basement" else "ground floor")


def _smooth(k):
    k = max(0.0, min(1.0, k))
    return k * k * (3.0 - 2.0 * k)


# =================================================================================================
# small builders
# =================================================================================================
def _box(world, parent, name, pos, size, color, tex=None):
    return HL._box(world, parent, name, Vec3(*pos), size, color, tex)


def _glow(np, color, sort=6):
    """Shines by itself: not darkened by the dark house, no shader of its own."""
    np.setLightOff(1)
    np.setFogOff(1)
    np.setShaderOff(1)
    np.setColorScale(*color)
    return np


def _halo_texture():
    tex = _halo_texture.__dict__.get("tex")
    if tex is None:
        img = PNMImage(64, 64, 3)
        for y in range(64):
            for x in range(64):
                a = max(0.0, 1.0 - math.hypot(x - 31.5, y - 31.5) / 31.5) ** 2
                img.setXel(x, y, a, a, a)
        tex = Texture("lk_halo")
        tex.load(img)
        tex.setWrapU(Texture.WMClamp)
        tex.setWrapV(Texture.WMClamp)
        _halo_texture.tex = tex
    return tex


def _halo(parent, pos, size, color):
    cm = CardMaker("halo")
    cm.setFrame(-0.5, 0.5, -0.5, 0.5)
    np = parent.attachNewNode(cm.generate())
    np.setTexture(_halo_texture())
    np.setBillboardPointEye()
    np.setPos(*pos)
    np.setScale(size)
    np.setDepthWrite(False)
    np.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd))
    np.setBin("fixed", 6)
    return _glow(np, color)


def _text(parent, text, pos, size, color):
    tn = TextNode("lk_text")
    tn.setText(text)
    tn.setAlign(TextNode.ACenter)
    np = parent.attachNewNode(tn)
    np.setPos(*pos)
    np.setScale(size)
    np.setTextureOff(0)
    np.clearTexture()
    np.setDepthOffset(2)
    np.setLightOff(1)
    np.setFogOff(1)
    np.setShaderOff(1)
    tn.setTextColor(*color)
    return tn


def pack_texture(name):
    """A picture from painting_pack.py (None without that file)."""
    cache = pack_texture.__dict__.setdefault("cache", {})
    if name not in cache:
        tex = None
        try:
            import painting_pack
            img = painting_pack.image(name)
            if img is not None:
                tex = Texture(f"lk_{name}")
                tex.load(img)
                tex.setWrapU(Texture.WMClamp)
                tex.setWrapV(Texture.WMClamp)
                tex.setMinfilter(Texture.FTLinearMipmapLinear)
        except Exception as e:
            print(f"[lockdown] painting_pack.py: {e}")
        cache[name] = tex
    return cache[name]


# =================================================================================================
# the Server Room, the panel in the Basement, the two shutters (world._build_layout)
# =================================================================================================
def build(world):
    root = world.root.attachNewNode("server_room")
    world.lk["root"] = root
    steel, dark = (0.30, 0.32, 0.35, 1), (0.055, 0.06, 0.07, 1)

    # cold steel floor plates over the old planks
    floor = root.attachNewNode("plates")
    x0, x1, y0, y1 = SERVER_ROOM
    nx, ny = 8, 9
    for i in range(nx):
        for j in range(ny):
            w, d = (x1 - x0) / nx, (y1 - y0) / ny
            k = 0.85 + 0.15 * ((i * 7 + j * 3) % 5) / 4.0
            _box(world, floor, "plate", (x0 + (i + 0.5) * w, y0 + (j + 0.5) * d, 0.008), (w - 0.03, d - 0.03, 0.016),
                 (0.24 * k, 0.26 * k, 0.29 * k, 1))
    floor.flattenStrong()

    # two rows of server racks (solid: cover from a gun), lights that blink in 4 groups
    racks = root.attachNewNode("racks")
    groups = [root.attachNewNode(f"leds_{k}") for k in range(4)]
    rng = random.Random(77)
    for xs, y, face in (((11.0, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0), -5.0, -1), ((13.0, 14.0, 15.0, 16.0, 17.0, 18.0), -14.9, 1)):
        for x in xs:
            _box(world, racks, "rack", (x, y, 1.1), (0.94, 0.9, 2.2), dark)
            for side in (-1, 1):
                _box(world, racks, "rack_frame", (x, y + side * 0.455, 2.16), (0.94, 0.02, 0.08), steel)
                for z in range(9):
                    zc = 0.25 + z * 0.215
                    _box(world, racks, "unit", (x, y + side * 0.46, zc), (0.82, 0.02, 0.17), (0.13, 0.14, 0.16, 1))
                    for n in range(5):
                        if rng.random() < 0.6:
                            col = rng.choice(((0.2, 0.8, 1.0, 1), (0.2, 0.8, 1.0, 1), (0.25, 1.0, 0.4, 1), (1.0, 0.5, 0.1, 1)))
                            _box(world, groups[rng.randrange(4)], "led", (x - 0.33 + n * 0.07, y + side * 0.474, zc),
                                 (0.03, 0.008, 0.03), col)
        world.colliders.append((xs[0] - 0.5, xs[-1] + 0.5, y - 0.47, y + 0.47))
        tray = (xs[0] + xs[-1]) * 0.5
        _box(world, racks, "cable_tray", (tray, y, 2.75), (xs[-1] - xs[0] + 1.0, 0.35, 0.08), steel)
        for x in xs:
            _box(world, racks, "cable", (x + 0.2, y, 2.45), (0.06, 0.06, 0.55), (0.03, 0.03, 0.035, 1))
    for g in groups:
        g.flattenStrong()
        _glow(g, (1, 1, 1, 1))
    racks.flattenStrong()
    world.lk["leds"] = groups

    # the core: a tall machine with the main terminal in front, on the east side, facing the room
    tx, ty = TERMINAL
    core = root.attachNewNode("core")
    core.setPos(tx, ty, 0)
    core.setH(-90)             # front (-Y) looks west, at the door
    geo = core.attachNewNode("core_geo")
    _box(world, geo, "core_base", (0, 0.75, 0.2), (3.0, 1.5, 0.4), steel)
    for sx in (-1.15, 1.15):
        _box(world, geo, "core_tower", (sx, 0.75, 1.65), (0.62, 1.2, 2.9), dark)
        for z in range(6):
            _box(world, geo, "core_rib", (sx, 0.13, 0.65 + z * 0.42), (0.66, 0.06, 0.08), steel)
    _box(world, geo, "core_head", (0, 0.75, 3.15), (3.0, 1.3, 0.35), steel)
    _box(world, geo, "desk", (0, -0.12, 0.93), (1.5, 0.55, 0.08), steel)
    _box(world, geo, "desk_leg", (0, 0.05, 0.45), (1.2, 0.2, 0.9), dark)
    _box(world, geo, "keys", (0, -0.2, 0.98), (0.7, 0.22, 0.03), (0.16, 0.17, 0.18, 1))
    _box(world, geo, "screen_back", (0, 0.16, 1.62), (1.5, 0.08, 0.95), (0.03, 0.035, 0.04, 1))
    geo.flattenStrong()
    column = _box(world, core, "core_light", (0, 0.8, 1.75), (0.55, 0.55, 2.5), (1, 1, 1, 1))
    _glow(column, (0.9, 0.08, 0.05, 1))
    halo = _halo(core, (0, 0.35, 1.9), 4.2, (0.5, 0.04, 0.03, 1))
    world.lk.update(core=column, core_halo=halo,
                    screen=_text(core, "", (0, 0.11, 1.80), 0.105, (1.0, 0.25, 0.2, 1)))
    world.colliders.append((tx - 0.45, tx + 1.55, ty - 1.55, ty + 1.55))

    # the three breakers on the walls
    world.lk["breakers"] = []
    for i, (bx, by, hd) in enumerate(BREAKERS):
        n = world._wall_normal(hd)
        b = root.attachNewNode("breaker")
        b.setPos(bx + n[0] * 0.09, by + n[1] * 0.09, 1.45)
        b.setH(hd)
        _box(world, b, "breaker_box", (0, 0, 0), (0.5, 0.18, 0.8), (0.42, 0.36, 0.08, 1))
        _box(world, b, "breaker_face", (0, -0.095, 0), (0.4, 0.01, 0.68), dark)
        pipe = 4.2 - 1.85
        _box(world, b, "breaker_pipe", (0, 0.03, 0.4 + pipe * 0.5), (0.06, 0.06, pipe), steel)
        lamp = _glow(_box(world, b, "breaker_lamp", (0.0, -0.11, 0.27), (0.09, 0.03, 0.09), (1, 1, 1, 1)), GREEN)
        arm = b.attachNewNode("breaker_arm")
        arm.setPos(0, -0.11, -0.08)
        arm.setP(-40)
        _box(world, arm, "arm", (0, -0.13, 0), (0.07, 0.26, 0.06), (0.60, 0.06, 0.05, 1))
        world.lk["breakers"].append(dict(arm=arm, lamp=lamp, pos=Vec3(bx + n[0] * 0.85, by + n[1] * 0.85, 0),
                                         at=Vec3(bx + n[0] * 0.25, by + n[1] * 0.25, 1.5), n=Vec3(n[0], n[1], 0)))
    _terminal_text(world)
    _build_panel(world)
    _build_shutters(world)


def _build_panel(world):
    """The lockdown panel in the Basement, straight ahead when you come down the stairs."""
    z = world.BASEMENT_Z
    p = world.root.attachNewNode("lockdown_panel")
    p.setPos(PANEL[0], PANEL[1], z + 1.65)
    _box(world, p, "panel_body", (0, -0.06, -0.10), (1.25, 0.12, 1.05), (0.20, 0.21, 0.23, 1))
    _box(world, p, "panel_face", (0, -0.125, -0.10), (1.15, 0.01, 0.95), (0.03, 0.03, 0.035, 1))
    lamps = {}
    for k, z0 in (("helicopter", 0.10), ("cable_car", -0.06)):
        lamps[k] = _glow(_box(world, p, "panel_lamp", (-0.46, -0.14, z0 + 0.025), (0.07, 0.03, 0.07), (1, 1, 1, 1)), GREEN)
    world.lk.update(panel_lamps=lamps, panel_text=_text(p, "", (0.06, -0.14, 0.23), 0.082, (0.9, 0.85, 0.75, 1)),
                    panel_halo=_halo(p, (0, -0.3, 0.1), 3.0, (0, 0, 0, 1)))
    world.colliders.append((-0.62, 0.62, 27.0, 27.85))
    _panel_text(world)


def _build_shutters(world):
    """Two steel shutters, rolled up until the lockdown: foot of the roof stairs, cellar gateway."""
    import rooftop as RT
    world.lk["shutters"] = []
    x0, x1, yb = RT.RS_X0 - 0.25, RT.RS_X1 + 0.25, RT.RS_Y_BOTTOM
    for name, cx, w, y, floor, height, cols in (
            ("helicopter", (x0 + x1) * 0.5, x1 - x0, yb - 0.22, world.UPPER_Z, 4.1, world.upper_colliders),
            ("cable_car", 0.0, 4.4, world.GATE_Y - 0.42, world.BASEMENT_Z, 4.1, world.colliders)):
        s = world.root.attachNewNode(f"shutter_{name}")
        slats = s.attachNewNode("slats")
        n = 16
        for i in range(n):
            k = 0.9 if i % 2 else 1.1
            _box(world, slats, "slat", (0, 0, (i + 0.5) * height / n), (w, 0.10 if i % 2 else 0.14, height / n),
                 (0.30 * k, 0.31 * k, 0.33 * k, 1))
        for i in range(9):    # warning stripes
            b = _box(world, slats, "stripe", (-w * 0.5 + (i + 0.5) * w / 9, 0, 1.55), (w / 18, 0.16, 0.30), (0.75, 0.55, 0.05, 1))
            b.setShear(0, 0, 0)
        slats.flattenStrong()
        lamp = _halo(s, (0, -0.35, 2.4), 1.8, (0.9, 0.05, 0.03, 1))
        s.setPos(cx, y, floor)
        s.hide()
        world.lk["shutters"].append(dict(name=name, node=s, lamp=lamp, floor=floor, k=0.0, height=height, cols=cols,
                                         box=(cx - w * 0.5, cx + w * 0.5, y - 0.09, y + 0.09)))


def _terminal_text(world):
    if world.ultron_killed:
        text, col = "ULTRON\nCORE  DEAD", (0.35, 0.35, 0.36, 1)
    elif world.overload is not None:
        text, col = f"CORE OVERLOAD\n\n{int(world.overload * 100)} %", (1.0, 0.75, 0.2, 1)
    elif all(world.breakers_off):
        text, col = "ULTRON\nPROTECTION OFF\n\n> OVERLOAD ?", (1.0, 0.45, 0.2, 1)
    else:
        text, col = f"ULTRON  ONLINE\n\nBREAKERS OFF\n{sum(world.breakers_off)} / {len(BREAKERS)}", (1.0, 0.25, 0.2, 1)
    world.lk["screen"].setText(text)
    world.lk["screen"].setTextColor(*col)


def _panel_text(world):
    seal = {k: "SEALED" if v else "OPEN" for k, v in world.lockdowns.items()}
    lines = ["LOCKDOWN" if world.lockdowns_active else "EXITS", f"HELICOPTER   {seal['helicopter']}",
             f"CABLE CAR   {seal['cable_car']}"]
    if world.lockdowns_active:
        lines += ["", "RELEASE LEVER", _floor_name(world).upper() if PANEL_TELLS_FLOOR else "BEHIND A PHOTO"]
    code = world.lk["code_floor"] = _code_floor(world)
    if code:
        lines += ["", f"CODE: {code.upper()}"]
    tn = world.lk["panel_text"]
    tn.setText("\n".join(lines))
    tn.setTextColor(*((1.0, 0.25, 0.18, 1) if world.lockdowns_active else (0.6, 0.8, 0.62, 1)))
    for k, lamp in world.lk["panel_lamps"].items():
        lamp.setColorScale(*(RED if world.lockdowns[k] else GREEN))


# =================================================================================================
# the paintings
# =================================================================================================
def _rooms(world):
    import furnish as FN
    out = [(r, 0, 0.0, rect) for r, rect in FN.GROUND_ROOMS.items()]
    out.append(("Server Room", 0, 0.0, SERVER_ROOM))
    out.append(("Basement", 0, world.BASEMENT_Z, FN.CELLAR))
    return out + [(r, 1, world.UPPER_Z, rect) for r, rect in FN.UPPER_ROOMS.items()]


CELL = 0.25


def _reachable(world, level):
    """The floor cells you can really walk to on this floor (closed doors count as open)."""
    x0, y0, nx, ny = -23.0, -19.0, int(46 / CELL), int(52 / CELL)
    solid = bytearray(nx * ny)
    closed = [d["closed_box"] for d in world.doors]
    for box in world.colliders_for(level):
        if box in closed or any(box is s["box"] for s in world.lk["shutters"]):
            continue
        a0, a1 = max(0, int((box[0] - 0.46 - x0) / CELL + 0.5)), min(nx, int((box[1] + 0.46 - x0) / CELL + 0.5))
        b0, b1 = max(0, int((box[2] - 0.46 - y0) / CELL + 0.5)), min(ny, int((box[3] + 0.46 - y0) / CELL + 0.5))
        for j in range(b0, b1):
            if a1 > a0:
                solid[j * nx + a0:j * nx + a1] = b"\x01" * (a1 - a0)
    start = (0.0, -10.0)
    s = int((start[1] - y0) / CELL) * nx + int((start[0] - x0) / CELL)
    seen, stack = bytearray(nx * ny), [s]
    seen[s] = 1
    while stack:
        c = stack.pop()
        i = c % nx
        for q, ok in ((c - 1, i > 0), (c + 1, i < nx - 1), (c - nx, c >= nx), (c + nx, c < nx * (ny - 1))):
            if ok and not seen[q] and not solid[q]:
                seen[q] = 1
                stack.append(q)

    def test(x, y):
        i, j = int((x - x0) / CELL), int((y - y0) / CELL)
        return 0 <= i < nx and 0 <= j < ny and bool(seen[j * nx + i])
    return test


def hang_paintings(world):
    """Every corner of every room gets PAINTINGS_PER_CORNER paintings (one on each of its two walls when
    both have room), always where you can walk up to them. One of them hides the lever."""
    import upper_floor as UF
    clear_paintings(world)
    reach = {0: _reachable(world, 0), 1: _reachable(world, 1)}
    busy = {0: [(w[0], w[1], 1.2) for w in HL.WINDOWS], 1: [(w[0], w[1], 1.2) for w in UF.UPPER_WINDOWS]}
    for lv in (0, 1):
        busy[lv] += [(x, y, 1.15) for x, y in HL.WALL_THINGS[:13 if lv == 0 else 16][0 if lv == 0 else 13:]]
        busy[lv] += [(x, y, 0.95) for x, y, level in getattr(world, "wall_hung", ()) if level == lv]
    for thing in (world.fuse_box, world.safe, world.code_spot):
        if thing is not None:
            p = thing["root"].getPos(world.root)
            busy[thing.get("level", 0)].append((p.x, p.y, 1.25))
    busy[0] += [(b[0], b[1], 0.85) for b in BREAKERS]
    order = []
    for room, level, fz, (x0, x1, y0, y1) in _rooms(world):
        doors = world.UPPER_DOORWAYS if level else world.DOORWAYS
        cols = [c for c in world.colliders_for(level)]
        walls = {"N": (y1, 0, x0, x1), "S": (y0, 180, x0, x1), "W": (x0, 90, y0, y1), "E": (x1, -90, y0, y1)}

        def fits(side, t):
            plane, hd, _a, _b = walls[side]
            nx, ny = world._wall_normal(hd)
            x, y = (t, plane) if side in "NS" else (plane, t)
            for d in doors.values():
                flat = (d["orientation"] == "h") == (side in "NS")
                along, across = (d["cx"], d["cy"]) if side in "NS" else (d["cy"], d["cx"])
                if flat and abs(across - plane) < 0.6 and abs(along - t) < d["width"] * 0.5 + 0.75:
                    return None
            if any(math.hypot(x - bx, y - by) < r for bx, by, r in busy[level]):
                return None
            if room == "Basement" and side == "N" and abs(t) < 3.0:      # the gateway
                return None
            if room == "Basement" and side == "S" and abs(t) < 2.6:      # under the stairs
                return None
            fx, fy = x + nx * 0.35, y + ny * 0.35                       # nothing stands in front of it
            hx, hy = (0.36, 0.24) if side in "NS" else (0.24, 0.36)
            if any(c[0] < fx + hx and c[1] > fx - hx and c[2] < fy + hy and c[3] > fy - hy for c in cols):
                return None
            sx, sy = x + nx * 0.85, y + ny * 0.85
            if not reach[level](sx, sy) or world.on_grand_stairs(sx, sy):
                return None
            if abs(world.floor_height(sx, sy, fz) - fz) > 0.05:
                return None
            return dict(room=room, level=level, x=x, y=y, z=fz, hd=hd, pos=Vec3(sx, sy, fz))

        for ns in "NS":
            for ew in "WE":
                found = {}
                for side in (ns, ew):
                    _p, _h, a, b = walls[side]
                    low = (ew == "W") if side in "NS" else (ns == "S")     # which end the corner is at
                    found[side] = iter([a + k * 0.3 if low else b - k * 0.3 for k in range(2, int((b - a) * 0.5 / 0.3) + 1)])
                n, sides = 0, [ns, ew]
                while n < PAINTINGS_PER_CORNER and sides:
                    side = sides.pop(0)
                    for t in found[side]:
                        spot = fits(side, t)
                        if spot is not None:
                            spot["corner"] = ns + ew
                            busy[level].append((spot["x"], spot["y"], 0.95))
                            order.append(spot)
                            n += 1
                            sides.append(side)
                            break
    arts = [t for t in (pack_texture(f"art{k}") for k in range(8)) if t is not None] or [world.creepy_art_tex]
    root = world.root.attachNewNode("lockdown_paintings")
    world.lk["paintings_root"] = root
    last = -1
    for spot in order:
        k = random.choice([i for i in range(len(arts)) if i != last or len(arts) == 1])
        last = k
        _hang(world, root, spot, arts[k])
    lever = random.choice(world.paintings)
    lever["lever"] = True
    _build_lever(world, lever)


def _hang(world, root, spot, tex):
    node = root.attachNewNode("painting")
    w, h = random.choice(((0.62, 0.78), (0.58, 0.74), (0.66, 0.82)))
    node.setPos(spot["x"], spot["y"], spot["z"] + random.uniform(1.62, 1.78))
    node.setH(spot["hd"])
    hinge = node.attachNewNode("painting_hinge")     # it swings on its left edge
    hinge.setPos(-w * 0.5, -0.035, 0)
    c = random.uniform(0.8, 1.15)
    _box(world, hinge, "frame", (w * 0.5, 0, 0), (w, 0.05, h), (0.30 * c, 0.19 * c, 0.09 * c, 1),
         getattr(world, "wood_brown_tex", None))
    cm = CardMaker("art")
    cm.setFrame(0.055, w - 0.055, -h * 0.5 + 0.055, h * 0.5 - 0.055)
    art = hinge.attachNewNode(cm.generate())
    art.setY(-0.03)
    art.setTexture(tex)
    art.setColorScale(1.9, 1.8, 1.7, 1)      # readable in the dark house
    tilt = random.uniform(-3.5, 3.5)
    node.setR(tilt)
    spot.update(node=node, hinge=hinge, w=w, h=h, open=False, lever=False, pulled=False, swing=0.0)
    world.paintings.append(spot)


def _build_lever(world, p):
    """In the wall behind the right painting: a red box with the lever (hidden while the painting is shut)."""
    n = p["node"].attachNewNode("hidden_lever")
    _box(world, n, "hole", (0, -0.004, 0), (0.36, 0.008, 0.46), (0.02, 0.02, 0.02, 1))
    _box(world, n, "plate", (0, -0.010, 0), (0.26, 0.012, 0.36), (0.50, 0.05, 0.04, 1))
    arm = n.attachNewNode("lever_arm")
    arm.setPos(0, -0.012, 0)
    arm.setP(-50)            # up; 50 = pulled down
    _box(world, arm, "lever_rod", (0, -0.13, 0), (0.035, 0.26, 0.035), (0.62, 0.62, 0.65, 1))
    _box(world, arm, "lever_grip", (0, -0.27, 0), (0.15, 0.06, 0.06), (0.85, 0.62, 0.05, 1))
    p["lever_halo"] = _halo(n, (0, -0.25, 0), 0.9, (0.5, 0.05, 0.03, 1))
    p["lever_arm"] = arm
    n.hide()
    p["lever_node"] = n


def clear_paintings(world):
    root = world.lk.pop("paintings_root", None)
    if root is not None and not root.isEmpty():
        root.removeNode()
    world.paintings = []


# =================================================================================================
# the lockdown itself
# =================================================================================================
def kill_ultron(world):
    """The core is burnt out: Ultron dies and, in the same moment, both ways out are sealed."""
    if world.ultron_killed:
        return
    world.overload = None
    world.ultron_killed = True
    for k in world.lockdowns:
        world.lockdowns[k] = True
    world.lk.update(t=0.0, panel_read=False)
    world.ultron_timer = ULTRON_RETURNS if ULTRON_RETURNS > 0 else None
    hang_paintings(world)
    for s in world.lk["shutters"]:
        s["node"].show()
        s["cols"].append(s["box"])
        world.sound_events.append(("heavy_fall", s["node"].getPos(world.root), 1.0, 0.7))
    _build_guides(world)
    _terminal_text(world)
    _panel_text(world)
    for g in world.lk["leds"]:
        g.setColorScale(0.10, 0.02, 0.02, 1)
    world.lk["core"].setColorScale(0.03, 0.03, 0.035, 1)
    world.lk["core_halo"].hide()
    world.story_events.append("ultron_killed")


def lift_lockdowns(world):
    """The lever: both seals open in the same moment."""
    for k in world.lockdowns:
        world.lockdowns[k] = False
    for s in world.lk["shutters"]:
        if s["box"] in s["cols"]:
            s["cols"].remove(s["box"])
        world.sound_events.append(("gate_creak", s["node"].getPos(world.root), 0.9, 0.9))
    for np in (world.lk.pop("guides", None),):
        if np is not None:
            np.removeNode()
    world.lk["chevrons"], world.lk["beacons"] = [], []
    _panel_text(world)
    world.story_events.append("lockdown_lifted")


def _build_guides(world):
    """Red arrows on the floor and red lamps from everywhere down to the Basement."""
    root = world.root.attachNewNode("lockdown_guides")
    world.lk["guides"] = root
    z1 = world.UPPER_Z
    routes = (((9.6, -14.6), (8.0, -16.0), (3.4, -15.2), (0.0, -11.0), (0.0, 16.4), 0.0),
              ((0.0, 6.0), (0.0, -14.4), (4.6, -14.4), z1), ((5.4, -3.4), (1.0, -2.4), 0.0),
              ((0.0, 22.9), (0.0, 26.2), world.BASEMENT_Z))
    lights = []
    for *pts, z in routes:
        dist = 0.0
        for a, b in zip(pts, pts[1:]):
            d = Vec3(b[0] - a[0], b[1] - a[1], 0)
            length = d.length()
            d.normalize()
            while dist < length:
                c = root.attachNewNode("arrow")
                c.setPos(a[0] + d.x * dist, a[1] + d.y * dist, z + 0.03)
                c.setH(math.degrees(math.atan2(-d.x, d.y)))
                for sgn in (-1, 1):
                    arm = _box(world, c, "arrow_arm", (sgn * 0.13, -0.10, 0), (0.09, 0.42, 0.012), (1, 1, 1, 1))
                    arm.setH(sgn * 38)
                c.flattenStrong()
                c.setBin("fixed", 1)         # over the ground fog, still hidden by walls
                _glow(c, (1, 0.05, 0.03, 1))
                lights.append(c)
                dist += 1.7
            dist -= length
    world.lk["chevrons"] = lights
    beacons = []
    for x, y, z in ((7.8, -14.0, 2.9), (0.0, -1.6, 3.95), (0.0, 16.45, 3.95), (0.0, 26.9, world.BASEMENT_Z + 2.7),
                    (0.0, -0.4, 3.95), (0.0, -1.6, z1 + 3.95), (3.9, -14.5, z1 + 2.9), (4.2, -4.4, 2.9)):
        _glow(_box(world, root, "beacon", (x, y, z), (0.16, 0.16, 0.14), (1, 1, 1, 1)), (1.0, 0.12, 0.08, 1))
        beacons.append(_halo(root, (x, y, z), 2.2, (0.8, 0.04, 0.03, 1)))
    world.lk["beacons"] = beacons


# =================================================================================================
# every frame (from World.update_doors)
# =================================================================================================
def update(world, dt):
    lk = world.lk
    if "root" not in lk:
        return
    lk["t"] += dt
    t = lk["t"]
    if _code_floor(world) != lk.get("code_floor"):    # the code is placed after the panel is built
        _panel_text(world)
    if not world.ultron_killed:
        for k, g in enumerate(lk["leds"]):
            on = 0.55 + 0.45 * (math.sin(t * (2.1 + k * 1.3) + k * 2.0) > -0.2)
            if world.overload is not None:
                on = random.uniform(0.1, 1.6)
            g.setColorScale(on, on, on, 1)
        beat = 0.55 + 0.45 * math.sin(t * 2.4)
        if world.overload is not None:
            beat = random.uniform(0.5, 1.0) + world.overload
        lk["core"].setColorScale(0.5 + 0.5 * beat, 0.05 + 0.25 * (world.overload or 0.0) * beat, 0.04, 1)
        lk["core_halo"].setColorScale(0.45 * beat, 0.04 * beat, 0.03 * beat, 1)
    # the core burns out while you are in the room
    if world.overload is not None:
        if lk["in_room"]:
            before = int(world.overload * 100)
            world.overload = min(1.0, world.overload + dt / max(0.1, OVERLOAD_TIME))
            if int(world.overload * 100) != before:
                _terminal_text(world)
            if random.random() < dt * 2.2:       # sparks out of the machines
                b = random.choice(lk["breakers"])
                at = b["at"] if random.random() < 0.5 else Vec3(TERMINAL[0] - 0.4, TERMINAL[1] + random.uniform(-1.2, 1.2), 2.4)
                world._spawn_sparks(Point3(at), Vec3(b["n"]) if at is b["at"] else Vec3(-1, 0, 0), 12)
                world.sound_events.append(("fuse_zap", Vec3(at), 0.7, random.uniform(0.8, 1.15)))
            if world.overload >= 1.0:
                kill_ultron(world)
    for b, off in zip(lk["breakers"], world.breakers_off):
        goal = 40.0 if off else -40.0
        p = b["arm"].getP()
        if abs(p - goal) > 0.1:
            b["arm"].setP(p + max(-dt * 420, min(dt * 420, goal - p)))
    # shutters fall fast, roll up slowly
    for s in lk["shutters"]:
        down = world.lockdowns[s["name"]]
        if down and s["k"] < 1.0:
            s["k"] = min(1.0, s["k"] + dt * 2.6)
        elif not down and s["k"] > 0.0:
            s["k"] = max(0.0, s["k"] - dt * 0.5)
            if s["k"] <= 0.0:
                s["node"].hide()
        if s["k"] > 0.0:                         # it rolls out of the ceiling
            s["node"].setScale(1, 1, max(0.02, s["k"]))
            s["node"].setZ(s["floor"] + s["height"] * (1.0 - s["k"]))
            on = down and math.sin(t * 7.0) > 0.0
            s["lamp"].setColorScale(0.8 if on else 0.08, 0.04 if on else 0.0, 0.02 if on else 0.0, 1)
    if world.lockdowns_active:
        n = max(1, len(lk["chevrons"]))
        for i, c in enumerate(lk["chevrons"]):   # a wave of light runs toward the Basement
            k = 0.22 + 0.9 * max(0.0, math.cos((i * 0.9 - t * 6.0))) ** 3
            c.setColorScale(k, 0.05 * k, 0.03 * k, 1)
        for i, b in enumerate(lk["beacons"]):
            k = max(0.0, math.sin(t * 5.0 + i * 0.7)) ** 2
            b.setColorScale(0.15 + 0.85 * k, 0.05 * k, 0.03 * k, 1)
        lk["panel_halo"].setColorScale(0.35 * (0.6 + 0.4 * math.sin(t * 5.0)), 0.02, 0.01, 1)
    else:
        lk["panel_halo"].setColorScale(0, 0, 0, 1)
    for p in world.paintings:
        goal = 1.0 if p["open"] else 0.0
        if p["swing"] < goal:
            p["swing"] = min(1.0, p["swing"] + dt * 2.6)
            u = 1.0 - (1.0 - p["swing"]) ** 3
            p["hinge"].setH(-112.0 * u)
        if p["lever"]:
            p["lever_halo"].setColorScale(*((0.03, 0.4, 0.08, 1) if p["pulled"] else
                                            (0.45 + 0.25 * math.sin(t * 6.0), 0.05, 0.03, 1)))
            if p["pulled"] and p["lever_arm"].getP() < 50.0:
                p["lever_arm"].setP(min(50.0, p["lever_arm"].getP() + dt * 260.0))


def alarm_light(world):
    """How red the house is right now (0..1): main.py's AmbientLight for the alarm."""
    if not world.lockdowns_active:
        return 0.0
    fade = 1.0 if world.lk["t"] < ALARM_LOUD else 0.55
    return fade * (0.25 + 0.75 * max(0.0, math.sin(world.lk["t"] * 3.1)) ** 2)


# =================================================================================================
# using things (from World._nearest_target / get_interact_prompt / interact)
# =================================================================================================
def targets(world, player_pos):
    """Usable things near the player: (kind, position, reach, payload)."""
    level, room = world.level_of(player_pos), world.get_current_section(player_pos)
    out = []
    if room == "Server Room" and not world.ultron_killed:
        for i, b in enumerate(world.lk["breakers"]):
            if not world.breakers_off[i]:
                out.append(("lk_breaker", b["pos"], 1.5, i))
        if world.overload is None:
            out.append(("lk_terminal", Vec3(TERMINAL[0] - 1.05, TERMINAL[1], 0), 1.7, None))
    if room == "Basement":
        out.append(("lk_panel", Vec3(PANEL[0], PANEL[1] - 0.9, 0), 1.5, None))
    if world.lockdowns_active:
        for p in world.paintings:
            if p["level"] == level and p["room"] == room:
                if not p["open"]:
                    out.append(("lk_painting", p["pos"], 1.25, p))
                elif p["lever"] and not p["pulled"] and p["swing"] > 0.6:
                    out.append(("lk_lever", p["pos"], 1.5, p))
    return out


def prompt(world, kind, payload):
    if kind == "lk_breaker":
        return "Press [E] to switch off the breaker"
    if kind == "lk_terminal":
        if all(world.breakers_off):
            return "Press [E] to OVERLOAD the core"
        return "Main terminal - the core is protected: breakers off " f"{sum(world.breakers_off)} / {len(BREAKERS)}"
    if kind == "lk_panel":
        return "Press [E] to read the lockdown panel"
    if kind == "lk_painting":
        return "Press [E] to look behind the photograph"
    return "Press [E] to PULL THE LEVER"


def interact(world, kind, payload):
    if kind == "lk_breaker":
        world.breakers_off[payload] = True
        b = world.lk["breakers"][payload]
        b["lamp"].setColorScale(*OFF)
        world._spawn_sparks(Point3(b["at"]), Vec3(b["n"]), 14)
        world.sound_events.append(("fuse_zap", Vec3(b["at"]), 1.0, 0.85))
        _terminal_text(world)
        left = len(BREAKERS) - sum(world.breakers_off)
        msg = (f"The breaker slams down. {left} more." if left
               else "The last breaker is down - the core has no protection now. The main terminal!")
        return world._result("breaker", msg, noise=(Vec3(b["at"]), 0.35))
    if kind == "lk_terminal":
        if not all(world.breakers_off):
            return world._result("terminal", "The core is protected. Switch off the 3 breakers on the walls of this room first.")
        world.overload = 0.0
        _terminal_text(world)
        return world._result("overload", "OVERLOAD STARTED. Stay in the Server Room until the core burns out... "
                                         "and everything down here has heard it.",
                             noise=(Vec3(TERMINAL[0], TERMINAL[1], 1.0), 1.0))
    if kind == "lk_panel":
        code = _code_floor(world)
        if code == "Basement":
            code = "  The safe code is written down here, in the Basement."
        elif code:
            code = f"  The safe code is written on the {code}."
        if world.lockdowns_active:
            world.lk["panel_read"] = True
            where = f"  It is somewhere on the {_floor_name(world)}." if PANEL_TELLS_FLOOR else ""
            if _floor_name(world) == "Basement" and PANEL_TELLS_FLOOR:
                where = "  It is down here, in the Basement."
            return world._result("panel", "Helicopter: SEALED.  Cable car: SEALED.  One lever opens both - it is hidden "
                                          "behind a photograph." + where + code)
        return world._result("panel", "Two lamps: HELICOPTER and CABLE CAR. Both are green." + code)
    if kind == "lk_painting":
        payload["open"] = True
        res = world._result("painting", "", noise=(Vec3(payload["pos"]) + Vec3(0, 0, 1.0), 0.12))
        world.sound_events.append(("door_creak", Vec3(payload["x"], payload["y"], payload["z"] + 1.7), 0.4,
                                   random.uniform(1.6, 1.9)))
        if payload["lever"]:
            payload["lever_node"].show()
            res["message"] = "A lever! It was hidden behind this one."
        else:
            res["message"] = random.choice(("Bare wall.", "Nothing. Only a pale square on the wall.", "Nothing behind it...",
                                            "Dust and old nails."))
        res["painting"] = payload
        return res
    if kind == "lk_lever":
        payload["pulled"] = True
        world.sound_events.append(("key_click", Vec3(payload["pos"]) + Vec3(0, 0, 1.7), 1.0, 0.6))
        lift_lockdowns(world)
        return world._result("lever", "CLUNK. Far away two steel shutters roll up. Both ways out are open - GET OUT!",
                             noise=(Vec3(payload["pos"]) + Vec3(0, 0, 1.0), 0.6))
    return None


# =================================================================================================
# the film of Ultron's death (main.py: phase "film")
# =================================================================================================
class DeathFilm:
    """Ultron upstairs: sparks, its light dies, it falls. Then a shutter crashes down. update() returns
    True at the end; stop() may be called at any time (SPACE skips it)."""

    FALL, GATE, END = 1.9, 4.3, 6.4

    def __init__(self, app, world, ultron):
        self.app, self.world, self.m = app, world, ultron
        self.t = 0.0
        self.shot = 0
        self.landed = False
        m = ultron
        # turn it so that it falls into free space and the camera sees it from the side
        z = world.UPPER_Z
        best = None
        for k in range(24):
            h = k * 15.0
            a = math.radians(h)
            fall = Vec3(math.sin(a), -math.cos(a), 0)
            for side in (55, -55):
                b = a + math.radians(side)
                view = Vec3(math.sin(b), -math.cos(b), 0)
                free = 0.0
                for d in (0.8, 1.4, 2.0, 2.6):
                    if world._blocked(m.pos.x + fall.x * d, m.pos.y + fall.y * d, 0.25, 1):
                        break
                    free += 1.0
                for d in (0.9, 1.6, 2.3, 3.0, 3.6):
                    if world._blocked(m.pos.x + view.x * d, m.pos.y + view.y * d, 0.25, 1):
                        break
                    free += 1.2
                    cam = m.pos + view * d
                if free > 0 and (best is None or free > best[0] + 0.01):
                    best = (free, h, Vec3(cam) if free >= 1.2 else m.pos + view)
        _f, h, cam = best or (0, 0.0, m.pos + Vec3(0, -2.5, 0))
        m.node.setPos(m.pos)
        m.node.setH(h)
        self.cam = Vec3(cam.x, cam.y, z + 1.5)
        a = math.radians(h)
        self.fall = Vec3(math.sin(a), -math.cos(a), 0)
        self.fov = app.camLens.getFov()[0]
        app.scares.prepare()                      # the bodies for the jump scares, loaded now
        app.camLens.setFov(68)
        app.sounds.play("fuse_zap", 1.0, 0.7)

    def update(self, dt):
        self.t += dt
        t, app, m = self.t, self.app, self.m
        cam = app.camera
        if t < self.GATE:
            k = max(0.0, min(1.0, (t - self.FALL) / 0.75))
            m.power_down(min(1.0, t / self.FALL), k)
            if t < self.FALL + 0.6 and random.random() < dt * 14.0:
                p = m.pos + Vec3(random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3), random.uniform(1.0, 2.3) * (1 - k * 0.8))
                self.world._spawn_sparks(Point3(p), Vec3(random.uniform(-1, 1), random.uniform(-1, 1), 0.2), 9)
                app.sounds.play_at("fuse_zap", p, self.cam, 0.8, random.uniform(0.7, 1.2))
            if k >= 1.0 and not self.landed:
                self.landed = True
                app.sounds.play("heavy_fall", 1.0, 0.75)
                app.sounds.play("boom", 0.8)
            shake = 0.03 if self.landed and t < self.FALL + 1.1 else 0.006
            cam.setPos(app.render, self.cam + Vec3(*(random.uniform(-shake, shake) for _ in range(3))))
            on = m.pos + self.fall * (1.15 * k)      # the camera follows it down
            cam.lookAt(app.render, Point3(on.x, on.y, m.pos.z + 1.45 - 1.2 * k))
            return False
        if self.shot == 0:
            self.shot = 1
            s = self.world.lk["shutters"][1]
            s["k"] = 0.0                          # you see it come down
            app.scares.warm_up(Vec3(-0.7, 36.5, self.world.BASEMENT_Z))   # behind it: nobody sees them
            app.sounds.play("heavy_fall", 1.0, 0.65)
        z = self.world.BASEMENT_Z
        cam.setPos(app.render, 1.5, 28.7, z + 1.7)
        cam.lookAt(app.render, Point3(0, 32.3, z + 1.75))
        return t >= self.END

    def stop(self):
        self.app.scares.warm_up()
        self.app.camLens.setFov(self.fov)
        self.m.power_down(1.0, 1.0)
        for s in self.world.lk["shutters"]:
            s["k"] = 1.0


def make_alarm_light(render):
    """Red light over everything while the alarm runs. An ambient light, black until then: Panda adds
    all ambient lights up, so it costs nothing and no shader has to be made again."""
    light = AmbientLight("lockdown_alarm")
    light.setColor((0, 0, 0, 1))
    render.setLight(render.attachNewNode(light))
    return light
