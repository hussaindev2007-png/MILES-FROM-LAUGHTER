"""The cable car: the second way out of the haveli (used by world.py and main.py).

The haveli stands on the edge of a cliff in the mountains. A gap in the back lawn's west wall
leads onto an old cable car station: a concrete platform at the cliff edge, a steel shelter
with the big cable wheel, a dead diesel generator, the machine that drives the wheel (its
battery cradle is empty), the start lever (its handle snapped off) and the orange gondola,
waiting at the edge. The cable runs out over a deep valley to a small station on the far
mountain. Snowy peaks and the green aurora fill the western sky.

To ride it you need
  * the HELICOPTER BATTERY: it sits in a locked box on the helicopter on the roof, bolted down
    under a steel strap. The helicopter KEY opens the box, a SPANNER (somewhere in the house,
    upstairs or down) undoes the bolts. Without its battery the helicopter can't fly, so the
    player has to choose (the battery can be put back).
  * the LEVER HANDLE: it lies somewhere downstairs (the Mimicer's floor).
Battery into the machine (sparks, lights, the wheel groans, the noise draws the Mimicer to the
cellar gate) + handle on the lever + pull = the ending (class Ride): the gondola leaves, the
Mannequin leaps after it and clings on, the gondola stops over the valley, the light dies,
something thumps on the roof, its face at the window... it falls into the valley, a red glow
flares far below, and the gondola carries you on into the fog to the far station.

Layout (level 0, ground z 0), seen from above (north = +y):

      y = 60.5  +---- railing ------------------------------------+  lawn wall
                |  machine (battery cradle)                       |  (x = -16.6)
   cliff  [gondola] <- bay   wheel     shelter                    gap  -> the lawn
   x=-25.9      |  lever                                          |
                |                                  generator      |
      y = 47.0  +---- railing ------------------------------------+
"""
import math
import random

from panda3d.core import (
    CardMaker,
    ColorBlendAttrib,
    CompassEffect,
    Fog,
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    OmniBoundingVolume,
    PNMImage,
    Point3,
    PointLight,
    TextureStage,
    TransparencyAttrib,
    Vec3,
)

import house_look as HL

# --------------------------------------------------------------------------------- layout
GAP_Y0, GAP_Y1 = 52.6, 55.4          # the gap in the lawn's west wall
PLAT_X0, PLAT_X1 = -25.0, -16.6      # the platform deck (x0 = its cliff edge)
PLAT_Y0, PLAT_Y1 = 47.0, 60.5
CLIFF_X = -26.2                      # the forest ground ends here and the rock drops away
BOUNDS_X = -25.8                     # the player can't go further west than this
CABLE_Y = 54.0
GRIP_Z = 4.25                        # cable height above the deck at the station
CABIN_F = -3.85                      # gondola cabin floor, below the grip (one step up from the deck)
DOCK_X = -26.55                      # gondola centre when it waits at the platform
CAB_X, CAB_Y, CAB_H = 1.3, 1.1, 2.2  # cabin half length (along the cable), half width, height
WHEEL = Vec3(-21.4, CABLE_Y, 3.15)   # the big cable wheel (axle along y), radius 1.1: its top holds the cable
WHEEL_R = 1.1
MACHINE = (-19.4, 59.6)              # machine cabinet centre (against the north railing)
MACHINE_USE = Vec3(-19.4, 58.2, 0.0)
GENERATOR = (-18.5, 48.2)
GENERATOR_USE = Vec3(-18.5, 49.5, 0.0)
LEVER = (-23.7, 51.0)
LEVER_USE = Vec3(-22.9, 51.7, 0.0)
GONDOLA_USE = Vec3(-24.2, CABLE_Y, 0.0)
STATION_SPOT = Vec3(-20.5, CABLE_Y, 0.0)

VALLEY_Z = -150.0
FAR_X = -405.0                       # the far station (on the far mountain)
SAG = 34.0                           # how far the cable hangs down in the middle
MOON_DIR = Vec3(-0.243, 0.908, 0.342)

ORANGE = (0.86, 0.50, 0.10, 1)
ORANGE_DARK = (0.60, 0.33, 0.07, 1)
CREAM = (0.84, 0.82, 0.76, 1)
STEEL = (0.36, 0.37, 0.39, 1)
DARK = (0.08, 0.08, 0.085, 1)
RUST = (0.38, 0.21, 0.12, 1)
CONCRETE = (0.50, 0.50, 0.52, 1)

HELD = {  # main.py adds these to Character.HELD (builder on the World, scale, grip, height)
    "heli_battery": ("_make_heli_battery_model", 0.75, 0.0, -0.22),
    "lever_handle": ("_make_lever_handle_model", 1.0, 0.2, -0.05),
    "spanner": ("_make_spanner_model", 1.3, 0.08, -0.03),
}


def _w():
    import world
    return world


def _smoothstep(e0, e1, x):
    t = (x - e0) / (e1 - e0)
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return t * t * (3.0 - 2.0 * t)


def _smooth(x):
    return _smoothstep(0.0, 1.0, x)


def _box(world, parent, name, pos, scale, color, tex=None, tex_scale=(1.0, 1.0), hpr=None):
    node = HL._box(world, parent, name, Vec3(*pos), scale, color, tex, tex_scale)
    if hpr:
        node.setHpr(*hpr)
    return node


def _plain_box(parent, name, pos, scale, color, hpr=None):
    node = _w().create_3d_box_node(name, parent, color=color)
    node.setPos(*pos)
    node.setScale(*scale)
    if hpr:
        node.setHpr(*hpr)
    return node


# --------------------------------------------------------------------------------- the valley
def terrain_h(x, y):
    """Ground height of the valley: deep in the middle, ridges to the north and south, and the
    far mountain in the west (the far station stands on its eastern slope)."""
    dy = abs(y - CABLE_Y)
    side = _smoothstep(90.0, 300.0, dy) * 190.0
    peak = 240.0 * math.exp(-(((x + 505.0) / 105.0) ** 2 + ((y - CABLE_Y) / 150.0) ** 2))
    n = (14.0 * math.sin(x * 0.031 + y * 0.017) + 9.0 * math.sin(x * 0.067 - y * 0.043)
         + 5.0 * math.sin(x * 0.13 + y * 0.11) + 3.0 * math.sin(x * 0.29 - y * 0.23))
    return VALLEY_Z + side + peak + n * (0.45 + 0.55 * _smoothstep(30.0, 160.0, dy))


FAR_Z = round(terrain_h(FAR_X, CABLE_Y) + 7.0, 2)   # far station floor
FAR_DOCK_X = FAR_X + 4.6                           # where the gondola stops over there
CABLE_LEN = DOCK_X - FAR_DOCK_X                    # metres along x from dock to dock


def cable_point(d):
    """Point on the cable d metres (measured along x) west of the dock at the station."""
    s = max(0.0, min(1.0, d / CABLE_LEN))
    z = GRIP_Z + FAR_Z * s - SAG * 4.0 * s * (1.0 - s)   # from GRIP_Z here to FAR_Z + GRIP_Z over there
    return Vec3(DOCK_X - d, CABLE_Y, z)


def _shade(normal, rock, snow, k_snow, contrast=0.7):
    lit = (1.0 - contrast) + contrast * max(0.0, normal.dot(MOON_DIR))
    return tuple((rock[i] + (snow[i] - rock[i]) * k_snow) * lit for i in range(3)) + (1.0,)


def _heightfield(name, parent, x0, x1, y0, y1, nx, ny, height):
    """Terrain mesh with its moonlight and snow baked into the vertex colours (no lights needed)."""
    vdata = GeomVertexData(name, GeomVertexFormat.getV3c4(), Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    cw = GeomVertexWriter(vdata, "color")
    dx, dy = (x1 - x0) / nx, (y1 - y0) / ny
    rock, snow = (0.075, 0.078, 0.095), (0.42, 0.45, 0.52)
    for j in range(ny + 1):
        y = y0 + dy * j
        for i in range(nx + 1):
            x = x0 + dx * i
            z = height(x, y)
            n = Vec3(height(x - 4.0, y) - height(x + 4.0, y), height(x, y - 4.0) - height(x, y + 4.0), 8.0)
            n.normalize()
            snowline = -45.0 + 18.0 * math.sin(x * 0.05 + y * 0.03)
            k = _smoothstep(snowline - 25.0, snowline + 10.0, z) * _smoothstep(0.45, 0.8, n.z)
            vw.addData3f(x, y, z)
            cw.addData4f(*_shade(n, rock, snow, k, 0.45))
    tris = GeomTriangles(Geom.UHStatic)
    row = nx + 1
    for j in range(ny):
        for i in range(nx):
            a = j * row + i
            tris.addVertices(a, a + 1, a + row + 1)
            tris.addVertices(a, a + row + 1, a + row)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    gn = GeomNode(name)
    gn.addGeom(geom)
    node = parent.attachNewNode(gn)
    node.setTwoSided(True)
    return node


def _cliff(name, parent, y0, y1):
    """The rock face under the station: from the forest edge (z 0) down to the valley floor."""
    vdata = GeomVertexData(name, GeomVertexFormat.getV3c4(), Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    cw = GeomVertexWriter(vdata, "color")
    ny, nz = 64, 26
    pts = []
    for k in range(nz + 1):
        f = k / nz                        # 0 at the top, 1 at the bottom
        z = VALLEY_Z * (f ** 1.15)
        for j in range(ny + 1):
            y = y0 + (y1 - y0) * j / ny
            jag = 0.0 if k == 0 else (1.6 * math.sin(y * 0.37 + z * 0.21) + 0.9 * math.sin(y * 1.13 - z * 0.47)
                                      + 0.5 * math.sin(y * 2.7 + z * 1.3))
            x = CLIFF_X - 7.0 * f - jag * (0.4 + 0.6 * f)
            pts.append(Vec3(x, y, z))
    row = ny + 1
    for k in range(nz + 1):
        for j in range(ny + 1):
            p = pts[k * row + j]
            a = pts[k * row + min(ny, j + 1)] - pts[k * row + max(0, j - 1)]
            b = pts[min(nz, k + 1) * row + j] - pts[max(0, k - 1) * row + j]
            n = b.cross(a)
            if n.x > 0.0:
                n = -n
            n.normalize()
            depth = 1.0 - 0.75 * (k / nz)
            c = _shade(n, (0.20 * depth, 0.19 * depth, 0.19 * depth), (0.5, 0.52, 0.58), 0.0)
            vw.addData3f(p)
            cw.addData4f(*c)
    tris = GeomTriangles(Geom.UHStatic)
    for k in range(nz):
        for j in range(ny):
            a = k * row + j
            tris.addVertices(a, a + row, a + row + 1)
            tris.addVertices(a, a + row + 1, a + 1)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    gn = GeomNode(name)
    gn.addGeom(geom)
    node = parent.attachNewNode(gn)
    node.setTwoSided(True)
    node.setLightOff()
    return node


def _soft_glow_image(size=128, color=(1.0, 0.35, 0.12)):
    def build():
        img = PNMImage(size, size, 4)
        c = (size - 1) * 0.5
        for y in range(size):
            for x in range(size):
                r = math.hypot(x - c, y - c) / c
                a = max(0.0, 1.0 - r) ** 2.2
                img.setXelA(x, y, color[0], color[1] * (0.6 + 0.4 * a), color[2], a)
        return img
    return build


def _flakes_image(size=256, count=150, seed=31):
    def build():
        rng = random.Random(seed)
        img = PNMImage(size, size, 4)
        img.fill(1.0, 1.0, 1.0)
        img.alphaFill(0.0)
        for _ in range(count):
            cx, cy = rng.uniform(0, size), rng.uniform(0, size)
            r = rng.uniform(0.9, 2.4)
            for yy in range(int(cy - r - 1), int(cy + r + 2)):
                for xx in range(int(cx - r - 1), int(cx + r + 2)):
                    d = math.hypot(xx - cx, yy - cy)
                    a = max(0.0, 1.0 - d / (r + 0.5))
                    px, py = xx % size, yy % size
                    img.setAlpha(px, py, min(1.0, img.getAlpha(px, py) + a * 0.95))
        return img
    return build


def _streaks_image(w=256, h=32, seed=12):
    """Aurora rays: brighter and dimmer vertical streaks."""
    def build():
        rng = random.Random(seed)
        img = PNMImage(w, h, 4)
        cols = [rng.random() for _ in range(w // 4)]
        for x in range(w):
            u = x / 4.0
            i0 = int(u) % len(cols)
            i1 = (i0 + 1) % len(cols)
            t = u - int(u)
            v = cols[i0] + (cols[i1] - cols[i0]) * t
            v = 0.35 + 0.65 * v ** 1.6
            for y in range(h):
                img.setXelA(x, y, 1.0, 1.0, 1.0, v)
        return img
    return build


def _texture(name, size, channels, build, clamp=False):
    return HL._texture(name, HL._cached(name, size, channels, build), clamp=clamp)


def _additive(node):
    node.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OIncomingAlpha,
                                         ColorBlendAttrib.OOne))
    node.setDepthWrite(False)
    node.setLightOff()
    node.setFogOff()
    return node


# --------------------------------------------------------------------------------- the sky
def build_sky(world, sky):
    """Snowy mountains all round the horizon (tallest in the west) and the aurora, both on the
    camera-centred sky (world._build_night_sky), so they are always far away."""
    rng = random.Random(606)
    vdata = GeomVertexData("mountains", GeomVertexFormat.getV3c4(), Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    cw = GeomVertexWriter(vdata, "color")
    seg, radius = 300, 12.4
    tops = []
    peaks = [(rng.uniform(0, 2 * math.pi), rng.uniform(0.015, 0.06), rng.uniform(0.03, 0.12)) for _ in range(60)]
    for s in range(seg + 1):
        az = 2.0 * math.pi * s / seg
        west = max(0.0, -math.sin(az)) ** 2         # +1 straight west (the valley side)
        e = 0.035 + 0.02 * math.sin(az * 3.0 + 1.0) + 0.13 * west
        for pa, h, wdt in peaks:
            d = abs((az - pa + math.pi) % (2 * math.pi) - math.pi)
            if d < wdt:
                e += h * (1.0 + 1.6 * west) * (1.0 - d / wdt)
        tops.append(e)
    tris = GeomTriangles(Geom.UHStatic)
    base_el = -0.16
    idx = 0
    for s in range(seg):
        az0, az1 = 2.0 * math.pi * s / seg, 2.0 * math.pi * (s + 1) / seg
        e0, e1 = tops[s], tops[s + 1]
        lit = 1.0 if (e1 - e0) * math.cos(az0 + 0.26) < 0.0 else 0.55   # sunny / shady sides of the peaks
        for az, e in ((az0, e0), (az1, e1)):
            x, y = math.sin(az) * radius, math.cos(az) * radius
            snow = e - 0.045 - 0.01 * math.sin(az * 17.0)
            for el, col in ((base_el, (0.015, 0.02, 0.035)), (snow - 0.03, (0.05, 0.06, 0.09)),
                            (snow, (0.30 * lit, 0.33 * lit, 0.41 * lit)), (e, (0.46 * lit, 0.50 * lit, 0.60 * lit))):
                vw.addData3f(x, y, radius * math.tan(el))
                cw.addData4f(col[0], col[1], col[2], 1.0)
        for r in range(3):
            a, b = idx + r, idx + 4 + r
            tris.addVertices(a, b, b + 1)
            tris.addVertices(a, b + 1, a + 1)
        idx += 8
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    gn = GeomNode("sky_mountains")
    gn.addGeom(geom)
    mountains = sky.attachNewNode(gn)
    mountains.setTwoSided(True)
    mountains.setBin("background", 4)

    # the aurora: three glowing green curtains in the western sky
    tex = _texture("aurora_streaks", 256, 4, _streaks_image())
    world.aurora = []
    for k, (a0, a1, base, height, phase) in enumerate(((-2.05, -0.95, 0.16, 0.36, 0.0), (-1.55, -0.45, 0.22, 0.30, 1.7),
                                                        (-2.4, -1.5, 0.27, 0.24, 3.1))):
        vd = GeomVertexData("aurora", GeomVertexFormat.getV3c4t2(), Geom.UHStatic)
        avw, acw, atw = GeomVertexWriter(vd, "vertex"), GeomVertexWriter(vd, "color"), GeomVertexWriter(vd, "texcoord")
        n = 48
        for i in range(n + 1):
            f = i / n
            az = a0 + (a1 - a0) * f
            r = 11.6 - k * 0.3
            el_b = base + 0.05 * math.sin(f * 7.0 + phase) + 0.025 * math.sin(f * 17.0 + phase * 2.0)
            edge = math.sin(math.pi * f) ** 0.6           # the curtain fades out at both ends
            for el, col in ((el_b - 0.02, (0.15, 0.9, 0.45, 0.0)), (el_b + 0.015, (0.25, 1.0, 0.55, 0.85 * edge)),
                            (el_b + height * 0.45, (0.18, 0.75, 0.55, 0.35 * edge)),
                            (el_b + height, (0.35, 0.25, 0.65, 0.0))):
                ce = math.cos(el)
                avw.addData3f(math.sin(az) * ce * r, math.cos(az) * ce * r, math.sin(el) * r)
                acw.addData4f(*col)
                atw.addData2f(f * 6.0, el)
        at = GeomTriangles(Geom.UHStatic)
        for i in range(n):
            for r_ in range(3):
                a = i * 4 + r_
                at.addVertices(a, a + 4, a + 5)
                at.addVertices(a, a + 5, a + 1)
        g = Geom(vd)
        g.addPrimitive(at)
        gnode = GeomNode("aurora")
        gnode.addGeom(g)
        curtain = sky.attachNewNode(gnode)
        curtain.setTwoSided(True)
        curtain.setTexture(tex)
        _additive(curtain)
        curtain.setDepthTest(False)
        curtain.setBin("background", 2)
        world.aurora.append([curtain, phase, 0.0])


# --------------------------------------------------------------------------------- the station
def build(world):
    """Station, cliff, valley, far station and the cable (after the lawn is built)."""
    root = world.root.attachNewNode("cable_car_station")
    for light in (getattr(world, "moon_light_np", None), getattr(world, "night_amb_np", None)):
        if light is not None:
            root.setLight(light)
    cols = world.colliders
    world.cc_powered = False
    world.cc_handle = False
    world.cc_flicker = 0.0
    cc = {"root": root}
    world.cc = cc

    # ground strips round the lawn's west side (the house stands further south)
    for cx, cy, sx, sy in ((CLIFF_X + 1.5, 8.0, 3.0, 66.6), (-19.9, 37.45, 6.6, 7.7)):
        HL.flat_grid(root, "cc_ground", cx, cy, -0.03, sx, sy, True, (0.42, 0.41, 0.36, 1), world.ground_tex, 0.25, step=1.5)
    # the platform: a concrete deck with a kerb and railings
    HL.flat_grid(root, "cc_deck", (PLAT_X0 + PLAT_X1) * 0.5, (PLAT_Y0 + PLAT_Y1) * 0.5, 0.012, PLAT_X1 - PLAT_X0,
                 PLAT_Y1 - PLAT_Y0, True, CONCRETE, world.wall_tex, 0.35, step=0.8)
    _box(world, root, "cc_deck_edge", (PLAT_X0 + 0.1, (PLAT_Y0 + PLAT_Y1) * 0.5, -0.4), (0.2, PLAT_Y1 - PLAT_Y0, 0.8),
         CONCRETE, world.wall_tex, (3.0, 0.3))
    rail = (0.20, 0.17, 0.15, 1)
    runs = (((PLAT_X1, PLAT_Y1), (PLAT_X0, PLAT_Y1)), ((PLAT_X1, PLAT_Y0), (PLAT_X0, PLAT_Y0)),
            ((PLAT_X0, PLAT_Y0), (PLAT_X0, CABLE_Y - CAB_Y - 0.25)), ((PLAT_X0, CABLE_Y + CAB_Y + 0.25), (PLAT_X0, PLAT_Y1)))
    for (xa, ya), (xb, yb) in runs:
        length = math.hypot(xb - xa, yb - ya)
        n = max(1, int(length / 1.6))
        for i in range(n + 1):
            f = i / n
            _plain_box(root, "rail_post", (xa + (xb - xa) * f, ya + (yb - ya) * f, 0.55), (0.07, 0.07, 1.1), rail)
        for z in (0.55, 1.08):
            _plain_box(root, "rail_bar", ((xa + xb) * 0.5, (ya + yb) * 0.5, z),
                       (max(0.05, abs(xb - xa)), max(0.05, abs(yb - ya)), 0.05), rail)
        cols.append((min(xa, xb) - 0.12, max(xa, xb) + 0.12, min(ya, yb) - 0.12, max(ya, yb) + 0.12))
    # the gondola's wall closes the bay while it waits there
    cols.append((PLAT_X0 - 0.3, PLAT_X0 + 0.05, CABLE_Y - CAB_Y - 0.3, CABLE_Y + CAB_Y + 0.3))

    _shelter(world, root, cols)
    _wheel(world, root, cc, cols)
    _machine(world, root, cc, cols)
    _generator(world, root, cols)
    _lever(world, root, cc, cols)
    _lamps(world, root, cc)
    cc["gondola"] = build_gondola(world, root)
    cc["gondola"]["root"].setPos(cable_point(0.0))
    _cables(world, root)
    _cliff("cc_cliff", root, -40.0, 120.0)
    _valley(world)


def _shelter(world, root, cols):
    steel = (0.24, 0.24, 0.25, 1)
    for x in (-20.3, -25.3):
        for y in (CABLE_Y - 2.1, CABLE_Y + 2.1):
            _plain_box(root, "shelter_post", (x, y, 2.8), (0.22, 0.22, 5.6), steel)
            cols.append((x - 0.2, x + 0.2, y - 0.2, y + 0.2))
    for y in (CABLE_Y - 2.1, CABLE_Y + 2.1):
        _plain_box(root, "shelter_beam", (-22.8, y, 5.5), (5.4, 0.22, 0.3), steel)
    roof = _box(world, root, "shelter_roof", (-23.4, CABLE_Y, 5.75), (8.6, 5.4, 0.08), RUST, world.roof_tex, (3.0, 2.0))
    roof.setR(-3)
    _box(world, root, "shelter_sign", (-20.25, CABLE_Y, 4.75), (0.08, 2.6, 0.55), (0.55, 0.48, 0.30, 1))
    _plain_box(root, "shelter_sign_text", (-20.2, CABLE_Y, 4.75), (0.02, 2.2, 0.08), (0.25, 0.08, 0.06, 1))


def _wheel(world, root, cc, cols):
    W = _w()
    stand = (0.27, 0.28, 0.30, 1)
    for y in (CABLE_Y - 0.55, CABLE_Y + 0.55):
        for dx in (-0.9, 0.9):
            leg = _plain_box(root, "wheel_leg", (WHEEL.x + dx * 0.5, y, WHEEL.z * 0.5), (0.14, 0.14, WHEEL.z + 0.2), stand)
            leg.setP(0)
            leg.setR(-dx * 18.0)
    _plain_box(root, "wheel_axle", (WHEEL.x, CABLE_Y, WHEEL.z), (0.16, 1.3, 0.16), STEEL)
    spin = root.attachNewNode("cable_wheel")
    spin.setPos(WHEEL)
    rim = W._make_torus("wheel_rim", spin, WHEEL_R, 0.07, (0.30, 0.30, 0.32, 1), seg=28, tube_seg=6)
    rim.setP(90)
    for k in range(6):
        sp = spin.attachNewNode("spoke")
        sp.setP(k * 30)
        _plain_box(sp, "spoke_bar", (0, 0, 0), (0.06, 0.06, WHEEL_R * 2.0), (0.26, 0.26, 0.28, 1))
    cc["wheel"] = spin
    cols.append((WHEEL.x - 1.25, WHEEL.x + 1.25, CABLE_Y - 0.75, CABLE_Y + 0.75))


def _machine(world, root, cc, cols):
    mx, my = MACHINE
    _box(world, root, "machine_cabinet", (mx, my, 0.7), (2.0, 1.1, 1.4), (0.30, 0.33, 0.31, 1), world.roof_tex, (1.0, 0.6))
    _plain_box(root, "machine_vent", (mx + 0.55, my - 0.56, 1.0), (0.6, 0.02, 0.35), (0.12, 0.12, 0.12, 1))
    _plain_box(root, "machine_plate", (mx - 0.5, my - 0.56, 1.15), (0.55, 0.02, 0.2), (0.62, 0.55, 0.30, 1))
    # the empty battery cradle on the front, with its two cable clamps hanging loose
    _plain_box(root, "cradle", (mx, my - 0.78, 0.5), (0.62, 0.45, 0.05), DARK)
    _plain_box(root, "cradle_lip", (mx, my - 0.99, 0.56), (0.62, 0.03, 0.1), DARK)
    for sx, col in ((-0.22, (0.08, 0.08, 0.08, 1)), (0.22, (0.62, 0.10, 0.06, 1))):
        _plain_box(root, "clamp_lead", (mx + sx, my - 0.6, 0.85), (0.04, 0.04, 0.6), col, hpr=(0, 0, sx * 30))
        _plain_box(root, "clamp", (mx + sx * 1.3, my - 0.62, 0.55), (0.07, 0.05, 0.1), col)
    batt = root.attachNewNode("machine_battery")
    batt.setPos(mx, my - 0.78, 0.53)
    make_heli_battery(batt)
    batt.hide()
    cc["battery"] = batt
    lamp = _plain_box(root, "machine_lamp", (mx + 0.75, my - 0.57, 1.25), (0.1, 0.04, 0.1), (1, 1, 1, 1))
    lamp.setLightOff()
    lamp.setColorScale(0.35, 0.03, 0.02, 1)
    cc["indicator"] = lamp
    # a fat cable from the cabinet up to the wheel
    W = _w()
    W._bar_between(root, Point3(mx - 0.8, my - 0.3, 1.2), Point3(WHEEL.x + 0.4, CABLE_Y + 0.6, WHEEL.z - 0.3), 0.07,
                   (0.05, 0.05, 0.05, 1), name="machine_cable")
    cols.append((mx - 1.05, mx + 1.05, my - 1.05, my + 0.6))


def _generator(world, root, cols):
    gx, gy = GENERATOR
    _box(world, root, "generator_body", (gx, gy, 0.55), (1.8, 1.0, 0.9), RUST, world.roof_tex, (1.2, 0.8))
    _plain_box(root, "generator_tank", (gx - 0.3, gy, 1.12), (1.0, 0.8, 0.25), (0.30, 0.17, 0.10, 1))
    _plain_box(root, "generator_skid", (gx, gy, 0.06), (2.0, 1.1, 0.12), DARK)
    _plain_box(root, "generator_exhaust", (gx + 0.7, gy + 0.3, 1.35), (0.1, 0.1, 0.7), (0.15, 0.10, 0.08, 1))
    _plain_box(root, "generator_panel", (gx + 0.55, gy + 0.51, 0.75), (0.45, 0.02, 0.3), (0.10, 0.10, 0.10, 1))
    _plain_box(root, "generator_cord", (gx - 0.6, gy + 0.52, 0.8), (0.02, 0.02, 0.35), (0.6, 0.6, 0.55, 1))
    cols.append((gx - 1.0, gx + 1.0, gy - 0.6, gy + 0.6))


def _lever(world, root, cc, cols):
    lx, ly = LEVER
    _box(world, root, "lever_stand", (lx, ly, 0.5), (0.38, 0.38, 1.0), (0.32, 0.35, 0.33, 1))
    _plain_box(root, "lever_plate", (lx, ly + 0.2, 0.8), (0.3, 0.02, 0.25), (0.62, 0.55, 0.30, 1))
    pivot = root.attachNewNode("lever_pivot")
    pivot.setPos(lx, ly, 1.0)
    pivot.setP(25)
    _plain_box(pivot, "lever_stub", (0, 0, 0.12), (0.06, 0.06, 0.24), STEEL)
    handle = pivot.attachNewNode("lever_handle_fitted")
    _plain_box(handle, "lever_arm", (0, 0, 0.45), (0.05, 0.05, 0.5), STEEL)
    _plain_box(handle, "lever_grip", (0, 0, 0.72), (0.08, 0.08, 0.16), (0.62, 0.08, 0.06, 1))
    handle.hide()
    cc["lever"], cc["lever_handle"] = pivot, handle
    cols.append((lx - 0.3, lx + 0.3, ly - 0.3, ly + 0.3))


def _lamps(world, root, cc):
    bulbs = []
    for y in (CABLE_Y - 2.1, CABLE_Y + 2.1):
        _plain_box(root, "lamp_hood", (-20.1, y, 3.5), (0.3, 0.3, 0.1), DARK)
        bulb = _plain_box(root, "lamp_bulb", (-20.1, y, 3.4), (0.16, 0.16, 0.1), (1, 1, 1, 1))
        bulb.setLightOff()
        bulb.setColorScale(0.10, 0.09, 0.07, 1)
        bulbs.append(bulb)
    pl = PointLight("station_light")
    pl.setColor((0.0, 0.0, 0.0, 1))
    pl.setAttenuation((1.0, 0.0, 0.012))
    lnp = root.attachNewNode(pl)
    lnp.setPos(-21.0, CABLE_Y, 3.6)
    root.setLight(lnp)
    cc["bulbs"], cc["light"] = bulbs, pl


def _cables(world, root):
    W = _w()
    black = (0.04, 0.04, 0.045, 1)
    for dz, thick in ((0.0, 0.06), (-0.32, 0.035)):
        W._bar_between(root, Point3(WHEEL.x, CABLE_Y, GRIP_Z + dz), Point3(DOCK_X, CABLE_Y, GRIP_Z + dz), thick, black,
                       name="cable")
        n = 40
        prev = cable_point(0.0)
        for i in range(1, n + 1):
            p = cable_point(CABLE_LEN * i / n)
            W._bar_between(root, Point3(prev.x, prev.y, prev.z + dz), Point3(p.x, p.y, p.z + dz), thick, black,
                           name="cable")
            prev = p


def _valley(world):
    """The valley far below, the ridges, the far mountain with its station (all with their own,
    thinner fog so they stay visible far away)."""
    v = world.root.attachNewNode("valley")
    v.setLightOff()
    fog = Fog("valley_fog")
    fog.setColor(0.03, 0.035, 0.06)
    fog.setExpDensity(0.0075)
    v.setFog(fog)
    _heightfield("valley_ground", v, -34.0, -660.0, -250.0, 360.0, 44, 44, terrain_h)
    mist = _w()._make_soft_sheet("valley_mist", v)
    mist.setPos(-330.0, CABLE_Y + 40.0, -95.0)
    mist.setScale(600.0, 520.0, 1.0)
    mist.setTexture(world.smoke_tex)
    mist.setTexScale(TextureStage.getDefault(), 600.0 / 40.0, 520.0 / 40.0)
    mist.setTransparency(TransparencyAttrib.MAlpha)
    mist.setColorScale(0.35, 0.40, 0.55, 0.35)
    mist.setTwoSided(True)
    mist.setDepthWrite(False)
    # the far station: a concrete house on a pillar, two lamps and a red beacon on the roof
    far = v.attachNewNode("far_station")
    far.setPos(FAR_X, CABLE_Y, FAR_Z)
    _plain_box(far, "far_pillar", (0.0, 0.0, -18.0), (4.0, 4.0, 36.0), (0.22, 0.22, 0.24, 1))
    _plain_box(far, "far_house", (-0.5, 0.0, 2.0), (7.0, 6.5, 4.0), (0.30, 0.30, 0.32, 1))
    _plain_box(far, "far_roof", (-0.5, 0.0, 4.15), (7.6, 7.2, 0.3), (0.12, 0.10, 0.09, 1))
    bay = _plain_box(far, "far_bay", (3.05, 0.0, 1.6), (0.1, 3.0, 3.0), (0.40, 0.31, 0.16, 1))
    bay.setFogOff()                     # a dim yellow light inside the bay
    for y in (-2.0, 2.0):
        lamp = _plain_box(far, "far_lamp", (3.15, y, 3.4), (0.16, 0.4, 0.26), (1.0, 0.85, 0.5, 1))
        lamp.setFogOff()
        glow = _glow_card(far, (3.5, y, 3.4), 4.0, (1.0, 0.8, 0.4))
        glow.setAlphaScale(0.85)
    beacon = _plain_box(far, "far_beacon", (-0.5, 0.0, 4.5), (0.25, 0.25, 0.25), (1.0, 0.1, 0.05, 1))
    beacon.setFogOff()
    beacon_glow = _glow_card(far, (-0.5, 0.0, 4.6), 5.0, (1.0, 0.15, 0.08))
    world.cc["far_beacon"] = (beacon, beacon_glow)
    world.cc["valley"] = v


def _glow_card(parent, pos, size, color):
    cm = CardMaker("glow")
    cm.setFrame(-0.5, 0.5, -0.5, 0.5)
    card = parent.attachNewNode(cm.generate())
    card.setPos(*pos)
    card.setScale(size)
    card.setBillboardPointEye()
    name = "glow_%d_%d_%d" % tuple(int(c * 100) for c in color)
    card.setTexture(_texture(name, 128, 4, _soft_glow_image(128, color), clamp=True))
    _additive(card)
    card.setBin("fixed", 10)
    return card


# --------------------------------------------------------------------------------- the gondola
def build_gondola(world, parent):
    """Orange cabin hanging under its grip. root = the grip on the cable; the cabin floor is at
    z CABIN_F; it travels along -x (west); its sliding door is in the east wall (+x)."""
    root = parent.attachNewNode("gondola")
    F = CABIN_F
    cab = root.attachNewNode("gondola_cabin")
    _plain_box(cab, "floor", (0, 0, F + 0.04), (2 * CAB_X, 2 * CAB_Y, 0.08), (0.12, 0.11, 0.10, 1))
    _plain_box(cab, "underbody", (0, 0, F - 0.14), (2 * CAB_X - 0.2, 2 * CAB_Y - 0.2, 0.28), ORANGE_DARK)
    lo = 0.95   # top of the lower walls; the window band runs from there to 1.85
    # lower walls (the east wall leaves room for the door)
    _plain_box(cab, "wall_w", (-CAB_X + 0.03, 0, F + lo * 0.5), (0.06, 2 * CAB_Y, lo), ORANGE)
    for sy in (-1, 1):
        _plain_box(cab, "wall_side", (0, sy * (CAB_Y - 0.03), F + lo * 0.5), (2 * CAB_X, 0.06, lo), ORANGE)
        _plain_box(cab, "wall_e", (CAB_X - 0.03, sy * (CAB_Y + 0.55) * 0.5, F + lo * 0.5), (0.06, CAB_Y - 0.55, lo), ORANGE)
        _plain_box(cab, "rust_strip", (0, sy * (CAB_Y + 0.005), F + 0.12), (2 * CAB_X - 0.1, 0.02, 0.2), RUST)
    # window band: corner posts and mullions
    for sx in (-1, 1):
        for sy in (-1, 1):
            _plain_box(cab, "post", (sx * (CAB_X - 0.05), sy * (CAB_Y - 0.05), F + 1.4), (0.1, 0.1, 0.9), ORANGE)
    for x in (-0.43, 0.43):
        for sy in (-1, 1):
            _plain_box(cab, "mullion", (x, sy * (CAB_Y - 0.04), F + 1.4), (0.06, 0.06, 0.9), ORANGE_DARK)
    _plain_box(cab, "mullion_w", (-CAB_X + 0.04, 0, F + 1.4), (0.06, 0.06, 0.9), ORANGE_DARK)
    for sy in (-1, 1):
        _plain_box(cab, "door_post", (CAB_X - 0.04, sy * 0.58, F + 1.4), (0.07, 0.07, 0.9), ORANGE_DARK)
        _plain_box(cab, "sill", (0, sy * (CAB_Y - 0.02), F + 0.97), (2 * CAB_X, 0.1, 0.05), CREAM)
        _plain_box(cab, "head", (0, sy * (CAB_Y - 0.03), F + 2.02), (2 * CAB_X, 0.06, 0.35), ORANGE)
        _plain_box(cab, "stripe", (0, sy * (CAB_Y + 0.004), F + 2.0), (2 * CAB_X - 0.1, 0.02, 0.08), CREAM)
    _plain_box(cab, "sill_w", (-CAB_X + 0.02, 0, F + 0.97), (0.1, 2 * CAB_Y, 0.05), CREAM)
    _plain_box(cab, "head_w", (-CAB_X + 0.03, 0, F + 2.02), (0.06, 2 * CAB_Y, 0.35), ORANGE)
    _plain_box(cab, "head_e", (CAB_X - 0.03, 0, F + 2.02), (0.06, 2 * CAB_Y, 0.35), ORANGE)
    _plain_box(cab, "roof", (0, 0, F + 2.24), (2 * CAB_X + 0.1, 2 * CAB_Y + 0.1, 0.08), CREAM)
    _plain_box(cab, "roof_cap", (0, 0, F + 2.32), (1.4, 1.2, 0.1), ORANGE_DARK)
    # glass (faint, so you can see out)
    glass = (0.55, 0.65, 0.72, 0.16)
    panes = cab.attachNewNode("glass")
    for sy in (-1, 1):
        _plain_box(panes, "pane", (0, sy * (CAB_Y - 0.03), F + 1.4), (2 * CAB_X - 0.1, 0.01, 0.86), glass)
    _plain_box(panes, "pane_w", (-CAB_X + 0.03, 0, F + 1.4), (0.01, 2 * CAB_Y - 0.1, 0.86), glass)
    panes.setTransparency(TransparencyAttrib.MAlpha)
    panes.setDepthWrite(False)
    panes.setTwoSided(True)
    panes.setBin("transparent", 0)
    # inside: benches and a lamp
    for sy in (-1, 1):
        _plain_box(cab, "bench", (0, sy * (CAB_Y - 0.28), F + 0.45), (1.9, 0.4, 0.08), (0.25, 0.18, 0.12, 1))
        _plain_box(cab, "bench_base", (0, sy * (CAB_Y - 0.28), F + 0.22), (1.8, 0.35, 0.42), (0.18, 0.17, 0.16, 1))
    lamp = _plain_box(cab, "ceiling_lamp", (0, 0, F + 2.15), (0.4, 0.12, 0.05), (1, 1, 1, 1))
    lamp.setLightOff()
    lamp.setColorScale(0.2, 0.18, 0.12, 1)
    pl = PointLight("gondola_light")
    pl.setColor((0.0, 0.0, 0.0, 1))
    pl.setAttenuation((1.0, 0.4, 0.6))
    lnp = root.attachNewNode(pl)
    lnp.setPos(0, 0, F + 1.95)
    cab.setLight(lnp)
    # the sliding door: two leaves just outside the east wall
    leaves = []
    for sy in (-1, 1):
        leaf = root.attachNewNode("door_leaf")
        leaf.setPos(CAB_X + 0.04, sy * 0.28, 0)
        _plain_box(leaf, "leaf_low", (0, 0, F + lo * 0.5), (0.04, 0.56, lo), ORANGE)
        _plain_box(leaf, "leaf_frame", (0, sy * 0.25, F + 1.4), (0.05, 0.06, 0.9), ORANGE_DARK)
        _plain_box(leaf, "leaf_top", (0, 0, F + 1.88), (0.05, 0.56, 0.06), ORANGE_DARK)
        lg = _plain_box(leaf, "leaf_glass", (0, -sy * 0.03, F + 1.4), (0.01, 0.48, 0.86), glass)
        lg.setTransparency(TransparencyAttrib.MAlpha)
        lg.setDepthWrite(False)
        lg.setBin("transparent", 0)
        leaves.append(leaf)
    # hanger arm and the grip (two little wheels on the cable)
    _plain_box(root, "hanger", (0, 0, (F + 2.3) * 0.5 - 0.15), (0.12, 0.12, -(F + 2.3) - 0.3), (0.22, 0.22, 0.23, 1))
    _plain_box(root, "hanger_arm", (0, 0, F + 2.45), (1.0, 0.12, 0.1), (0.22, 0.22, 0.23, 1))
    _plain_box(root, "grip", (0, 0, -0.05), (0.9, 0.22, 0.28), (0.18, 0.18, 0.19, 1))
    W = _w()
    for x in (-0.3, 0.3):
        wh = W._make_torus("grip_wheel", root, 0.12, 0.035, STEEL, seg=12, tube_seg=4)
        wh.setPos(x, 0, 0.05)
        wh.setP(90)
    return {"root": root, "cabin": cab, "leaves": leaves, "lamp": lamp, "light": pl, "light_np": lnp}


def set_cabin_light(g, k):
    """0 = off, 1 = on (the gondola's ceiling lamp)."""
    g["light"].setColor((0.75 * k, 0.62 * k, 0.40 * k, 1))
    g["lamp"].setColorScale(0.2 + 0.8 * k, 0.18 + 0.7 * k, 0.12 + 0.45 * k, 1)


def set_doors(g, open_k):
    for sy, leaf in zip((-1, 1), g["leaves"]):
        leaf.setY(sy * (0.28 + 0.58 * open_k))


# --------------------------------------------------------------------------------- item models
def make_heli_battery(parent):
    """A big black battery with a red and a black terminal and a carry strap (about 45 cm)."""
    root = parent.attachNewNode("heli_battery_model")
    _plain_box(root, "battery_case", (0, 0, 0.15), (0.44, 0.27, 0.3), (0.10, 0.10, 0.11, 1))
    _plain_box(root, "battery_lid", (0, 0, 0.31), (0.46, 0.29, 0.03), (0.17, 0.17, 0.18, 1))
    _plain_box(root, "terminal_pos", (0.14, 0.07, 0.35), (0.06, 0.06, 0.06), (0.75, 0.12, 0.08, 1))
    _plain_box(root, "terminal_neg", (-0.14, 0.07, 0.35), (0.06, 0.06, 0.06), (0.15, 0.15, 0.15, 1))
    _plain_box(root, "battery_label", (0, -0.137, 0.17), (0.3, 0.005, 0.11), (0.75, 0.62, 0.15, 1))
    _plain_box(root, "strap", (0, -0.04, 0.42), (0.05, 0.05, 0.12), (0.2, 0.2, 0.2, 1))
    _plain_box(root, "strap_top", (0, -0.04, 0.48), (0.05, 0.2, 0.03), (0.2, 0.2, 0.2, 1))
    return root


def make_spanner(parent):
    """An old steel spanner (about 30 cm, along +X): open jaw at one end, ring at the other."""
    root = parent.attachNewNode("spanner_model")
    steel = (0.55, 0.56, 0.58, 1)
    _plain_box(root, "spanner_shaft", (0, 0, 0.012), (0.26, 0.035, 0.012), steel)
    for sy in (-0.03, 0.03):
        _plain_box(root, "spanner_jaw", (0.15, sy, 0.012), (0.05, 0.018, 0.014), steel)
    _plain_box(root, "spanner_jaw_back", (0.125, 0, 0.012), (0.02, 0.075, 0.014), steel)
    ring = _w()._make_torus("spanner_ring", root, 0.03, 0.009, steel, seg=12, tube_seg=4)
    ring.setPos(-0.15, 0, 0.012)
    return root


def make_lever_handle(parent):
    """A steel lever arm with a red rubber grip and a square socket (about 60 cm, along +X)."""
    root = parent.attachNewNode("lever_handle_model")
    _plain_box(root, "handle_bar", (0, 0, 0.025), (0.6, 0.04, 0.04), STEEL)
    _plain_box(root, "handle_grip", (0.22, 0, 0.025), (0.18, 0.06, 0.06), (0.62, 0.08, 0.06, 1))
    _plain_box(root, "handle_socket", (-0.28, 0, 0.03), (0.08, 0.07, 0.07), DARK)
    return root


# --------------------------------------------------------------------------------- playing
def targets(world, level):
    """Things to press E on: the battery box on the helicopter (roof) and the station (level 0)."""
    out = []
    h = getattr(world, "heli", None)
    if level == 2 and h and "battery_use" in h:
        out.append(("heli_battery", h["battery_use"], 1.25))
    if level == 0 and getattr(world, "cc", None):
        out += [("cc_machine", MACHINE_USE, 1.5), ("cc_lever", LEVER_USE, 1.4),
                ("cc_generator", GENERATOR_USE, 1.4), ("cc_gondola", GONDOLA_USE, 1.3)]
    return out


KINDS = ("heli_battery", "cc_machine", "cc_lever", "cc_generator", "cc_gondola")


def needs(world):
    out = []
    if not world.cc_powered:
        out.append("power")
    if not world.cc_handle:
        out.append("a lever handle")
    return out


def _can_open_box(world, inventory):
    return world._has(inventory, "heli_key") or world.heli_key


def prompt(world, kind, inventory):
    has = lambda k: world._has(inventory, k)
    if kind == "heli_battery":
        if world.heli_battery:
            if world.battery_box_open:
                if has("spanner"):
                    return "Press [E] to unbolt and take out the Battery (then the helicopter can't fly)"
                return "Battery - bolted down under a steel strap (a spanner would undo it)"
            if _can_open_box(world, inventory):
                return "Press [E] to unlock the Battery Box with the Helicopter Key"
            return "Battery Box - locked (the helicopter key opens it)"
        if has("heli_battery"):
            return "Press [E] to put the Battery back"
        return "Battery Box - empty"
    if kind == "cc_machine":
        if not world.cc_powered:
            if has("heli_battery"):
                return "Press [E] to connect the Helicopter Battery"
            return "Cable car machine - dead (it needs a big battery)"
        return "Press [E] to unhook the Battery"
    if kind == "cc_lever":
        if not world.cc_handle:
            if has("lever_handle"):
                return "Press [E] to fit the Lever Handle"
            return "Start lever - its handle is snapped off"
        if world.cc_powered:
            return "Press [E] to pull the lever and RIDE THE CABLE CAR"
        return "Press [E] to pull the lever"
    if kind == "cc_generator":
        return "Old generator - rusted solid"
    if kind == "cc_gondola":
        missing = needs(world)
        if missing:
            return "Cable car - it needs " + " and ".join(missing)
        return "Cable car - pull the lever to go"
    return ""


def interact(world, kind, inventory):
    has = lambda k: world._has(inventory, k)
    R = world._result
    RT = _rt()
    if kind == "heli_battery":
        c = Vec3(world.heli["battery_use"])
        if world.heli_battery:
            if not world.battery_box_open:
                if not _can_open_box(world, inventory):
                    return R("battery_locked", "The battery box is locked. The helicopter key would open it.")
                world.battery_box_open = True
                RT.show_parts(world)
                world.sound_events.append(("key_click", c, 1.0, 0.9))
                return R("battery_box", "Click - the battery box opens. Take the battery and the helicopter won't fly...")
            if not has("spanner"):
                return R("battery_bolted", "The battery is bolted down under a steel strap. You need a spanner.")
            world.heli_battery = False
            RT.show_parts(world)
            world.sound_events.append(("hammer_hit", c, 0.5, 1.4))
            world.sound_events.append(("item_drop", c, 0.8, 0.7))
            return R("battery_out", "You undo the rusty bolts and heave out the heavy battery. The helicopter is dead "
                     "now - but this could power something else.", give="heli_battery")
        if has("heli_battery"):
            world.heli_battery = True
            RT.show_parts(world)
            world.sound_events.append(("key_click", c, 1.0, 0.8))
            return R("battery_in", "The battery clunks back into the helicopter.", consume="heli_battery")
        return R("battery_empty", "The battery box is empty.")
    if kind == "cc_machine":
        at = Vec3(MACHINE[0], MACHINE[1] - 0.8, 0.8)
        if not world.cc_powered:
            if not has("heli_battery"):
                return R("cc_dead", "The machine is dead. Its battery cradle is empty - a big, heavy battery could "
                         "run it.")
            set_power(world, True)
            world._spawn_sparks(at, Vec3(0, -1, 0.4), count=26)
            world.sound_events.append(("fuse_zap", at, 1.0, 0.9))
            world.sound_events.append(("boom", at, 0.6, 0.7))
            # the noise carries: the Mimicer comes to the cellar gate (it can't come out)
            gate = Vec3(0.0, world.GATE_Y - 1.2, world.BASEMENT_Z + 1.0)
            return R("cc_power", "Sparks spit, the lights stutter on and the big wheel groans awake... "
                     "that noise carried far.", consume="heli_battery", noise=(gate, 1.0))
        set_power(world, False)
        world.sound_events.append(("key_click", at, 1.0, 0.7))
        return R("cc_unpower", "You unhook the battery. The station dies again.", give="heli_battery")
    if kind == "cc_lever":
        at = Vec3(LEVER[0], LEVER[1], 1.0)
        if not world.cc_handle:
            if not has("lever_handle"):
                return R("cc_no_handle", "The lever's handle has been snapped off. There must be another one somewhere.")
            world.cc_handle = True
            world.cc["lever_handle"].show()
            world.sound_events.append(("key_click", at, 1.0, 0.75))
            return R("cc_handle", "The handle slots onto the lever.", consume="lever_handle")
        if not world.cc_powered:
            world.cc["lever_jerk"] = 0.5
            world.sound_events.append(("key_click", at, 1.0, 0.6))
            return R("cc_lever_dead", "You pull the lever... nothing. There's no power.")
        return R("cable_ride", "")
    if kind == "cc_generator":
        return R("cc_generator", "An old diesel generator, rusted solid. It will never run again.")
    if kind == "cc_gondola":
        missing = needs(world)
        if missing:
            return R("cc_gondola", "The cable car waits at the edge. It needs " + " and ".join(missing) + ".")
        return R("cc_gondola", "Everything is ready. Pull the lever.")
    return None


def _rt():
    import rooftop
    return rooftop


def set_power(world, on):
    world.cc_powered = on
    cc = world.cc
    cc["battery"].show() if on else cc["battery"].hide()
    cc["indicator"].setColorScale(*((0.15, 1.0, 0.3, 1) if on else (0.35, 0.03, 0.02, 1)))
    world.cc_flicker = 1.4 if on else 0.0
    if not on:
        _lamps_level(world, 0.0)


def _lamps_level(world, k):
    cc = world.cc
    for b in cc["bulbs"]:
        b.setColorScale(0.10 + 0.9 * k, 0.09 + 0.76 * k, 0.07 + 0.45 * k, 1)
    cc["light"].setColor((0.95 * k, 0.78 * k, 0.48 * k, 1))


def update(world, dt):
    """Every frame (from World._update_exit_systems): aurora, station lights and wheel, beacon."""
    t = getattr(world, "_cc_time", 0.0) + dt
    world._cc_time = t
    for a in getattr(world, "aurora", ()):
        node, phase, _ = a
        k = 0.55 + 0.25 * math.sin(t * 0.35 + phase) + 0.12 * math.sin(t * 1.1 + phase * 2.0)
        node.setAlphaScale(max(0.15, k) * getattr(world, "aurora_boost", 1.0))
        node.setTexOffset(TextureStage.getDefault(), (t * 0.012 + phase) % 1.0, 0.0)
    cc = getattr(world, "cc", None)
    if not cc:
        return
    if world.cc_powered:
        if world.cc_flicker > 0.0:
            world.cc_flicker = max(0.0, world.cc_flicker - dt)
            k = 1.0 if random.random() < 0.45 + 0.4 * (1.4 - world.cc_flicker) else 0.1
        else:
            k = 0.92 + 0.08 * math.sin(t * 13.0) * (1.0 if random.random() < 0.97 else 3.0)
        _lamps_level(world, k)
        if not cc.get("riding"):
            cc["wheel"].setR(cc["wheel"].getR() + dt * 8.0)   # it creeps round, waiting
    jerk = cc.get("lever_jerk", 0.0)
    if jerk > 0.0:
        cc["lever_jerk"] = max(0.0, jerk - dt)
        cc["lever"].setP(25.0 - 40.0 * math.sin(math.pi * (1.0 - cc["lever_jerk"] / 0.5)))
    beacon = cc.get("far_beacon")
    if beacon:
        on = (t % 1.6) < 0.35
        beacon[0].setColorScale((1, 1, 1, 1) if on else (0.25, 0.25, 0.25, 1))
        beacon[1].setAlphaScale(0.9 if on else 0.1)


# --------------------------------------------------------------------------------- snow
def make_snow(world, base):
    """Falling snow round the camera: two rings of flake textures that scroll down."""
    tex = _texture("snow_flakes", 256, 4, _flakes_image())
    snow = world.root.attachNewNode("snow")
    snow.setEffect(CompassEffect.make(base.camera, CompassEffect.P_pos))
    snow.node().setBounds(OmniBoundingVolume())
    snow.node().setFinal(True)
    rings = []
    for radius, rep, alpha in ((3.4, 5.0, 0.9), (7.5, 9.0, 0.6), (14.0, 14.0, 0.45)):
        vd = GeomVertexData("snow_ring", GeomVertexFormat.getV3t2(), Geom.UHStatic)
        vw, tw = GeomVertexWriter(vd, "vertex"), GeomVertexWriter(vd, "texcoord")
        seg = 24
        for s in range(seg + 1):
            a = 2.0 * math.pi * s / seg
            for z, v in ((-7.0, 0.0), (7.0, 1.6)):
                vw.addData3f(math.sin(a) * radius, math.cos(a) * radius, z)
                tw.addData2f(s / seg * rep, v * rep * 0.35)
        tr = GeomTriangles(Geom.UHStatic)
        for s in range(seg):
            a = 2 * s
            tr.addVertices(a, a + 2, a + 3)
            tr.addVertices(a, a + 3, a + 1)
        g = Geom(vd)
        g.addPrimitive(tr)
        gn = GeomNode("snow_ring")
        gn.addGeom(g)
        ring = snow.attachNewNode(gn)
        ring.setTexture(tex)
        ring.setTwoSided(True)
        ring.setTransparency(TransparencyAttrib.MAlpha)
        ring.setDepthWrite(False)
        ring.setLightOff()
        ring.setFogOff()
        ring.setColorScale(0.85, 0.88, 0.95, alpha)
        ring.setBin("transparent", 5)
        rings.append(ring)
    return snow, rings


# --------------------------------------------------------------------------------- the ending
class Ride:
    """Cutscene after the lever is pulled. update(dt) returns True when the end screen should come
    (it keeps going underneath the end screen until the gondola docks on the far side)."""

    T_IN = 2.2       # the camera is inside the cabin
    T_APPEAR = 1.6   # the monsters burst through the wall gap
    T_GO = 3.4       # the gondola leaves
    T_LEAP = 4.6     # the Mannequin jumps after it
    T_GRAB = 5.2
    T_WIDE = 8.5     # outside: the gondola over the valley, snow, aurora
    T_STOP = 14.0    # it stops dead
    T_DARK = 14.8
    T_THUMPS = (15.4, 16.1)
    T_FACE = 16.8    # its face at the window
    T_JOLT = 18.1
    T_FALL = 19.4    # outside again: it lets go and falls
    T_ARRIVE = 24.0  # in the fog, the far station's lights
    LENGTH = 28.5

    def __init__(self, base, world, monsters, sounds, player):
        self.base, self.world, self.monsters, self.sounds, self.player = base, world, monsters, sounds, player
        self.t = 0.0
        cc = world.cc
        cc["riding"] = True
        self.g = cc["gondola"]
        self.d = 0.0
        self.v = 0.0
        self.start_cam = Vec3(base.camera.getPos(base.render))
        self.start_look = self.start_cam + base.render.getRelativeVector(base.camera, Vec3(0, 5, 0))
        self.look = None
        self.mimicer, self.mannequin = monsters[0], monsters[1]
        self.appeared = False
        self.leap_from = None
        self.fall = None          # [pos, vel, spin] once it lets go
        self.glow = None
        self.glow_t = None
        self.stop_d = None
        self.sway = 0.0
        self.sway_v = 0.0
        self._next_creak = 2.0
        self._events = set()
        self.snow, self.snow_rings = make_snow(world, base)
        world.aurora_boost = 1.35
        base.render.clearLight(player.slnp)   # no torch: the cabin lamp, the station lights, the moon
        self._lit = []
        for m in monsters:
            m.caught = False
            m.state = "Cutscene"
            m.node.hide()
            for light in (getattr(world, "moon_light_np", None), getattr(world, "night_amb_np", None)):
                if light is not None:
                    m.node.setLight(light)
                    self._lit.append((m.node, light))
        set_cabin_light(self.g, 1.0)
        cc["lever"].setP(-35.0)                 # the lever is pulled
        sounds.loop("wind", 0.0, 1.0)
        sounds.play("key_click", 1.0, 0.55)
        sounds.play("gate_creak", 0.6, 0.7)

    # ---- helpers
    def gpos(self):
        return Vec3(self.g["root"].getPos(self.base.render))

    def local(self, x, y, z):
        return self.base.render.getRelativePoint(self.g["root"], Point3(x, y, z))

    def _once(self, name):
        if name in self._events:
            return False
        self._events.add(name)
        return True

    def cleanup(self):
        """Lights back on the monsters' nodes off (they live on between games)."""
        for node, light in self._lit:
            if not node.isEmpty():
                node.clearLight(light)
        self._lit = []
        for m in self.monsters:
            m.node.setR(0)
            m.node.setP(0)

    # ---- per frame
    def update(self, dt):
        self.t += dt
        t = self.t
        base, g = self.base, self.g
        # doors: open, then shut behind you
        if t < self.T_GO:
            set_doors(g, _smooth(t / 0.9) * (1.0 - _smooth((t - 2.6) / 0.7)))
            if t > 2.6 and self._once("door_shut"):
                self.sounds.play("door_creak", 0.8, 1.3)
        # how far along the cable
        self._move(dt)
        cp = cable_point(self.d)
        g["root"].setPos(cp)
        g["root"].setR(self.sway)
        g["root"].setP(self.sway * 0.35)
        self.world.cc["wheel"].setR(self.world.cc["wheel"].getR() - self.v * dt * 52.0)
        # sounds
        wind = 0.0 if t < self.T_GO else min(0.75, (t - self.T_GO) * 0.25)
        self.sounds.set_loop("wind", wind, 1.0)
        if t > self.T_GO and t > self._next_creak and self.v > 0.5:
            self._next_creak = t + random.uniform(1.6, 3.2)
            self.sounds.play("gate_creak", 0.25, random.uniform(1.5, 1.9))
        hum_d = (Vec3(MACHINE[0], MACHINE[1], 1.0) - Vec3(base.camera.getPos(base.render))).length()
        self.sounds.set_loop("hum", max(0.0, 0.5 * (1.0 - hum_d / 40.0)), 0.9 + 0.25 * min(1.0, self.v / 7.0))
        # snow scrolls down, the outer rings slower
        for k, ring in enumerate(self.snow_rings):
            ring.setTexOffset(TextureStage.getDefault(), 0.03 * math.sin(t * 0.3 + k), (t * (0.22 - k * 0.05)) % 1.0)
        self._monsters(dt)
        self._lights(dt)
        self._glow(dt)
        self._camera(dt)
        if t >= self.LENGTH + 3.0 and self._once("sound_off"):
            self.sounds.stop("hum")
        if t >= self.LENGTH + 6.0 and self._once("wind_off"):
            self.sounds.stop("wind")
        return t >= self.LENGTH

    def _move(self, dt):
        t = self.t
        if t < self.T_GO:
            self.v = 0.0
        elif t < self.T_STOP:
            if self._once("go"):
                self.sounds.play("boom", 0.5, 0.6)
                self.sway_v += 6.0
            self.v = min(7.0, self.v + 1.75 * dt)
        elif t < self.T_ARRIVE:
            if self._once("stop"):
                self.sounds.play("boom", 0.9, 0.5)
                self.sounds.play("gate_creak", 0.7, 0.8)
                self.sway_v -= 26.0
            self.v = max(0.0, self.v - 12.0 * dt)
        else:
            if self._once("arrive_cut"):
                self.d = CABLE_LEN - 72.0
                self.v = 6.0
                self.sway = 2.0
            left = CABLE_LEN - self.d
            self.v = min(6.0, max(0.0, left * 0.35))
        if self.T_JOLT <= t and self._once("jolt"):
            self.sounds.play("boom", 1.0, 0.45)
            self.sounds.play("gate_creak", 0.9, 0.6)
            self.sway_v += 34.0
        self.d = min(CABLE_LEN - 0.3, self.d + self.v * dt)
        # the cabin swings on its hanger (a damped spring)
        self.sway_v += (-self.sway * 9.0 - self.sway_v * 1.1) * dt
        self.sway += self.sway_v * dt

    def _monsters(self, dt):
        t = self.t
        mim, man = self.mimicer, self.mannequin
        if t >= self.T_APPEAR and not self.appeared:
            self.appeared = True
            self.sounds.play("sting", 0.9)
            for m, y in ((mim, CABLE_Y - 0.7), (man, CABLE_Y + 0.7)):
                m.pos = Vec3(-15.6, y, 0.0)
                m.node.setPos(m.pos)
                m.node.show()
        if not self.appeared:
            return
        # the Mimicer runs to the edge and stays there, watching
        stop = Vec3(PLAT_X0 + 0.9, CABLE_Y - 0.9, 0.0)
        self._run(mim, stop, dt, look_at=self.gpos() + Vec3(0, 0, CABIN_F + 1.5))
        # the Mannequin: runs, leaps after the gondola, clings on under the door, comes to the
        # window, slips, lets go and falls into the valley
        if t < self.T_LEAP:
            self._run(man, Vec3(PLAT_X0 + 0.6, CABLE_Y + 0.6, 0.0), dt, look_at=self.gpos())
            self.leap_from = Vec3(man.pos)
            return
        if t < self.T_GRAB:
            k = (t - self.T_LEAP) / (self.T_GRAB - self.T_LEAP)
            target = self.local(CAB_X + 0.45, 0.35, CABIN_F - 1.9)
            p = self.leap_from + (target - self.leap_from) * k
            p.z += 1.4 * 4.0 * k * (1.0 - k)
            self._place(man, p, self.local(0.0, 0.35, CABIN_F - 1.0), dt, 6.0)
            return
        if self._once("grab"):
            self.sounds.play("hammer_hit", 1.0, 0.45)
            self.sounds.play("boom", 0.7, 0.8)
            self.sway_v += 14.0
        if t < self.T_FACE:
            self._place(man, self.local(CAB_X + 0.45, 0.35, CABIN_F - 1.9), self.local(0.0, 0.35, CABIN_F - 1.9), dt, 0.0)
            return
        if t < self.T_JOLT + 0.2:
            k = _smooth((t - self.T_FACE) / 0.5)          # rises up outside the north window
            z = CABIN_F - 1.9 + 1.25 * k
            p = self.local(0.15, CAB_Y + 0.42, z)
            self._place(man, p, self.local(0.15, 0.0, z), dt, 0.0)
            return
        if t < self.T_FALL:
            k = _smooth((t - self.T_JOLT - 0.2) / 0.35)  # slips down out of sight
            z = CABIN_F - 0.65 - 1.9 * k
            self._place(man, self.local(0.15, CAB_Y + 0.42, z), self.local(0.15, 0.0, z), dt, 0.0)
            return
        if self.fall is None:
            self.fall = [self.local(0.15, CAB_Y + 0.42, CABIN_F - 2.55), Vec3(0.4, 1.2, 0.0), 0.0]
            self.sounds.play("gasp", 0.6, 0.6)
        pos, vel, spin = self.fall
        if pos.z > VALLEY_Z + 4.0:
            vel.z -= 30.0 * dt
            pos += vel * dt
            self.fall[2] = spin + dt * 160.0
            man.pos = Vec3(pos)
            man.node.setPos(pos)
            man.node.setR(self.fall[2])
            man.node.setP(self.fall[2] * 0.6)
            ground = terrain_h(pos.x, pos.y)
            if pos.z <= ground + 2.0:
                pos.z = ground + 2.0
                self.fall[0] = pos
                self._land(pos)
        elif self.glow_t is None:
            self._land(pos)

    def _land(self, pos):
        if self.glow_t is not None:
            return
        self.glow_t = self.t
        self.mannequin.node.hide()
        self.glow = _glow_card(self.world.cc["valley"], (pos.x, pos.y, pos.z + 3.0), 1.0, (1.0, 0.28, 0.10))
        self.glow_pos = Vec3(pos)
        self.sounds.play("boom", 0.6, 0.35)

    def _run(self, m, stop, dt, look_at):
        d = stop - m.pos
        d.z = 0.0
        speed = 0.0
        if d.length() > 0.1:
            m.pos += d.normalized() * min(d.length(), 5.0 * dt)
            speed = 5.0
            m._face_toward(stop)
        else:
            m._face_toward(look_at)
        m.node.setPos(m.pos)
        try:
            m._animate_character(dt, speed, 1.7 if speed == 0.0 else 1.0, speed == 0.0)
        except Exception:
            pass

    def _place(self, m, pos, face, dt, speed):
        m.pos = Vec3(pos)
        m.node.setPos(m.pos)
        m._face_toward(face)
        try:
            m._animate_character(dt, speed, 1.4, False)
        except Exception:
            pass

    def _lights(self, dt):
        t, g = self.t, self.g
        if self.T_DARK <= t < self.T_ARRIVE + 0.4:
            if t < self.T_DARK + 0.5:
                set_cabin_light(g, 1.0 if random.random() < 0.5 else 0.0)
                if self._once("zap"):
                    self.sounds.play("fuse_zap", 0.6, 1.2)
            else:
                set_cabin_light(g, 0.0)
        elif t >= self.T_ARRIVE + 0.4:
            set_cabin_light(g, 0.55 if random.random() < 0.97 else 0.1)
        for i, tt in enumerate(self.T_THUMPS):
            if t >= tt and self._once("thump%d" % i):
                self.sounds.play("hammer_hit", 0.9, 0.5 + 0.05 * i)
                self.sway_v += 8.0
                self.player.trigger_shake(0.02, 0.25)
        if t >= self.T_FACE + 0.15 and self._once("face"):
            self.sounds.play("sting", 1.0, 0.9)
            self.sounds.play("heartbeat", 0.8, 1.2)

    def _glow(self, dt):
        if self.glow is None:
            return
        k = self.t - self.glow_t
        size = 6.0 + 40.0 * _smooth(k / 0.8) + 4.0 * math.sin(self.t * 5.0)
        self.glow.setScale(size)
        self.glow.setAlphaScale(min(1.0, k * 3.0) * (0.8 + 0.2 * math.sin(self.t * 7.3)))

    def _camera(self, dt):
        t, base, F = self.t, self.base, CABIN_F
        cam = base.camera
        if t < self.T_IN:          # step from the platform to the door, then into the cabin
            k = _smooth(t / self.T_IN)
            inside = self.local(0.2, -0.3, F + 1.6)
            front = Vec3(PLAT_X0 + 0.6, CABLE_Y, GRIP_Z + F + 1.55)
            if k < 0.5:
                pos = self.start_cam + (front - self.start_cam) * (k / 0.5)
            else:
                pos = front + (inside - front) * ((k - 0.5) / 0.5)
            target = self.start_look + (self.local(-3.0, 0.2, F + 1.4) - self.start_look) * k
            if t > 1.0:
                k2 = _smooth((t - 1.0) / 1.2)
                target = target + (self.local(6.0, -0.2, F + 1.3) - target) * k2   # turn round: the platform
        elif t < self.T_WIDE:      # inside, looking back at the platform as it falls away
            pos = self.local(-0.6, -0.2, F + 1.35)
            mim = Vec3(self.mimicer.pos) + Vec3(0, 0, 1.0)
            target = self.local(6.0, -0.2, F + 1.2)
            if t > self.T_GO + 1.0:
                k = _smooth((t - self.T_GO - 1.0) / 2.0)
                target = target + (mim - target) * k
        elif t < self.T_STOP:      # outside: below and behind, the aurora behind the gondola
            k = (t - self.T_WIDE) / (self.T_STOP - self.T_WIDE)
            ang = math.radians(-35.0 + 40.0 * k)
            gp = self.gpos()
            pos = gp + Vec3(9.0 * math.cos(ang), 9.0 * math.sin(ang) - 3.0, F - 3.2 + 1.5 * k)
            target = gp + Vec3(-2.0, 0.0, F + 0.6)
        elif t < self.T_FALL:      # inside, the stop: staring at the north window
            push = _smooth((t - self.T_FACE) / 1.2) * 0.35 if t > self.T_FACE else 0.0
            pos = self.local(0.15, -0.8 + push, F + 1.4)
            target = self.local(0.15, CAB_Y + 2.5, F + 1.45)
            if t < self.T_FACE:    # looking round in the dark
                target = self.local(0.15 + 0.6 * math.sin(t * 0.9), CAB_Y + 2.5, F + 1.35 + 0.15 * math.sin(t * 1.3))
        elif t < self.T_ARRIVE:    # outside, above: it falls; far below a red glow
            gp = self.gpos()
            pos = gp + Vec3(3.5, 8.5, 1.5)
            target = Vec3(self.mannequin.pos) if self.glow is None else Vec3(self.glow_pos)
        else:                      # inside, looking ahead: the far station's lights in the fog
            pos = self.local(0.9, 0.3, F + 1.3)
            target = Vec3(FAR_X + 3.2, CABLE_Y, FAR_Z + 1.6)
        if self.look is None:
            self.look = Vec3(target)
        cut = self.T_WIDE, self.T_STOP, self.T_FALL, self.T_ARRIVE
        rate = 30.0 if any(0.0 <= t - c < dt * 1.5 for c in cut) else 6.0
        self.look += (target - self.look) * min(1.0, dt * rate)
        shake = 0.0
        if self.T_STOP <= t < self.T_STOP + 0.5 or self.T_JOLT <= t < self.T_JOLT + 0.6:
            shake = 0.035
        cam.setPos(pos + Vec3(random.uniform(-shake, shake), random.uniform(-shake, shake), random.uniform(-shake, shake)))
        cam.lookAt(self.look)