from panda3d.core import (
    AmbientLight,
    CardMaker,
    CompassEffect,
    DirectionalLight,
    Filename,
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    OmniBoundingVolume,
    PNMImage,
    Point3,
    SamplerState,
    TextNode,
    Texture,
    TextureStage,
    TransparencyAttrib,
    Vec3,
)
import math
import os
import random
import tempfile

import house_look as HL  # dirty plaster walls, blood, windows, furniture (the creepy-house look)
import furnish as FN       # the Granny look of every room: tiles, blood, cobwebs, furniture
import tech_floor as TF  # the first floor after Ultron's return
import lockdown as LK   # the Server Room, Ultron's death, the lockdown, the paintings, the lever
import upper_floor as UF  # the grand staircase and the first floor (4 rooms, landing, gallery)
import rooftop as RT      # roof stairs, the roof, the helicopter and the ending
import lawn as LW         # the back lawn behind the cellar gate, with the store room (engine)
import cablecar as CC     # the cable car station on the cliff, the valley and the second ending


_BOX_GEOMS = {}   # colour -> the unit cube's Geom: made once, shared by every box of that colour


def create_3d_box_node(name, parent, color=(0.5, 0.5, 0.5, 1)):
    """Procedural 3D unit cube (-0.5..0.5 on X, Y, Z) with outward normals and UVs.
    Boxes of the same colour share one Geom (Panda copies it if one is ever changed)."""
    key = tuple(float(c) for c in color)
    geom = _BOX_GEOMS.get(key)
    if geom is None:
        geom = _make_box_geom(name, color)
        _BOX_GEOMS[key] = geom
    node = GeomNode(name)
    node.addGeom(geom)
    return parent.attachNewNode(node)


def _make_box_geom(name, color):
    fmt = GeomVertexFormat.getV3n3c4t2()
    vdata = GeomVertexData(name, fmt, Geom.UHStatic)

    vw = GeomVertexWriter(vdata, "vertex")
    nw = GeomVertexWriter(vdata, "normal")
    cw = GeomVertexWriter(vdata, "color")
    tw = GeomVertexWriter(vdata, "texcoord")

    pts = [
        (-0.5, -0.5, -0.5),  # 0
        (0.5, -0.5, -0.5),   # 1
        (0.5, 0.5, -0.5),    # 2
        (-0.5, 0.5, -0.5),   # 3
        (-0.5, -0.5, 0.5),   # 4
        (0.5, -0.5, 0.5),    # 5
        (0.5, 0.5, 0.5),     # 6
        (-0.5, 0.5, 0.5),    # 7
    ]

    uvs = [
        (0.0, 0.0),
        (1.0, 0.0),
        (1.0, 1.0),
        (0.0, 1.0),
    ]

    faces = [
        ((4, 5, 6, 7), (0, 0, 1)),    # Top (+Z)
        ((3, 2, 1, 0), (0, 0, -1)),   # Bottom (-Z)
        ((7, 6, 2, 3), (0, 1, 0)),    # North (+Y)
        ((0, 1, 5, 4), (0, -1, 0)),   # South (-Y)
        ((1, 2, 6, 5), (1, 0, 0)),    # East (+X)
        ((3, 0, 4, 7), (-1, 0, 0)),   # West (-X)
    ]

    tris = GeomTriangles(Geom.UHStatic)
    v_idx = 0
    for quad, normal in faces:
        for i, corner_i in enumerate(quad):
            vw.addData3f(*pts[corner_i])
            nw.addData3f(*normal)
            cw.addData4f(*color)
            tw.addData2f(*uvs[i])
        tris.addVertices(v_idx, v_idx + 1, v_idx + 2)
        tris.addVertices(v_idx, v_idx + 2, v_idx + 3)
        v_idx += 4

    geom = Geom(vdata)
    geom.addPrimitive(tris)
    return geom


# ---------------------------------------------------------------------------
# Helpers for the procedural textures and the soft (fading) fog / smoke cards.
# All noise wraps around, so every texture tiles without visible seams.
# ---------------------------------------------------------------------------
def _smooth(t):
    return t * t * (3.0 - 2.0 * t)


def _smoothstep(e0, e1, x):
    """Hermite step from e0 to e1 (also works with e0 > e1 for a falling edge)."""
    t = (x - e0) / (e1 - e0)
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return t * t * (3.0 - 2.0 * t)


def _noise_field(w, h, cells_x, cells_y, rng):
    """Tileable value noise (0..1) on a w*h pixel grid, returned as a list of rows.
    Different cell counts on X and Y give stretched noise (good for wood grain)."""
    lat = [[rng.random() for _ in range(cells_x)] for _ in range(cells_y)]
    cols = []
    for x in range(w):
        fx = x * cells_x / w
        x0 = int(fx)
        cols.append((x0 % cells_x, (x0 + 1) % cells_x, _smooth(fx - x0)))
    out = []
    for y in range(h):
        fy = y * cells_y / h
        y0 = int(fy)
        ty = _smooth(fy - y0)
        r0 = lat[y0 % cells_y]
        r1 = lat[(y0 + 1) % cells_y]
        row = []
        for x0, x1, tx in cols:
            a = r0[x0] + (r0[x1] - r0[x0]) * tx
            b = r1[x0] + (r1[x1] - r1[x0]) * tx
            row.append(a + (b - a) * ty)
        out.append(row)
    return out


def _fbm_field(w, h, cells_x, cells_y, octaves, rng, gain=0.5):
    """Several octaves of tileable noise added together, normalised to roughly 0..1."""
    total = [[0.0] * w for _ in range(h)]
    amp, norm = 1.0, 0.0
    cx, cy = cells_x, cells_y
    for _ in range(octaves):
        f = _noise_field(w, h, cx, cy, rng)
        for y in range(h):
            trow, frow = total[y], f[y]
            for x in range(w):
                trow[x] += frow[x] * amp
        norm += amp
        amp *= gain
        cx *= 2
        cy *= 2
    inv = 1.0 / norm
    return [[v * inv for v in row] for row in total]


def _noise_sampler(cells, rng):
    """Tileable value noise that can be sampled anywhere: sample(u, v) with u, v in tile units."""
    lat = [[rng.random() for _ in range(cells)] for _ in range(cells)]

    def sample(u, v):
        fx = (u % 1.0) * cells
        fy = (v % 1.0) * cells
        x0 = int(fx)
        y0 = int(fy)
        tx = _smooth(fx - x0)
        ty = _smooth(fy - y0)
        x0 %= cells
        y0 %= cells
        x1 = (x0 + 1) % cells
        r0 = lat[y0]
        r1 = lat[(y0 + 1) % cells]
        a = r0[x0] + (r0[x1] - r0[x0]) * tx
        b = r1[x0] + (r1[x1] - r1[x0]) * tx
        return a + (b - a) * ty

    return sample


ANISOTROPIC = 4   # main.py sets this (ANISOTROPIC): higher = floors and walls sharper at an angle
TEX_CACHE = True  # True: the walls' / floors' textures are made once and kept in assets/world_tex_cache
                  # (they are the same every game), so the game starts faster. False: made at every start.
TEX_CACHE_VERSION = 1   # +1 after changing one of the _make_*_texture functions below


def _tex_cache_folders():
    here = os.path.dirname(os.path.abspath(__file__))
    return (os.path.join(here, "assets", "world_tex_cache"),
            os.path.join(tempfile.gettempdir(), "miles_from_laughter_textures"))


def _read_txo(path):
    try:
        tex = Texture()
        if tex.read(Filename.fromOsSpecific(path)) and tex.hasRamImage():
            tex.clearFilename()      # it stays in memory like a texture made in code
            tex.clearFullpath()
            return tex
    except Exception:
        pass
    return None


def cached_textures(names, make):
    """Textures that come out the same every game (made in code with fixed random seeds): made once,
    then read back from assets/world_tex_cache (a .txo file keeps the picture and its settings).
    names: one cache name per texture; make() returns the textures in that order. main.py uses this
    for its screen textures too. Delete that folder to make them all again."""
    files = [f"{n}_v{TEX_CACHE_VERSION}.txo" for n in names]
    if TEX_CACHE:
        for folder in _tex_cache_folders():
            paths = [os.path.join(folder, f) for f in files]
            if not all(os.path.exists(p) for p in paths):
                continue
            texs = [_read_txo(p) for p in paths]
            if all(t is not None for t in texs):
                return texs
            print(f"[world] could not read the cached {', '.join(names)} in {folder}, making them again")
            for p in paths:
                try:
                    os.remove(p)   # a spoilt file: written again below
                except OSError:
                    pass
    texs = list(make())
    if TEX_CACHE:
        for folder in _tex_cache_folders():
            try:
                os.makedirs(folder, exist_ok=True)
                if all(t.write(Filename.fromOsSpecific(os.path.join(folder, f))) for t, f in zip(texs, files)):
                    break
            except Exception:
                pass
    return texs


def _finish_texture(tex, wrap_u=Texture.WMRepeat, wrap_v=Texture.WMRepeat, mipmap=True):
    """Wrap mode + mipmapped filtering, so tiled textures don't shimmer in the distance."""
    tex.setWrapU(wrap_u)
    tex.setWrapV(wrap_v)
    if mipmap:
        tex.setMinfilter(SamplerState.FT_linear_mipmap_linear)
        tex.setMagfilter(SamplerState.FT_linear)
        tex.setAnisotropicDegree(ANISOTROPIC)
    return tex


def _make_soft_sheet(name, parent, nx=8, ny=8, fade=0.18):
    """Flat square sheet (-0.5..0.5 on X/Y, facing +Z) whose vertex alpha fades to zero at
    its borders, so fog sheets never show hard rectangular edges."""
    fmt = GeomVertexFormat.getV3n3c4t2()
    vdata = GeomVertexData(name, fmt, Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    nw = GeomVertexWriter(vdata, "normal")
    cw = GeomVertexWriter(vdata, "color")
    tw = GeomVertexWriter(vdata, "texcoord")
    for j in range(ny + 1):
        v = j / ny
        for i in range(nx + 1):
            u = i / nx
            a = _smoothstep(0.0, fade, min(u, 1.0 - u)) * _smoothstep(0.0, fade, min(v, 1.0 - v))
            vw.addData3f(u - 0.5, v - 0.5, 0.0)
            nw.addData3f(0.0, 0.0, 1.0)
            cw.addData4f(1.0, 1.0, 1.0, a)
            tw.addData2f(u, v)
    tris = GeomTriangles(Geom.UHStatic)
    row = nx + 1
    for j in range(ny):
        for i in range(nx):
            a = j * row + i
            tris.addVertices(a, a + 1, a + row + 1)
            tris.addVertices(a, a + row + 1, a + row)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    node = GeomNode(name)
    node.addGeom(geom)
    return parent.attachNewNode(node)


def _make_fade_card(name, parent, width, height, stops=((0.0, 0.55), (0.18, 1.0), (1.0, 0.0))):
    """Upright card (XZ plane, facing -Y like CardMaker) from z=0 up to z=height. Its vertex
    alpha follows the (fraction_of_height, alpha) stops, e.g. dense at the floor, gone at the top."""
    fmt = GeomVertexFormat.getV3n3c4t2()
    vdata = GeomVertexData(name, fmt, Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    nw = GeomVertexWriter(vdata, "normal")
    cw = GeomVertexWriter(vdata, "color")
    tw = GeomVertexWriter(vdata, "texcoord")
    for f, a in stops:
        for sx in (-0.5, 0.5):
            vw.addData3f(sx * width, 0.0, f * height)
            nw.addData3f(0.0, -1.0, 0.0)
            cw.addData4f(1.0, 1.0, 1.0, a)
            tw.addData2f(sx + 0.5, f)
    tris = GeomTriangles(Geom.UHStatic)
    for k in range(len(stops) - 1):
        a = 2 * k
        tris.addVertices(a, a + 1, a + 3)
        tris.addVertices(a, a + 3, a + 2)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    node = GeomNode(name)
    node.addGeom(geom)
    return parent.attachNewNode(node)


def _make_torus(name, parent, radius, tube, color, seg=20, tube_seg=8):
    """Ring (torus) lying in the XZ plane, hole along Y, with smooth normals.
    Used for chain links, gate scrolls, the key bow and the padlock shackle."""
    fmt = GeomVertexFormat.getV3n3c4()
    vdata = GeomVertexData(name, fmt, Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    nw = GeomVertexWriter(vdata, "normal")
    cw = GeomVertexWriter(vdata, "color")
    for i in range(seg):
        u = 2.0 * math.pi * i / seg
        cu, su = math.cos(u), math.sin(u)
        for j in range(tube_seg):
            v = 2.0 * math.pi * j / tube_seg
            cv, sv = math.cos(v), math.sin(v)
            nx, ny, nz = cv * cu, sv, cv * su
            vw.addData3f(radius * cu + tube * nx, tube * ny, radius * su + tube * nz)
            nw.addData3f(nx, ny, nz)
            cw.addData4f(*color)
    tris = GeomTriangles(Geom.UHStatic)
    for i in range(seg):
        i2 = (i + 1) % seg
        for j in range(tube_seg):
            j2 = (j + 1) % tube_seg
            a, b = i * tube_seg + j, i2 * tube_seg + j
            c, d = i2 * tube_seg + j2, i * tube_seg + j2
            tris.addVertices(a, b, c)
            tris.addVertices(a, c, d)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    node = GeomNode(name)
    node.addGeom(geom)
    np = parent.attachNewNode(node)
    np.setTwoSided(True)
    return np


def _make_lathe(name, parent, profile, seg=16):
    """Round object turned around the X axis (battery, handle, fuse...).
    profile: [(x, radius, color), ...] from one end to the other; each point's colour is used for
    the band that starts at it. Start and end with radius 0 to close the ends."""
    fmt = GeomVertexFormat.getV3n3c4()
    vdata = GeomVertexData(name, fmt, Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    nw = GeomVertexWriter(vdata, "normal")
    cw = GeomVertexWriter(vdata, "color")
    tris = GeomTriangles(Geom.UHStatic)
    rows = 0
    for (x0, r0, col), (x1, r1, _c) in zip(profile, profile[1:]):
        dx, dr = x1 - x0, r1 - r0
        ln = math.hypot(dx, dr)
        if ln < 1e-9:
            continue
        na, nr = -dr / ln, dx / ln  # band normal: axial / radial parts
        start = rows
        for x, r in ((x0, r0), (x1, r1)):
            for i in range(seg + 1):
                a = 2.0 * math.pi * i / seg
                ca, sa = math.cos(a), math.sin(a)
                vw.addData3f(x, r * ca, r * sa)
                nw.addData3f(na, nr * ca, nr * sa)
                cw.addData4f(*col)
            rows += 1
        a0, b0 = start * (seg + 1), (start + 1) * (seg + 1)
        for i in range(seg):
            if r0 > 1e-9:
                tris.addVertices(a0 + i, a0 + i + 1, b0 + i)
            if r1 > 1e-9:
                tris.addVertices(a0 + i + 1, b0 + i + 1, b0 + i)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    node = GeomNode(name)
    node.addGeom(geom)
    return parent.attachNewNode(node)


def _bar_between(parent, p1, p2, thick, color, name="bar"):
    """Square iron bar from point p1 to point p2 (both in parent space)."""
    holder = parent.attachNewNode(name)
    holder.setPos(p1)
    holder.lookAt(parent, Point3(p2))
    length = (Point3(p2) - Point3(p1)).length()
    box = create_3d_box_node(name, holder, color=color)
    box.setPos(0.0, length * 0.5, 0.0)
    box.setScale(thick, length, thick)
    return holder


def _make_sky_dome(name, parent, radius, color_at, uv_repeat=(1.0, 1.0), seg=36, rings=12, min_elev=-0.3):
    """Inside-visible dome. color_at(direction, elevation) gives each vertex colour (RGBA)."""
    fmt = GeomVertexFormat.getV3c4t2()
    vdata = GeomVertexData(name, fmt, Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    cw = GeomVertexWriter(vdata, "color")
    tw = GeomVertexWriter(vdata, "texcoord")
    for r in range(rings + 1):
        el = min_elev + (math.pi * 0.5 - min_elev) * r / rings
        ce, se = math.cos(el), math.sin(el)
        for s in range(seg + 1):
            az = 2.0 * math.pi * s / seg
            d = (math.sin(az) * ce, math.cos(az) * ce, se)
            vw.addData3f(d[0] * radius, d[1] * radius, d[2] * radius)
            cw.addData4f(*color_at(d, el))
            tw.addData2f(s / seg * uv_repeat[0], r / rings * uv_repeat[1])
    tris = GeomTriangles(Geom.UHStatic)
    for r in range(rings):
        for s in range(seg):
            a = r * (seg + 1) + s
            tris.addVertices(a, a + 1, a + seg + 2)
            tris.addVertices(a, a + seg + 2, a + seg + 1)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    node = GeomNode(name)
    node.addGeom(geom)
    np = parent.attachNewNode(node)
    np.setTwoSided(True)
    return np


def _make_sky_band(name, parent, radius, elev_lo, elev_hi, u_repeat, seg=64):
    """Cylinder ring around the viewer between two elevations (for the distant tree line)."""
    fmt = GeomVertexFormat.getV3c4t2()
    vdata = GeomVertexData(name, fmt, Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    cw = GeomVertexWriter(vdata, "color")
    tw = GeomVertexWriter(vdata, "texcoord")
    z_lo, z_hi = radius * math.tan(elev_lo), radius * math.tan(elev_hi)
    for s in range(seg + 1):
        az = 2.0 * math.pi * s / seg
        x, y = math.sin(az) * radius, math.cos(az) * radius
        for z, v in ((z_lo, 0.0), (z_hi, 1.0)):
            vw.addData3f(x, y, z)
            cw.addData4f(1.0, 1.0, 1.0, 1.0)
            tw.addData2f(s / seg * u_repeat, v)
    tris = GeomTriangles(Geom.UHStatic)
    for s in range(seg):
        a = 2 * s
        tris.addVertices(a, a + 2, a + 3)
        tris.addVertices(a, a + 3, a + 1)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    node = GeomNode(name)
    node.addGeom(geom)
    np = parent.attachNewNode(node)
    np.setTwoSided(True)
    return np


class World:
    WALL_H = 4.2
    DOOR_H = 3.65

    # Vertex tints for the stone walls. The stone texture carries the actual colour,
    # so these are neutral greys that only set the overall brightness.
    STONE_TINT = (0.54, 0.54, 0.56, 1)
    STONE_TINT_DARK = (0.48, 0.48, 0.50, 1)

    # The Basement is a real cellar: its floor is BASEMENT_Z below the house, reached by stairs
    # that go down from the Living Room door. Basement rooms are also 4.2 high (ceiling at 0.8).
    BASEMENT_Z = -3.4
    STAIR_Y0, STAIR_Y1 = 17.35, 22.35   # stairs run from the doorway (top) to the cellar (bottom), ~34 deg
    STAIR_HALF = 1.6                    # half width of the stairwell (walls are 0.3 thick outside it)
    STAIR_STEPS = 12

    # Player wakes up here (Entrance Hall floor). z is the floor: add your own eye height.
    PLAYER_START = (0.0, -15.0, 0.0)
    PLAYER_START_HEADING = 0.0  # facing north, toward the Living Room door

    # Exit gate (Basement north wall). The iron leaf hangs in the plane y = GATE_Y.
    GATE_Y = 32.7
    GATE_HALF = 1.55            # half width of the opening between the two stone pillars
    IRON = (0.10, 0.095, 0.09, 1)
    RUST = (0.24, 0.14, 0.09, 1)
    PILLAR_TINT = (0.62, 0.60, 0.57, 1)

    # Wall spots for random things (fuse box, the code written in blood):
    # (room, x, y on the wall surface, heading so the front faces into the room)
    WALL_SPOTS = (
        ("Store Room", -12.0, -18.6, 180), ("Store Room", -7.35, -16.0, -90),
        ("Kitchen", -22.6, 2.0, 90), ("Kitchen", -11.0, -0.65, 180),
        ("Living Room", -3.2, 16.65, 0), ("Living Room", 6.65, 13.5, -90),
        ("Bedroom/Bath", 22.6, 13.0, -90), ("Bedroom/Bath", 17.0, -0.65, 180),
        ("Basement", 22.6, 27.0, -90), ("Basement", 12.0, 17.35, 180),
        ("Entrance Hall", -6.65, -15.4, 90), ("Entrance Hall", 6.65, -2.9, -90),   # (6.65, -16) = the Server Room door
    )
    # Safe spots, one per room: (room, x, y of the safe centre, heading)
    SAFE_SPOTS = (
        ("Entrance Hall", -0.8, -18.15, 180), ("Store Room", -22.15, -16.0, 90),
        ("Kitchen", -20.2, 16.2, 0), ("Living Room", -6.2, 13.8, 90),
        ("Bedroom/Bath", 7.8, 14.5, 90), ("Basement", -16.0, 17.8, 180),
    )

    # Doorways: (center_along_wall, width). Walls are CUT at exactly these
    # openings, and the doors are placed in the very same openings.
    DOORWAYS = {
        "door_hall_to_living": dict(cx=0.0, cy=-1.0, width=2.8, orientation="h", start_open=True),
        "door_living_to_kitchen": dict(cx=-7.0, cy=3.0, width=2.6, orientation="v", start_open=False),
        "door_living_to_bedroom": dict(cx=7.0, cy=3.0, width=2.6, orientation="v", start_open=False),
        "door_hall_to_store": dict(cx=-7.0, cy=-10.0, width=2.6, orientation="v", start_open=True),
        "door_hall_to_server_room": dict(cx=7.0, cy=-16.0, width=2.6, orientation="v", start_open=False),
        "door_living_to_basement": dict(cx=0.0, cy=17.0, width=3.0, orientation="h", start_open=False),
    }
    LOCKED_DOORS = {}  # door -> the key that opens it (e.g. {"door_living_to_basement": "cellar_key"}); none now

    # ---- First floor ------------------------------------------------------------------------
    # Levels: 0 = ground floor + cellar, 1 = first floor. The first floor's floor is the ground
    # floor's ceiling (UPPER_Z). Everything that walks, collides or is picked up knows its level.
    UPPER_Z = 4.2
    LEVEL_SPLIT = 3.0   # z above this (feet or eyes) = first floor
    ROOF_Z = 8.4        # the flat roof (level 2): the helicopter stands there
    ROOF_SPLIT = 7.2    # z above this (feet or eyes) = the roof
    # outside the cellar gate: a landing, then steps up to the lawn (ground level, z 0)
    OUT_STEPS_Y0, OUT_STEPS_Y1 = 36.8, 41.3
    # Grand staircase along the Entrance Hall's east wall: bottom (z 0) at y=-5, top (z 4.2) at y=-13
    UP_X0, UP_X1 = 4.25, 6.65
    UP_Y_BOTTOM, UP_Y_TOP = -5.0, -13.0
    UP_STEPS = 16
    UPPER_DOORWAYS = {
        "door_landing_to_gallery": dict(cx=0.0, cy=-1.0, width=2.8, orientation="h", start_open=True),
        "door_landing_to_study": dict(cx=-7.0, cy=-10.0, width=2.6, orientation="v", start_open=False),
        "door_landing_to_bathroom": dict(cx=7.0, cy=-16.0, width=2.6, orientation="v", start_open=False),
        "door_gallery_to_nursery": dict(cx=-7.0, cy=8.0, width=2.6, orientation="v", start_open=False),
        "door_gallery_to_master": dict(cx=7.0, cy=8.0, width=2.6, orientation="v", start_open=False),
    }
    UPPER_SECTIONS = {
        "Upper Landing": Vec3(-2.5, -10.0, 4.2),
        "Gallery": Vec3(0.0, 4.0, 4.2),
        "Study": Vec3(-15.0, -9.0, 4.2),
        "Nursery": Vec3(-15.0, 8.0, 4.2),
        "Master Bedroom": Vec3(14.0, 6.0, 4.2),
        "Bathroom": Vec3(15.0, -9.0, 4.2),
    }
    UPPER_ROOMS = ("Study", "Nursery", "Master Bedroom", "Bathroom")  # the 4 rooms off the landing/gallery
    # the safe (gate key) and the code in blood are upstairs now: (room, x, y, heading)
    UPPER_SAFE_SPOTS = (
        ("Study", -11.0, -18.15, 180), ("Nursery", -22.15, 2.5, 90),
        ("Master Bedroom", 10.0, 16.2, 0), ("Bathroom", 22.15, -6.0, -90),
    )
    UPPER_WALL_SPOTS = (
        ("Study", -7.35, -16.0, -90), ("Nursery", -22.6, 12.5, 90),
        ("Master Bedroom", 7.35, 14.0, 90), ("Bathroom", 16.0, -1.35, 0),
    )

    def __init__(self, base):
        self.base = base
        self.root = self.base.render.attachNewNode("world_root")
        self._layer = self.root          # where new geometry goes (root or the basement level)
        self.basement_root = self.root
        self.sections = {
            "Entrance Hall": Vec3(0, -10, 0),
            "Living Room": Vec3(0, 8, 0),
            "Kitchen": Vec3(-14, 8, 0),
            "Bedroom/Bath": Vec3(14, 8, 0),
            "Store Room": Vec3(-14, -10, 0),
            "Basement": Vec3(0, 24, 0),
            "Server Room": Vec3(15, -10, 0),   # Ultron's core (lockdown.py)
        }
        self.sections.update(self.UPPER_SECTIONS)
        # house + cellar + the back lawn (+ the cable car platform west of the lawn)
        self.bounds = (CC.BOUNDS_X if self.CABLE_CAR else -23.0, 23.0, -19.0, LW.LAWN_Y1)
        self.colliders = []            # ground floor + cellar + lawn walls / furniture (level 0)
        self.upper_colliders = []      # first floor (level 1)
        self.roof_colliders = []       # the roof (level 2)
        self.monster_blocks = ([], [], [])  # extra walls only monsters bump into (stairs, gateway), per level
        self.upper_root = self.root
        self.roof_root = self.root
        self.heli = None
        # floor_height() / _blocked() without a height use this: the level being built, and while
        # playing main.py sets it to the player's feet (so callers like character.py follow the player)
        self._build_z = 0.0
        self.doors = []
        self.gate_collider = None
        self.gate_node = None

        self.pickups = []
        self.smoke_layers = []
        self.smoke_wisps = []
        self.ghosts = []
        self._smoke_time = 0.0
        self.safe_code = "".join(str(random.randint(0, 9)) for _ in range(3))
        self.safe_pos = None
        self.player_start = Vec3(*self.PLAYER_START)
        self.player_start_heading = self.PLAYER_START_HEADING
        self._init_exit_state()

        self._progress("Painting the walls...")
        ts = self.TEX_SCALE   # main.py's TEXTURE_DETAIL: 2 = twice as detailed
        self.wall_tex = self._tex("_make_grunge_wall_texture", 256 * ts)
        self.floor_tex = self._tex("_make_floorboard_texture", 256 * ts)
        self.roof_tex = self._tex("_make_roof_texture", 256 * ts)
        self.beam_tex = self._tex("_make_beam_texture", 256 * ts, 64 * ts)
        self.smoke_tex = self._tex("_make_floor_smoke_texture")
        self.wisp_tex = self._tex("_make_smoke_wisp_texture")
        self.ghost_tex = self._tex("_make_ghost_texture")
        self.wall_face_tex = self._tex("_make_wall_face_texture")
        self.creepy_art_tex = self._tex("_make_creepy_painting_texture")
        self.door_tex = self._tex("_make_door_texture")
        # night forest behind the exit gate
        self.pine_tex = self._tex("_make_pine_texture")
        self.dead_tree_tex = self._tex("_make_dead_tree_texture")
        self.treeline_tex = self._tex("_make_treeline_texture")
        self.stars_tex = self._tex("_make_stars_texture")
        self.moon_tex = self._tex("_make_moon_texture")
        self.ground_tex = self._tex("_make_forest_ground_texture", 128 * self.TEX_SCALE)
        self._progress("Staining the floors with blood...")
        HL.make_house_textures(self)  # plaster, bloody floor/ceiling, blood marks, fabric, glass...

        self._build_layout()
        self._progress("Hiding the things you need...")
        self._spawn_items()

    # main.py sets this while the game starts: called with a few words before every big step (its
    # loading screen shows them). None = nothing (a new game rebuilds the house behind a black screen).
    ON_PROGRESS = None

    def _progress(self, what):
        callback = type(self).ON_PROGRESS   # (read from the class: a plain function stays plain)
        if callback is not None:
            try:
                callback(what)
            except Exception as exc:
                print(f"[world] loading screen: {exc!r}")

    def _tex(self, maker, *args):
        """A texture from one of the _make_*_texture functions, made once and then read back from
        assets/world_tex_cache (see cached_textures)."""
        make = getattr(self, maker)
        size = "x".join(str(a) for a in args) or "std"
        name = f"{maker.strip('_')}_{size}_a{ANISOTROPIC}"
        return cached_textures([name], lambda: [make(*args)])[0]

    def _init_exit_state(self):
        """State of the 3 gate locks, the safe, the fuse box and their animations."""
        self.chain_hits = 0
        self.chain_broken = False
        self.power_on = False
        self.key_lock_open = False
        self.gate_state = "locked"   # "locked" -> "opening" -> "open"
        self.gate_angle = 0.0
        self._gate_t = 0.0
        self._shake_t = 0.0
        self._chain_fall = None
        self._chain_drop = 0.0
        self._chain_base_z = 0.0
        self.noise_events = []
        self.sound_events = []   # (sound name, position, volume, play rate): main.py plays them
        self.sparks = []
        self.chain_root = None
        self.padlock = None
        self.elock_bolt = None
        self.elock_led = None
        self._elock_bolt_x = 0.0
        self.keylock_bolt = None
        self.keylock_key = None
        self._keylock_bolt_x = 0.0
        self.safe = None
        self.fuse_box = None
        self.code_spot = None
        self.sky_clouds = None
        self.outside_root = None
        self.gate_interact_pos = Vec3(0.0, 31.9, 0.0)
        LK.init_state(self)      # Ultron alive, no lockdown, no paintings (lockdown.py)

    def _make_door_texture(self, width=128, height=168):
        """Old haunted wooden door: vertical planks, 6 recessed panels, scratches, blood splats.
        Vertically symmetric layout so it also looks right on the back face."""
        img = PNMImage(width, height, 3)
        rng = random.Random(404)

        panels_x = [(14, 57), (71, 114)]
        panels_y = [(10, 50), (64, 104), (118, 158)]
        splats = [(34, 58, 7), (92, 112, 9), (60, 30, 5), (100, 40, 6)]

        for y in range(height):
            for x in range(width):
                grain = rng.uniform(-0.06, 0.06) + 0.035 * math.sin(x * 0.85 + math.sin(y * 0.05) * 3.0)
                v = 0.60 + grain

                # plank seams
                if x % 32 == 0:
                    v -= 0.24

                px = None
                py = None
                for a, b in panels_x:
                    if a <= x <= b:
                        px = (a, b)
                for a, b in panels_y:
                    if a <= y <= b:
                        py = (a, b)

                if px and py:
                    v -= 0.10  # recessed panel
                    if (x - px[0] < 3) or (y - py[0] < 3):
                        v -= 0.16  # shadowed top/left bevel
                    elif (px[1] - x < 3) or (py[1] - y < 3):
                        v += 0.10  # lit bottom/right bevel

                # deep scratch
                if abs((x - 62) + int(7 * math.sin(y * 0.09))) <= 0 and 24 < y < height - 24:
                    v -= 0.26

                blood = 0.0
                for sx, sy, rad in splats:
                    d2 = (x - sx) ** 2 + (y - sy) ** 2
                    if d2 <= rad * rad:
                        blood = max(blood, 0.7 * (1.0 - d2 / (rad * rad)))

                v = max(0.16, min(1.0, v))
                r = v * 0.80 * (1.0 - blood) + 0.62 * blood
                g = v * 0.54 * (1.0 - blood) + 0.04 * blood
                b = v * 0.42 * (1.0 - blood) + 0.05 * blood
                img.setXel(x, y, max(0.0, min(1.0, r)), max(0.0, min(1.0, g)), max(0.0, min(1.0, b)))

        tex = Texture("horror_door_tex")
        tex.load(img)
        tex.setWrapU(Texture.WMClamp)
        tex.setWrapV(Texture.WMClamp)
        return tex

    # ------------------------------------------------------------------ fog & smoke
    def _make_floor_smoke_texture(self, size=128):
        """Thick, curling ground fog (RGBA): domain-warped noise gives soft billows,
        plus thin bright filaments like smoke on a dark floor. Tiles seamlessly."""
        rng = random.Random(1313)
        n1 = _noise_sampler(4, rng)
        n2 = _noise_sampler(8, rng)
        n3 = _noise_sampler(16, rng)
        c1 = _noise_sampler(5, rng)
        c2 = _noise_sampler(10, rng)
        w1 = _noise_sampler(3, rng)
        w2 = _noise_sampler(3, rng)
        w3 = _noise_sampler(6, rng)
        w4 = _noise_sampler(6, rng)

        img = PNMImage(size, size, 4)
        for y in range(size):
            v = y / size
            for x in range(size):
                u = x / size
                # two levels of domain warping make the noise curl like real smoke
                qu = u + (w1(u, v) - 0.5) * 0.35
                qv = v + (w2(u, v) - 0.5) * 0.35
                uu = qu + (w3(qu, qv) - 0.5) * 0.12
                vv = qv + (w4(qu, qv) - 0.5) * 0.12
                f = 0.55 * n1(uu, vv) + 0.30 * n2(uu, vv) + 0.15 * n3(uu, vv)
                body = _smoothstep(0.30, 0.78, f)
                g = 0.65 * c1(uu, vv) + 0.35 * c2(uu, vv)
                ridge = 1.0 - abs(2.0 * g - 1.0)
                fil = ridge ** 6  # soft curling wisps through the billows
                a = min(1.0, 0.10 + 0.55 * body ** 1.2 + 0.10 * fil + 0.10 * fil * body)
                shade = min(1.0, 0.84 + 0.08 * body + 0.08 * fil)
                img.setXelA(x, y, shade * 0.92, shade * 0.95, shade, a)

        tex = Texture("floor_smoke_tex")
        tex.load(img)
        return _finish_texture(tex)

    def _make_smoke_wisp_texture(self, w=64, h=128):
        """Thin curling smoke tendrils rising off the floor (RGBA). Repeats vertically,
        so scrolling it makes the smoke climb."""
        rng = random.Random(2024)
        haze = _noise_sampler(4, rng)
        tendrils = []
        for _ in range(4):
            tendrils.append((
                rng.uniform(0.32, 0.68),                                              # centre
                rng.uniform(0.06, 0.13), rng.choice((1, 2)), rng.uniform(0.0, 6.283),  # big curl
                rng.uniform(0.02, 0.05), rng.choice((3, 4, 5)), rng.uniform(0.0, 6.283),  # small curl
                rng.uniform(0.035, 0.07), rng.choice((1, 2, 3)), rng.uniform(0.0, 6.283),  # width
                rng.uniform(0.55, 1.0),                                               # brightness
            ))

        img = PNMImage(w, h, 4)
        two_pi = 2.0 * math.pi
        for y in range(h):
            vv = y / h
            t = vv * two_pi
            for x in range(w):
                u = x / (w - 1)
                a = 0.0
                for cx0, a1, f1, p1, a2, f2, p2, wd, fw, pw, br in tendrils:
                    c = cx0 + a1 * math.sin(t * f1 + p1) + a2 * math.sin(t * f2 + p2)
                    width = wd * (0.6 + 0.4 * math.sin(t * fw + pw))
                    d = (u - c) / width
                    a += br * math.exp(-d * d)
                hz = haze(u, vv)
                a = a * (0.6 + 0.4 * hz) + 0.10 * hz
                a *= _smoothstep(0.0, 0.28, u) * _smoothstep(1.0, 0.72, u)
                img.setXelA(x, y, 0.90, 0.93, 0.97, min(1.0, a * 0.75))

        tex = Texture("smoke_wisp_tex")
        tex.load(img)
        return _finish_texture(tex, wrap_u=Texture.WMClamp, wrap_v=Texture.WMRepeat)

    def _build_floor_smoke_layers(self):
        """Thick low ground fog (a dense layer hugging the floor plus a thinner, faster layer
        just above it) and wisps of smoke curling up from the floor in every room."""
        self.smoke_layers.clear()
        self.smoke_wisps.clear()
        spots = [
            (0.0, -10.0, 13.0, 17.0, 0.10, 0.26, 0.35),
            (0.0, 8.0, 13.0, 17.0, 0.14, 0.28, -0.28),
            (-14.0, 8.0, 15.0, 17.0, 0.12, 0.25, 0.22),
            (14.0, 8.0, 15.0, 17.0, 0.12, 0.25, -0.24),
            (-14.0, -10.0, 15.0, 17.0, 0.10, 0.24, 0.30),
            (0.0, 24.0, 44.0, 15.0, 0.16, 0.32, -0.38),
        ]
        for idx, (cx, cy, sx, sy, z_h, alpha, drift_x) in enumerate(spots):
            self._layer = self.basement_root if cy > 17.0 else self.root
            layers = (
                # (height, alpha, world units per texture tile, drift multiplier)
                (z_h, min(0.92, alpha * 2.8), 5.5, 1.0),
                (z_h + 0.20, alpha * 1.5, 8.0, -1.7),
            )
            for li, (z, a, tile, drift_mul) in enumerate(layers):
                node = _make_soft_sheet(f"floor_smoke_{idx}_{li}", self._layer)
                node.setPos(cx, cy, z)
                node.setScale(sx, sy, 1)
                node.setTexture(self.smoke_tex)
                node.setTexScale(TextureStage.getDefault(), sx / tile, sy / tile)
                node.setTransparency(TransparencyAttrib.MAlpha)
                node.setColorScale(0.78, 0.77, 0.75, a * 0.55)  # thin grey haze: the bloody floor shows through
                node.setTwoSided(True)
                node.setDepthWrite(False)
                dx = drift_x * drift_mul
                self.smoke_layers.append((node, dx, -dx * 0.35, idx * 1.3 + li * 0.5))

        # Rising smoke wisps, mostly in corners and along the walls
        wisp_spots = [
            (-5.5, -17.4), (5.4, -17.2), (5.2, -3.0),                                # Entrance Hall
            (-5.4, 14.6), (5.4, 0.9), (-4.6, 1.8),                                   # Living Room
            (-21.4, 15.4), (-20.6, 0.6), (-9.0, 14.2),                               # Kitchen
            (21.4, 15.4), (9.4, 0.6), (20.2, 2.2),                                   # Bedroom/Bath
            (-21.4, -17.4), (-9.0, -3.2),                                            # Store Room
            (-20.2, 31.4), (20.2, 31.4), (-10.0, 19.0), (10.0, 19.0), (0.0, 31.4),   # Basement
        ]
        rng = random.Random(4242)
        for i, (wx, wy) in enumerate(wisp_spots):
            self._layer = self.basement_root if wy > 17.0 else self.root
            card = _make_fade_card(
                f"smoke_wisp_{i}", self._layer, rng.uniform(0.9, 1.3), rng.uniform(1.7, 2.6)
            )
            card.setPos(wx, wy, 0.0)
            card.setBillboardAxis()
            card.setTexture(self.wisp_tex)
            card.setTransparency(TransparencyAttrib.MAlpha)
            card.setTwoSided(True)
            card.setDepthWrite(False)
            card.setLightOff()  # smoke glows faintly, like in the dark reference photo
            a = rng.uniform(0.55, 0.80)
            card.setColorScale(0.62, 0.65, 0.70, a)
            self.smoke_wisps.append((card, rng.uniform(0.10, 0.18), rng.uniform(0.0, 6.283), a))
        self._layer = self.root

    def update_smoke(self, dt):
        """Drifts the ground fog, lifts the smoke wisps and sways the hanging ghosts."""
        self._smoke_time += dt
        t = self._smoke_time
        stage = TextureStage.getDefault()
        for node, drift_x, drift_y, phase in self.smoke_layers:
            u_off = (t * drift_x * 0.08 + phase) % 1.0
            v_off = (t * drift_y * 0.08 + math.sin(t * 0.35 + phase) * 0.08) % 1.0
            node.setTexOffset(stage, u_off, v_off)
        for card, speed, phase, base_a in self.smoke_wisps:
            card.setTexOffset(stage, 0.0, (phase - t * speed) % 1.0)
            card.setColorScale(0.62, 0.65, 0.70, base_a * (0.70 + 0.30 * math.sin(t * 0.7 + phase * 3.0)))
        for pivot, card, phase, top_z, base_a in self.ghosts:
            card.setR(4.0 * math.sin(t * 0.55 + phase))
            pivot.setZ(top_z + 0.05 * math.sin(t * 0.8 + phase * 1.7))
            card.setColorScale(0.80, 0.86, 0.95, base_a * (0.65 + 0.35 * math.sin(t * 1.2 + phase * 2.3)))
        if self.sky_clouds is not None:
            self.sky_clouds.setTexOffset(stage, (t * 0.006) % 1.0, 0.0)  # clouds creep past the moon

    # ------------------------------------------------------------------ wall / floor / roof textures
    def _make_grunge_wall_texture(self, size=256):
        """Dark rubble-stone wall (old cellar masonry): irregular rough blocks laid in courses,
        deep black mortar joints, granite speckle, pale mineral stains and hairline cracks.
        Lit from above so the stones look rounded. Tiles seamlessly."""
        rng = random.Random(777)
        big = _fbm_field(size, size, 4, 4, 3, rng)
        fine = _fbm_field(size, size, 16, 16, 2, rng)
        bumpy = _fbm_field(size, size, 24, 24, 2, rng)
        stain = _fbm_field(size, size, 3, 3, 3, rng)
        crack_n = _fbm_field(size, size, 6, 6, 3, rng)
        rough = _noise_field(size, size, 32, 32, rng)

        def split(total, lo, hi):
            """Random lengths (roughly lo..hi) that add up exactly to total."""
            parts, used = [], 0
            while used < total:
                rem = total - used
                if rem <= hi:
                    n = rem
                elif rem < hi + lo:
                    n = rem // 2
                else:
                    n = rng.randint(lo, hi)
                parts.append(n)
                used += n
            return parts

        tints = ((1.0, 0.99, 0.97), (0.95, 0.97, 1.0), (0.98, 0.98, 0.98), (1.01, 0.99, 0.95))
        courses = []
        row_of = [0] * size
        y0 = 0
        for ci, hgt in enumerate(split(size, 38, 60)):
            owner = [0] * size
            local = [0] * size
            blocks = []
            start = rng.randrange(size)
            x0 = 0
            for bi, bw in enumerate(split(size, 56, 140)):
                for k in range(bw):
                    px = (start + x0 + k) % size
                    owner[px] = bi
                    local[px] = k
                blocks.append((
                    bw,
                    rng.randint(1, 3), rng.randint(1, 3),   # left / right inset
                    rng.randint(1, 3), rng.randint(2, 4),   # top / bottom inset
                    rng.uniform(0.62, 1.08),                # brightness of this stone
                    rng.choice(tints),
                    rng.uniform(7.0, 15.0),                 # corner roundness
                ))
                x0 += bw
            for yy in range(y0, y0 + hgt):
                row_of[yy] = ci
            courses.append((y0, hgt, owner, local, blocks))
            y0 += hgt

        img = PNMImage(size, size, 3)
        for y in range(size):
            cy0, hgt, owner, local, blocks = courses[row_of[y]]
            ly = y - cy0
            brow, frow, srow, crow, rrow = big[y], fine[y], stain[y], crack_n[y], rough[y]
            for x in range(size):
                bw, in_l, in_r, in_t, in_b, bright, tint, rad = blocks[owner[x]]
                lx = local[x]
                dl = lx - in_l
                dr = bw - 1 - in_r - lx
                dt = ly - in_t
                db = hgt - 1 - in_b - ly
                dx = dl if dl < dr else dr
                dy = dt if dt < db else db
                if dx < rad and dy < rad:
                    ex, ey = rad - dx, rad - dy
                    d = rad - math.sqrt(ex * ex + ey * ey)
                else:
                    d = dx if dx < dy else dy
                d += (rrow[x] - 0.5) * 6.0 + (brow[x] - 0.5) * 4.0  # chipped, irregular edges

                if d < 0.0:
                    # deep, dark mortar joint
                    v = 0.04 + 0.06 * frow[x] + 0.04 * _smoothstep(-3.0, 0.0, d)
                    r, g, b = v, v * 0.98, v * 0.96
                else:
                    edge = _smoothstep(0.0, 11.0, d)
                    v = (0.24 + 0.34 * brow[x] + 0.18 * frow[x]) * bright
                    v *= 0.45 + 0.55 * edge                                # rounded, darker rims
                    v += 0.11 * (1.0 - _smoothstep(0.0, 8.0, dt))          # top lip catches light
                    v *= 1.0 - 0.36 * (1.0 - _smoothstep(0.0, 11.0, db))   # underside in shadow
                    # rough, pitted surface lit from the upper left
                    v += (bumpy[y][x] - bumpy[y - 2][x - 2]) * 1.1
                    s = rng.random()                                       # granite speckle
                    if s < 0.045:
                        v += rng.uniform(0.10, 0.26)
                    elif s < 0.12:
                        v -= rng.uniform(0.04, 0.11)
                    else:
                        v += rng.uniform(-0.03, 0.03)
                    v += 0.15 * _smoothstep(0.60, 0.80, srow[x]) * edge    # pale mineral stains
                    c = abs(crow[x] - 0.5)
                    if c < 0.007 and srow[x] < 0.42:
                        v *= 0.40 + 80.0 * c                               # hairline crack
                    r, g, b = v * tint[0], v * tint[1], v * tint[2]
                img.setXel(x, y, max(0.0, min(1.0, r)), max(0.0, min(1.0, g)), max(0.0, min(1.0, b)))

        tex = Texture("rubble_stone_wall_tex")
        tex.load(img)
        return _finish_texture(tex)

    def _make_floorboard_texture(self, size=256):
        """Dark, almost black old wooden floorboards: faint grain, worn glossy patches,
        a few knots, board seams and butt joints. Boards run along U. Tiles seamlessly."""
        rng = random.Random(512)
        grain = _fbm_field(size, size, 4, 48, 3, rng)
        sheen = _fbm_field(size, size, 3, 3, 3, rng)
        fine = _noise_field(size, size, 64, 64, rng)
        boards = 8
        bh = size // boards
        info = []
        for _ in range(boards):
            joints = [rng.randrange(size) for _ in range(rng.randint(1, 2))]
            knots = [
                (rng.randrange(size), rng.uniform(9.0, bh - 9.0), rng.uniform(2.5, 4.5))
                for _ in range(rng.randint(0, 2))
            ]
            info.append((rng.uniform(0.80, 1.20), joints, knots, rng.uniform(0.0, 6.283)))

        img = PNMImage(size, size, 3)
        half = size * 0.5
        for y in range(size):
            tone, joints, knots, ph = info[y // bh]
            ly = y % bh
            grow, srow, frow = grain[y], sheen[y], fine[y]
            for x in range(size):
                gr = grow[x]
                lines = 0.5 + 0.5 * math.sin(ly * 1.7 + gr * 14.0 + ph)
                v = (0.17 + 0.12 * gr + 0.05 * lines) * tone
                for kx, ky, kr in knots:
                    kdx = (x - kx + half) % size - half
                    kdy = (ly - ky) * 1.8
                    dk = math.sqrt(kdx * kdx * 0.3 + kdy * kdy)
                    if dk < kr * 3.0:
                        v += 0.025 * math.sin(dk * 1.8)
                        if dk < kr:
                            v *= 0.40 + 0.60 * (dk / kr)
                v += 0.08 * _smoothstep(0.56, 0.76, srow[x])       # worn, faintly glossy patches
                v += (frow[x] - 0.5) * 0.05 + rng.uniform(-0.018, 0.018)
                if ly < 2:
                    v *= 0.22                                       # gap between boards
                elif ly == 2 or ly == bh - 1:
                    v *= 0.70                                       # rounded board edge
                for jx in joints:
                    dj = abs(x - jx)
                    if min(dj, size - dj) < 1.5:
                        v *= 0.30                                   # butt joint
                v = max(0.0, min(1.0, v))
                img.setXel(x, y, v, v * 0.93, v * 0.88)

        tex = Texture("dark_floorboard_tex")
        tex.load(img)
        return _finish_texture(tex)

    def _make_roof_texture(self, size=256):
        """Weathered grey ceiling planks (old barn / attic ceiling): silvery dried-out wood
        with long grain, dark gaps between the boards, cracks, knots and end joints.
        Planks run along V. Tiles seamlessly."""
        rng = random.Random(808)
        grain = _fbm_field(size, size, 40, 4, 3, rng)
        patch = _fbm_field(size, size, 3, 3, 3, rng)
        crack_n = _fbm_field(size, size, 20, 3, 2, rng)
        fine = _noise_field(size, size, 64, 64, rng)

        widths, used = [], 0
        while used < size:
            rem = size - used
            w = rem if rem <= 52 else (rem // 2 if rem < 80 else rng.randint(36, 50))
            widths.append(w)
            used += w
        owner, local, planks = [0] * size, [0] * size, []
        x0 = 0
        for i, w in enumerate(widths):
            for k in range(w):
                owner[x0 + k] = i
                local[x0 + k] = k
            x0 += w
            knot = None
            if rng.random() < 0.6:
                knot = (rng.uniform(10.0, w - 10.0), rng.randrange(size), rng.uniform(3.0, 5.5))
            planks.append((
                w,
                rng.uniform(0.82, 1.15),     # tone
                rng.randrange(size),         # end joint position
                knot,
                rng.uniform(0.0, 6.283),     # grain phase
                rng.random() < 0.6,          # has cracks
            ))

        img = PNMImage(size, size, 3)
        half = size * 0.5
        for y in range(size):
            grow, prow, crow, frow = grain[y], patch[y], crack_n[y], fine[y]
            for x in range(size):
                w, tone, joint, knot, ph, cracked = planks[owner[x]]
                lx = local[x]
                gr = grow[x]
                lines = 0.5 + 0.5 * math.sin(lx * 1.25 + gr * 16.0 + ph)
                v = (0.44 + 0.18 * gr + 0.08 * lines) * tone
                v += 0.12 * (prow[x] - 0.5)
                if knot is not None:
                    kx, ky, kr = knot
                    kdy = ((y - ky + half) % size - half) * 0.5
                    kdx = lx - kx
                    dk = math.sqrt(kdx * kdx + kdy * kdy)
                    if dk < kr * 3.0:
                        v += 0.04 * math.sin(dk * 1.6)
                        if dk < kr:
                            v *= 0.35 + 0.65 * (dk / kr)
                if cracked and 4 < lx < w - 4:
                    c = abs(crow[x] - 0.5)
                    if c < 0.012 and prow[x] < 0.52:
                        v *= 0.30 + 55.0 * c                        # long drying crack
                v += (frow[x] - 0.5) * 0.06 + rng.uniform(-0.025, 0.025)
                e = min(lx, w - 1 - lx)
                if e < 2:
                    v *= 0.16                                       # dark gap between planks
                elif e < 6:
                    v *= 0.62 + 0.095 * (e - 2)                     # worn plank edge
                dj = abs(y - joint)
                dj = min(dj, size - dj)
                if dj < 1.5:
                    v *= 0.22                                       # end joint
                elif dj < 3.0:
                    v *= 0.70
                v = max(0.0, min(1.0, v))
                img.setXel(x, y, v * 0.90, v * 0.92, v * 0.97)

        tex = Texture("weathered_ceiling_planks_tex")
        tex.load(img)
        return _finish_texture(tex)

    def _make_beam_texture(self, w=256, h=64):
        """Old weathered timber for the ceiling beams: grain and long drying cracks run
        along U (the beam's length). Tiles seamlessly."""
        rng = random.Random(909)
        grain = _fbm_field(w, h, 3, 16, 3, rng)
        patch = _fbm_field(w, h, 4, 2, 2, rng)
        crack_n = _fbm_field(w, h, 2, 6, 3, rng)
        img = PNMImage(w, h, 3)
        for y in range(h):
            grow, prow, crow = grain[y], patch[y], crack_n[y]
            for x in range(w):
                gr = grow[x]
                lines = 0.5 + 0.5 * math.sin(y * 1.3 + gr * 18.0)
                v = 0.36 + 0.20 * gr + 0.08 * lines + 0.12 * (prow[x] - 0.5)
                c = abs(crow[x] - 0.5)
                if c < 0.010:
                    v *= 0.28 + 65.0 * c
                v += rng.uniform(-0.03, 0.03)
                v = max(0.0, min(1.0, v))
                img.setXel(x, y, v * 0.92, v * 0.92, v * 0.96)
        tex = Texture("weathered_beam_tex")
        tex.load(img)
        return _finish_texture(tex)

    # ------------------------------------------------------------------ creepy extras
    def _make_wall_face_texture(self, size=256):
        """A wrinkled, grimacing face pushing out of the stone (RGBA). Built as a height map
        (angry brow, sunken eyes, big nose, frowning mouth, wrinkles) lit from above and ringed
        by a soft dark shadow so it melts into the wall around it."""
        rng = random.Random(1666)
        n = size
        wrinkle = _fbm_field(n, n, 8, 22, 2, rng)  # stretched sideways -> wrinkle lines
        mottle = _fbm_field(n, n, 6, 6, 2, rng)
        exp = math.exp

        def bump(u, v, cu, cv, su, sv):
            du, dv = (u - cu) / su, (v - cv) / sv
            return exp(-(du * du + dv * dv))

        hbase = [[0.0] * n for _ in range(n)]  # big shapes only, used for crease shadows
        hmap = [[0.0] * n for _ in range(n)]
        albedo = [[1.0] * n for _ in range(n)]
        face_a = [[0.0] * n for _ in range(n)]
        halo_a = [[0.0] * n for _ in range(n)]
        for y in range(n):
            v = 1.0 - 2.0 * y / (n - 1)
            for x in range(n):
                u = 2.0 * x / (n - 1) - 1.0
                au = abs(u)
                hu, hv = u / 0.60, (v + 0.02) / 0.86
                rr = math.sqrt(hu * hu + hv * hv)
                fa = _smoothstep(1.0, 0.80, rr)
                face_a[y][x] = fa
                halo_a[y][x] = _smoothstep(1.45, 0.90, rr)
                if rr >= 1.0:
                    continue
                h = 0.50 * math.sqrt(1.0 - rr * rr)
                # angry brow ridge slanting down toward the nose, with frown creases between
                if au < 0.46:
                    dv = (v - (0.19 + 0.26 * au)) / 0.07
                    h += 0.13 * exp(-dv * dv) * _smoothstep(0.46, 0.30, au)
                    h -= (0.022 * exp(-((au - 0.05) / 0.028) ** 2)
                          * _smoothstep(0.18, 0.26, v) * _smoothstep(0.50, 0.40, v))
                # deep, hollow eye sockets
                h -= 0.22 * bump(au, v, 0.22, 0.07, 0.115, 0.08)
                h += 0.045 * bump(au, v, 0.23, -0.04, 0.10, 0.035)  # baggy lower lids
                # big bulbous nose
                h += 0.11 * exp(-(u / 0.065) ** 2) * _smoothstep(0.24, 0.10, v) * _smoothstep(-0.30, -0.12, v)
                h += 0.20 * bump(u, v, 0.0, -0.17, 0.11, 0.09)
                h += 0.07 * bump(au, v, 0.11, -0.22, 0.06, 0.05)
                # cheeks and chin
                h += 0.07 * bump(au, v, 0.31, -0.13, 0.14, 0.12)
                h += 0.07 * bump(u, v, 0.0, -0.68, 0.17, 0.10)
                # deep folds from the nose down to the mouth corners
                if -0.50 < v < -0.14:
                    fu = 0.15 + (-0.20 - v) * 0.55
                    h -= (0.035 * exp(-((au - fu) / 0.040) ** 2)
                          * _smoothstep(-0.14, -0.22, v) * _smoothstep(-0.50, -0.42, v))
                # frowning mouth with lips
                mv = -0.43 - 0.38 * u * u
                mw = _smoothstep(0.32, 0.20, au)
                dm = (v - mv) / 0.032
                h -= 0.10 * exp(-dm * dm) * mw
                h += 0.04 * exp(-((v - mv - 0.055) / 0.030) ** 2) * mw
                h += 0.05 * exp(-((v - mv + 0.065) / 0.035) ** 2) * mw
                hbase[y][x] = h * fa
                # wavy forehead wrinkles + wrinkled skin
                h += (0.008 * math.sin(v * 46.0 + 2.0 * math.sin(u * 4.0) + 0.8 * math.sin(u * 11.0))
                      * _smoothstep(0.30, 0.42, v) * _smoothstep(0.80, 0.62, v))
                h += (wrinkle[y][x] - 0.5) * 0.045
                hmap[y][x] = h * fa
                # dark eyes, nostrils and mouth
                a = 1.0 - 0.88 * bump(au, v, 0.22, 0.065, 0.075, 0.05)
                a *= 1.0 - 0.70 * bump(au, v, 0.06, -0.26, 0.03, 0.022)
                a *= 1.0 - 0.85 * exp(-((v - mv) / 0.022) ** 2) * mw
                albedo[y][x] = a

        lx, ly, lz = -0.35, 0.70, 0.62  # light from the upper left, in front of the wall
        ln = math.sqrt(lx * lx + ly * ly + lz * lz)
        lx, ly, lz = lx / ln, ly / ln, lz / ln
        k = (n - 1) / 4.0
        img = PNMImage(n, n, 4)
        img.fill(0.0)
        img.alphaFill(0.0)
        for y in range(n):
            ym, yp = max(0, y - 1), min(n - 1, y + 1)
            for x in range(n):
                fa = face_a[y][x]
                alpha = fa + (1.0 - fa) * halo_a[y][x] * 0.80
                if alpha <= 0.002:
                    continue
                xm, xp = max(0, x - 1), min(n - 1, x + 1)
                nx = -(hmap[y][xp] - hmap[y][xm]) * k
                ny = -(hmap[ym][x] - hmap[yp][x]) * k
                lam = max(0.0, (nx * lx + ny * ly + lz) / math.sqrt(nx * nx + ny * ny + 1.0))
                hb = hbase[y]
                lap = hb[xm] + hb[xp] + hbase[ym][x] + hbase[yp][x] - 4.0 * hb[x]
                ao = 1.0 - max(0.0, min(0.55, lap * 240.0))  # big creases go dark
                shade = (0.14 + 0.95 * lam) * ao * albedo[y][x] * (0.85 + 0.30 * mottle[y][x])
                s = fa / alpha  # lit face over a black shadow halo
                img.setXelA(
                    x, y,
                    min(1.0, 0.44 * shade * s), min(1.0, 0.39 * shade * s), min(1.0, 0.36 * shade * s),
                    min(1.0, alpha),
                )

        tex = Texture("stone_wall_face_tex")
        tex.load(img)
        return _finish_texture(tex, wrap_u=Texture.WMClamp, wrap_v=Texture.WMClamp)

    def _make_ghost_texture(self, w=128, h=256):
        """Translucent hooded sheet-ghost (RGBA): pointed hood, long drapery with vertical
        folds, a brighter rim, and a ragged hem that dissolves into nothing."""
        rng = random.Random(666)
        streak = _fbm_field(w, h, 24, 2, 2, rng)
        img = PNMImage(w, h, 4)
        img.fill(1.0)
        img.alphaFill(0.0)
        cx = w * 0.5
        for y in range(h):
            yn = y / (h - 1)
            if yn < 0.03:
                continue
            if yn < 0.22:
                hw = w * 0.20 * ((yn - 0.03) / 0.19) ** 0.55
            else:
                hw = w * 0.20 + (yn - 0.22) * w * 0.30
            sway = w * 0.035 * math.sin(yn * 6.5)
            hood = 1.0 - _smoothstep(0.10, 0.32, yn)
            for x in range(w):
                edge = hw - abs(x - cx - sway)
                if edge <= -2.0:
                    continue
                s = streak[y][x]
                body = _smoothstep(-2.0, 4.0, edge)
                rim = 1.0 - _smoothstep(0.0, 9.0, edge)
                fold = 0.5 + 0.5 * math.sin((x - cx) * 0.30 + math.sin(yn * 9.0) * 2.4)
                fade = 1.0 - _smoothstep(0.42 + 0.20 * s, 1.0, yn)
                a = body * (0.16 + 0.22 * fold + 0.24 * s + 0.40 * hood + 0.22 * rim) * fade
                br = min(1.0, 0.60 + 0.22 * fold + 0.25 * rim + 0.25 * hood)
                img.setXelA(x, y, br * 0.88, br * 0.93, br, min(1.0, a))

        tex = Texture("hanging_ghost_tex")
        tex.load(img)
        return _finish_texture(tex, wrap_u=Texture.WMClamp, wrap_v=Texture.WMClamp)

    def _add_wall_face(self, name, pos, heading, size=1.45):
        """Mounts a face that seems to push out of the stone (normal faces into the room)."""
        cm = CardMaker(name)
        cm.setFrame(-0.5, 0.5, -0.5, 0.5)
        card = self._layer.attachNewNode(cm.generate())
        card.setPos(pos)
        card.setHpr(heading, 0, 0)
        card.setScale(size, 1.0, size * 1.08)
        card.setTexture(self.wall_face_tex)
        card.setTransparency(TransparencyAttrib.MAlpha)
        card.setTwoSided(True)
        return card

    def _build_hanging_ghosts(self):
        """Pale sheet-ghosts hanging under the ceiling beams, slowly swaying (no collision)."""
        self.ghosts.clear()
        spots = [(-14.6, 30.0, 0.0), (-12.9, 30.25, 1.7), (-19.6, -3.0, 3.1), (18.6, 11.0, 4.4)]
        top_z = 3.82  # just under the beams
        for i, (gx, gy, ph) in enumerate(spots):
            self._layer = self.basement_root if gy > 17.0 else self.root
            pivot = self._layer.attachNewNode(f"ghost_{i}")
            pivot.setPos(gx, gy, top_z)
            pivot.setBillboardAxis()
            cm = CardMaker(f"ghost_card_{i}")
            cm.setFrame(-0.5, 0.5, -1.0, 0.0)  # hangs down from its top edge
            card = pivot.attachNewNode(cm.generate())
            gh = 2.55 if i % 2 == 0 else 2.35
            card.setScale(gh * 0.5, 1.0, gh)
            card.setTexture(self.ghost_tex)
            card.setTransparency(TransparencyAttrib.MAlpha)
            card.setDepthWrite(False)
            card.setTwoSided(True)
            card.setLightOff()  # faint spectral glow even in the dark
            a = 0.55
            card.setColorScale(0.80, 0.86, 0.95, a)
            self.ghosts.append((pivot, card, ph, top_z, a))
        self._layer = self.root

    def _make_creepy_painting_texture(self, size=128):
        """Procedural scary portrait: pale face, hollow dark eyes, red tears/mouth, dark frame."""
        img = PNMImage(size, size, 3)
        cx, cy = size * 0.5, size * 0.52

        for y in range(size):
            for x in range(size):
                if x < 10 or x >= size - 10 or y < 10 or y >= size - 10:
                    img.setXel(x, y, 0.16, 0.05, 0.05)
                    continue

                r, g, b = 0.10, 0.06, 0.07

                dx = (x - cx) / 26.0
                dy = (y - cy) / 34.0
                wobble = 0.08 * math.sin(y * 0.25)
                face_dist = (dx + wobble) ** 2 + dy ** 2
                if face_dist <= 1.0:
                    shade = 0.82 - 0.25 * face_dist
                    r, g, b = 0.78 * shade, 0.72 * shade, 0.70 * shade

                for ex in (cx - 10.0, cx + 10.0):
                    if ((x - ex) / 5.2) ** 2 + ((y - (cy - 6.0)) / 4.2) ** 2 <= 1.0:
                        r, g, b = 0.04, 0.02, 0.02
                    if abs(x - ex) <= 1.5 and (cy - 2.0) <= y <= (cy + 22.0):
                        r, g, b = 0.65, 0.03, 0.04

                mouth_y = cy + 12.0 + 3.0 * ((x - cx) / 14.0) ** 2
                if abs(x - cx) <= 14.0 and abs(y - mouth_y) <= 2.4:
                    r, g, b = 0.58, 0.03, 0.04

                img.setXel(x, y, max(0.0, min(1.0, r)), max(0.0, min(1.0, g)), max(0.0, min(1.0, b)))

        tex = Texture("creepy_wall_art_tex")
        tex.load(img)
        tex.setWrapU(Texture.WMClamp)
        tex.setWrapV(Texture.WMClamp)
        return tex

    # The locks on the cellar gate to the back lawn (main.py sets this from its GATE_LOCKS):
    #   "fuse"    electric lock - the Power Fuse (downstairs) goes into the fuse box (downstairs wall)
    #   "key"     key lock - the Gate Key is in the safe (locker) upstairs; the code is written in
    #             blood on a random wall, upstairs or downstairs
    #   "padlock" chained padlock - three hits with the hammer
    # An empty tuple: the gate stands open. A lock that is not listed is simply not there.
    GATE_LOCKS = ("fuse", "key")
    TEX_SCALE = 1   # texture detail (main.py's TEXTURE_DETAIL sets it)
    # True: the cable car station on the cliff behind the lawn (a second way out, cablecar.py).
    # main.py sets this from its CABLE_CAR_ESCAPE setting.
    CABLE_CAR = True

    def reset(self):
        if hasattr(self, "root") and self.root:
            self.root.removeNode()
        self.root = self.base.render.attachNewNode("world_root")
        self._layer = self.root
        self.basement_root = self.root
        self.upper_root = self.root
        self.roof_root = self.root
        self.colliders.clear()
        self.upper_colliders.clear()
        self.roof_colliders.clear()
        for b in self.monster_blocks:
            b.clear()
        self.doors.clear()
        self.gate_collider = None
        self.gate_node = None
        self.pickups.clear()
        self.smoke_layers.clear()
        self.smoke_wisps.clear()
        self.ghosts.clear()
        self._smoke_time = 0.0
        self.safe_code = "".join(str(random.randint(0, 9)) for _ in range(3))
        self.safe_pos = None
        self._init_exit_state()

        self._build_layout()
        self._spawn_items()

    # ------------------------------------------------------------------ doors
    def _add_horror_door(
        self,
        name,
        cx,
        cy,
        width=2.8,
        height=3.65,
        thickness=0.16,
        orientation="h",
        start_open=False,
        wall_t=0.7,
        wall_h=4.2,
    ):
        """Builds a door that fits its wall opening exactly:
        frame jambs + trim, a filled header above the door (no gap up to the ceiling),
        a paneled leaf, hinges and knobs on both sides, and a collision box when closed.

        The door is built once in local 'horizontal' space and the whole assembly is
        rotated 90 degrees for vertical walls, so both orientations look identical."""
        door_root = self._layer.attachNewNode(f"{name}_root")
        door_root.setPos(cx, cy, 0.0)
        door_root.setH(0.0 if orientation == "h" else 90.0)

        granny = getattr(self, "GRANNY_LOOK", False)
        frame_col = (0.80, 0.70, 0.60, 1) if granny else (0.34, 0.16, 0.12, 1)   # worn brown frame
        trim_col = (0.90, 0.80, 0.68, 1) if granny else (0.46, 0.24, 0.16, 1)
        frame_tex = self.wood_brown_tex if granny else None
        metal_col = (0.10, 0.10, 0.11, 1)
        brass_col = (0.80, 0.62, 0.26, 1)

        depth = wall_t + 0.12
        jamb_w = 0.22

        # Jambs (inner face sits 3 cm inside the opening so it never z-fights the wall end)
        for sgn in (-1, 1):
            jamb = create_3d_box_node(f"{name}_jamb", door_root, color=frame_col)
            jamb.setPos(sgn * (width * 0.5 - 0.03 + jamb_w * 0.5), 0.0, height * 0.5)
            jamb.setScale(jamb_w, depth, height)
            if frame_tex is not None:
                jamb.setTexture(frame_tex)
                jamb.setTexScale(TextureStage.getDefault(), 0.4, 2.5)

        # Header: fills the wall above the door up to the ceiling (same stone as the walls)
        header_h = max(0.05, wall_h - height)
        header = create_3d_box_node(f"{name}_header", door_root, color=HL.PLASTER_TINT)
        header.setPos(0.0, 0.0, height + header_h * 0.5)
        header.setScale(width + 0.4, wall_t - 0.02, header_h)
        header.setTexture(self.plaster_tex)  # same dirty plaster as the walls (top part of it)
        header.setTexScale(TextureStage.getDefault(), (width + 0.4) / HL.PLASTER_TILE, header_h / HL.WALL_HEIGHT)
        header.setTexOffset(TextureStage.getDefault(), 0.0, height / HL.WALL_HEIGHT)

        # Lintel trim bar across the top of the frame
        lintel = create_3d_box_node(f"{name}_lintel", door_root, color=trim_col)
        lintel.setPos(0.0, 0.0, height + 0.07)
        lintel.setScale(width + 2.0 * jamb_w - 0.06, depth, 0.14)
        if frame_tex is not None:
            lintel.setTexture(frame_tex)
            lintel.setTexScale(TextureStage.getDefault(), 2.5, 0.4)

        # Hinged leaf
        leaf_w = width - 0.08
        leaf_h = height - 0.04
        hinge = door_root.attachNewNode(f"{name}_hinge")
        hinge.setPos(-(width * 0.5 - 0.04), 0.0, 0.02)

        leaf = create_3d_box_node(f"{name}_leaf", hinge,
                                  color=(1.0, 0.97, 0.94, 1) if granny else (0.60, 0.53, 0.48, 1))  # old, dirty paint
        leaf.setPos(leaf_w * 0.5, 0.0, leaf_h * 0.5)
        leaf.setScale(leaf_w, thickness, leaf_h)
        leaf.setTexture(self.door_tex)

        # Hinges (3) along the hinge edge
        for hz in (0.45, leaf_h * 0.5, leaf_h - 0.45):
            hg = create_3d_box_node(f"{name}_hinge_pin", hinge, color=metal_col)
            hg.setPos(0.03, 0.0, hz)
            hg.setScale(0.07, thickness + 0.05, 0.20)

        # Knob + plate on BOTH faces, near the free edge
        for face in (-1, 1):
            plate = create_3d_box_node(f"{name}_plate", hinge, color=metal_col)
            plate.setPos(leaf_w - 0.20, face * (thickness * 0.5 + 0.012), 1.05)
            plate.setScale(0.08, 0.025, 0.30)

            knob = create_3d_box_node(f"{name}_knob", hinge, color=brass_col)
            knob.setPos(leaf_w - 0.20, face * (thickness * 0.5 + 0.075), 1.05)
            knob.setScale(0.11, 0.10, 0.11)

        open_yaw = 85.0 if orientation == "h" else -85.0
        closed_yaw = 0.0
        hinge.setH(open_yaw if start_open else closed_yaw)

        half_t = wall_t * 0.5
        if orientation == "h":
            closed_box = (cx - width * 0.5, cx + width * 0.5, cy - half_t, cy + half_t)
        else:
            closed_box = (cx - half_t, cx + half_t, cy - width * 0.5, cy + width * 0.5)

        level_z = self.UPPER_Z if self._layer is self.upper_root and self.upper_root is not self.root else 0.0
        door_entry = {
            "name": name,
            "level": 1 if level_z > 0.0 else 0,
            "cols": self.colliders,             # the collider list of the door's level
            "locked": name in self.LOCKED_DOORS,
            "center": Vec3(cx, cy, level_z + height * 0.5),
            "root": door_root,
            "hinge": hinge,
            "is_open": start_open,
            "cur_yaw": open_yaw if start_open else closed_yaw,
            "target_yaw": open_yaw if start_open else closed_yaw,
            "closed_yaw": closed_yaw,
            "open_yaw": open_yaw,
            "closed_box": closed_box,
        }

        if not start_open:
            self.colliders.append(closed_box)

        self.doors.append(door_entry)
        return door_entry

    def _build_doors(self, doorways=None):
        """Places doors in exactly the openings that were cut into the walls."""
        if doorways is None:
            self.doors.clear()
            doorways = self.DOORWAYS
        for name, d in doorways.items():
            self._add_horror_door(
                name,
                d["cx"],
                d["cy"],
                width=d["width"],
                height=self.DOOR_H,
                orientation=d["orientation"],
                start_open=d["start_open"],
                wall_t=0.7,
                wall_h=self.WALL_H,
            )

    # ---- a door held shut for some seconds, never for good
    def jam_door(self, door, seconds, who="vecna"):
        d = self._find_door(door)
        if not d:
            return
        self.close_door(d)
        self.free_door(d)
        d["jam_t"], d["jam_by"] = float(seconds), who
        self.sound_events.append(("lock" if who == "ultron" else "heavy_fall", Vec3(d["center"]), 1.0, 1.0 if who == "ultron" else 1.5))
        if who != "vecna":
            return
        # black, wet tendrils across the wood
        root = d["root"].attachNewNode("door_jam")
        w, rng = d["closed_box"], random.Random()
        half = max(w[1] - w[0], w[3] - w[2]) * 0.5
        for side in (-1, 1):
            for _ in range(9):
                z0, z1 = rng.uniform(0.1, 3.4), rng.uniform(0.1, 3.4)
                pts = [Point3(-half + 2 * half * k / 5.0, side * (0.13 + rng.uniform(0, 0.05)),
                              z0 + (z1 - z0) * k / 5.0 + rng.uniform(-0.22, 0.22)) for k in range(6)]
                for a, b in zip(pts, pts[1:]):
                    _bar_between(root, a, b, rng.uniform(0.035, 0.085), rng.choice(((0.10, 0.02, 0.025, 1), (0.05, 0.015, 0.02, 1), (0.22, 0.05, 0.05, 1))), name="tendril")
        root.flattenStrong()
        d["jam_node"] = root

    def free_door(self, d):
        d["jam_t"] = 0.0
        node = d.pop("jam_node", None)
        if node is not None:
            node.removeNode()

    def _find_door(self, door_or_name):
        if isinstance(door_or_name, dict):
            return door_or_name
        for d in self.doors:
            if d["name"] == door_or_name:
                return d
        return None

    def open_door(self, door_or_name):
        """Opens a door by dict or name and removes its collision box."""
        d = self._find_door(door_or_name)
        if not d:
            return False
        if not d["is_open"]:
            self.sound_events.append(("servo", Vec3(d["center"]), 0.7, 1.0) if d.get("auto") else ("door_creak", Vec3(d["center"]), 0.8, random.uniform(0.92, 1.06)))
        if d.get("jam_t", 0.0) > 0.0:   # only a monster gets here (interact() stops you): it goes through
            self.free_door(d)
        d["is_open"] = True
        d["target_yaw"] = d.get("open_yaw", 85.0)
        box = d["closed_box"]
        cols = d.get("cols", self.colliders)
        if box in cols:
            cols.remove(box)
        return True

    def close_door(self, door_or_name):
        """Closes a door by dict or name and adds its collision box."""
        d = self._find_door(door_or_name)
        if not d:
            return False
        if d["is_open"]:
            self.sound_events.append(("servo", Vec3(d["center"]), 0.6, 1.1) if d.get("auto") else ("door_creak", Vec3(d["center"]), 0.6, random.uniform(1.15, 1.3)))
        d["is_open"] = False
        d["target_yaw"] = d.get("closed_yaw", 0.0)
        box = d["closed_box"]
        cols = d.get("cols", self.colliders)
        if box not in cols:
            cols.append(box)
        return True

    def toggle_door(self, door_or_name):
        """Toggles a door between open and closed."""
        d = self._find_door(door_or_name)
        if not d:
            return None
        if d["is_open"]:
            self.close_door(d)
            return f"Closed {d['name'].replace('_', ' ')}"
        else:
            self.open_door(d)
            return f"Opened {d['name'].replace('_', ' ')}"

    def _nearest_door(self, player_pos, max_dist=3.2):
        flat_p = Vec3(player_pos.x, player_pos.y, 0.0)
        nearest = None
        best_dist = max_dist
        level = self.level_of(player_pos)
        for d in self.doors:
            if d.get("level", 0) != level or (d.get("auto") and d.get("jam_t", 0.0) <= 0.0):
                continue        # (automatic doors open by themselves)
            flat_c = Vec3(d["center"].x, d["center"].y, 0.0)
            dist = (flat_c - flat_p).length()
            if dist < best_dist:
                best_dist = dist
                nearest = d
        return nearest

    def interact_door(self, player_pos, max_dist=3.2):
        """Finds the nearest door within max_dist of player_pos and toggles it."""
        nearest = self._nearest_door(player_pos, max_dist)
        if nearest is not None:
            return self.toggle_door(nearest)
        return None

    def try_toggle_door(self, player_pos):
        """Backward-compatible wrapper for nearby door toggle."""
        return self.interact_door(player_pos)

    def get_door_prompt(self, player_pos, max_dist=3.2):
        d = self._nearest_door(player_pos, max_dist)
        if d is None:
            return ""
        action = "Close" if d["is_open"] else "Open"
        return f"Press [E] to {action} {d['name'].replace('_', ' ')}"

    def update_doors(self, dt):
        """Smoothly swings doors toward their target angle (also runs the item twinkles)."""
        self._update_glints(dt)
        for d in self.doors:
            diff = d["target_yaw"] - d["cur_yaw"]
            if abs(diff) > 0.2:
                d["cur_yaw"] += diff * min(1.0, dt * 8.0)
                d["hinge"].setH(d["cur_yaw"])
            elif d["cur_yaw"] != d["target_yaw"]:
                d["cur_yaw"] = d["target_yaw"]
                d["hinge"].setH(d["cur_yaw"])
        # Gate, locks, safe door and sparks are animated here too, so the main file
        # needs no extra per-frame call (the cable car station and the aurora as well).
        self._update_exit_systems(dt)
        LK.update(self, dt)      # the Server Room, the lockdown, the paintings
        TF.update(self, dt)      # Ultron's first floor: lights, eyes, automatic doors
        for d in self.doors:     # doors held shut for a moment (Vecna / Ultron)
            if d.get("jam_t", 0.0) > 0.0:
                d["jam_t"] -= dt
                if d["jam_t"] <= 0.0:
                    self.free_door(d)
        if self.CABLE_CAR:
            CC.update(self, dt)

    # ------------------------------------------------------------------ walls & props
    def _add_wall_blood_splats(self, cx, cy, w_x, w_y, wall_h, horizontal):
        """Adds 3D dark, dried blood smears/drips on walls."""
        blood_col = (0.32, 0.03, 0.03, 1)
        if horizontal:
            offsets = [-w_x * 0.22, w_x * 0.08, w_x * 0.30]
            for ox in offsets:
                drip_h = random.uniform(0.85, 1.85)
                drip = create_3d_box_node("wall_blood_drip", self._layer, color=blood_col)
                drip.setPos(cx + ox, cy - w_y * 0.5 - 0.03, wall_h - 0.9 - drip_h * 0.4)
                drip.setScale(0.24, 0.05, drip_h)
        else:
            offsets = [-w_y * 0.20, w_y * 0.14]
            for oy in offsets:
                drip_h = random.uniform(0.85, 1.75)
                drip = create_3d_box_node("wall_blood_drip", self._layer, color=blood_col)
                drip.setPos(cx + w_x * 0.5 + 0.03, cy + oy, wall_h - 0.9 - drip_h * 0.4)
                drip.setScale(0.05, 0.24, drip_h)

    def _add_wall_skeleton(self, name, pos, hpr=(0, 0, 0), scale=1.0):
        """Builds a 3D bone skeleton (skull, spine, ribs, pelvis, arms/legs) mounted on a wall."""
        skel = self._layer.attachNewNode(name)
        skel.setPos(pos)
        skel.setHpr(hpr)
        skel.setScale(scale)

        bone_col = (0.86, 0.82, 0.74, 1)
        dark_col = (0.12, 0.04, 0.04, 1)

        skull = create_3d_box_node("skel_skull", skel, color=bone_col)
        skull.setPos(0, 0.06, 0.82)
        skull.setScale(0.24, 0.16, 0.24)

        for ex in (-0.055, 0.055):
            eye = create_3d_box_node("skel_eye", skel, color=dark_col)
            eye.setPos(ex, 0.135, 0.84)
            eye.setScale(0.05, 0.04, 0.05)

        spine = create_3d_box_node("skel_spine", skel, color=bone_col)
        spine.setPos(0, 0.04, 0.34)
        spine.setScale(0.08, 0.08, 0.76)

        for rz in (0.62, 0.50, 0.38, 0.26):
            ribs = create_3d_box_node("skel_ribs", skel, color=bone_col)
            ribs.setPos(0, 0.06, rz)
            ribs.setScale(0.42, 0.12, 0.06)

        pelvis = create_3d_box_node("skel_pelvis", skel, color=bone_col)
        pelvis.setPos(0, 0.05, -0.05)
        pelvis.setScale(0.32, 0.12, 0.12)

        for side, sx in (("l", -0.26), ("r", 0.26)):
            u_arm = create_3d_box_node(f"{side}_u_arm", skel, color=bone_col)
            u_arm.setPos(sx, 0.05, 0.45)
            u_arm.setHpr(0, 0, -18 if side == "l" else 18)
            u_arm.setScale(0.07, 0.07, 0.34)

            l_leg = create_3d_box_node(f"{side}_leg", skel, color=bone_col)
            l_leg.setPos(sx * 0.55, 0.05, -0.36)
            l_leg.setScale(0.08, 0.08, 0.52)

        return skel

    def _add_wall_painting(self, name, pos, hpr=(0, 0, 0), sx=1.35, sz=1.65):
        """Mounts a scary framed portrait on a wall."""
        frame = create_3d_box_node(f"{name}_frame", self._layer, color=(0.22, 0.06, 0.06, 1))
        frame.setPos(pos)
        frame.setHpr(hpr)
        frame.setScale(sx + 0.12, 0.08, sz + 0.12)

        cm = CardMaker(f"{name}_card")
        cm.setFrame(-0.5, 0.5, -0.5, 0.5)
        art = self._layer.attachNewNode(cm.generate())
        art.setPos(pos)
        art.setHpr(hpr)
        art.setScale(sx, 1, sz)
        art.setTexture(self.creepy_art_tex)
        art.setTwoSided(True)

        yaw_rad = math.radians(hpr[0])
        art.setX(pos.x + math.sin(yaw_rad) * 0.05)
        art.setY(pos.y - math.cos(yaw_rad) * 0.05)
        return art

    def _build_horror_wall_props(self):
        """Places 3D skeletons, creepy wall images and faces pushing out of the stone."""
        self._add_wall_skeleton("skel_entrance", Vec3(-3.2, -18.55, 1.45), hpr=(0, 0, 0), scale=1.15)
        self._add_wall_skeleton("skel_living", Vec3(6.6, 8.0, 1.45), hpr=(90, 0, 0), scale=1.20)
        self._add_wall_skeleton("skel_kitchen", Vec3(-22.55, 8.0, 1.45), hpr=(-90, 0, 0), scale=1.15)

        self._add_wall_painting("art_entrance", Vec3(3.6, -18.55, 2.05), hpr=(0, 0, 0), sx=1.4, sz=1.7)
        self._add_wall_painting("art_living", Vec3(-6.55, 8.0, 2.05), hpr=(-90, 0, 0), sx=1.5, sz=1.8)
        self._add_wall_painting("art_bedroom", Vec3(22.55, 8.0, 2.05), hpr=(90, 0, 0), sx=1.4, sz=1.7)

        # Faces emerging from the stone walls (heading makes them face into the room)
        self._add_wall_face("face_store", Vec3(-22.56, -7.0, 2.0), 90)
        self._add_wall_face("face_kitchen", Vec3(-13.8, 16.61, 2.1), 0)
        self._add_wall_face("face_bedroom", Vec3(16.3, 16.61, 2.1), 0)
        self._add_wall_face("face_hall", Vec3(-6.61, -4.6, 2.0), 90)

        # cellar (basement level)
        self._layer = self.basement_root
        self._add_wall_skeleton("skel_basement", Vec3(-5.0, 32.55, 1.50), hpr=(0, 0, 0), scale=1.25)
        self._add_wall_painting("art_basement", Vec3(5.2, 32.55, 2.10), hpr=(0, 0, 0), sx=1.5, sz=1.8)
        self._add_wall_face("face_basement", Vec3(-22.56, 25.0, 2.0), 90)
        self._layer = self.root

    def _add_wall_details(self, cx, cy, w_x, w_y, wall_h, horizontal):
        """Cellar: conduit pipe, tube light and a switch. House: only an old switch on its wire."""
        if self._layer is not self.basement_root:
            if horizontal:
                sw_x = cx - w_x * 0.28
                for face in (-1, 1):
                    yy = cy + face * (w_y * 0.5 + 0.04)
                    wire = create_3d_box_node("wall_wire", self._layer, color=(0.10, 0.09, 0.08, 1))
                    wire.setPos(sw_x, yy, 2.45)
                    wire.setScale(0.03, 0.03, 2.3)
                    sw = create_3d_box_node("wall_switch", self._layer, color=(0.62, 0.58, 0.50, 1))
                    sw.setPos(sw_x, cy + face * (w_y * 0.5 + 0.05), 1.3)
                    sw.setScale(0.14, 0.06, 0.18)
            return
        if horizontal:
            pipe = create_3d_box_node("wall_pipe", self._layer, color=(0.24, 0.27, 0.28, 1))
            pipe.setPos(cx, cy - w_y * 0.5 - 0.05, wall_h - 0.55)
            pipe.setScale(w_x * 0.96, 0.08, 0.08)

            tube = create_3d_box_node("wall_tube_light", self._layer, color=(0.82, 0.94, 0.98, 1))
            tube.setPos(cx + w_x * 0.12, cy - w_y * 0.5 - 0.08, wall_h - 0.72)
            tube.setScale(min(3.6, w_x * 0.38), 0.12, 0.14)

            sw_x = cx - w_x * 0.28
            wire = create_3d_box_node("wall_wire", self._layer, color=(0.35, 0.38, 0.38, 1))
            wire.setPos(sw_x, cy - w_y * 0.5 - 0.04, 1.85)
            wire.setScale(0.04, 0.05, 1.55)

            sw = create_3d_box_node("wall_switch", self._layer, color=(0.65, 0.68, 0.68, 1))
            sw.setPos(sw_x, cy - w_y * 0.5 - 0.07, 1.15)
            sw.setScale(0.18, 0.10, 0.22)
        else:
            pipe = create_3d_box_node("wall_pipe", self._layer, color=(0.24, 0.27, 0.28, 1))
            pipe.setPos(cx + w_x * 0.5 + 0.05, cy, wall_h - 0.55)
            pipe.setScale(0.08, w_y * 0.96, 0.08)

            tube = create_3d_box_node("wall_tube_light", self._layer, color=(0.82, 0.94, 0.98, 1))
            tube.setPos(cx + w_x * 0.5 + 0.08, cy + w_y * 0.10, wall_h - 0.72)
            tube.setScale(0.12, min(3.6, w_y * 0.35), 0.14)

    def _add_wall_collider(
        self,
        cx,
        cy,
        sx,
        sy,
        thickness=0.65,
        hpr=(0, 0, 0),
        scale=(1, 1, 1),
        color=STONE_TINT,
        trim=True,
        collide=True,
    ):
        wall_h = scale[1] if len(scale) > 1 else 4.2
        horizontal = abs(hpr[2]) < 45 or abs(hpr[2] - 180) < 45

        if horizontal:
            w_x, w_y = sx, thickness
        else:
            w_x, w_y = thickness, sy

        # walls are made of small squares so the torch makes a real pool of light on them
        in_house = self._layer is not self.basement_root
        if in_house:  # dirty plaster with blood speckle
            wall = HL.wall_box(self._layer, "wall_3d", cx, cy, 0.0, w_x, w_y, wall_h, HL.PLASTER_TINT,
                               self.plaster_tex, "plaster")
        else:         # the cellar stays rough stone
            wall = HL.wall_box(self._layer, "wall_3d", cx, cy, 0.0, w_x, w_y, wall_h, color, self.wall_tex, "stone")

        # skirting board (house) / dark stone plinth (cellar) along the bottom of the wall
        if trim:
            plinth = create_3d_box_node(
                "wall_trim",
                self._layer,
                color=HL.SKIRTING if in_house else (0.16, 0.15, 0.15, 1),
            )
            if in_house:
                plinth.setPos(cx, cy, 0.09)
                plinth.setScale(w_x + 0.05, w_y + 0.05, 0.18)
                plinth.setTexture(getattr(self, "wood_brown_tex", self.roof_tex))
            else:
                plinth.setPos(cx, cy, 0.15)
                plinth.setScale(w_x + 0.08, w_y + 0.08, 0.30)

        HL.wall_decals(self, cx, cy, w_x, w_y, wall_h, horizontal)  # blood on the walls

        if max(w_x, w_y) >= 8.0:
            self._add_wall_details(cx, cy, w_x, w_y, wall_h, horizontal)

        box = (cx - sx * 0.5, cx + sx * 0.5, cy - sy * 0.5, cy + sy * 0.5)
        if collide:
            self.colliders.append(box)
        return wall, box

    # Wall helpers that cut exact doorway openings ---------------------------
    def _add_h_wall(self, x1, x2, y, thickness=0.7, color=STONE_TINT, trim=True):
        length = x2 - x1
        return self._add_wall_collider(
            (x1 + x2) * 0.5, y, length, thickness,
            thickness=thickness, hpr=(0, 0, 0), scale=(length, self.WALL_H, 1), color=color, trim=trim,
        )

    def _add_v_wall(self, x, y1, y2, thickness=0.7, color=STONE_TINT_DARK):
        length = y2 - y1
        return self._add_wall_collider(
            x, (y1 + y2) * 0.5, thickness, length,
            thickness=thickness, hpr=(90, 0, 90), scale=(length, self.WALL_H, 1), color=color,
        )

    def _add_h_wall_with_gaps(self, y, x_min, x_max, gaps, thickness=0.7, color=STONE_TINT, trim=True):
        """Horizontal wall along x at height y, with doorway gaps [(center_x, width), ...]."""
        cursor = x_min
        for gc, gw in sorted(gaps):
            left, right = gc - gw * 0.5, gc + gw * 0.5
            if left - cursor > 0.05:
                self._add_h_wall(cursor, left, y, thickness, color, trim)
            cursor = right
        if x_max - cursor > 0.05:
            self._add_h_wall(cursor, x_max, y, thickness, color, trim)

    def _add_v_wall_with_gaps(self, x, y_min, y_max, gaps, thickness=0.7, color=STONE_TINT_DARK):
        """Vertical wall along y at position x, with doorway gaps [(center_y, width), ...]."""
        cursor = y_min
        for gc, gw in sorted(gaps):
            low, high = gc - gw * 0.5, gc + gw * 0.5
            if low - cursor > 0.05:
                self._add_v_wall(x, cursor, low, thickness, color)
            cursor = high
        if y_max - cursor > 0.05:
            self._add_v_wall(x, cursor, y_max, thickness, color)

    def _add_3d_pillar(self, cx, cy, width=0.95, depth=0.95, height=4.2, color=STONE_TINT):
        in_house = self._layer is not self.basement_root
        if in_house:
            pillar = HL.wall_box(self._layer, "pillar", cx, cy, 0.0, width, depth, height, HL.PLASTER_TINT,
                                 self.plaster_tex, "plaster")
        else:
            pillar = HL.wall_box(self._layer, "pillar", cx, cy, 0.0, width, depth, height, color, self.wall_tex, "stone")

        cap = create_3d_box_node(
            "pillar_base",
            self._layer,
            color=HL.SKIRTING if in_house else (0.18, 0.17, 0.17, 1),
        )
        cap.setScale(width + 0.18, depth + 0.18, 0.30)
        cap.setPos(cx, cy, 0.15)

        box = (cx - width * 0.5, cx + width * 0.5, cy - depth * 0.5, cy + depth * 0.5)
        self.colliders.append(box)
        return pillar

    def _add_ceiling_beam(self, cx, cy, sx, sy, sz=0.28, ceiling_z=4.2, color=(0.40, 0.38, 0.38, 1), hpr=(0, 0, 0)):
        """Timber beam whose length runs along its local X (rotate with hpr for other directions)."""
        beam = create_3d_box_node("ceiling_beam", self._layer, color=color)
        beam.setPos(cx, cy, ceiling_z - sz * 0.5)
        beam.setHpr(hpr)
        beam.setScale(sx, sy, sz)
        beam.setTexture(self.beam_tex)
        beam.setTexScale(TextureStage.getDefault(), max(1.5, sx * 0.25), 1.0)
        return beam

    def _build_roof_details(self):
        """Old plank ceilings with heavy weathered beams, diagonal trusses and light panels.
        The house ceiling is at 4.2; the cellar has its own lower ceiling (basement level)."""
        ceil_c = (0.46, 0.46, 0.49, 1)
        beam_c, beam_y_c, truss_c = (0.40, 0.38, 0.38, 1), (0.36, 0.34, 0.34, 1), (0.42, 0.40, 0.40, 1)

        def trusses(ty, z):
            self._add_ceiling_beam(-5.5, ty, 9.5, 0.24, sz=0.20, ceiling_z=z - 0.12, color=truss_c, hpr=(0, 0, 22))
            self._add_ceiling_beam(5.5, ty, 9.5, 0.24, sz=0.20, ceiling_z=z - 0.12, color=truss_c, hpr=(0, 0, -22))

        def panel(lx, ly, z):
            HL.hanging_bulb(self, lx, ly, z)  # a bare bulb on a cord

        # house (also covers the top of the cellar stairwell), with a hole above the grand staircase
        for x0, x1, y0, y1 in UF.around_stair_hole(self, -23.0, 23.0, -19.0, 21.0):
            self._make_floor_or_ceiling(((x0 + x1) * 0.5, (y0 + y1) * 0.5, 4.2), (0, 90, 0), (x1 - x0, y1 - y0, 1),
                                        (0.85, 0.85, 0.85, 1), is_floor=False)
        for by in (-15.0, -3.0, 4.0, 11.0, 18.0):
            self._add_ceiling_beam(0.0, by, 45.2, 0.44, sz=0.30, ceiling_z=4.2, color=beam_c)
        hx0, hx1 = self.UP_X0 - 0.05, self.UP_X1 + 0.05  # y=-9 crosses the stair hole: two pieces
        self._add_ceiling_beam((-22.6 + hx0) * 0.5, -9.0, hx0 + 22.6, 0.44, sz=0.30, ceiling_z=4.2, color=beam_c)
        self._add_ceiling_beam((hx1 + 22.6) * 0.5, -9.0, 22.6 - hx1, 0.44, sz=0.30, ceiling_z=4.2, color=beam_c)
        # beams along Y are built along X and turned 90 degrees, so the wood grain follows them
        for bx in (-14.0, -7.0, 0.0, 7.0, 14.0):
            self._add_ceiling_beam(bx, 1.2, 39.6, 0.36, sz=0.26, ceiling_z=4.2, color=beam_y_c, hpr=(90, 0, 0))
        # (no diagonal trusses in the house any more: they stuck up through the first floor's floor)
        for lx, ly in ((0.0, -8.0), (0.0, 9.0), (-14.0, 8.0), (14.0, 8.0)):
            panel(lx, ly, 4.2)

        # cellar ceiling (basement level: local 4.2 = world 0.8), open above the stairwell
        self._layer = self.basement_root
        y1 = self.STAIR_Y1
        self._make_floor_or_ceiling((0, (y1 + 33) * 0.5, 4.2), (0, 90, 0), (46, 33 - y1, 1), ceil_c, is_floor=False)
        for sgn in (-1, 1):
            self._make_floor_or_ceiling((sgn * 12.3, (17 + y1) * 0.5, 4.2), (0, 90, 0), (21.4, y1 - 17, 1), ceil_c, is_floor=False)
        for by in (24.0, 30.0):
            self._add_ceiling_beam(0.0, by, 45.2, 0.44, sz=0.30, ceiling_z=4.2, color=beam_c)
        for bx in (-14.0, -7.0, 0.0, 7.0, 14.0):
            self._add_ceiling_beam(bx, (y1 + 32.6) * 0.5, 32.6 - y1, 0.36, sz=0.26, ceiling_z=4.2, color=beam_y_c, hpr=(90, 0, 0))
        trusses(26.0, 4.2)
        panel(0.0, 24.0, 4.2)
        self._layer = self.root

    def _make_floor_or_ceiling(self, pos, hpr, scale, color, is_floor=True, tex=None, tex_k=None):
        """Floor / ceiling slab. The card is made in the XZ plane and pitched flat, so its
        depth is the local Z scale (scaling local Y would leave a 1-unit-deep strip)."""
        # made of small squares so the torch lights the floor (hpr is not needed: always flat)
        in_house = self._layer is not self.basement_root
        if tex is not None:
            k = tex_k or 0.28
        elif is_floor:
            tex, k = (self.house_floor_tex, 0.30) if in_house else (self.floor_tex, 0.24)
        else:
            tex, k = (self.house_ceiling_tex, 0.30) if in_house else (self.roof_tex, 0.30)
        return HL.flat_grid(self._layer, "slab", pos[0], pos[1], pos[2], scale[0], scale[1], is_floor,
                            tuple(color), tex, k)

    def _make_3d_prop(self, name, pos, scale, color, textured=True, tex=None):
        node = create_3d_box_node(name, self._layer, color=color)
        node.setPos(pos)
        node.setScale(scale)
        if textured:
            node.setTexture(tex if tex is not None else self.wall_tex)
            node.setTexScale(TextureStage.getDefault(), 1.2, 1.2)
        return node

    def _gaps(self, orientation, wall_pos, doorways=None):
        """Collect doorway openings that belong to one wall line, as (center, width)."""
        out = []
        for d in (doorways or self.DOORWAYS).values():
            if d["orientation"] != orientation:
                continue
            if orientation == "h" and abs(d["cy"] - wall_pos) < 1e-6:
                out.append((d["cx"], d["width"]))
            elif orientation == "v" and abs(d["cx"] - wall_pos) < 1e-6:
                out.append((d["cy"], d["width"]))
        return out

    def _build_layout(self):
        self._progress("Building the haveli...")
        self.wall_hung = []     # pictures, clocks, shelves on the walls: (x, y, level), furnish.py
        self._build_z = 0.0
        self.colliders.clear()
        self.upper_colliders.clear()
        self.roof_colliders.clear()
        for b in self.monster_blocks:
            b.clear()
        # Cellar level: everything built on it sits BASEMENT_Z lower, with the same x/y/z as before.
        self.basement_root = self.root.attachNewNode("basement_level")
        self.basement_root.setZ(self.BASEMENT_Z)
        # First floor: everything built on it sits UPPER_Z higher (local z 0 = its floor).
        self.upper_root = self.root.attachNewNode("first_floor")
        self.upper_root.setZ(self.UPPER_Z)
        # Roof: local z 0 = the roof floor.
        self.roof_root = self.root.attachNewNode("roof")
        self.roof_root.setZ(self.ROOF_Z)
        B = self.basement_root
        self._layer = self.root

        # Floors (wood in the house, stone in the cellar), low smoke and the ceilings
        self._make_floor_or_ceiling((0, -1, 0), (0, -90, 0), (46, 36, 1), (0.92, 0.92, 0.92, 1), is_floor=True)
        self._layer = B
        self._make_floor_or_ceiling((0, 25, 0), (0, -90, 0), (46, 16, 1), (0.42, 0.42, 0.44, 1),
                                    is_floor=True, tex=self.wall_tex, tex_k=0.3)
        self._layer = self.root
        self._build_floor_smoke_layers()
        self._build_roof_details()

        # Outer walls of the house
        self._add_wall_collider(0, -19, 46, 0.8, thickness=0.8, hpr=(180, 0, 0), scale=(46, 4.2, 1), color=self.STONE_TINT)
        self._add_wall_collider(-23, -1, 0.8, 36, thickness=0.8, hpr=(90, 0, 90), scale=(36, 4.2, 1), color=self.STONE_TINT_DARK)
        self._add_wall_collider(23, -1, 0.8, 36, thickness=0.8, hpr=(-90, 0, 90), scale=(36, 4.2, 1), color=self.STONE_TINT_DARK)

        # Divider walls. Each one is CUT at exactly the width of its door(s).
        # y = -1  : Entrance Hall <-> Living Room
        self._add_h_wall_with_gaps(-1.0, -23.0, 23.0, self._gaps("h", -1.0), thickness=0.7, color=self.STONE_TINT)
        # x = -7  : Store Room | Entrance Hall  and  Kitchen | Living Room
        self._add_v_wall_with_gaps(-7.0, -19.0, 17.0, self._gaps("v", -7.0), thickness=0.7, color=self.STONE_TINT_DARK)
        # x = +7  : Living Room | Bedroom/Bath
        self._add_v_wall_with_gaps(7.0, -19.0, 17.0, self._gaps("v", 7.0), thickness=0.7, color=self.STONE_TINT_DARK)
        # y = 17  : Living Room wall; its doorway opens onto the stairs down to the cellar
        self._add_h_wall_with_gaps(17.0, -23.0, 23.0, self._gaps("h", 17.0), thickness=0.7, color=self.STONE_TINT, trim=False)

        # Doors sit exactly inside those openings
        self._build_doors()

        # Cellar walls (basement level)
        self._layer = B
        self._add_wall_collider(-12.6, 33, 20.8, 0.8, thickness=0.8, hpr=(0, 0, 0), scale=(20.8, 4.2, 1), color=self.STONE_TINT)
        self._add_wall_collider(12.6, 33, 20.8, 0.8, thickness=0.8, hpr=(0, 0, 0), scale=(20.8, 4.2, 1), color=self.STONE_TINT)
        self._add_wall_collider(-23, 25, 0.8, 16, thickness=0.8, hpr=(90, 0, 90), scale=(16, 4.2, 1), color=self.STONE_TINT_DARK)
        self._add_wall_collider(23, 25, 0.8, 16, thickness=0.8, hpr=(-90, 0, 90), scale=(16, 4.2, 1), color=self.STONE_TINT_DARK)
        # cellar side of the Living Room wall (below the house floor, so no collider)
        self._add_wall_collider(0, 17, 46, 0.7, thickness=0.7, hpr=(0, 0, 0), scale=(46, -self.BASEMENT_Z, 1),
                                color=self.STONE_TINT, collide=False)
        self._layer = self.root
        self._build_cellar_stairs()

        # 3D Structural Pillars across rooms for depth & cover
        # (the hall's east pillar at (3.5, -6) is gone: the grand staircase stands there now)
        for px, py in ((-3.5, -6.0), (-3.5, 8.0), (3.5, 8.0), (-14.0, 5.0), (-14.0, 12.0),
                       (14.0, 5.0), (14.0, 12.0), (-14.0, -13.0)):
            self._add_3d_pillar(px, py, width=0.95, depth=0.95, height=4.2, color=self.STONE_TINT)
        self._layer = B
        for px, py in ((-4.5, 24.0), (4.5, 24.0)):
            self._add_3d_pillar(px, py, width=0.95, depth=0.95, height=4.2, color=self.STONE_TINT)
        self._layer = self.root

        self._build_horror_wall_props()
        self._build_hanging_ghosts()
        self._build_hiding_spots()

        # Atmospheric non-blocking props across rooms (table & crates use the old wood texture)
        self._make_3d_prop("kitchen_counter", Vec3(-17.5, 8.5, 0.48), (1.3, 3.6, 0.96), (0.62, 0.60, 0.56, 1),
                           tex=self.paint_tex)
        # the creepy-house look: bloody windows, a furnished Living Room, blood on the floors
        HL.build_windows(self)
        HL.build_living_room(self)
        HL.floor_decals(self)
        self._make_3d_prop("store_crate_1", Vec3(-17.5, -14.0, 0.55), (1.1, 1.1, 1.1), (0.32, 0.26, 0.20, 1), tex=self.roof_tex)
        self._make_3d_prop("store_crate_2", Vec3(-16.2, -14.8, 0.38), (0.76, 0.76, 0.76), (0.28, 0.23, 0.18, 1), tex=self.roof_tex)

        # Cellar: post, the exit gate with its 3 locks, and the night forest up the steps outside
        self._layer = B
        self._make_3d_prop("basement_post", Vec3(0.0, 27.5, 2.1), (0.65, 0.65, 4.2), (0.35, 0.16, 0.16, 1))
        self._build_exit_gate()
        self._build_outside()
        self._layer = self.root

        # The grand staircase in the Entrance Hall and the whole first floor (upper_floor.py)
        self._progress("Building the first floor...")
        UF.build_staircase(self)
        with self.upper_level():
            UF.build_first_floor(self)
            RT.build_roof_stairs(self)
        with self.upper_level(level=2):
            self._progress("The roof and the helicopter...")
            RT.build_roof(self)
        self._progress("The back lawn...")
        LW.build_lawn(self)
        if self.CABLE_CAR:
            self._progress("The cliff and the valley...")
            CC.build(self)   # the station on the cliff, the valley, the far mountain
        # the monsters never go through the cellar gateway (the lawn and the roof are safe)
        self.monster_blocks[0].append((-2.5, 2.5, self.GATE_Y + 0.25, self.GATE_Y + 0.8))
        LK.build(self)           # the Server Room, the lockdown panel, the two shutters
        # the Granny look: tiles, blood, cobwebs and furniture in every room (furnish.py)
        self._progress("Furnishing the rooms...")
        FN.dress_ground(self)

    def _build_cellar_stairs(self):
        """Stone stairs from the Living Room doorway down into the cellar, inside a walled stairwell."""
        z0, y0, y1, half = self.BASEMENT_Z, self.STAIR_Y0, self.STAIR_Y1, self.STAIR_HALF
        n = self.STAIR_STEPS
        rise, depth = -z0 / n, (y1 - y0) / n
        for k in range(n - 1):
            top = -(k + 1) * rise
            h = top - z0
            self._stone_box("stair_step", Vec3(0.0, y0 + (k + 0.5) * depth, z0 + h * 0.5),
                            (2 * half, depth, h), (0.50, 0.49, 0.48, 1))
            edge = create_3d_box_node("stair_edge", self.root, color=(0.60, 0.58, 0.54, 1))
            edge.setPos(0.0, y0 + k * depth + 0.03, top - 0.02)
            edge.setScale(2 * half, 0.06, 0.04)
        # stairwell walls from the cellar floor up to the house ceiling
        h = 4.2 - z0
        for sgn in (-1, 1):
            x = sgn * (half + 0.15)
            self._stone_box("stairwell_wall", Vec3(x, (y0 + y1) * 0.5, z0 + h * 0.5), (0.3, y1 - y0, h), self.STONE_TINT_DARK)
            self.colliders.append((x - 0.15, x + 0.15, y0, y1))
        # wall over the foot of the stairs: between the high stairwell and the low cellar ceiling
        low = z0 + 4.2
        self._stone_box("stairwell_header", Vec3(0.0, y1 + 0.15, low + (4.2 - low) * 0.5),
                        (2 * half + 0.6, 0.3, 4.2 - low), self.STONE_TINT)
        # old wooden handrail along the left wall
        _bar_between(self.root, Point3(-half + 0.07, y0 + 0.1, 0.95), Point3(-half + 0.07, y1, z0 + 0.95),
                     0.06, (0.30, 0.21, 0.14, 1), name="stair_handrail")

    def level_of(self, pos):
        """0 = ground floor / cellar / lawn, 1 = first floor, 2 = roof. Works with feet or eyes."""
        if pos.z > self.ROOF_SPLIT:
            return 2
        return 1 if pos.z > self.LEVEL_SPLIT else 0

    def level_z(self, level):
        return (0.0, self.UPPER_Z, self.ROOF_Z)[level]

    def in_safe_zone(self, pos):
        """No monster can see, hear or reach you here: on the roof, or out beyond the cellar gate."""
        level = self.level_of(pos)
        return level == 2 or (level == 0 and pos.y > self.GATE_Y + 0.35)

    def in_upper_floor(self, x, y):
        return -23.0 <= x <= 23.0 and -19.0 <= y <= 17.0

    def on_grand_stairs(self, x, y):
        return self.UP_X0 <= x <= self.UP_X1 and self.UP_Y_TOP <= y <= self.UP_Y_BOTTOM

    def upper_level(self, on_layer=True, level=1):
        """with world.upper_level(): ...  builds on the first floor (its own colliders, and
        floor_height() gives the first floor). on_layer=False keeps the world root as the layer,
        for builders that put their root at the world z from floor_height() (safe, code)."""
        return _UpperBuild(self, on_layer, level)

    def floor_height(self, x, y, z=None):
        """Floor z under (x, y) for someone whose feet are at about z (None: the level being built):
        0 in the house, UPPER_Z on the first floor, sloping on the grand staircase and on the cellar
        stairs, BASEMENT_Z in the cellar (and on the landing outside the exit gate)."""
        if z is None:
            z = self._build_z
        if z > self.UPPER_Z - 0.6 and RT.on_roof_stairs(x, y):
            return RT.roof_stairs_height(self, y)
        if z < self.UPPER_Z + 1.0 and self.on_grand_stairs(x, y):
            return self.UPPER_Z * (self.UP_Y_BOTTOM - y) / (self.UP_Y_BOTTOM - self.UP_Y_TOP)
        if z > self.ROOF_Z - 2.1 and self.in_upper_floor(x, y):
            return self.ROOF_Z
        if z > self.UPPER_Z * 0.5 and self.in_upper_floor(x, y):
            return self.UPPER_Z
        if y > self.GATE_Y + 0.2:  # out through the cellar gate: landing, steps up, then the lawn
            if y < self.OUT_STEPS_Y0:
                return self.BASEMENT_Z
            if y < self.OUT_STEPS_Y1:
                return self.BASEMENT_Z * (self.OUT_STEPS_Y1 - y) / (self.OUT_STEPS_Y1 - self.OUT_STEPS_Y0)
            return 0.0
        if y <= self.STAIR_Y0:
            return 0.0
        if y < self.STAIR_Y1 and abs(x) <= self.STAIR_HALF + 0.3:
            return self.BASEMENT_Z * (y - self.STAIR_Y0) / (self.STAIR_Y1 - self.STAIR_Y0)
        return self.BASEMENT_Z

    # ================================================================== EXIT GATE & ITS 3 LOCKS
    def _stone_box(self, name, pos, size, tint, parent=None):
        node = create_3d_box_node(name, parent if parent is not None else self._layer, color=tint)
        node.setPos(pos)
        node.setScale(*size)
        node.setTexture(self.wall_tex)
        node.setTexScale(TextureStage.getDefault(), max(size[0], size[1]) * 0.28, size[2] * 0.28)
        return node

    def _build_exit_gate(self):
        """Wrought-iron gate (arched top, spear tips, scroll rings) between two stone pillars.
        Locked three ways:
          A) a chain with a big padlock   -> 3 hammer hits (every hit is loud)
          B) an electric lock             -> power fuse in the fuse box
          C) a heavy key lock             -> gate key from the safe"""
        gy, half = self.GATE_Y, self.GATE_HALF

        # stone pillars, plinths, cornices, recessed panels and the header above the opening
        for sgn in (-1, 1):
            px = sgn * (half + 0.325)
            self._stone_box("gate_pillar", Vec3(px, 33.0, 1.8), (0.65, 1.0, 3.6), self.PILLAR_TINT)
            self._stone_box("gate_pillar_base", Vec3(px + sgn * 0.05, 33.0, 0.2), (0.75, 1.2, 0.4), (0.48, 0.47, 0.45, 1))
            self._stone_box("gate_pillar_cornice", Vec3(px + sgn * 0.03, 33.0, 3.45), (0.71, 1.16, 0.16), (0.55, 0.54, 0.52, 1))
            self._stone_box("gate_pillar_panel", Vec3(px, 32.485, 1.95), (0.34, 0.03, 2.3), (0.30, 0.29, 0.28, 1))
            self.colliders.append((px - 0.325, px + 0.325, 32.5, 33.5))
        self._stone_box("gate_header", Vec3(0.0, 33.0, 3.9), (4.4, 0.8, 0.6), self.STONE_TINT)

        # the swinging iron leaf (hinged on the left pillar, swings outward)
        width = 2.0 * half - 0.08
        hinge = self._layer.attachNewNode("exit_gate_hinge")
        hinge.setPos(-half + 0.04, gy, 0.0)
        self._build_gate_leaf(hinge, width)
        self.gate_node = hinge
        self.gate_collider = (-half, half, gy - 0.15, 33.4)
        self.colliders.append(self.gate_collider)

        # --- Lock B: electric lock on the right pillar, its bolt runs into the gate
        ex = half + 0.31
        box = create_3d_box_node("elock_box", self._layer, color=(0.17, 0.18, 0.19, 1))
        box.setPos(ex, 32.44, 1.9)
        box.setScale(0.28, 0.12, 0.34)
        stripe = create_3d_box_node("elock_stripe", self._layer, color=(0.72, 0.58, 0.10, 1))
        stripe.setPos(ex, 32.376, 1.78)
        stripe.setScale(0.22, 0.01, 0.05)
        self.elock_led = create_3d_box_node("elock_led", self._layer, color=(1, 1, 1, 1))
        self.elock_led.setPos(ex - 0.08, 32.372, 2.0)
        self.elock_led.setScale(0.045, 0.02, 0.045)
        self.elock_led.setLightOff()
        self.elock_led.setColorScale(0.22, 0.03, 0.03, 1)  # dead: no power
        conduit = create_3d_box_node("elock_conduit", self._layer, color=(0.24, 0.27, 0.28, 1))
        conduit.setPos(ex + 0.06, 32.36, 3.135)
        conduit.setScale(0.05, 0.05, 2.13)
        self.elock_bolt = create_3d_box_node("elock_bolt", self._layer, color=(0.55, 0.56, 0.58, 1))
        self._elock_bolt_x = half - 0.02
        self.elock_bolt.setPos(self._elock_bolt_x, gy - 0.10, 1.9)
        self.elock_bolt.setScale(0.36, 0.045, 0.045)

        # --- Lock A: chain from the gate to an eye bolt on the pillar, with a big padlock
        # (the chain bows forward so it hangs in front of the pillar face, not inside the stone)
        eye = Point3(half + 0.10, 32.47, 1.35)
        plate = create_3d_box_node("chain_eye_plate", self._layer, color=self.IRON)
        plate.setPos(eye.x, 32.488, eye.z)
        plate.setScale(0.10, 0.025, 0.10)
        _make_torus("chain_eye", self._layer, 0.03, 0.009, self.IRON).setPos(eye)

        a = Point3(half - 0.15, gy - 0.12, 1.35)
        b = Point3(eye.x, eye.y - 0.01, eye.z - 0.03)
        sag, bulge, n = 0.25, 0.08, 12
        pts = []
        for i in range(n + 1):
            t = i / n
            p = a + (b - a) * t
            p.z -= sag * 4.0 * t * (1.0 - t)
            p.y -= bulge * 4.0 * t * (1.0 - t)
            pts.append(p)
        center = (a + b) * 0.5
        self.chain_root = self._layer.attachNewNode("gate_chain")
        self.chain_root.setPos(center)
        self._chain_base_z = center.z
        links = self.chain_root.attachNewNode("chain_geom")
        chain_col = (0.50, 0.49, 0.47, 1)
        for i in range(n):
            link = links.attachNewNode("chain_link")
            link.setPos((pts[i] + pts[i + 1]) * 0.5 - center)
            link.lookAt(links, Point3(pts[i + 1] - center))
            if i % 2:
                link.setR(90)
            tor = _make_torus("chain_link", link, 0.034, 0.010, chain_col, seg=12, tube_seg=6)
            tor.setScale(1.5, 1.0, 1.0)
            tor.setH(90)
        links.flattenStrong()

        low = pts[n // 2]
        self.padlock = self.chain_root.attachNewNode("padlock")
        self.padlock.setPos(low - center + Vec3(0.0, -0.01, -0.02))
        pl = self.padlock.attachNewNode("padlock_geom")
        _make_torus("padlock_shackle", pl, 0.045, 0.013, (0.70, 0.70, 0.72, 1)).setPos(0, 0, -0.05)
        body = create_3d_box_node("padlock_body", pl, color=(0.72, 0.56, 0.26, 1))
        body.setPos(0, 0, -0.13)
        body.setScale(0.14, 0.06, 0.12)
        hole = create_3d_box_node("padlock_keyhole", pl, color=(0.02, 0.02, 0.02, 1))
        hole.setPos(0, -0.032, -0.15)
        hole.setScale(0.02, 0.01, 0.04)
        pl.flattenStrong()
        self._chain_drop = (low.z - 0.21) - 0.03  # lowest point (padlock bottom) down to the floor

    def _build_gate_leaf(self, hinge, W):
        """Iron leaf in hinge space: x from 0 (hinge) to W (latch side), room side is -y."""
        iron, rust = self.IRON, self.RUST
        geo = hinge.attachNewNode("gate_leaf_geom")
        rng = random.Random(55)

        def top(x):
            return 2.75 + 0.5 * math.sin(math.pi * x / W)  # arched top, highest in the middle

        n_bars = 12
        xs = [0.035 + (W - 0.07) * i / (n_bars - 1) for i in range(n_bars)]
        for i, x in enumerate(xs):
            t = 0.07 if i in (0, n_bars - 1) else 0.04
            h = top(x) - 0.06
            bar = create_3d_box_node("gate_bar", geo, color=rust if rng.random() < 0.2 else iron)
            bar.setPos(x, 0.0, 0.06 + h * 0.5)
            bar.setScale(t, t, h)
            tip = create_3d_box_node("gate_spear_tip", geo, color=iron)
            tip.setPos(x, 0.0, top(x) + 0.035)
            tip.setR(45)
            tip.setScale(0.065, 0.028, 0.065)
            spike = create_3d_box_node("gate_spike", geo, color=iron)
            spike.setPos(x, 0.0, top(x) + 0.11)
            spike.setScale(0.02, 0.02, 0.11)
        for z, th in ((0.10, 0.07), (0.52, 0.05), (1.45, 0.05), (1.78, 0.05), (2.45, 0.05)):
            rail = create_3d_box_node("gate_rail", geo, color=iron)
            rail.setPos(W * 0.5, 0.0, z)
            rail.setScale(W, 0.05, th)
        for i in range(n_bars - 1):
            x1, x2 = xs[i], xs[i + 1]
            mx = (x1 + x2) * 0.5
            _bar_between(geo, Point3(x1, 0, top(x1) - 0.2), Point3(x2, 0, top(x2) - 0.2), 0.045, iron)
            _make_torus("gate_scroll", geo, 0.115, 0.013, iron).setPos(mx, 0.0, 1.615)
            _make_torus("gate_scroll_small", geo, 0.055, 0.01, iron).setPos(mx, 0.0, (2.45 + top(mx) - 0.2) * 0.5)
            puppy = create_3d_box_node("gate_short_bar", geo, color=iron)
            puppy.setPos(mx, 0.0, 0.31)
            puppy.setScale(0.03, 0.03, 0.40)
        geo.flattenStrong()

        # strike plate that the electric lock's bolt goes into
        strike = create_3d_box_node("elock_strike", hinge, color=iron)
        strike.setPos(W - 0.10, -0.09, 1.9)
        strike.setScale(0.08, 0.12, 0.10)

        # --- Lock C: heavy rim lock on the leaf (needs the gate key)
        kx = W - 0.30
        lock = create_3d_box_node("keylock_box", hinge, color=(0.38, 0.27, 0.15, 1))
        lock.setPos(kx, -0.075, 0.85)
        lock.setScale(0.32, 0.09, 0.24)
        for p, s in (((kx, -0.122, 0.88), (0.035, 0.01, 0.035)), ((kx, -0.122, 0.84), (0.014, 0.01, 0.05))):
            hole = create_3d_box_node("keylock_hole", hinge, color=(0.02, 0.02, 0.02, 1))
            hole.setPos(*p)
            hole.setScale(*s)
        self.keylock_bolt = create_3d_box_node("keylock_bolt", hinge, color=(0.50, 0.48, 0.45, 1))
        self._keylock_bolt_x = W
        self.keylock_bolt.setPos(W, -0.075, 0.85)
        self.keylock_bolt.setScale(0.26, 0.05, 0.06)
        self.keylock_key = self._make_key(hinge)
        self.keylock_key.setPos(kx, -0.20, 0.86)
        self.keylock_key.setHpr(90, 0, 0)  # shaft points into the lock
        self.keylock_key.hide()

    def _make_key(self, parent, color=(0.78, 0.60, 0.26, 1)):
        """Old brass key lying along +X, bow (ring) at the -X end."""
        key = parent.attachNewNode("gate_key")
        g = key.attachNewNode("key_geom")
        _make_torus("key_bow", g, 0.045, 0.012, color).setPos(-0.12, 0, 0)
        shaft = create_3d_box_node("key_shaft", g, color=color)
        shaft.setPos(0.02, 0, 0)
        shaft.setScale(0.20, 0.022, 0.022)
        for bx, bh in ((0.09, 0.05), (0.115, 0.035)):
            bit = create_3d_box_node("key_bit", g, color=color)
            bit.setPos(bx, 0, -bh * 0.5 - 0.005)
            bit.setScale(0.02, 0.018, bh)
        g.flattenStrong()
        return key

    # ------------------------------------------------------------------ fuse box, safe, blood code
    @staticmethod
    def _wall_normal(heading):
        rad = math.radians(heading)
        return math.sin(rad), -math.cos(rad)

    def _build_fuse_box(self, spot):
        """Old metal fuse box with its door hanging open and the middle fuse missing."""
        room, wx, wy, hd = spot
        nx, ny = self._wall_normal(hd)
        root = self._layer.attachNewNode("fuse_box")
        root.setPos(wx + nx * 0.085, wy + ny * 0.085, self.floor_height(wx + nx * 0.1, wy + ny * 0.1) + 1.45)
        root.setH(hd)
        geo = root.attachNewNode("fuse_box_geom")

        def box(name, p, s, col, parent=geo):
            node = create_3d_box_node(name, parent, color=col)
            node.setPos(*p)
            node.setScale(*s)
            return node

        box("fuse_body", (0, 0, 0), (0.55, 0.16, 0.75), (0.30, 0.33, 0.31, 1))
        box("fuse_panel", (0, -0.081, 0), (0.47, 0.012, 0.66), (0.07, 0.07, 0.075, 1))
        for fx in (-0.14, 0.0, 0.14):
            box("fuse_holder", (fx, -0.092, 0.02), (0.085, 0.02, 0.24), (0.62, 0.58, 0.50, 1))
        for fx in (-0.14, 0.14):  # the two burnt fuses still in their clips
            old = self._make_fuse_model(geo, burnt=True)
            old.setPos(fx, -0.124, 0.02)
            old.setR(90)  # stand it up
        pipe_h = 4.2 - (1.45 + 0.375)
        box("fuse_conduit", (0, 0.03, 0.375 + pipe_h * 0.5), (0.05, 0.05, pipe_h), (0.24, 0.27, 0.28, 1))
        door = geo.attachNewNode("fuse_door")
        door.setPos(-0.275, -0.085, 0)
        door.setH(-115)  # hanging open
        box("fuse_door_plate", (0.27, -0.01, 0), (0.54, 0.02, 0.73), (0.28, 0.31, 0.29, 1), door)
        box("fuse_warning", (0.27, -0.022, 0.18), (0.16, 0.004, 0.12), (0.75, 0.62, 0.10, 1), door)
        box("fuse_warning_bolt", (0.27, -0.025, 0.18), (0.03, 0.004, 0.09), (0.05, 0.05, 0.05, 1), door)
        geo.flattenStrong()

        lamp = box("fuse_lamp", (0, -0.02, 0.41), (0.06, 0.06, 0.06), (1, 1, 1, 1), root)
        lamp.setLightOff()
        lamp.setColorScale(0.25, 0.03, 0.03, 1)
        new_fuse = self._make_fuse_model(root)
        new_fuse.setPos(0, -0.124, 0.02)
        new_fuse.setR(90)
        new_fuse.hide()
        self.fuse_box = dict(
            root=root, lamp=lamp, new_fuse=new_fuse, room=room,
            pos=Vec3(wx + nx * 0.8, wy + ny * 0.8, 0.0),
            spark_at=Point3(wx + nx * 0.22, wy + ny * 0.22, self.floor_height(wx + nx * 0.1, wy + ny * 0.1) + 1.47),
            normal=Vec3(nx, ny, 0.0),
        )

    def _build_safe(self, spot):
        """Heavy steel safe against a wall: keypad door hinged on the left, gate key inside."""
        room, sx, sy, hd = spot
        W, D, H, t = 0.9, 0.8, 1.0, 0.06
        steel, dark = (0.22, 0.25, 0.24, 1), (0.06, 0.06, 0.065, 1)
        root = self._layer.attachNewNode("safe")
        root.setPos(sx, sy, self.floor_height(sx, sy))
        root.setH(hd)
        geo = root.attachNewNode("safe_geom")

        def box(name, p, s, col, parent=geo):
            node = create_3d_box_node(name, parent, color=col)
            node.setPos(*p)
            node.setScale(*s)
            return node

        box("safe_back", (0, D / 2 - t / 2, H / 2), (W, t, H), steel)
        for side in (-1, 1):
            box("safe_side", (side * (W / 2 - t / 2), 0, H / 2), (t, D, H), steel)
            box("safe_lining_side", (side * (W / 2 - t - 0.005), 0.0, H / 2), (0.01, D - 0.02, H - 2 * t), dark)
        box("safe_top", (0, 0, H - t / 2), (W, D, t), steel)
        box("safe_bottom", (0, 0, t / 2), (W, D, t), steel)
        box("safe_lining_back", (0, D / 2 - t - 0.006, H / 2), (W - 2 * t, 0.01, H - 2 * t), dark)
        box("safe_lining_top", (0, 0, H - t - 0.006), (W - 2 * t, D - 0.02, 0.01), dark)
        box("safe_shelf", (0, 0.02, 0.45), (W - 2 * t, D - t - 0.04, 0.03), (0.16, 0.17, 0.17, 1))
        geo.flattenStrong()

        door = root.attachNewNode("safe_door_hinge")
        door.setPos(-W / 2, -D / 2, 0.0)
        dg = door.attachNewNode("safe_door_geom")
        box("safe_door", (W / 2, -0.035, H / 2), (W, 0.07, H), (0.24, 0.27, 0.26, 1), dg)
        box("safe_keypad", (0.66, -0.078, 0.66), (0.20, 0.016, 0.28), (0.10, 0.10, 0.11, 1), dg)
        box("safe_keypad_screen", (0.66, -0.087, 0.75), (0.15, 0.004, 0.045), (0.05, 0.20, 0.08, 1), dg)
        for r in range(4):
            for c in range(3):
                box("safe_key_button", (0.61 + c * 0.05, -0.088, 0.69 - r * 0.045), (0.035, 0.006, 0.03), (0.45, 0.46, 0.46, 1), dg)
        box("safe_handle_hub", (0.32, -0.10, 0.52), (0.08, 0.06, 0.08), (0.55, 0.55, 0.55, 1), dg)
        for ang in (0, 60, 120):
            spoke = box("safe_handle_spoke", (0.32, -0.115, 0.52), (0.26, 0.022, 0.022), (0.55, 0.55, 0.55, 1), dg)
            spoke.setR(ang)
        for hz in (0.22, 0.78):
            box("safe_hinge", (0.0, -0.05, hz), (0.05, 0.06, 0.14), (0.15, 0.15, 0.15, 1), dg)
        box("safe_maker_plate", (0.45, -0.074, 0.9), (0.22, 0.006, 0.05), (0.55, 0.45, 0.20, 1), dg)
        dg.flattenStrong()
        led = box("safe_led", (0.73, -0.088, 0.79), (0.025, 0.006, 0.025), (1, 1, 1, 1), door)
        led.setLightOff()
        led.setColorScale(0.9, 0.05, 0.05, 1)

        key = self._make_key(root)
        key.setPos(0.0, 0.05, 0.48)
        key.setHpr(30, 90, 0)  # lying flat on the shelf

        hx, hy = (W / 2, D / 2) if hd in (0, 180) else (D / 2, W / 2)
        collider = (sx - hx - 0.02, sx + hx + 0.02, sy - hy - 0.02, sy + hy + 0.02)
        self.colliders.append(collider)
        nx, ny = self._wall_normal(hd)
        self.safe = dict(
            root=root, door=door, led=led, key=key, room=room, box=collider,
            pos=Vec3(sx + nx * (D / 2 + 0.55), sy + ny * (D / 2 + 0.55), 0.0),
            open=False, key_taken=False,
        )
        self.safe_pos = Vec3(sx, sy, self.floor_height(sx, sy) + 0.5)

    def _build_code_writing(self, spot):
        """The safe code scrawled on a wall in dripping blood. Nothing goes in the inventory:
        the player has to remember it."""
        room, wx, wy, hd = spot
        nx, ny = self._wall_normal(hd)
        root = self._layer.attachNewNode("blood_code")
        root.setPos(wx + nx * 0.02, wy + ny * 0.02, self.floor_height(wx + nx * 0.1, wy + ny * 0.1) + 2.05)
        root.setH(hd)
        blood = (0.72, 0.04, 0.03, 1)  # fresh, bright blood (unlit: it shows even in the dark)
        for i, ch in enumerate(self.safe_code):
            tn = TextNode(f"code_digit_{i}")
            tn.setText(ch)
            tn.setAlign(TextNode.ACenter)
            tn.setTextColor(*blood)
            digit = root.attachNewNode(tn.generate())
            digit.setPos((i - 1) * 0.62, -0.004 - i * 0.001, random.uniform(-0.06, 0.06))
            digit.setR(random.uniform(-12, 12))
            digit.setScale(random.uniform(0.72, 0.82))
            digit.setLightOff()
            digit.setTwoSided(True)
            for _ in range(random.randint(1, 2)):
                dh = random.uniform(0.12, 0.45)
                drip = create_3d_box_node("code_drip", root, color=blood)
                drip.setPos((i - 1) * 0.62 + random.uniform(-0.15, 0.15), -0.006, -0.02 - dh * 0.5)
                drip.setScale(random.uniform(0.018, 0.03), 0.008, dh)
        tn = TextNode("code_remember")
        tn.setText("REMEMBER")
        tn.setAlign(TextNode.ACenter)
        tn.setTextColor(0.62, 0.04, 0.03, 1)
        word = root.attachNewNode(tn.generate())
        word.setPos(0.0, -0.004, 0.72)
        word.setR(-5)
        word.setScale(0.2)
        word.setLightOff()
        word.setTwoSided(True)
        self.code_spot = dict(root=root, room=room, pos=Vec3(wx + nx * 1.3, wy + ny * 1.3, 0.0))

    # ------------------------------------------------------------------ interaction API (call from main)
    @staticmethod
    def _has(inventory, kind):
        """Works with a list/set of kind strings, a dict {kind: count} or a list of item dicts."""
        if not inventory:
            return False
        if isinstance(inventory, dict):
            return bool(inventory.get(kind))
        for it in inventory:
            if it == kind or (isinstance(it, dict) and it.get("kind") == kind):
                return True
        return False

    def _heli_has(self, item):
        return {"engine": self.heli_engine, "petrol": self.heli_fuel, "heli_key": self.heli_key,
                "tail_rotor": self.heli_tail, "heli_battery": self.heli_battery}[item]

    def _interact_heli(self, inventory):
        c = Vec3(self.heli["center"])
        if self._has(inventory, "engine") and not self.heli_engine:
            self.heli_engine = True
            RT.show_parts(self)
            self.sound_events.append(("hammer_hit", c, 0.8, 0.6))
            msg = "You heave the engine into the bay and bolt it down."
            return self._result("heli_part", self._heli_left(msg), consume="engine")
        if self._has(inventory, "petrol") and not self.heli_fuel:
            self.heli_fuel = True
            RT.show_parts(self)
            self.sound_events.append(("pour", c, 1.0, 1.0))
            return self._result("heli_part", self._heli_left("You pour the petrol into the tank."), consume="petrol")
        if self._has(inventory, "heli_key") and not self.heli_key:
            self.heli_key = True
            RT.show_parts(self)
            self.sound_events.append(("key_click", c, 1.0, 1.1))
            return self._result("heli_part", self._heli_left("The key slides into the ignition."), consume="heli_key")
        if self._has(inventory, "tail_rotor") and not self.heli_tail:
            self.heli_tail = True
            RT.show_parts(self)
            self.sound_events.append(("hammer_hit", c, 0.7, 0.9))
            return self._result("heli_part", self._heli_left("You slot the tail rotor onto its shaft and tighten it."),
                                consume="tail_rotor")
        if self._has(inventory, "heli_battery") and not self.heli_battery:
            self.heli_battery = True
            RT.show_parts(self)
            self.sound_events.append(("key_click", c, 1.0, 0.8))
            return self._result("heli_part", self._heli_left("The battery clunks back into its box."),
                                consume="heli_battery")
        missing = self.heli_missing()
        if not missing:
            block = LK.escape_block(self)
            if block:
                return self._result("escape_blocked", block)
            return self._result("takeoff", "")
        return self._result("heli_missing", "The helicopter won't fly: it needs " + ", ".join(missing) + ".")

    # ---- Ultron and the double lockdown (lockdown.py)
    @property
    def lockdowns_active(self):
        """True while a way out is sealed (the lever behind a painting lifts both at once)."""
        return any(self.lockdowns.values())

    def _ready_to_leave(self, kind):
        """True when this would be the last press: the helicopter / the cable car would really leave."""
        if kind == "heli":
            return not self.heli_missing()
        if kind in ("cc_lever", "cc_gondola"):
            return bool(getattr(self, "cc_powered", False) and getattr(self, "cc_handle", False))
        return False

    def _heli_left(self, msg):
        missing = self.heli_missing()
        if not missing:
            block = LK.escape_block(self)
            return msg + ("  It's ready. Get in!" if block is None else "  It's ready. But... " + block)
        return msg + "  Still needed: " + ", ".join(missing) + "."

    def heli_missing(self):
        return [name for name, done in (("an engine", self.heli_engine), ("fuel", self.heli_fuel),
                                        ("a key", self.heli_key), ("a tail rotor", self.heli_tail),
                                        ("a battery", self.heli_battery)) if not done]

    def _special_targets(self, level=0):
        out = []
        if level == 2 and self.heli is not None:
            out.append(("heli", self.heli["center"], RT.HELI_REACH))
        if level == 0 and getattr(self, "main_gate_pos", None) is not None:
            out.append(("main_gate", self.main_gate_pos, 2.8))
        if self.gate_state == "locked" and level == 0:
            out.append(("gate", self.gate_interact_pos, 2.4))
        if self.CABLE_CAR:
            out += CC.targets(self, level)   # the helicopter's battery box, the cable car station
        if self.fuse_box is not None and not self.power_on and self.fuse_box.get("level", 0) == level:
            out.append(("fuse_box", self.fuse_box["pos"], 1.8))
        if (self.safe is not None and not (self.safe["open"] and self.safe["key_taken"])
                and self.safe.get("level", 0) == level):
            out.append(("safe", self.safe["pos"], 1.9))
        if self.code_spot is not None and self.code_spot.get("level", 0) == level:
            out.append(("code", self.code_spot["pos"], 2.4))
        for spot in getattr(self, "hide_spots", ()):
            if spot.get("level", 0) == level:
                out.append(("hide", spot["front"], 1.5, spot))
        return out

    def _nearest_target(self, player_pos):
        """Closest usable thing: ("gate"|"fuse_box"|"safe"|"code", None), ("hide", spot) or ("door", door)."""
        px, py = player_pos.x, player_pos.y
        best, best_d = None, None
        for target in self._special_targets(self.level_of(player_pos)):
            kind, p, reach = target[:3]
            payload = target[3] if len(target) > 3 else None
            d = math.hypot(p.x - px, p.y - py)
            if d <= reach and (best_d is None or d < best_d):
                best, best_d = (kind, payload), d
        for kind, p, reach, payload in LK.targets(self, player_pos):   # breakers, terminal, panel, paintings, lever
            d = math.hypot(p.x - px, p.y - py)
            if d <= reach and (best_d is None or d < best_d):
                best, best_d = (kind, payload), d
        door = self._nearest_door(player_pos)
        if door is not None:
            d = math.hypot(door["center"].x - px, door["center"].y - py)
            if best_d is None or d < best_d:
                best = ("door", door)
        return best

    def _locks_left(self):
        left = []
        if not self.chain_broken and "padlock" in self.GATE_LOCKS:
            left.append("a chained padlock (needs something heavy)")
        if not self.power_on:
            left.append("an electric lock (no power)")
        if not self.key_lock_open:
            left.append("a big key lock (needs a key)")
        return left

    def _result(self, event, message="", give=None, consume=None, noise=None):
        if noise is not None:
            self.noise_events.append(noise)
        return {"event": event, "message": message, "give": give, "consume": consume,
                "noise": noise, "gate_opening": False, "spot": None}

    def get_interact_prompt(self, player_pos, inventory=None):
        """Text to show when the player is near something usable (doors included)."""
        target = self._nearest_target(player_pos)
        if target is None:
            return ""
        kind, door = target
        if kind in LK.KINDS:
            return LK.prompt(self, kind, door)
        if self._ready_to_leave(kind) and LK.escape_block(self):
            return "LOCKDOWN - sealed" if self.ultron_killed else "It is ready, but Ultron controls it. Kill Ultron first."
        if kind in CC.KINDS:
            return CC.prompt(self, kind, inventory)
        if kind == "heli":
            for item, text in (("engine", "fit the Engine"), ("petrol", "fill the tank with Petrol"),
                               ("heli_key", "put the Key in"), ("tail_rotor", "fit the Tail Rotor"),
                               ("heli_battery", "put the Battery back")):
                if self._has(inventory, item) and not self._heli_has(item):
                    return f"Press [E] to {text}"
            missing = self.heli_missing()
            if not missing:
                return "Press [E] to start the helicopter and FLY AWAY"
            return "Helicopter - it needs " + ", ".join(missing)
        if kind == "main_gate":
            return "Press [E] to try the main gate"
        if kind == "door":
            if door.get("jam_t", 0.0) > 0.0:
                return f"{'SEALED BY ULTRON' if door.get('jam_by') == 'ultron' else 'Something holds it shut'}  ({math.ceil(door['jam_t'])})"
            if door.get("locked"):
                key = self.LOCKED_DOORS[door["name"]]
                if self._has(inventory, key):
                    return f"Press [E] to Unlock the door with the {self.item_label(key)}"
                return "The cellar door is locked"
            action = "Close" if door["is_open"] else "Open"
            return f"Press [E] to {action} {door['name'].replace('_', ' ')}"
        if kind == "gate":
            if not self.chain_broken and self._has(inventory, "hammer"):
                return f"Press [E] to Smash the Padlock ({self.chain_hits}/3)"
            if not self.key_lock_open and self._has(inventory, "gate_key"):
                return "Press [E] to Unlock the Gate with the Key"
            return (f"Exit Gate - {len(self._locks_left())} of {len(self.GATE_LOCKS)} locks still closed. "
                    "Press [E] to Inspect")
        if kind == "fuse_box":
            if self._has(inventory, "fuse"):
                return "Press [E] to Insert the Power Fuse"
            return "Fuse Box - one fuse is missing"
        if kind == "safe":
            if not self.safe["open"]:
                return "Press [E] to Use the Safe Keypad"
            return "Press [E] to Take the Gate Key"
        if kind == "code":
            return "Press [E] to Read the Writing"
        if kind == "hide":
            return f"Press [E] to hide {door['prompt']}"
        return ""

    def interact(self, player_pos, inventory=None):
        """Use whatever is nearest (gate, fuse box, safe, writing or a door). Returns None, or a dict:
          event        - what happened, e.g. "hammer_hit", "padlock_broken", "power_on", "key_unlocked",
                         "open_keypad", "take_key", "read_code", "gate_inspect", "fuse_missing", "door"
          message      - text to show on screen ("" for none)
          give/consume - item kind to add to / remove from the inventory (or None)
          noise        - (position, loudness 0..1) the entity can hear (or None)
          gate_opening - True when this action opened the last lock and the gate starts to swing"""
        target = self._nearest_target(player_pos)
        if target is None:
            return None
        kind, door = target
        if kind in LK.KINDS:
            return LK.interact(self, kind, door)
        if kind in CC.KINDS:
            block = LK.escape_block(self)
            if block and self._ready_to_leave(kind):     # everything is prepared, but Ultron lives / lockdown
                return self._result("escape_blocked", block)
            res = CC.interact(self, kind, inventory)
            if block and res and res.get("event") == "cable_ride":
                res.update(event="escape_blocked", message=block)
            return res
        if kind == "heli":
            return self._interact_heli(inventory)
        if kind == "main_gate":
            return self._result("main_gate", "The main gate is welded shut and chained... no way out on foot. "
                                              "Maybe from the roof?")
        if kind == "door":
            if door.get("jam_t", 0.0) > 0.0:
                return self._result("door_jammed", "It won't move. Another way - or wait.")
            if door.get("locked"):
                key = self.LOCKED_DOORS[door["name"]]
                if not self._has(inventory, key):
                    return self._result("door_locked", "Locked. There must be a key for the cellar door somewhere upstairs...")
                door["locked"] = False
                self.sound_events.append(("key_click", Vec3(door["center"]), 1.0, 0.9))
                self.open_door(door)
                return self._result("door_unlocked", "The key turns with a heavy clunk. The cellar door creaks open...",
                                    consume=key, noise=(Vec3(door["center"]), 0.35))
            return self._result("door", self.toggle_door(door) or "")
        if kind == "gate":
            return self._interact_gate(inventory)
        if kind == "fuse_box":
            if self._has(inventory, "fuse"):
                self.set_power(True)
                self._spawn_sparks(self.fuse_box["spark_at"], self.fuse_box["normal"])
                self.sound_events.append(("fuse_zap", Vec3(self.fuse_box["spark_at"]), 1.0, 1.0))
                res = self._result(
                    "power_on", "You push the fuse in. Sparks fly and the power hums back on - the electric lock clicks!",
                    consume="fuse", noise=(Vec3(self.fuse_box["spark_at"]), 0.5),
                )
                return self._maybe_open_gate(res)
            return self._result("fuse_missing", "The fuse box is empty. One power fuse is missing.")
        if kind == "safe":
            if not self.safe["open"]:
                return self._result("open_keypad")
            self.safe["key_taken"] = True
            self.safe["key"].hide()
            self.sound_events.append(("key_click", Vec3(self.safe_pos), 0.5, 1.2))
            return self._result("take_key", "You took the Gate Key.", give="gate_key")
        if kind == "code":
            return self._result("read_code", f"Scrawled in blood on the wall:  {'  '.join(self.safe_code)}   - remember it!")
        if kind == "hide":
            res = self._result("hide")
            res["spot"] = door
            return res
        return None

    def _interact_gate(self, inventory):
        gate_noise_pos = Vec3(0.0, 32.4, self.BASEMENT_Z + 1.2)
        if not self.chain_broken and self._has(inventory, "hammer"):
            self.chain_hits += 1
            self._shake_t = 0.35
            self.sound_events.append(("hammer_hit", Vec3(gate_noise_pos), 1.0, random.uniform(0.94, 1.06)))
            if self.chain_hits >= 3:
                self._break_chain()
                res = self._result("padlock_broken", "The padlock shatters and the chain crashes to the floor!",
                                   noise=(gate_noise_pos, 1.0))
            else:
                res = self._result("hammer_hit", f"CLANG! The padlock is giving way... ({self.chain_hits}/3)",
                                   noise=(gate_noise_pos, 1.0))
            return self._maybe_open_gate(res)
        if not self.key_lock_open and self._has(inventory, "gate_key"):
            self.key_lock_open = True
            self.keylock_key.show()
            self.keylock_key.setP(0)
            self.sound_events.append(("key_click", Vec3(gate_noise_pos), 1.0, 0.85))
            res = self._result("key_unlocked", "The rusty key turns with a groan. The big lock opens.",
                               consume="gate_key", noise=(gate_noise_pos, 0.35))
            return self._maybe_open_gate(res)
        return self._result("gate_inspect", "Still locked: " + ", ".join(self._locks_left()) + ".")

    def _maybe_open_gate(self, res):
        """Starts the creaking swing once all three locks are open."""
        if self.chain_broken and self.power_on and self.key_lock_open and self.gate_state == "locked":
            self.gate_state = "opening"
            self._gate_t = 0.0
            if self.gate_collider in self.colliders:
                self.colliders.remove(self.gate_collider)
            self.noise_events.append((Vec3(0.0, 32.7, self.BASEMENT_Z + 1.5), 0.8))
            self.sound_events.append(("gate_creak", Vec3(0.0, 32.7, self.BASEMENT_Z + 1.5), 1.0, 1.0))
            res["gate_opening"] = True
            res["message"] = (res["message"] + "  The last lock falls away... the gate creaks open! Steps lead up into the back lawn.").strip()
        return res

    def try_safe_code(self, code):
        """Called by the keypad. Returns True and opens the safe when the code is right."""
        if self.safe is None or self.safe["open"]:
            return False
        digits = "".join(ch for ch in str(code) if ch.isdigit())
        if digits != self.safe_code:
            return False
        self.safe["open"] = True
        self.safe["led"].setColorScale(0.15, 1.0, 0.3, 1)
        self.noise_events.append((Vec3(self.safe_pos), 0.3))
        self.sound_events.append(("key_click", Vec3(self.safe_pos), 0.9, 1.0))
        return True

    def set_power(self, on=True):
        """Power from the fuse box: releases the electric gate lock (house lights come in Step 2)."""
        self.power_on = on
        if self.elock_led is not None:
            self.elock_led.setColorScale(*((0.15, 1.0, 0.3, 1) if on else (0.22, 0.03, 0.03, 1)))
        if self.fuse_box is not None:
            self.fuse_box["lamp"].setColorScale(*((0.15, 1.0, 0.3, 1) if on else (0.25, 0.03, 0.03, 1)))
            if on:
                self.fuse_box["new_fuse"].show()
            else:
                self.fuse_box["new_fuse"].hide()

    def _break_chain(self):
        self.chain_broken = True
        self.chain_hits = 3
        self._chain_fall = 0.0

    def open_exit_gate(self):
        """Opens all three locks at once and swings the gate open (old API / debug cheat)."""
        if not self.chain_broken:
            self._break_chain()
        if not self.power_on:
            self.set_power(True)
        if not self.key_lock_open:
            self.key_lock_open = True
            if self.keylock_key is not None:
                self.keylock_key.show()
        self._maybe_open_gate(self._result("gate_forced"))

    def is_at_exit(self, pos):
        """The cellar gate only leads to the lawn now: the way out is the helicopter on the roof."""
        return False

    def get_lock_status(self):
        cellar = self._find_door("door_living_to_basement")
        return {"padlock_broken": self.chain_broken, "padlock_hits": self.chain_hits,
                "power_on": self.power_on, "key_lock_open": self.key_lock_open, "gate": self.gate_state,
                "cellar_open": bool(cellar is not None and not cellar.get("locked"))}

    def pop_sound_events(self):
        """Sounds that happened since the last call: [(name, position, volume, rate), ...]."""
        events, self.sound_events = self.sound_events, []
        return events

    def pop_noise_events(self):
        """Loud things that happened since the last call: [(position, loudness 0..1), ...].
        Give these to the entity so hammer hits etc. can draw it in."""
        events, self.noise_events = self.noise_events, []
        return events

    def _spawn_sparks(self, at, normal, count=18):
        cm = CardMaker("spark")
        cm.setFrame(-0.5, 0.5, -0.5, 0.5)
        for _ in range(count):
            s = self.root.attachNewNode(cm.generate())
            s.setPos(at)
            s.setScale(random.uniform(0.02, 0.045))
            s.setBillboardPointEye()
            s.setLightOff()
            s.setTransparency(TransparencyAttrib.MAlpha)
            s.setColorScale(1.0, 0.85, 0.4, 1.0)
            vel = Vec3(random.uniform(-1.2, 1.2), random.uniform(-1.2, 1.2), random.uniform(0.6, 2.4)) + normal * 1.5
            self.sparks.append([s, vel, random.uniform(0.35, 0.8)])

    def _update_exit_systems(self, dt):
        # padlock shudders after every hammer hit
        if self._shake_t > 0.0 and self.padlock is not None:
            self._shake_t = max(0.0, self._shake_t - dt)
            self.padlock.setR(16.0 * math.sin(self._shake_t * 55.0) * (self._shake_t / 0.35))
        # chain + padlock drop to the floor
        if self._chain_fall is not None and self.chain_root is not None:
            self._chain_fall += dt
            t = min(1.0, self._chain_fall / 0.45)
            self.chain_root.setZ(self._chain_base_z - self._chain_drop * t * t)
            self.chain_root.setR(-18.0 * t)
            if t >= 1.0:
                self._chain_fall = None
        # electric bolt slides back into the pillar when the power is on
        if self.power_on and self.elock_bolt is not None:
            target = self._elock_bolt_x + 0.30
            x = self.elock_bolt.getX()
            if x < target:
                self.elock_bolt.setX(min(target, x + dt * 0.6))
        # the key turns, then the heavy bolt slides back
        if self.key_lock_open and self.keylock_key is not None:
            p = self.keylock_key.getP()
            if p < 90.0:
                self.keylock_key.setP(min(90.0, p + dt * 160.0))
            elif self.keylock_bolt.getX() > self._keylock_bolt_x - 0.25:
                self.keylock_bolt.setX(max(self._keylock_bolt_x - 0.25, self.keylock_bolt.getX() - dt * 0.6))
        # safe door swings open
        if self.safe is not None and self.safe["open"]:
            h = self.safe["door"].getH()
            if h > -105.0:
                self.safe["door"].setH(max(-105.0, h - dt * 75.0))
        # sparks from the fuse box
        if self.sparks:
            alive = []
            for s in self.sparks:
                node, vel, life = s
                life -= dt
                if life <= 0.0:
                    node.removeNode()
                    continue
                vel.z -= 9.8 * dt
                node.setPos(node.getPos() + vel * dt)
                node.setAlphaScale(min(1.0, life / 0.5))
                s[2] = life
                alive.append(s)
            self.sparks = alive
        # the gate swings open in slow, jerky, creaking pushes ("charr... charr...")
        if self.gate_state == "opening" and self.gate_node is not None:
            self._gate_t += dt
            push = 0.25 + 0.75 * max(0.0, math.sin(self._gate_t * 6.5)) ** 2
            self.gate_angle = min(95.0, self.gate_angle + dt * 30.0 * push)
            self.gate_node.setH(self.gate_angle)
            if self.gate_angle >= 95.0:
                self.gate_state = "open"

    # ================================================================== OUTSIDE: NIGHT FOREST
    def _build_outside(self):
        """Beyond the gate: a stone landing and steps climbing up to a dark forest at night,
        with a big moon behind thin clouds and a starry sky (seen through the bars)."""
        out = self._layer.attachNewNode("outside")
        self.outside_root = out
        az, el = math.radians(-15.0), math.radians(20.0)
        moon_dir = Vec3(math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))

        # moonlight only lights the outside
        dl = DirectionalLight("moonlight")
        dl.setColor((0.30, 0.36, 0.52, 1))
        dl_np = out.attachNewNode(dl)
        dl_np.lookAt(Point3(-moon_dir))
        amb = AmbientLight("night_ambient")
        amb.setColor((0.07, 0.08, 0.12, 1))
        amb_np = out.attachNewNode(amb)
        out.setLight(dl_np)
        out.setLight(amb_np)
        self.moon_light_np, self.night_amb_np = dl_np, amb_np  # the lawn and the roof use them too

        stone = (0.46, 0.46, 0.48, 1)
        ground_z = -self.BASEMENT_Z  # outside ground level (= the house floor), in cellar-level units
        self._stone_box("exit_landing", Vec3(0.0, 35.1, -0.1), (4.4, 3.4, 0.2), stone, parent=out)
        for k in range(10):
            y0, top = 36.8 + k * 0.45, (k + 1) * ground_z / 10.0
            self._stone_box("exit_step", Vec3(0.0, y0 + 0.225, top * 0.5), (4.4, 0.45, top), stone, parent=out)
        for sgn in (-1, 1):
            self._stone_box("exit_side_wall", Vec3(sgn * 2.6, 37.7, 2.5), (0.8, 8.6, 5.0), self.STONE_TINT, parent=out)
            self.colliders.append((sgn * 2.6 - 0.4, sgn * 2.6 + 0.4, 33.4, 42.0))

        # forest floor
        cm = CardMaker("forest_ground")
        cm.setFrame(-0.5, 0.5, -0.5, 0.5)
        ground = out.attachNewNode(cm.generate())
        gx0 = CC.CLIFF_X if self.CABLE_CAR else -60.0     # west of the lawn the ground ends at the cliff
        ground.setPos((gx0 + 60.0) * 0.5, 71.3, ground_z - 0.03)  # just under the lawn's own ground
        ground.setHpr(0, -90, 0)
        ground.setScale(60.0 - gx0, 1.0, 60.0)
        ground.setTexture(self.ground_tex)
        ground.setTexScale(TextureStage.getDefault(), (60.0 - gx0) * 0.15, 60 * 0.15)
        ground.setColor(0.65, 0.65, 0.68, 1)
        ground.setTwoSided(True)

        # trees: dark billboards, a narrow path left open straight ahead
        rng = random.Random(9090)
        tree_cm = CardMaker("forest_tree")
        tree_cm.setFrame(-0.5, 0.5, 0.0, 1.0)
        placed, tries = 0, 0
        while placed < 70 and tries < 600:
            tries += 1
            x, y = rng.uniform(-58.0, 58.0), rng.uniform(43.0, 98.0)
            if abs(x) < LW.LAWN_X + 1.5 and y < LW.LAWN_Y1 + 1.5:
                continue  # not inside the walled lawn
            if self.CABLE_CAR and (x < CC.CLIFF_X + 1.5 or (x < CC.PLAT_X1 + 1.0 and y < CC.PLAT_Y1 + 1.5)):
                continue  # not over the cliff, not on the cable car platform
            dead = rng.random() < 0.35
            h = rng.uniform(5.0, 8.5) if dead else rng.uniform(7.0, 13.0)
            tree = out.attachNewNode(tree_cm.generate())
            tree.setPos(x, y, ground_z - 0.05)
            tree.setScale(h * (0.62 if dead else 0.5), 1.0, h)
            tree.setBillboardAxis()
            tree.setTexture(self.dead_tree_tex if dead else self.pine_tex)
            tree.setTransparency(TransparencyAttrib.MDual)
            tree.setLightOff()
            far = min(1.0, max(0.0, (y - 43.0) / 55.0))
            tree.setColorScale(0.9 + 0.5 * far, 0.95 + 0.6 * far, 1.1 + 0.8 * far, 1.0)
            placed += 1

        # low mist between the trees
        mist = _make_soft_sheet("forest_mist", out)
        mx0 = CC.CLIFF_X if self.CABLE_CAR else -55.0
        mist.setPos((mx0 + 55.0) * 0.5, 68.0, ground_z + 0.25)
        mist.setScale(55.0 - mx0, 56.0, 1.0)
        mist.setTexture(self.smoke_tex)
        mist.setTexScale(TextureStage.getDefault(), (55.0 - mx0) / 9.0, 56.0 / 9.0)
        mist.setTransparency(TransparencyAttrib.MAlpha)
        mist.setColorScale(0.55, 0.62, 0.80, 0.55)
        mist.setTwoSided(True)
        mist.setDepthWrite(False)
        self.smoke_layers.append((mist, 0.15, -0.05, 0.0))

        self._build_night_sky(moon_dir)

    def _build_night_sky(self, moon_dir):
        """Sky that always stays centred on the camera and is drawn behind everything, so it only
        shows where nothing else is: outside, through the gate."""
        sky = self.root.attachNewNode("night_sky")
        self.sky_root = sky
        if getattr(self.base, "camera", None) is not None:
            sky.setEffect(CompassEffect.make(self.base.camera, CompassEffect.P_pos))
        sky.node().setBounds(OmniBoundingVolume())  # never culled at its old position
        sky.node().setFinal(True)
        sky.setBin("background", 0)
        sky.setDepthWrite(False)
        sky.setDepthTest(False)
        sky.setLightOff()
        sky.setFogOff()

        horizon, zenith, glow = (0.075, 0.09, 0.15), (0.008, 0.01, 0.03), (0.07, 0.08, 0.11)

        def sky_color(d, el):
            k = max(0.0, min(1.0, el / (math.pi * 0.5))) ** 0.6
            dot = d[0] * moon_dir.x + d[1] * moon_dir.y + d[2] * moon_dir.z
            g = math.exp(-(1.0 - dot) / 0.08)
            return tuple(horizon[i] + (zenith[i] - horizon[i]) * k + glow[i] * g for i in range(3)) + (1.0,)

        _make_sky_dome("sky_dome", sky, 14.0, sky_color).setBin("background", 0)
        stars = _make_sky_dome("sky_stars", sky, 13.5, lambda d, el: (1, 1, 1, _smoothstep(0.03, 0.35, el)), uv_repeat=(6.0, 3.0))
        stars.setTexture(self.stars_tex)
        stars.setTransparency(TransparencyAttrib.MAlpha)
        stars.setBin("background", 1)

        cm = CardMaker("moon")
        cm.setFrame(-0.5, 0.5, -0.5, 0.5)
        moon = sky.attachNewNode(cm.generate())
        moon.setPos(moon_dir * 11.0)
        moon.setScale(2.4)
        moon.setBillboardPointEye()
        moon.setTexture(self.moon_tex)
        moon.setTransparency(TransparencyAttrib.MAlpha)
        moon.setBin("background", 3)   # (aurora 2, mountains 4: cablecar.build_sky)

        for name, rad, lo, hi, rep, col, sort in (
            ("treeline_far", 12.5, -0.06, 0.13, 5.0, (0.06, 0.075, 0.12, 1), 5),
            ("treeline_near", 12.0, -0.08, 0.17, 4.0, (0.02, 0.025, 0.04, 1), 6),
        ):
            band = _make_sky_band(name, sky, rad, lo, hi, rep)
            band.setTexture(self.treeline_tex)
            band.setTransparency(TransparencyAttrib.MAlpha)
            band.setColorScale(*col)
            band.setBin("background", sort)

        cloud_pivot = sky.attachNewNode("moon_clouds")
        cloud_pivot.setPos(moon_dir * 10.5 + Vec3(0.6, 0.0, 0.25))
        cloud_pivot.setBillboardPointEye()
        clouds = _make_soft_sheet("moon_clouds_sheet", cloud_pivot, fade=0.35)
        clouds.setP(90)  # sheet faces the camera
        clouds.setScale(7.5, 2.4, 1.0)
        clouds.setTexture(self.smoke_tex)
        clouds.setTexScale(TextureStage.getDefault(), 1.6, 0.6)
        clouds.setTransparency(TransparencyAttrib.MAlpha)
        clouds.setColorScale(0.28, 0.31, 0.40, 0.6)
        clouds.setBin("background", 7)
        self.sky_clouds = clouds
        if self.CABLE_CAR:
            CC.build_sky(self, sky)   # snowy mountains round the horizon and the aurora in the west

    # ------------------------------------------------------------------ night textures
    def _make_pine_texture(self, w=128, h=256):
        """Dark pine silhouette (RGBA) with a faint moonlit left edge."""
        rng = random.Random(7070)
        mask = [[0.0] * w for _ in range(h)]
        cx, tiers = w * 0.5, 7
        for y in range(h):
            yn = y / (h - 1)
            hw = 0.0
            if 0.02 <= yn <= 0.86:
                t = (yn - 0.02) / 0.84
                tier = (t * tiers) % 1.0
                hw = w * 0.5 * (0.05 + 0.42 * t) * (0.45 + 0.55 * tier ** 0.8)
                hw += rng.uniform(-1.0, 1.0) * 2.0 + 2.5 * math.sin(y * 1.7)
            lean = 2.0 * math.sin(yn * 3.0)
            trunk = w * 0.035 if yn > 0.70 else 0.0
            row = mask[y]
            for x in range(w):
                d = abs(x - cx - lean)
                a = _smoothstep(hw + 1.0, hw - 1.0, d + rng.uniform(-1.5, 1.5)) if hw > 0.0 else 0.0
                if d <= trunk and yn < 0.995:
                    a = 1.0
                row[x] = a
        return self._silhouette_texture("pine_tree_tex", mask, w, h, (0.035, 0.055, 0.06), (0.13, 0.16, 0.22))

    def _make_dead_tree_texture(self, w=128, h=256):
        """Bare, twisted dead tree silhouette (RGBA) drawn with recursive branches."""
        rng = random.Random(8181)
        mask = [[0.0] * w for _ in range(h)]

        def stamp(px, py, r):
            ir = int(r) + 1
            for yy in range(int(py) - ir, int(py) + ir + 1):
                if 0 <= yy < h:
                    row = mask[yy]
                    for xx in range(int(px) - ir, int(px) + ir + 1):
                        if 0 <= xx < w:
                            a = r + 0.5 - math.sqrt((xx - px) ** 2 + (yy - py) ** 2)
                            if a > row[xx]:
                                row[xx] = min(1.0, a)

        def branch(x, y, ang, length, th, depth):
            steps = max(2, int(length / 1.5))
            for s in range(steps):
                ang += rng.uniform(-0.07, 0.07)
                x += math.cos(ang) * 1.5
                y += math.sin(ang) * 1.5
                stamp(x, y, max(0.6, th * (1.0 - 0.45 * s / steps)))
            if depth > 0:
                for _ in range(rng.choice((2, 2, 3))):
                    branch(x, y, ang + rng.uniform(-0.8, 0.8), length * rng.uniform(0.55, 0.78), th * 0.62, depth - 1)

        branch(w * 0.5, h - 1.0, -math.pi * 0.5, h * 0.36, 5.0, 5)
        return self._silhouette_texture("dead_tree_tex", mask, w, h, (0.05, 0.05, 0.06), (0.15, 0.16, 0.21))

    def _silhouette_texture(self, name, mask, w, h, base, rim):
        img = PNMImage(w, h, 4)
        img.fill(0.0)
        img.alphaFill(0.0)
        for y in range(h):
            row = mask[y]
            for x in range(w):
                a = row[x]
                if a <= 0.0:
                    continue
                lit = 1.0 if (x < 3 or row[x - 3] < 0.5) else 0.0  # moonlit left edge
                img.setXelA(x, y, base[0] + rim[0] * lit, base[1] + rim[1] * lit, base[2] + rim[2] * lit, a)
        tex = Texture(name)
        tex.load(img)
        return _finish_texture(tex, wrap_u=Texture.WMClamp, wrap_v=Texture.WMClamp)

    def _make_treeline_texture(self, w=512, h=64):
        """Jagged far-away forest edge (white + alpha; tinted per band). Tiles along U."""
        rng = random.Random(6060)
        heights = [5.0] * w
        x = 0.0
        while x < w + 40:
            th = rng.uniform(18.0, 58.0)
            hw = th * rng.uniform(0.22, 0.34)
            for px in range(int(x - hw) - 1, int(x + hw) + 2):
                hh = th - abs(px - x) * (th / hw) + rng.uniform(-2.5, 2.5)
                i = px % w
                if hh > heights[i]:
                    heights[i] = hh
            x += rng.uniform(6.0, 16.0)
        img = PNMImage(w, h, 4)
        img.fill(1.0)
        img.alphaFill(0.0)
        for y in range(h):
            yy = h - 1 - y
            for x in range(w):
                img.setAlpha(x, y, max(0.0, min(1.0, heights[x] - yy)))
        tex = Texture("treeline_tex")
        tex.load(img)
        return _finish_texture(tex, wrap_u=Texture.WMRepeat, wrap_v=Texture.WMClamp)

    def _make_stars_texture(self, size=256):
        rng = random.Random(1717)
        img = PNMImage(size, size, 4)
        img.fill(1.0)
        img.alphaFill(0.0)
        for _ in range(240):
            x, y = rng.randrange(size), rng.randrange(size)
            b = 0.15 + 0.85 * rng.random() ** 2.2
            tint = rng.choice(((1.0, 1.0, 1.0), (0.8, 0.88, 1.0), (1.0, 0.95, 0.85)))
            img.setXelA(x, y, tint[0], tint[1], tint[2], b)
            if b > 0.7:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    img.setXelA((x + dx) % size, (y + dy) % size, tint[0], tint[1], tint[2], b * 0.45)
        tex = Texture("night_stars_tex")
        tex.load(img)
        return _finish_texture(tex, mipmap=False)

    def _make_moon_texture(self, size=128):
        """Pale full moon with dark 'seas', a few craters and a soft halo (RGBA)."""
        rng = random.Random(4545)
        maria = _fbm_field(size, size, 5, 5, 3, rng)
        craters = [(rng.uniform(-0.8, 0.8), rng.uniform(-0.8, 0.8), rng.uniform(0.05, 0.16)) for _ in range(9)]
        img = PNMImage(size, size, 4)
        c, R = (size - 1) * 0.5, size * 0.26
        for y in range(size):
            for x in range(size):
                dx, dy = (x - c) / R, (y - c) / R
                d = math.sqrt(dx * dx + dy * dy)
                disc = _smoothstep(1.02, 0.96, d)
                halo = 0.5 * math.exp(-max(0.0, d - 1.0) * 2.5) * _smoothstep(1.9, 1.4, d)
                shade = 0.0
                if d < 1.02:
                    limb = math.sqrt(max(0.0, 1.0 - d * d))
                    shade = (0.62 + 0.38 * limb ** 0.4) * (1.0 - 0.28 * _smoothstep(0.5, 0.62, maria[y][x]))
                    for cx_, cy_, cr in craters:
                        dd = math.sqrt((dx - cx_) ** 2 + (dy - cy_) ** 2) / cr
                        if dd < 1.0:
                            shade *= 0.86 + 0.14 * dd
                a = disc + (1.0 - disc) * halo
                if a <= 0.001:
                    img.setXelA(x, y, 0, 0, 0, 0)
                    continue
                gw = (1.0 - disc) * halo / a
                dw = disc / a
                img.setXelA(x, y,
                            min(1.0, 0.95 * shade * dw + 0.75 * gw),
                            min(1.0, 0.94 * shade * dw + 0.80 * gw),
                            min(1.0, 0.86 * shade * dw + 0.95 * gw), a)
        tex = Texture("moon_tex")
        tex.load(img)
        return _finish_texture(tex, wrap_u=Texture.WMClamp, wrap_v=Texture.WMClamp)

    def _make_forest_ground_texture(self, size=128):
        """Dark forest floor: damp earth, moss and dead leaves. Tiles seamlessly."""
        rng = random.Random(3131)
        big = _fbm_field(size, size, 4, 4, 3, rng)
        moss = _fbm_field(size, size, 6, 6, 2, rng)
        fine = _noise_field(size, size, 32, 32, rng)
        img = PNMImage(size, size, 3)
        for y in range(size):
            for x in range(size):
                v = 0.12 + 0.12 * big[y][x] + 0.06 * fine[y][x] + rng.uniform(-0.02, 0.02)
                m = _smoothstep(0.5, 0.7, moss[y][x])
                r, g, b = v * 1.0, v * 0.92, v * 0.72
                r, g = r * (1.0 - 0.3 * m), g * (1.0 + 0.25 * m)
                if rng.random() < 0.035:  # dead leaf
                    r, g, b = r + 0.12, g + 0.07, b + 0.02
                img.setXel(x, y, min(1.0, r), min(1.0, g), min(1.0, b))
        tex = Texture("forest_ground_tex")
        tex.load(img)
        return _finish_texture(tex)

    def colliders_for(self, level):
        return (self.colliders, self.upper_colliders, self.roof_colliders)[level]

    def resolve_circle_collision(self, pos, radius=0.45, monster=False):
        """Push circle (x, y, radius) cleanly outside any overlapping wall/pillar AABB of pos's level
        (monster=True: also the stair blocks, so each monster stays on its own floor)."""
        x, y = pos.x, pos.y
        level = self.level_of(pos)
        boxes = self.colliders_for(level)
        if monster:
            boxes = boxes + self.monster_blocks[level]
        for min_x, max_x, min_y, max_y in boxes:
            closest_x = max(min_x, min(x, max_x))
            closest_y = max(min_y, min(y, max_y))
            dx = x - closest_x
            dy = y - closest_y
            dist_sq = dx * dx + dy * dy

            if dist_sq < radius * radius:
                dist = dist_sq ** 0.5
                if dist > 1e-5:
                    overlap = radius - dist
                    x += (dx / dist) * overlap
                    y += (dy / dist) * overlap
                else:
                    pen_left = abs(x - min_x)
                    pen_right = abs(max_x - x)
                    pen_bottom = abs(y - min_y)
                    pen_top = abs(max_y - y)
                    m = min(pen_left, pen_right, pen_bottom, pen_top)
                    if m == pen_left:
                        x = min_x - radius
                    elif m == pen_right:
                        x = max_x + radius
                    elif m == pen_bottom:
                        y = min_y - radius
                    else:
                        y = max_y + radius

        pos.x = x
        pos.y = y
        return pos

    def remove_pickup(self, item):
        """Take an item off the floor (picked up)."""
        item["node"].removeNode()
        if item.get("glint") is not None:
            item["glint"].removeNode()
        if item in self.pickups:
            self.pickups.remove(item)

    def _gate_open_from_start(self):
        """No locks: the gate already stands open, the chain and padlock are gone, the electric
        lock is lit green and both bolts are pulled back. The monsters still can't pass it."""
        self.chain_broken = True
        self.chain_hits = 3
        self.key_lock_open = True
        self.set_power(True)
        if self.chain_root is not None:
            self.chain_root.hide()
        if self.elock_bolt is not None:
            self.elock_bolt.setX(self._elock_bolt_x + 0.30)
        if self.keylock_key is not None:
            self.keylock_key.hide()
        if self.keylock_bolt is not None:
            self.keylock_bolt.setX(self._keylock_bolt_x - 0.25)
        self.gate_state = "open"
        self.gate_angle = 95.0
        if self.gate_node is not None:
            self.gate_node.setH(self.gate_angle)
        if self.gate_collider in self.colliders:
            self.colliders.remove(self.gate_collider)

    def _spawn_items(self):
        self._build_z = 0.0
        for item in self.pickups:
            item["node"].removeNode()
            if item.get("glint") is not None:
                item["glint"].removeNode()
        self.pickups.clear()
        for old in (self.safe, self.fuse_box, self.code_spot):
            if old is not None:
                old["root"].removeNode()
        if self.safe is not None:
            for cols in (self.colliders, self.upper_colliders):
                if self.safe["box"] in cols:
                    cols.remove(self.safe["box"])
        self.safe = self.fuse_box = self.code_spot = None
        self.heli_engine = self.heli_fuel = self.heli_key = False
        self.heli_tail = False            # its tail rotor is missing (it lies downstairs)
        self.heli_battery = True          # the battery is in the helicopter from the start
        self.battery_box_open = False     # its box is locked (the helicopter key opens it)
        RT.show_parts(self)

        room_spots = [
            Vec3(0, -6, 0.55),
            Vec3(0, 8, 0.55),
            Vec3(-14, 8, 0.55),
            Vec3(14, 8, 0.55),
            Vec3(-14, -10, 0.55),
            Vec3(0, 24, 0.55),
        ]
        random.shuffle(room_spots)

        locks = self.GATE_LOCKS
        # What lies where (every new game different, never two things in the same room):
        #   downstairs: the power fuse, the helicopter's tail rotor, the cable car's lever handle
        #               (+ the hammer if the padlock is on)
        #   upstairs:   petrol and the helicopter key
        #   either:     the spanner that unbolts the helicopter's battery (for the cable car)
        #   the lawn's store room: the helicopter's engine
        ground = [k for k, on in (("hammer", "padlock" in locks), ("fuse", "fuse" in locks)) if on]
        ground.append("tail_rotor")
        upper = ["petrol", "heli_key"]
        if self.CABLE_CAR:
            ground.append("lever_handle")
            (upper if random.random() < 0.5 else ground).append("spanner")
        for idx, kind in enumerate(ground):
            spot = room_spots[idx % len(room_spots)]
            self.spawn_pickup(kind, spot.x + random.uniform(-1.3, 1.3), spot.y + random.uniform(-1.3, 1.3))
        for kind, room in zip(upper, random.sample(self.UPPER_ROOMS, len(upper))):
            x, y = random.choice(UF.ITEM_SPOTS[room])
            self.spawn_pickup(kind, x + random.uniform(-0.5, 0.5), y + random.uniform(-0.5, 0.5), level=1)
        self.spawn_pickup("engine", LW.ENGINE_SPOT[0], LW.ENGINE_SPOT[1], level=0)

        # The fuse box on a random wall downstairs (or in the cellar); the safe in a random room
        # upstairs; its code in blood on a random wall - upstairs or downstairs (never in the
        # safe's room, never where the fuse box hangs).
        fuse_spot = safe_spot = None
        if "fuse" in locks:
            fuse_spot = random.choice(self.WALL_SPOTS)
            self._build_fuse_box(fuse_spot)
            self.fuse_box["level"] = 0
        if "key" in locks:
            with self.upper_level(on_layer=False):
                safe_spot = random.choice(self.UPPER_SAFE_SPOTS)
                self._build_safe(safe_spot)
            self.safe["level"] = 1
            if random.random() < 0.5:
                with self.upper_level(on_layer=False):
                    self._build_code_writing(random.choice([s for s in self.UPPER_WALL_SPOTS if s[0] != safe_spot[0]]))
                self.code_spot["level"] = 1
            else:
                self._build_code_writing(random.choice([s for s in self.WALL_SPOTS if s != fuse_spot]))
                self.code_spot["level"] = 0
        self._apply_gate_locks()

    def _apply_gate_locks(self):
        """Locks that are not in GATE_LOCKS are simply not there (open from the start)."""
        locks = self.GATE_LOCKS
        if not locks:
            self._gate_open_from_start()
            return
        if "padlock" not in locks:
            self.chain_broken = True
            self.chain_hits = 3
            if self.chain_root is not None:
                self.chain_root.hide()
        if "fuse" not in locks:
            self.set_power(True)
            if self.elock_bolt is not None:
                self.elock_bolt.setX(self._elock_bolt_x + 0.30)
        if "key" not in locks:
            self.key_lock_open = True
            if self.keylock_key is not None:
                self.keylock_key.hide()
            if self.keylock_bolt is not None:
                self.keylock_bolt.setX(self._keylock_bolt_x - 0.25)

    def get_current_section(self, pos):
        x, y = pos.x, pos.y
        level = self.level_of(pos)
        if level == 2:
            return "Roof"
        if level == 0 and y > self.GATE_Y + 0.35:
            if abs(x - LW.SHED_X) < LW.SHED_W * 0.5 and abs(y - LW.SHED_Y) < LW.SHED_D * 0.5:
                return "Lawn Store Room"
            if self.CABLE_CAR and x < -LW.LAWN_X - 0.3:
                return "Cable Car Station"
            return "Lawn"
        if level == 1:
            if -7 <= x <= 7:
                return "Upper Landing" if y < -1 else "Gallery"
            if x < -7:
                return "Study" if y < -1 else "Nursery"
            return "Bathroom" if y < -1 else "Master Bedroom"
        if y < -1:
            if x < -7:
                return "Store Room"
            return "Server Room" if x > 7 else "Entrance Hall"
        elif y <= 17:
            if x < -7:
                return "Kitchen"
            elif x > 7:
                return "Bedroom/Bath"
            return "Living Room"
        return "Basement"

    # ================================================================== HIDING SPOTS
    # (name, kind, x, y, heading so the front faces into the room, prompt text)
    HIDE_DEFS = (
        ("wardrobe_bedroom", "wardrobe", 22.25, 3.5, -90, "in the wardrobe"),
        ("bed_bedroom", "bed", 16.2, 15.45, 0, "under the bed"),
        ("pantry_kitchen", "pantry", -9.2, 16.3, 0, "in the pantry cupboard"),
        ("locker_store", "locker", -14.0, -1.7, 0, "in the old locker"),
        ("coffin_basement", "coffin", 14.0, 29.5, 0, "inside the coffin"),
        ("locker_server", "locker", 7.7, -8.5, 90, "in the steel locker"),
    )

    def _build_hiding_spots(self):
        """Places the player can hide in. Each spot: front (where you stand to use it), cam_pos /
        cam_hpr (your eyes while hidden), view (screen overlay) and hide_nodes (hidden while inside)."""
        self.hide_spots = []
        for name, kind, x, y, hd, prompt in self.HIDE_DEFS:
            self._layer = self.basement_root if y > 17.0 else self.root
            if kind == "bed":
                spot = self._build_bed(name, x, y, hd)
            elif kind == "coffin":
                spot = self._build_coffin(name, x, y, hd)
            else:
                spot = self._build_cupboard(name, kind, x, y, hd)
            spot.update(name=name, kind=kind, prompt=prompt, level=0)
            self.hide_spots.append(spot)
        self._layer = self.root

    def _build_upper_hiding_spots(self, defs):
        """Hiding places on the first floor (call inside upper_level())."""
        for name, kind, x, y, hd, prompt in defs:
            if kind == "bed":
                spot = self._build_bed(name, x, y, hd)
            else:
                spot = self._build_cupboard(name, kind, x, y, hd)
            spot.update(name=name, kind=kind, prompt=prompt, level=1)
            self.hide_spots.append(spot)

    def _furniture_box(self, name, parent, pos, size, color, tex=None, tex_k=0.6):
        node = create_3d_box_node(name, parent, color=color)
        node.setPos(*pos)
        node.setScale(*size)
        if tex is not None:
            node.setTexture(tex)
            node.setTexScale(TextureStage.getDefault(), max(size[0], size[1]) * tex_k, size[2] * tex_k)
        return node

    def _footprint(self, x, y, hd, sx, sy):
        hx, hy = (sx / 2, sy / 2) if hd % 180 == 0 else (sy / 2, sx / 2)
        box = (x - hx, x + hx, y - hy, y + hy)
        self.colliders.append(box)
        return box

    def _build_cupboard(self, name, kind, x, y, hd):
        """Wardrobe / pantry cupboard / metal locker with louvred doors you can peek through."""
        w, d, h = {"wardrobe": (1.3, 0.7, 2.3), "pantry": (1.2, 0.65, 2.25), "locker": (0.9, 0.6, 2.1)}[kind]
        metal = kind == "locker"
        body_c = {"wardrobe": (0.48, 0.32, 0.21, 1), "pantry": (0.42, 0.35, 0.25, 1), "locker": (0.38, 0.40, 0.42, 1)}[kind]
        trim_c = tuple(c * 0.7 for c in body_c[:3]) + (1,)
        tex = None if metal else self.roof_tex
        root = self._layer.attachNewNode(name)
        root.setPos(x, y, 0.0)
        root.setH(hd)
        geo = root.attachNewNode("cupboard_geom")
        self._furniture_box("cup_body", geo, (0, 0, h / 2), (w, d, h), body_c, tex)
        self._furniture_box("cup_top", geo, (0, 0, h + 0.05), (w + 0.1, d + 0.08, 0.1), trim_c, tex)
        self._furniture_box("cup_base", geo, (0, 0, 0.05), (w + 0.04, d + 0.04, 0.1), trim_c)
        if metal:  # rust streaks
            for rx in (-0.25, 0.1, 0.3):
                self._furniture_box("cup_rust", geo, (rx, -d / 2 - 0.004, h * 0.55), (0.05, 0.006, h * 0.5), (0.30, 0.16, 0.08, 1))
        geo.flattenStrong()
        doors = root.attachNewNode("cupboard_doors")
        n_slats = 5 if metal else 9
        for side in (-1, 1):
            dx = side * w / 4
            self._furniture_box("cup_door", doors, (dx, -d / 2 - 0.02, h / 2 + 0.02), (w / 2 - 0.04, 0.04, h - 0.22), body_c, tex)
            for k in range(n_slats):  # louvres / vent slits in the upper half
                z = h * 0.48 + k * (h * 0.42 / n_slats)
                self._furniture_box("cup_slat", doors, (dx, -d / 2 - 0.042, z), (w / 2 - 0.16, 0.012, 0.022), (0.04, 0.03, 0.03, 1))
            self._furniture_box("cup_handle", doors, (side * 0.07, -d / 2 - 0.06, h * 0.5), (0.03, 0.03, 0.18), (0.70, 0.55, 0.24, 1))
        doors.flattenStrong()
        self._footprint(x, y, hd, w, d)
        nx, ny = self._wall_normal(hd)
        fz = self.floor_height(x, y)
        return dict(
            root=root, hide_nodes=[doors], view="slats",
            front=Vec3(x + nx * (d / 2 + 0.75), y + ny * (d / 2 + 0.75), 0.0),
            cam_pos=Vec3(x + nx * 0.05, y + ny * 0.05, fz + 1.62),
            cam_hpr=Vec3(hd + 180.0, -4.0, 0.0),
        )

    def _build_bed(self, name, x, y, hd):
        """Old iron-legged bed with a stained mattress; you hide underneath, looking out past the foot."""
        w, L = 1.6, 2.3
        wood = (0.36, 0.24, 0.16, 1)
        root = self._layer.attachNewNode(name)
        root.setPos(x, y, 0.0)
        root.setH(hd)
        geo = root.attachNewNode("bed_geom")
        for sx in (-1, 1):
            for sy in (-1, 1):
                self._furniture_box("bed_leg", geo, (sx * (w / 2 - 0.06), sy * (L / 2 - 0.06), 0.24), (0.09, 0.09, 0.48), (0.12, 0.11, 0.11, 1))
            self._furniture_box("bed_rail", geo, (sx * (w / 2 - 0.03), 0, 0.52), (0.06, L, 0.12), wood, self.roof_tex)
        self._furniture_box("bed_rail_foot", geo, (0, -L / 2 + 0.03, 0.52), (w, 0.06, 0.12), wood, self.roof_tex)
        self._furniture_box("bed_slats", geo, (0, 0, 0.47), (w - 0.06, L - 0.06, 0.03), (0.16, 0.12, 0.09, 1))
        self._furniture_box("bed_mattress", geo, (0, -0.02, 0.65), (w - 0.1, L - 0.12, 0.22), (0.55, 0.52, 0.45, 1))
        self._furniture_box("bed_stain", geo, (0.2, 0.25, 0.763), (0.55, 0.65, 0.006), (0.32, 0.03, 0.03, 1))
        self._furniture_box("bed_blanket", geo, (-0.05, -0.45, 0.79), (w - 0.02, L * 0.5, 0.06), (0.34, 0.08, 0.08, 1))
        self._furniture_box("bed_pillow", geo, (0, L / 2 - 0.32, 0.82), (w * 0.6, 0.35, 0.14), (0.68, 0.66, 0.58, 1))
        self._furniture_box("bed_headboard", geo, (0, L / 2 - 0.04, 0.75), (w + 0.06, 0.08, 1.5), wood, self.roof_tex)
        geo.flattenStrong()
        self._footprint(x, y, hd, w, L)
        nx, ny = self._wall_normal(hd)
        fz = self.floor_height(x, y)
        return dict(
            root=root, hide_nodes=[], view="bed",
            front=Vec3(x + nx * (L / 2 + 0.7), y + ny * (L / 2 + 0.7), 0.0),
            cam_pos=Vec3(x + nx * (L / 2 - 0.55), y + ny * (L / 2 - 0.55), fz + 0.27),
            cam_hpr=Vec3(hd + 180.0, 2.0, 0.0),
        )

    def _build_coffin(self, name, x, y, hd):
        """Old wooden coffin on the cellar floor; its lid is a little open on the front side."""
        L, w, h = 2.05, 0.78, 0.55
        wood = (0.26, 0.16, 0.10, 1)
        root = self._layer.attachNewNode(name)
        root.setPos(x, y, 0.0)
        root.setH(hd)
        geo = root.attachNewNode("coffin_geom")
        self._furniture_box("coffin_body", geo, (0, 0, h / 2 + 0.06), (L, w, h), wood, self.roof_tex)
        self._furniture_box("coffin_base", geo, (0, 0, 0.03), (L + 0.08, w + 0.08, 0.06), (0.16, 0.10, 0.07, 1))
        for sx in (-0.6, 0.0, 0.6):
            for sy in (-1, 1):
                self._furniture_box("coffin_handle", geo, (sx, sy * (w / 2 + 0.03), h * 0.55), (0.18, 0.03, 0.04), (0.60, 0.46, 0.20, 1))
        geo.flattenStrong()
        lid = root.attachNewNode("coffin_lid_hinge")
        lid.setPos(0, w / 2, h + 0.06)
        lid.setP(-6)  # front edge lifted: a dark crack to peek through
        self._furniture_box("coffin_lid", lid, (0, -w / 2, 0.035), (L + 0.04, w + 0.04, 0.07), (0.22, 0.13, 0.09, 1), self.roof_tex)
        self._furniture_box("coffin_cross_v", lid, (0.35, -w / 2, 0.075), (0.5, 0.06, 0.012), (0.62, 0.50, 0.24, 1))
        self._furniture_box("coffin_cross_h", lid, (0.47, -w / 2, 0.075), (0.06, 0.3, 0.012), (0.62, 0.50, 0.24, 1))
        self._footprint(x, y, hd, L, w)
        nx, ny = self._wall_normal(hd)
        fz = self.floor_height(x, y)
        return dict(
            root=root, hide_nodes=[], view="coffin",
            front=Vec3(x + nx * (w / 2 + 0.75), y + ny * (w / 2 + 0.75), 0.0),
            cam_pos=Vec3(x + nx * 0.05, y + ny * 0.05, fz + 0.42),
            cam_hpr=Vec3(hd + 180.0, 3.0, 0.0),
        )

    # ================================================================== ITEMS ON THE FLOOR
    # kind -> (label, colour). Everything except batteries is carried in the hand (one at a time).
    ITEM_GLINT = True  # a small sparkle now and then, so items on a dark floor can still be found

    # ------------------------------------------------------------------ item models (lying on the floor)
    @staticmethod
    def _box(parent, name, pos, scale, color):
        node = create_3d_box_node(name, parent, color=color)
        node.setPos(*pos)
        node.setScale(*scale)
        return node

    # models of the helicopter parts (character.py also builds them for the hand)
    def _make_engine_model(self, parent):
        return RT.make_engine(parent)

    def _make_petrol_model(self, parent):
        return RT.make_petrol(parent)

    def _make_heli_battery_model(self, parent):
        return CC.make_heli_battery(parent)

    def _make_lever_handle_model(self, parent):
        return CC.make_lever_handle(parent)

    def _make_spanner_model(self, parent):
        return CC.make_spanner(parent)

    def _make_tail_rotor_model(self, parent):
        return RT.make_tail_rotor(parent)

    def _make_heli_key_model(self, parent):
        return RT.make_heli_key(parent)

    def _make_battery_model(self, parent):
        """Battery pack: two fat cells taped together, copper tops, lying on the floor."""
        root = parent.attachNewNode("battery_model")
        L, r = 0.24, 0.05
        x0, x1 = -L / 2, L / 2
        silver, black = (0.70, 0.71, 0.72, 1), (0.08, 0.08, 0.085, 1)
        green, copper = (0.16, 0.62, 0.24, 1), (0.78, 0.45, 0.20, 1)
        cell = [
            (x0, 0.0, silver), (x0, r * 0.93, silver), (x0 + 0.005, r, black),
            (x0 + 0.30 * L, r, green), (x0 + 0.74 * L, r, copper), (x1 - 0.005, r, (0.62, 0.34, 0.15, 1)),
            (x1, r * 0.9, (0.62, 0.34, 0.15, 1)), (x1, 0.0, silver),
        ]
        nub = [(x1, 0.0, silver), (x1, 0.017, silver), (x1 + 0.012, 0.017, silver), (x1 + 0.012, 0.0, silver)]
        for side in (-1, 1):
            c = root.attachNewNode("cell")
            c.setPos(0.0, side * (r + 0.001), r)
            c.setH(180 if side > 0 else 0)  # one cell each way round, like in a real pack
            _make_lathe("cell_body", c, cell)
            _make_lathe("cell_nub", c, nub, seg=10)
        self._box(root, "pack_tape", (0.0, 0.0, r), (0.036, 4 * r + 0.008, 2 * r + 0.005), (0.72, 0.70, 0.62, 1))
        root.flattenStrong()
        return root

    def _make_hammer_model(self, parent):
        """Old claw hammer lying on its side: cloth-wrapped wooden handle, steel head."""
        root = parent.attachNewNode("hammer_model")
        g = root.attachNewNode("hammer_geom")
        g.setPos(-0.02, 0.0, 0.0)
        zc = 0.024
        wood, cloth = (0.60, 0.42, 0.25, 1), (0.30, 0.10, 0.08, 1)
        steel, face = (0.50, 0.52, 0.55, 1), (0.78, 0.79, 0.80, 1)
        handle = g.attachNewNode("handle")
        handle.setPos(0.0, 0.0, zc)
        _make_lathe("hammer_handle", handle, [
            (-0.24, 0.0, cloth), (-0.24, 0.021, cloth), (-0.235, 0.024, cloth), (-0.11, 0.023, wood),
            (-0.105, 0.019, wood), (0.15, 0.016, wood), (0.18, 0.016, wood), (0.18, 0.0, wood),
        ])
        hx = 0.165
        self._box(g, "hammer_eye", (hx, 0.0, zc), (0.055, 0.065, 0.044), steel)
        poll = g.attachNewNode("poll")
        poll.setPos(hx, 0.0, zc)
        poll.setH(90)  # the turned part now runs along +Y
        _make_lathe("hammer_poll", poll, [
            (0.03, 0.0, steel), (0.03, 0.019, steel), (0.075, 0.019, steel), (0.075, 0.025, steel),
            (0.108, 0.025, face), (0.112, 0.021, face), (0.112, 0.0, face),
        ])
        # claw: two prongs curving back toward the handle
        R = 0.09
        for dz in (-0.011, 0.011):
            prev = None
            for k in range(6):
                a = -1.2 * k / 5.0
                p = Point3(hx - R + R * math.cos(a), -0.03 + R * math.sin(a), zc + dz * (0.4 + 0.6 * k / 5.0))
                if prev is not None:
                    _bar_between(g, prev, p, 0.020 - 0.0016 * k, steel, "claw")
                prev = p
        # a little dried blood on the striking face
        self._box(g, "hammer_blood", (hx + 0.004, 0.113, zc + 0.004), (0.018, 0.003, 0.016), (0.30, 0.03, 0.03, 1))
        root.flattenStrong()
        return root

    def _make_fuse_model(self, parent, burnt=False):
        """Old ceramic power fuse along the X axis: brass end caps, blade contacts, blue band."""
        root = parent.attachNewNode("fuse_model")
        if burnt:
            body, band, brass, brass_d = (0.16, 0.13, 0.11, 1), (0.08, 0.07, 0.07, 1), (0.32, 0.24, 0.14, 1), (0.22, 0.16, 0.10, 1)
        else:
            body, band, brass, brass_d = (0.86, 0.83, 0.74, 1), (0.15, 0.45, 0.95, 1), (0.82, 0.63, 0.28, 1), (0.60, 0.45, 0.20, 1)
        _make_lathe("fuse_body", root, [
            (-0.077, 0.0, brass), (-0.077, 0.023, brass), (-0.055, 0.023, brass_d), (-0.055, 0.019, body),
            (-0.017, 0.019, band), (0.017, 0.019, body), (0.055, 0.019, brass_d), (0.055, 0.023, brass),
            (0.077, 0.023, brass), (0.077, 0.0, brass),
        ], seg=14)
        for sx in (-1, 1):
            self._box(root, "fuse_blade", (sx * 0.088, 0.0, 0.0), (0.024, 0.016, 0.004), brass)
        if burnt:  # soot from the blow-out
            self._box(root, "fuse_soot", (0.0, 0.0, 0.0195), (0.05, 0.02, 0.003), (0.03, 0.03, 0.03, 1))
        root.flattenStrong()
        return root

    def _glint_texture(self):
        if getattr(self, "_glint_tex", None) is None:
            n = 64
            img = PNMImage(n, n, 4)
            for y in range(n):
                for x in range(n):
                    u, v = (x - n / 2 + 0.5) / (n / 2), (y - n / 2 + 0.5) / (n / 2)
                    star = max(math.exp(-abs(u) * 14) * math.exp(-v * v * 3.0),
                               math.exp(-abs(v) * 14) * math.exp(-u * u * 3.0))
                    core = math.exp(-(u * u + v * v) * 18.0)
                    a = min(1.0, star * 0.9 + core)
                    img.setXelA(x, y, 1.0, 0.95, 0.80, a)
            self._glint_tex = Texture("item_glint")
            self._glint_tex.load(img)
        return self._glint_tex

    ITEM_LIGHT = 0.42  # extra light on items lying on the floor (0 = none)

    def _item_light(self):
        if getattr(self, "_item_light_np", None) is None:
            light = AmbientLight("item_light")
            light.setColor((self.ITEM_LIGHT, self.ITEM_LIGHT * 0.97, self.ITEM_LIGHT * 0.92, 1))
            self._item_light_np = self.base.render.attachNewNode(light)
        return self._item_light_np

    def _add_glint(self, item, height):
        cm = CardMaker("glint")
        cm.setFrame(-0.09, 0.09, -0.09, 0.09)
        g = self.root.attachNewNode(cm.generate())
        g.setPos(item["node"].getPos(self.root) + Vec3(0, 0, height))
        g.setTexture(self._glint_texture())
        g.setTransparency(TransparencyAttrib.MAlpha)
        g.setDepthWrite(False)
        g.setLightOff()
        g.setBillboardPointEye()
        g.setBin("fixed", 5)
        g.setAlphaScale(0.0)
        item["glint"] = g
        item["glint_t"] = random.uniform(0.5, 4.0)

    def _update_glints(self, dt):
        for item in self.pickups:
            g = item.get("glint")
            if g is None or g.isEmpty():
                continue
            item["glint_t"] -= dt
            t = item["glint_t"]
            if t < 0.0:
                item["glint_t"] = random.uniform(1.2, 2.6)
                g.setAlphaScale(0.0)
            elif t < 0.6:  # a quick twinkle: grows, shines, fades
                k = math.sin(math.pi * t / 0.6)
                g.setAlphaScale(1.0 * k)
                g.setScale(0.7 + 0.9 * k)
                g.setR(t * 120.0)
            else:
                g.setAlphaScale(0.0)

    ITEMS = {
        "battery": ("Battery Pack", (0.2, 0.85, 0.3, 1)),
        "hammer": ("Heavy Hammer", (0.85, 0.65, 0.2, 1)),
        "fuse": ("Power Fuse", (0.25, 0.65, 1.0, 1)),
        "gate_key": ("Gate Key", (0.78, 0.60, 0.26, 1)),
        "cellar_key": ("Cellar Key", (0.36, 0.33, 0.30, 1)),
        "engine": ("Helicopter Engine", (0.34, 0.35, 0.36, 1)),
        "petrol": ("Petrol Can", (0.55, 0.10, 0.07, 1)),
        "heli_key": ("Helicopter Key", (0.62, 0.10, 0.06, 1)),
        "heli_battery": ("Helicopter Battery", (0.10, 0.10, 0.11, 1)),
        "tail_rotor": ("Tail Rotor", (0.12, 0.12, 0.11, 1)),
        "spanner": ("Spanner", (0.55, 0.56, 0.58, 1)),
        "lever_handle": ("Lever Handle", (0.62, 0.08, 0.06, 1)),
    }

    def item_label(self, kind):
        return self.ITEMS.get(kind, (kind.replace("_", " ").title(), None))[0]

    def spawn_pickup(self, kind, x, y, level=0):
        """Put an item on the floor at (x, y) on a level so it can be picked up (also for dropping)."""
        label, color = self.ITEMS.get(kind, (self.item_label(kind), (0.8, 0.8, 0.8, 1)))
        fz = self.floor_height(x, y, self.level_z(level))
        pos = Vec3(x, y, fz + 0.55)
        glint_h = 0.12
        if kind in ("gate_key", "cellar_key"):
            node = self._make_key(self.root, color)
            node.setPos(x, y, fz + 0.06)
            node.setHpr(random.uniform(0, 360), 90, 0)  # lying flat on the floor
            node.setScale(2.5)
        else:
            node = self.root.attachNewNode(f"pickup_{kind}")
            node.setPos(x, y, fz)
            node.setH(random.uniform(0, 360))
            if kind == "battery":
                self._make_battery_model(node)
            elif kind == "hammer":
                self._make_hammer_model(node).setScale(1.6)  # bigger on the floor, easier to spot
                glint_h = 0.12
            elif kind == "fuse":
                f = self._make_fuse_model(node)
                f.setScale(1.6)
                f.setZ(0.023 * 1.6)  # lying on its caps
                glint_h = 0.09
            elif kind == "engine":
                self._make_engine_model(node)
                glint_h = 0.5
            elif kind == "petrol":
                self._make_petrol_model(node)
                glint_h = 0.62
            elif kind == "heli_key":
                k = self._make_heli_key_model(node)
                k.setScale(2.0)
                k.setZ(0.02)
                glint_h = 0.06
            elif kind == "heli_battery":
                self._make_heli_battery_model(node)
                glint_h = 0.5
            elif kind == "lever_handle":
                self._make_lever_handle_model(node).setScale(1.3)  # a bit bigger on the floor
                glint_h = 0.08
            elif kind == "tail_rotor":
                self._make_tail_rotor_model(node)
                glint_h = 0.12
            elif kind == "spanner":
                self._make_spanner_model(node).setScale(1.5)       # small: bigger on the floor
                glint_h = 0.05
            else:
                box = create_3d_box_node(kind, node, color=color)
                box.setPos(0, 0, 0.2)
                box.setScale(0.4)
        # Items lie under the thick ground fog: draw them after the fog (walls still hide them,
        # because they are drawn first and fill the depth buffer), so they poke out of the mist.
        node.setBin("fixed", 0)
        node.setLight(self._item_light())  # a little extra light: items stand out on the dark floor
        item = {"kind": kind, "label": label, "pos": pos, "node": node, "level": self.level_of(pos)}
        if self.ITEM_GLINT:
            self._add_glint(item, glint_h)
        self.pickups.append(item)
        return item

    def _blocked(self, x, y, r, level=None):
        if level is None:
            level = self.level_of(Vec3(x, y, self._build_z))
        for min_x, max_x, min_y, max_y in self.colliders_for(level):
            cx, cy = max(min_x, min(x, max_x)), max(min_y, min(y, max_y))
            if (x - cx) ** 2 + (y - cy) ** 2 < r * r:
                return True
        return False

    def drop_point(self, player_pos, heading_deg, dist=1.1):
        """Free spot on the floor in front of the player (never on the other side of a wall)."""
        fx, fy = -math.sin(math.radians(heading_deg)), math.cos(math.radians(heading_deg))
        best = (player_pos.x, player_pos.y)
        level = self.level_of(player_pos)
        for k in range(1, 9):
            d = dist * k / 8.0
            x, y = player_pos.x + fx * d, player_pos.y + fy * d
            if self._blocked(x, y, 0.3, level) or self.on_grand_stairs(x, y) or RT.on_roof_stairs(x, y):
                break
            best = (x, y)
        return best

    def clear_line(self, a, b, level=None):
        """True when nothing solid stands between a and b on that floor: walls, closed doors and
        furniture (a 2D line against the collision boxes). The shotgun only fires down a clear line,
        so anything you can't walk through is cover."""
        if level is None:
            level = self.level_of(a)
        cols = self.upper_colliders if level == 1 else self.colliders
        ax, ay, bx, by = a.x, a.y, b.x, b.y
        dx, dy = bx - ax, by - ay
        for c in cols:
            x0, x1, y0, y1 = c[0] + 0.05, c[1] - 0.05, c[2] + 0.05, c[3] - 0.05
            if x0 >= x1 or y0 >= y1:
                continue
            if (x0 <= ax <= x1 and y0 <= ay <= y1) or (x0 <= bx <= x1 and y0 <= by <= y1):
                continue   # standing in it (a doorway's frame): not in between
            t0, t1, hit = 0.0, 1.0, True
            for pp, qq in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
                if abs(pp) < 1e-9:
                    if qq < 0.0:
                        hit = False
                        break
                    continue
                t = qq / pp
                if pp < 0.0:
                    if t > t1:
                        hit = False
                        break
                    t0 = max(t0, t)
                else:
                    if t < t0:
                        hit = False
                        break
                    t1 = min(t1, t)
            if hit and t0 <= t1:
                return False
        return True

    def throw_point(self, player_pos, heading_deg, reach):
        """Where a thrown item lands: straight ahead, up to `reach` metres, but it stops in front
        of a wall, a closed door or furniture, never lands on the stairs and never drops to
        another floor (it stays on the floor you threw it on)."""
        fx, fy = -math.sin(math.radians(heading_deg)), math.cos(math.radians(heading_deg))
        level = self.level_of(player_pos)
        hint = self.level_z(level)
        base = self.floor_height(player_pos.x, player_pos.y, hint)
        best = self.drop_point(player_pos, heading_deg, 0.6)  # at worst it lands at your feet
        steps = max(1, int(reach / 0.15))
        for k in range(1, steps + 1):
            d = reach * k / steps
            x, y = player_pos.x + fx * d, player_pos.y + fy * d
            if (self._blocked(x, y, 0.28, level) or self.on_grand_stairs(x, y) or RT.on_roof_stairs(x, y)
                    or abs(self.floor_height(x, y, hint) - base) > 0.45):
                break
            if d >= 0.6:
                best = (x, y)
        return best

    # ================================================================== NAVIGATION (for Penny)
    # Which two rooms every doorway connects.
    # "stair_foot" is not a real door: it is the bottom of the stairs, where they open into the cellar.
    DOOR_LINKS = {
        "door_hall_to_living": ("Entrance Hall", "Living Room"),
        "door_living_to_kitchen": ("Living Room", "Kitchen"),
        "door_living_to_bedroom": ("Living Room", "Bedroom/Bath"),
        "door_hall_to_store": ("Entrance Hall", "Store Room"),
        "door_hall_to_server_room": ("Entrance Hall", "Server Room"),
        "door_living_to_basement": ("Living Room", "Stairs"),
        "stair_foot": ("Stairs", "Basement"),
        # first floor (no link between the floors: each monster stays on its own floor)
        "door_landing_to_gallery": ("Upper Landing", "Gallery"),
        "door_landing_to_study": ("Upper Landing", "Study"),
        "door_landing_to_bathroom": ("Upper Landing", "Bathroom"),
        "door_gallery_to_nursery": ("Gallery", "Nursery"),
        "door_gallery_to_master": ("Gallery", "Master Bedroom"),
    }
    # The monsters never start in the player's start room / the landing at the top of the stairs.
    PENNY_SPAWN_ROOMS = ("Living Room", "Kitchen", "Bedroom/Bath", "Basement")
    UPPER_SPAWN_ROOMS = ("Gallery", "Nursery", "Master Bedroom", "Study", "Bathroom")
    LEVEL0_ROOMS = ("Entrance Hall", "Living Room", "Kitchen", "Bedroom/Bath", "Store Room", "Server Room", "Basement")

    def _door_passable(self, name):
        d = self._find_door(name)
        return d is None or not d.get("locked")

    def rooms_on_level(self, level):
        """Rooms a monster on this level can walk to now (the cellar only once its door is unlocked)."""
        if level:
            return list(self.UPPER_SECTIONS)
        rooms = list(self.LEVEL0_ROOMS)
        if not self._door_passable("door_living_to_basement"):
            rooms.remove("Basement")
        return rooms

    def room_point(self, room, jitter=1.5):
        """A spot near the middle of a room (kept clear of the pillars)."""
        c = self.sections[room]
        x, y = c.x + random.uniform(-jitter, jitter), c.y + random.uniform(-jitter, jitter)
        return Vec3(x, y, self.floor_height(x, y, c.z))

    def pick_monster_spawn(self, level=0):
        """Random start room for a monster on a level: (room name, position)."""
        if level:
            rooms = self.UPPER_SPAWN_ROOMS
        else:
            rooms = [r for r in self.PENNY_SPAWN_ROOMS if r in self.rooms_on_level(0)]
        room = random.choice(rooms)
        return room, self.room_point(room)

    def _nav_room(self, p):
        """Like get_current_section, but the cellar stairwell counts as its own little room."""
        if self.level_of(p) == 0 and self.STAIR_Y0 < p.y < self.STAIR_Y1 and abs(p.x) < self.STAIR_HALF + 0.3:
            return "Stairs"
        return self.get_current_section(p)

    def _door_side_points(self, name):
        if name == "stair_foot":
            return Vec3(0.0, self.STAIR_Y1 - 0.9, 0.0), Vec3(0.0, self.STAIR_Y1 + 0.9, 0.0)
        if name in self.UPPER_DOORWAYS:
            d, z = self.UPPER_DOORWAYS[name], self.UPPER_Z
        else:
            d, z = self.DOORWAYS[name], 0.0
        if d["orientation"] == "h":
            return Vec3(d["cx"], d["cy"] - 1.3, z), Vec3(d["cx"], d["cy"] + 1.3, z)
        return Vec3(d["cx"] - 1.3, d["cy"], z), Vec3(d["cx"] + 1.3, d["cy"], z)

    def find_path(self, start, goal):
        """Route from start to goal through the doorways, so nobody walks into walls.
        Returns waypoints [(point, kind, door_name)], kind = "near" (in front of a door),
        "far" (just through it) or "goal"."""
        a, b = self._nav_room(start), self._nav_room(goal)
        end = (Vec3(goal.x, goal.y, goal.z), "goal", None)
        if a == b:
            return [end]
        prev = {a: None}
        queue = [a]
        while queue:
            r = queue.pop(0)
            if r == b:
                break
            for name, (r1, r2) in self.DOOR_LINKS.items():
                if not self._door_passable(name):
                    continue  # locked (the cellar door until its key is used)
                nxt = r2 if r1 == r else (r1 if r2 == r else None)
                if nxt is not None and nxt not in prev:
                    prev[nxt] = (r, name)
                    queue.append(nxt)
        if b not in prev:
            return [end]
        chain, r = [], b
        while prev[r] is not None:
            r0, name = prev[r]
            chain.append((r0, name))
            r = r0
        chain.reverse()
        path = []
        for r0, name in chain:
            p1, p2 = self._door_side_points(name)
            near, far = (p1, p2) if self._nav_room(p1) == r0 else (p2, p1)
            path.append((near, "near", name))
            path.append((far, "far", name))
        path.append(end)
        return path


class _UpperBuild:
    """with world.upper_level(): everything built goes on the first floor: its layer, its collider
    list and floor_height() without z gives the first floor."""

    def __init__(self, world, on_layer=True, level=1):
        self.w = world
        self.on_layer = on_layer
        self.level = level

    def __enter__(self):
        w = self.w
        self.saved = (w._layer, w.colliders, w.upper_colliders, w.roof_colliders, w._build_z)
        if self.level == 2:
            w._layer = w.roof_root if self.on_layer else w.root
            w.colliders, w.roof_colliders = w.roof_colliders, w.colliders
            w._build_z = w.ROOF_Z
        else:
            w._layer = w.upper_root if self.on_layer else w.root
            w.colliders, w.upper_colliders = w.upper_colliders, w.colliders
            w._build_z = w.UPPER_Z
        return w

    def __exit__(self, *exc):
        w = self.w
        w._layer, w.colliders, w.upper_colliders, w.roof_colliders, w._build_z = self.saved
        return False