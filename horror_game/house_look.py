"""The creepy-house look of the haveli (used by world.py).

- Dirty plaster walls with blood-red speckle, dirt rising from the floor, stains running down
  from the ceiling, patches of fallen plaster; worn bloody wooden floor; dark stained plank
  ceiling. The cellar keeps its stone.
- Walls, floors and ceilings are split into small squares (GRID_STEP). The game's lights are
  per-vertex, so with one big square per wall the torch never made a pool of light on it.
- Blood on the walls and floors (splatter, drips, a dragged hand, pools, a trail to the cellar).
- Windows with bloody glass, a furnished Living Room (sofa, armchair, old TV on a cabinet,
  floor lamp, rug) and bare bulbs hanging from the ceiling.

Textures: the Granny look comes from texture_pack.py (made outside the game, packed in that file):
grey-white plaster with dark peeled patches, grey weathered floorboards, dark plank ceilings,
octagon tiles in the Kitchen, bloody square tiles in the Bathroom, brown doors and frames, grey
wood furniture. Without texture_pack.py the old textures are made in code the first time and
saved in assets/tex_cache (delete that folder to make them again; bump TEX_VERSION after
changing a texture function).
"""
import math
import os
import random
from array import array

from panda3d.core import (
    Filename,
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    PNMImage,
    Texture,
    TransparencyAttrib,
    Vec3,
)

HERE = os.path.dirname(os.path.abspath(__file__))
TEX_VERSION = 2
CACHE_DIR = os.path.join(HERE, "assets", "tex_cache")

GRID_STEP = 0.5            # size of the little squares walls are made of (torch light needs them)
FLOOR_STEP = 0.6
PLASTER_TILE = 3.0         # the plaster texture repeats every 3 m along a wall (and spans its height)
WALL_HEIGHT = 4.2

PLASTER_TINT = (0.86, 0.85, 0.84, 1)
SKIRTING = (0.21, 0.155, 0.12, 1)          # (make_house_textures makes it lighter with the Granny look)

# Windows: (x, y on the inner wall surface, inward normal x, normal y). House level only.
WINDOWS = (
    (4.3, 16.65, 0.0, -1.0),     # Living Room, north wall
    (-22.6, 12.8, 1.0, 0.0),     # Kitchen, west wall
    (22.6, 10.6, -1.0, 0.0),     # Bedroom, east wall
    (-22.6, -11.5, 1.0, 0.0),    # Store Room, west wall
)
WINDOW_W, WINDOW_H, WINDOW_Z = 1.5, 1.5, 2.0

# Keep blood off the things already on the walls (skeletons, paintings, faces) and the windows.
WALL_THINGS = (
    (-3.2, -18.55), (6.6, 8.0), (-22.55, 8.0), (-5.0, 32.55),
    (3.6, -18.55), (-6.55, 8.0), (22.55, 8.0), (5.2, 32.55),
    (-22.56, -7.0), (-13.8, 16.61), (16.3, 16.61), (-6.61, -4.6), (-22.56, 25.0),
    # first floor: paintings (see upper_floor.py)
    (-6.55, 2.5), (6.55, 3.0), (-6.55, -15.0),
) + tuple((w[0], w[1]) for w in WINDOWS)


def _w():
    import world  # late import: world.py imports this file
    return world


def _clamp(v):
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


# =================================================================================================
# geometry: subdivided quads with normals + UVs
# =================================================================================================
class Mesh:
    """Collects grid quads into one GeomNode. The corners are gathered in plain arrays and written
    into the vertex data in one go by node() (much faster than a GeomVertexWriter call per value;
    the result is the same)."""

    def __init__(self, name):
        self.name = name
        self._pos = array("f")      # x y z per corner
        self._nrm = array("f")      # normal per corner
        self._col = bytearray()     # colour per corner (4 bytes, as Panda stores it)
        self._uv = array("f")       # u v per corner
        self._idx = []              # 3 corners per triangle
        self.count = 0

    def grid(self, origin, udir, vdir, su, sv, normal, color, uv, step=GRID_STEP):
        """Square from origin along udir (length su) and vdir (length sv), cut into ~step squares.
        uv(p, a, b) gives the texture coordinate of point p (a, b = distance along udir, vdir)."""
        nu = max(1, int(math.ceil(su / step - 1e-6)))
        nv = max(1, int(math.ceil(sv / step - 1e-6)))
        base = self.count
        pos, uvs = self._pos, self._uv
        for j in range(nv + 1):
            b = sv * j / nv
            for i in range(nu + 1):
                a = su * i / nu
                p = origin + udir * a + vdir * b
                pos.extend(p)
                uvs.extend(uv(p, a, b))
        n = (nu + 1) * (nv + 1)
        self._nrm.extend(tuple(normal) * n)
        self._col += _color_bytes(color) * n
        flip = udir.cross(vdir).dot(normal) < 0.0
        row = nu + 1
        idx = self._idx
        for j in range(nv):
            a0 = base + j * row
            for i in range(nu):
                b0 = a0 + row
                if flip:
                    idx += (a0, b0 + 1, a0 + 1, a0, b0, b0 + 1)
                else:
                    idx += (a0, a0 + 1, b0 + 1, a0, b0 + 1, b0)
                a0 += 1
        self.count += n

    def quad(self, p00, du, dv, normal, color, u0, u1):
        """grid(p00, du, dv, 1, 1, normal, color, (u0 + (u1 - u0) * a, b), step=2): one square
        (the lathes are made of thousands of these)."""
        base = self.count
        zero = du * 0.0
        p0 = p00 + zero + dv * 0.0
        p1 = p00 + du * 1.0 + dv * 0.0
        p2 = p00 + zero + dv * 1.0
        p3 = p00 + du * 1.0 + dv * 1.0
        self._pos.extend((*p0, *p1, *p2, *p3))
        self._uv.extend((u0 + (u1 - u0) * 0.0, 0.0, u0 + (u1 - u0) * 1.0, 0.0,
                         u0 + (u1 - u0) * 0.0, 1.0, u0 + (u1 - u0) * 1.0, 1.0))
        self._nrm.extend(tuple(normal) * 4)
        self._col += _color_bytes(color) * 4
        if du.cross(dv).dot(normal) < 0.0:
            self._idx += (base, base + 3, base + 1, base, base + 2, base + 3)
        else:
            self._idx += (base, base + 1, base + 3, base, base + 3, base + 2)
        self.count += 4

    def node(self, parent):
        fmt = GeomVertexFormat.getV3n3c4t2()
        vdata = GeomVertexData(self.name, fmt, Geom.UHStatic)
        tris = GeomTriangles(Geom.UHStatic)
        n = self.count
        if n:
            vdata.uncleanSetNumRows(n)
            buf = bytearray(n * 36)
            pb, nb, ub, cb = self._pos.tobytes(), self._nrm.tobytes(), self._uv.tobytes(), bytes(self._col)
            for k in range(12):          # interleave: vertex 0-11, normal 12-23, colour 24-27, uv 28-35
                buf[k::36] = pb[k::12]
                buf[12 + k::36] = nb[k::12]
            for k in range(4):
                buf[24 + k::36] = cb[k::4]
            for k in range(8):
                buf[28 + k::36] = ub[k::8]
            memoryview(vdata.modifyArray(0)).cast("B")[:] = buf
            if self._idx:
                if n > 65535:
                    tris.setIndexType(Geom.NT_uint32)
                data = array("I" if n > 65535 else "H", self._idx).tobytes()
                handle = tris.modifyVertices()
                handle.uncleanSetNumRows(len(self._idx))
                memoryview(handle).cast("B")[:] = data
        geom = Geom(vdata)
        geom.addPrimitive(tris)
        gn = GeomNode(self.name)
        gn.addGeom(geom)
        return parent.attachNewNode(gn)


_COLOR_BYTES = {}


def _color_bytes(color):
    """A colour the way Panda stores it in the vertex data (4 bytes), worked out once per colour."""
    key = tuple(color)
    got = _COLOR_BYTES.get(key)
    if got is None:
        vd = GeomVertexData("c", GeomVertexFormat.getV3n3c4t2(), Geom.UHStatic)
        GeomVertexWriter(vd, "color").addData4f(*key)
        got = bytes(memoryview(vd.getArray(0)).cast("B")[24:28])
        _COLOR_BYTES[key] = got
    return got


UP = Vec3(0, 0, 1)


def _right_of(normal):
    """Looking at a wall face from the front, the direction to the right."""
    return (-normal).cross(UP)


def wall_box(parent, name, cx, cy, z0, w_x, w_y, h, color, tex, mode):
    """A wall / pillar box made of small squares. mode "plaster": the texture spans the wall
    height (dirt at the bottom, stains from the top). mode "stone": tiled every ~3.6 m."""
    m = Mesh(name)
    x0, x1, y0, y1 = cx - w_x * 0.5, cx + w_x * 0.5, cy - w_y * 0.5, cy + w_y * 0.5
    faces = (
        (Vec3(0, 1, 0), Vec3(x1, y1, z0), w_x),
        (Vec3(0, -1, 0), Vec3(x0, y0, z0), w_x),
        (Vec3(1, 0, 0), Vec3(x1, y0, z0), w_y),
        (Vec3(-1, 0, 0), Vec3(x0, y1, z0), w_y),
    )
    for normal, corner, length in faces:
        right = _right_of(normal)
        if mode == "plaster":
            def uv(p, a, b, r=right):
                return (p.dot(r) / PLASTER_TILE, (p.z - z0) / WALL_HEIGHT)
        else:
            def uv(p, a, b, r=right):
                return (p.dot(r) * 0.28, (p.z - z0) * 0.28)
        m.grid(corner, right, UP, length, h, normal, color, uv)
    m.grid(Vec3(x0, y0, z0 + h), Vec3(1, 0, 0), Vec3(0, 1, 0), w_x, w_y, UP, color,
           lambda p, a, b: (p.x * 0.28, p.y * 0.28), step=4.0)
    node = m.node(parent)
    node.setTexture(tex)
    return node


def flat_grid(parent, name, cx, cy, z, sx, sy, up, color, tex, k, step=FLOOR_STEP):
    """Floor (up=True) or ceiling (up=False) made of small squares; texture every 1/k metres."""
    m = Mesh(name)
    normal = UP if up else -UP
    m.grid(Vec3(cx - sx * 0.5, cy - sy * 0.5, z), Vec3(1, 0, 0), Vec3(0, 1, 0), sx, sy, normal, color,
           lambda p, a, b: (p.x * k, p.y * k), step=step)
    node = m.node(parent)
    node.setTexture(tex)
    return node


def _decal(parent, name, center, right, up, normal, width, height, tex, color=(1, 1, 1, 1), blend=True):
    """Flat picture on a surface (blood marks with alpha; blend=False for solid ones like glass)."""
    m = Mesh(name)
    origin = center - right * (width * 0.5) - up * (height * 0.5)
    m.grid(origin, right, up, width, height, normal, color, lambda p, a, b: (a / width, b / height), step=0.4)
    node = m.node(parent)
    node.setTexture(tex)
    node.setDepthOffset(2)
    if blend:
        node.setTransparency(TransparencyAttrib.MAlpha)
        node.setDepthWrite(False)
    return node


# =================================================================================================
# textures (cached as PNG files)
# =================================================================================================
def _cached(name, size, channels, build):
    path = os.path.join(CACHE_DIR, f"{name}_v{TEX_VERSION}.png")
    img = PNMImage()
    try:
        if os.path.exists(path) and img.read(Filename.fromOsSpecific(path)) \
                and img.getXSize() == size and img.getNumChannels() == channels:
            return img
    except Exception:
        pass
    img = build()
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        for old in os.listdir(CACHE_DIR):  # remove this texture's older versions
            if old.startswith(name + "_v") and old.endswith(".png") and old != os.path.basename(path):
                os.remove(os.path.join(CACHE_DIR, old))
        img.write(Filename.fromOsSpecific(path))
    except Exception:
        pass
    return img


def _texture(name, img, mipmap=True, clamp=False):
    tex = Texture(name)
    tex.load(img)
    if clamp:
        return _w()._finish_texture(tex, Texture.WMClamp, Texture.WMClamp, mipmap)
    return _w()._finish_texture(tex, mipmap=mipmap)


def _blood_mix(r, g, b, s, dark=0.34):
    return (r + (dark - r) * s, g + (dark * 0.17 - g) * s, b + (dark * 0.13 - b) * s)


def _gen_plaster(size=256, seed=4242):
    W = _w()
    rng = random.Random(seed)
    ss = W._smoothstep
    big = W._fbm_field(size, size, 4, 3, 3, rng)
    fine = W._noise_field(size, size, size // 4, size // 4, rng)
    grime = W._fbm_field(size, size, 3, 3, 4, rng)
    speck = W._fbm_field(size, size, 6, 6, 3, rng)
    peel = W._fbm_field(size, size, 5, 4, 3, rng)
    crack = W._fbm_field(size, size, 4, 4, 3, rng)
    col_n = W._noise_field(size, 1, 28, 1, rng)[0]
    len_n = W._noise_field(size, 1, 11, 1, rng)[0]
    img = PNMImage(size, size, 3)
    for y in range(size):
        h = 1.0 - y / (size - 1.0)                      # 0 = floor, 1 = ceiling
        fd = (1.0 - h / 0.28) ** 1.6 if h < 0.28 else 0.0
        top = ss(0.80, 1.0, h)
        brow, frow, grow, srow, prow, crow = big[y], fine[y], grime[y], speck[y], peel[y], crack[y]
        for x in range(size):
            v = 0.70 + 0.12 * (brow[x] - 0.5) + 0.06 * (frow[x] - 0.5)
            r, g, b = v, v * 0.975, v * 0.935
            k = 1.0 - 0.45 * ss(0.46, 0.80, grow[x])     # grey-brown grime
            r, g, b = r * k, g * k * 0.97, b * k * 0.93
            cs = col_n[x]                               # stains running down from the ceiling
            if cs > 0.58:
                ln = 0.15 + 0.55 * len_n[x]
                if h > 1.0 - ln:
                    f = (cs - 0.58) / 0.42 * ss(1.0 - ln, 1.0 - ln * 0.4, h)
                    r, g, b = r * (1 - 0.40 * f), g * (1 - 0.47 * f), b * (1 - 0.53 * f)
            k = 1.0 - 0.18 * top                        # soot under the ceiling
            r, g, b = r * k, g * k, b * k
            if fd > 0.0:                                # dirt rising from the floor
                r, g, b = r * (1 - 0.50 * fd), g * (1 - 0.55 * fd), b * (1 - 0.60 * fd)
            pv = prow[x]
            if pv > 0.795:                              # plaster fallen off: old brick behind
                if pv < 0.81:
                    r, g, b = r * 0.55, g * 0.55, b * 0.55
                else:
                    t = 0.85 + 0.35 * (frow[x] - 0.5)
                    r, g, b = 0.42 * t, 0.27 * t, 0.21 * t
            c = abs(crow[x] - 0.5)
            if c < 0.0035 and grow[x] > 0.52:           # hairline crack (broken up, no closed rings)
                k = 0.45 + 157.0 * c
                r, g, b = r * k, g * k, b * k
            d = ss(0.42, 0.80, srow[x]) * 0.5 + 0.025 + 0.22 * fd
            if rng.random() < d * 0.55:                 # blood-red speckle
                r, g, b = _blood_mix(r, g, b, rng.uniform(0.45, 0.95), rng.uniform(0.28, 0.42))
            img.setXel(x, y, _clamp(r), _clamp(g), _clamp(b))
    _speck_blobs(img, rng, speck, 260 * (size // 256) ** 2)
    return img


def _speck_blobs(img, rng, field, count):
    """Small round blood drops (wrap around, so the texture still tiles)."""
    size = img.getXSize()
    hgt = img.getYSize()
    for _ in range(count):
        x, y = rng.randrange(size), rng.randrange(hgt)
        if field[y][x] < 0.5 and rng.random() > 0.25:
            continue
        rad = rng.uniform(0.8, 2.4)
        dark = rng.uniform(0.24, 0.38)
        for yy in range(int(y - rad - 1), int(y + rad + 2)):
            for xx in range(int(x - rad - 1), int(x + rad + 2)):
                d = math.hypot(xx - x, yy - y)
                a = _clamp(rad + 0.5 - d) * 0.9
                if a <= 0.0:
                    continue
                px, py = xx % size, yy % hgt
                r, g, b = img.getXel(px, py)
                img.setXel(px, py, *(_clamp(c) for c in _blood_mix(r, g, b, a, dark)))


def _gen_house_floor(size=256, seed=919):
    W = _w()
    rng = random.Random(seed)
    ss = W._smoothstep
    boards = 16
    bh = size // boards
    grain = W._fbm_field(size, size, 4, 64, 3, rng)
    wear = W._fbm_field(size, size, 3, 24, 3, rng)
    stain = W._fbm_field(size, size, 3, 3, 4, rng)
    speck = W._fbm_field(size, size, 5, 5, 3, rng)
    fine = W._noise_field(size, size, 64, 64, rng)
    info = [(rng.uniform(0.78, 1.18), [rng.randrange(size) for _ in range(rng.randint(1, 2))],
             rng.uniform(0.0, 6.283)) for _ in range(boards)]
    img = PNMImage(size, size, 3)
    for y in range(size):
        tone, joints, ph = info[y // bh]
        ly = y % bh
        grow, wrow, strow, sprow, frow = grain[y], wear[y], stain[y], speck[y], fine[y]
        for x in range(size):
            gr = grow[x]
            lines = 0.5 + 0.5 * math.sin(ly * 1.9 + gr * 16.0 + ph)
            v = (0.30 + 0.13 * gr + 0.05 * lines) * tone + (frow[x] - 0.5) * 0.04
            r, g, b = v, v * 0.86, v * 0.74
            w = ss(0.55, 0.80, wrow[x]) * 0.7           # worn, scuffed grey streaks
            r, g, b = r + (0.50 - r) * w, g + (0.48 - g) * w, b + (0.45 - b) * w
            st = ss(0.62, 0.86, strow[x])                # old dark stains
            r, g, b = r + (0.17 - r) * st * 0.8, g + (0.06 - g) * st * 0.8, b + (0.045 - b) * st * 0.8
            d = ss(0.40, 0.80, sprow[x]) * 0.45 + 0.03
            if rng.random() < d * 0.5:
                r, g, b = _blood_mix(r, g, b, rng.uniform(0.45, 0.95), rng.uniform(0.26, 0.40))
            k = 1.0
            if ly < 2:
                k = 0.25                                  # gap between boards
            elif ly == 2 or ly == bh - 1:
                k = 0.72
            for jx in joints:
                dj = abs(x - jx)
                if min(dj, size - dj) < 1.5:
                    k *= 0.35
            img.setXel(x, y, _clamp(r * k), _clamp(g * k), _clamp(b * k))
    _speck_blobs(img, rng, speck, 180)
    return img


def _gen_house_ceiling(roof_tex, seed=313):
    W = _w()
    rng = random.Random(seed)
    ss = W._smoothstep
    img = PNMImage()
    roof_tex.store(img)
    size = img.getXSize()
    stain = W._fbm_field(size, size, 3, 3, 4, rng)
    speck = W._fbm_field(size, size, 5, 5, 3, rng)
    out = PNMImage(size, size, 3)
    for y in range(size):
        strow, sprow = stain[y], speck[y]
        for x in range(size):
            r, g, b = img.getXel(x, y)
            r, g, b = r * 0.70, g * 0.62, b * 0.56
            s = strow[x]
            if s > 0.64:                                 # water stains with a dark rim
                k = 0.80 if s > 0.655 else 0.58
                r, g, b = r * k, g * k * 0.95, b * k * 0.88
            d = ss(0.45, 0.85, sprow[x]) * 0.25 + 0.015
            if rng.random() < d * 0.5:
                r, g, b = _blood_mix(r, g, b, rng.uniform(0.4, 0.9), rng.uniform(0.22, 0.34))
            out.setXel(x, y, _clamp(r), _clamp(g), _clamp(b))
    return out


def _gen_dirty_paint(size=128, seed=55, base=(0.66, 0.64, 0.60), speckle=0.12):
    """Old painted wood / plaster for frames and the cabinet."""
    W = _w()
    rng = random.Random(seed)
    ss = W._smoothstep
    big = W._fbm_field(size, size, 3, 3, 3, rng)
    grain = W._fbm_field(size, size, 2, 24, 2, rng)
    grime = W._fbm_field(size, size, 4, 4, 3, rng)
    img = PNMImage(size, size, 3)
    for y in range(size):
        for x in range(size):
            v = 1.0 + 0.16 * (big[y][x] - 0.5) + 0.10 * (grain[y][x] - 0.5)
            k = v * (1.0 - 0.42 * ss(0.5, 0.82, grime[y][x]))
            r, g, b = base[0] * k, base[1] * k, base[2] * k
            if rng.random() < speckle * (0.3 + grime[y][x]):
                r, g, b = _blood_mix(r, g, b, rng.uniform(0.4, 0.9), rng.uniform(0.26, 0.38))
            img.setXel(x, y, _clamp(r), _clamp(g), _clamp(b))
    return img


def _gen_fabric(size=128, seed=77):
    """Stained, faded patterned upholstery."""
    W = _w()
    rng = random.Random(seed)
    ss = W._smoothstep
    pattern = W._fbm_field(size, size, 4, 4, 3, rng)
    stain = W._fbm_field(size, size, 3, 3, 3, rng)
    speck = W._fbm_field(size, size, 5, 5, 2, rng)
    img = PNMImage(size, size, 3)
    for y in range(size):
        for x in range(size):
            weave = 0.035 * math.sin(x * 2.1) * math.sin(y * 2.1) + rng.uniform(-0.03, 0.03)
            swirl = 0.5 + 0.5 * math.sin(pattern[y][x] * 34.0)
            v = 0.52 + weave - 0.10 * ss(0.55, 0.9, swirl)
            r, g, b = v * 1.0, v * 0.90, v * 0.84
            st = ss(0.58, 0.85, stain[y][x])
            r, g, b = r * (1 - 0.45 * st), g * (1 - 0.52 * st), b * (1 - 0.55 * st)
            if rng.random() < ss(0.35, 0.8, speck[y][x]) * 0.32 + 0.03:
                r, g, b = _blood_mix(r, g, b, rng.uniform(0.4, 0.95), rng.uniform(0.28, 0.42))
            img.setXel(x, y, _clamp(r), _clamp(g), _clamp(b))
    return img


def _gen_plaid(size=64, seed=81):
    rng = random.Random(seed)
    cols = ((0.68, 0.60, 0.48), (0.42, 0.09, 0.07), (0.20, 0.12, 0.10), (0.55, 0.18, 0.12))
    bands = [0, 0, 0, 1, 1, 0, 2, 0, 0, 3, 3, 3, 0, 0, 2, 2]

    def band(i):
        return cols[bands[(i // 4) % len(bands)]]

    img = PNMImage(size, size, 3)
    for y in range(size):
        for x in range(size):
            a, b2 = band(x), band(y)
            r, g, b = (a[0] + b2[0]) * 0.5, (a[1] + b2[1]) * 0.5, (a[2] + b2[2]) * 0.5
            k = 0.85 + rng.uniform(-0.08, 0.08)
            img.setXel(x, y, _clamp(r * k), _clamp(g * k), _clamp(b * k))
    return img


def _gen_glass(size=128, seed=91):
    """Dark night glass smeared with blood and grime."""
    W = _w()
    rng = random.Random(seed)
    ss = W._smoothstep
    smear = W._fbm_field(size, size, 3, 3, 4, rng)
    speck = W._fbm_field(size, size, 6, 6, 3, rng)
    img = PNMImage(size, size, 3)
    for y in range(size):
        for x in range(size):
            v = 0.10 + 0.05 * (y / size) + rng.uniform(-0.01, 0.01)
            r, g, b = v * 0.92, v * 0.97, v * 1.05
            s = ss(0.42, 0.75, smear[y][x])
            r, g, b = r + (0.30 - r) * s * 0.75, g + (0.05 - g) * s * 0.75, b + (0.04 - b) * s * 0.75
            if rng.random() < ss(0.3, 0.8, speck[y][x]) * 0.5 + 0.05:
                r, g, b = _blood_mix(r, g, b, rng.uniform(0.5, 1.0), rng.uniform(0.22, 0.40))
            img.setXel(x, y, _clamp(r), _clamp(g), _clamp(b))
    return img


def _gen_rug(size=128, seed=61):
    W = _w()
    rng = random.Random(seed)
    ss = W._smoothstep
    wear = W._fbm_field(size, size, 3, 3, 3, rng)
    stain = W._fbm_field(size, size, 3, 3, 3, rng)
    img = PNMImage(size, size, 3)
    for y in range(size):
        for x in range(size):
            e = min(x, y, size - 1 - x, size - 1 - y)
            if e < 5:
                r, g, b = 0.30, 0.10, 0.08
            elif e < 14:
                r, g, b = (0.50, 0.40, 0.28) if (x // 6 + y // 6) % 2 else (0.36, 0.12, 0.09)
            else:
                cx, cy = x - size / 2, y - size / 2
                ring = 0.5 + 0.5 * math.sin(math.hypot(cx, cy * 1.4) * 0.35)
                r, g, b = 0.38 + 0.10 * ring, 0.16 + 0.05 * ring, 0.12 + 0.03 * ring
            k = 1.0 - 0.35 * ss(0.5, 0.8, wear[y][x]) + rng.uniform(-0.05, 0.05)
            r, g, b = r * k, g * k, b * k
            st = ss(0.6, 0.82, stain[y][x])
            r, g, b = r * (1 - 0.5 * st), g * (1 - 0.6 * st), b * (1 - 0.6 * st)
            img.setXel(x, y, _clamp(r), _clamp(g), _clamp(b))
    return img


def _gen_crt(size=64, seed=5):
    rng = random.Random(seed)
    img = PNMImage(size, size, 3)
    for y in range(size):
        for x in range(size):
            cx, cy = (x - size / 2) / (size / 2), (y - size / 2) / (size / 2)
            d = math.hypot(cx * 0.9, cy)
            v = 0.09 + 0.07 * max(0.0, 1.0 - d) + (0.015 if y % 3 == 0 else 0.0) + rng.uniform(-0.015, 0.015)
            if 0.15 < cx < 0.55 and -0.75 < cy < -0.45:
                v += 0.05  # dull reflection
            img.setXel(x, y, _clamp(v * 0.85), _clamp(v), _clamp(v * 0.92))
    return img


# ---- blood decals (RGBA) -----------------------------------------------------------------------
def _new_alpha(size):
    return [0.0] * (size * size)


def _stamp(alpha, size, cx, cy, rad, val=1.0):
    for yy in range(max(0, int(cy - rad - 1)), min(size, int(cy + rad + 2))):
        for xx in range(max(0, int(cx - rad - 1)), min(size, int(cx + rad + 2))):
            a = _clamp(rad + 0.5 - math.hypot(xx + 0.5 - cx, yy + 0.5 - cy)) * val
            i = yy * size + xx
            if a > alpha[i]:
                alpha[i] = a


def _blob(alpha, size, cx, cy, rad, rng, wobble=0.22, stretch=1.0):
    waves = [(k, rng.uniform(0.3, 1.0) * wobble / k ** 0.5, rng.uniform(0, 6.283)) for k in range(2, 10)]
    reach = rad * (1.0 + wobble * 2.2)
    for yy in range(max(0, int(cy - reach)), min(size, int(cy + reach) + 1)):
        for xx in range(max(0, int(cx - reach * stretch)), min(size, int(cx + reach * stretch) + 1)):
            dx, dy = (xx + 0.5 - cx) / stretch, yy + 0.5 - cy
            d = math.hypot(dx, dy)
            th = math.atan2(dy, dx)
            r = rad * (1.0 + sum(a * math.sin(k * th + p) for k, a, p in waves))
            a = _clamp(r + 0.5 - d)
            i = yy * size + xx
            if a > alpha[i]:
                alpha[i] = a


def _alpha_to_image(alpha, size, rng, base=(0.34, 0.035, 0.03), max_a=0.94):
    W = _w()
    tone = W._fbm_field(size, size, 4, 4, 2, rng)
    img = PNMImage(size, size, 4)
    for y in range(size):
        for x in range(size):
            a = alpha[y * size + x]
            k = 0.72 + 0.45 * tone[y][x]
            img.setXelA(x, y, _clamp(base[0] * k), _clamp(base[1] * k), _clamp(base[2] * k), a * max_a)
    return img


def _gen_splat(size=128, seed=11):
    rng = random.Random(seed)
    al = _new_alpha(size)
    c = size / 2
    rad = size * 0.2
    _blob(al, size, c, c, rad, rng, wobble=0.25)
    for _ in range(42):
        ang = rng.uniform(0, 6.283)
        dist = rad * rng.uniform(1.0, 2.25)
        r = max(0.8, rad * rng.uniform(0.03, 0.16) * (2.3 - dist / rad) / 1.3)
        x, y = c + math.cos(ang) * dist, c + math.sin(ang) * dist
        _stamp(al, size, x, y, r)
        if rng.random() < 0.4:  # a streak flung outward
            for t in range(1, 6):
                _stamp(al, size, x - math.cos(ang) * t * r * 0.8, y - math.sin(ang) * t * r * 0.8, r * (1 - t * 0.12))
    return _alpha_to_image(al, size, rng)


def _gen_drips(size=128, seed=12):
    rng = random.Random(seed)
    al = _new_alpha(size)
    ss = _w()._smoothstep
    band_bottom = {}
    for x in range(6, size - 6):
        taper = ss(6, 26, x) * ss(size - 6, size - 26, x)
        top = 10 + 3.0 * math.sin(x * 0.11) + rng.uniform(-1, 1)
        th = (7 + 9 * (0.5 + 0.5 * math.sin(x * 0.07 + 1.3))) * taper
        for y in range(int(top), int(top + th) + 1):
            if 0 <= y < size:
                al[y * size + x] = max(al[y * size + x], _clamp(top + th - y + 0.5))
        band_bottom[x] = top + th
    for _ in range(rng.randint(5, 8)):
        x = rng.uniform(16, size - 16)
        w = rng.uniform(1.4, 3.2)
        y0 = band_bottom.get(int(x), 20) - 1
        length = rng.uniform(25, size - y0 - 10)
        steps = int(length)
        for t in range(steps):
            f = t / max(1, steps)
            _stamp(al, size, x + math.sin(t * 0.09) * 0.8, y0 + t, w * (1.0 - 0.35 * f))
        _stamp(al, size, x, y0 + steps, w * 1.25)
    return _alpha_to_image(al, size, rng)


def _gen_hand_smear(size=128, seed=13):
    """A bloody hand dragged along the wall: a palm and four finger streaks fading out."""
    rng = random.Random(seed)
    al = _new_alpha(size)
    noise = _w()._noise_field(size, 1, 16, 1, rng)[0]
    for i in range(4):
        y = 38 + i * 13 + rng.uniform(-2, 2)
        end = rng.uniform(96, 120)
        w0 = rng.uniform(3.2, 4.2)
        x = 22.0
        while x < end:
            f = (x - 22) / (end - 22)
            fade = (1.0 - f) ** 0.7 * (0.55 + 0.45 * noise[int(x) % size])
            _stamp(al, size, x, y + f * f * 9.0, w0 * (1.0 - 0.5 * f), fade)
            x += 0.7
    _blob(al, size, 22, 60, 15, rng, wobble=0.12, stretch=0.75)
    return _alpha_to_image(al, size, rng)


def _gen_pool(size=128, seed=14):
    rng = random.Random(seed)
    al = _new_alpha(size)
    c = size / 2
    _blob(al, size, c, c, size * 0.24, rng, wobble=0.3)
    for _ in range(4):
        ang = rng.uniform(0, 6.283)
        _blob(al, size, c + math.cos(ang) * size * 0.26, c + math.sin(ang) * size * 0.26, size * rng.uniform(0.06, 0.1), rng)
    for _ in range(16):
        ang = rng.uniform(0, 6.283)
        d = size * rng.uniform(0.33, 0.46)
        _stamp(al, size, c + math.cos(ang) * d, c + math.sin(ang) * d, rng.uniform(0.8, 2.6))
    return _alpha_to_image(al, size, rng, base=(0.24, 0.02, 0.018), max_a=0.96)


def _pack_texture(name, ts, clamp=False):
    """A texture from texture_pack.py (None without that file). TEXTURE_DETAIL 1 halves the big ones."""
    try:
        import texture_pack
        img = texture_pack.image(name)
    except Exception as e:
        print(f"[textures] texture_pack.py: {e}")
        return None
    if img is None:
        return None
    if ts < 2 and img.getXSize() >= 1024:
        small = PNMImage(img.getXSize() // 2, img.getYSize() // 2, img.getNumChannels())
        small.gaussianFilterFrom(1.0, img)
        img = small
    return _texture(f"pack_{name}", img, clamp=clamp)


def make_house_textures(world):
    """Sets world.plaster_tex, house_floor_tex, house_ceiling_tex, paint_tex, fabric_tex, plaid_tex,
    glass_tex, rug_tex, crt_tex, blood_wall_texs (list) and blood_floor_tex; with texture_pack.py
    also tile_oct_tex, tile_bath_tex, wood_grey_tex, wood_brown_tex, porcelain_tex, spatter_tex,
    cobweb_tex, a new door_tex, and world.GRANNY_LOOK = True."""
    global SKIRTING, PLASTER_TILE
    ts = getattr(world, "TEX_SCALE", 1)   # main.py's TEXTURE_DETAIL (the cache keeps one size at a time)

    def pick(pack_name, fallback, clamp=False):
        tex = _pack_texture(pack_name, ts, clamp)
        return fallback() if tex is None else tex

    world.plaster_tex = pick("plaster", lambda: _texture("plaster", _cached("plaster", 512 * ts, 3,
                                                                           lambda: _gen_plaster(512 * ts))))
    world.GRANNY_LOOK = world.plaster_tex.getName() == "pack_plaster"
    if world.GRANNY_LOOK:   # the packed plaster is twice as wide as it is high: it spans 6 m of wall
        PLASTER_TILE = 3.0 * world.plaster_tex.getXSize() / max(1, world.plaster_tex.getYSize())
    world.house_floor_tex = pick("floor", lambda: _texture("house_floor", _cached(
        "house_floor", 256 * ts, 3, lambda: _gen_house_floor(256 * ts))))
    world.house_ceiling_tex = pick("ceiling", lambda: _texture(
        "house_ceiling", _cached("house_ceiling", 256, 3, lambda: _gen_house_ceiling(world.roof_tex))))
    world.paint_tex = pick("paint", lambda: _texture("dirty_paint", _cached("dirty_paint", 128, 3, _gen_dirty_paint)))
    world.fabric_tex = pick("fabric", lambda: _texture("fabric", _cached("fabric", 128, 3, _gen_fabric)))
    world.tile_oct_tex = pick("tile_oct", lambda: world.paint_tex)
    world.tile_bath_tex = pick("tile_bath", lambda: world.paint_tex)
    world.wood_grey_tex = pick("wood_grey", lambda: world.roof_tex)
    world.wood_brown_tex = pick("wood_brown", lambda: world.roof_tex)
    world.porcelain_tex = pick("porcelain", lambda: world.paint_tex)
    world.cobweb_tex = _pack_texture("cobweb", ts, clamp=True)
    door = _pack_texture("door", ts, clamp=True)
    if door is not None:
        world.door_tex = door
    if world.GRANNY_LOOK:
        SKIRTING = (0.66, 0.60, 0.54, 1)   # worn brown (the wood_brown texture carries the colour)
    world.plaid_tex = _texture("plaid", _cached("plaid", 64, 3, _gen_plaid))
    world.glass_tex = _texture("bloody_glass", _cached("bloody_glass", 128, 3, _gen_glass))
    world.rug_tex = _texture("rug", _cached("rug", 128, 3, _gen_rug))
    world.crt_tex = _texture("crt", _cached("crt", 64, 3, _gen_crt))
    world.blood_wall_texs = {
        "splat": _texture("blood_splat", _cached("blood_splat", 128, 4, _gen_splat), clamp=True),
        "drips": _texture("blood_drips", _cached("blood_drips", 128, 4, _gen_drips), clamp=True),
        "hand": _texture("blood_hand", _cached("blood_hand", 128, 4, _gen_hand_smear), clamp=True),
    }
    world.blood_floor_tex = _texture("blood_pool", _cached("blood_pool", 128, 4, _gen_pool), clamp=True)
    world.spatter_tex = pick("spatter", lambda: world.blood_wall_texs["splat"], clamp=True)


# =================================================================================================
# blood on walls and floors
# =================================================================================================
def _layer_bounds(world):
    if world._layer is world.basement_root:
        return (-23.0, 23.0, 17.0, 33.0)
    return (-23.0, 23.0, -19.0, 17.0)  # ground floor and first floor


def wall_decals(world, cx, cy, w_x, w_y, wall_h, horizontal):
    """A few blood marks on both sides of a wall (not on the hidden outside faces)."""
    bx0, bx1, by0, by1 = _layer_bounds(world)
    spots = [(s[1], s[2]) for s in world.WALL_SPOTS + getattr(world, "UPPER_WALL_SPOTS", ())]
    spots += [(w[0], w[1]) for w in getattr(world, "UPPER_WINDOWS_XY", ())]
    if horizontal:
        faces = ((Vec3(0, 1, 0), cy + w_y * 0.5, cx - w_x * 0.5, w_x), (Vec3(0, -1, 0), cy - w_y * 0.5, cx - w_x * 0.5, w_x))
    else:
        faces = ((Vec3(1, 0, 0), cx + w_x * 0.5, cy - w_y * 0.5, w_y), (Vec3(-1, 0, 0), cx - w_x * 0.5, cy - w_y * 0.5, w_y))
    for normal, plane, start, length in faces:
        probe = (cx + normal.x * (w_x * 0.5 + 0.3), cy + normal.y * (w_y * 0.5 + 0.3))
        if not (bx0 < probe[0] < bx1 and by0 < probe[1] < by1) or length < 1.8:
            continue
        right = _right_of(normal)
        placed = []
        for _ in range(int(length / 5.0 + random.random())):
            for _try in range(6):
                kind = random.choice(("splat", "splat", "drips", "hand"))
                size = {"splat": random.uniform(0.9, 1.5), "drips": random.uniform(1.3, 2.0),
                        "hand": random.uniform(0.9, 1.25)}[kind]
                t = random.uniform(0.6 + size * 0.5, length - 0.6 - size * 0.5) if length > size + 1.2 else None
                if t is None:
                    break
                if horizontal:
                    px, py = start + t, plane
                    cross = any(abs(px - X) < size * 0.5 + 0.5 for X in (-7.0, 7.0))
                else:
                    px, py = plane, start + t
                    cross = any(abs(py - Y) < size * 0.5 + 0.5 for Y in (-1.0, 17.0))
                near = any(math.hypot(px - ax, py - ay) < 1.2 + size * 0.5 for ax, ay in WALL_THINGS + tuple(spots))
                near = near or any(abs(t - q) < (size + qs) * 0.5 + 0.2 for q, qs in placed)
                if cross or near:
                    continue
                if kind == "drips":
                    zc = min(wall_h - 0.25, random.uniform(3.2, 3.9)) - size * 0.5
                elif kind == "hand":
                    zc = random.uniform(0.9, 1.6)
                else:
                    zc = random.uniform(0.9, min(2.6, wall_h - size * 0.5 - 0.1))
                center = Vec3(px, py, zc) + normal * 0.012
                _decal(world._layer, f"blood_{kind}", center, right, UP, normal, size, size,
                       world.blood_wall_texs[kind])
                placed.append((t, size))
                break


def floor_decals(world):
    """Blood pools in every room and a dragged trail across the Living Room to the cellar door."""
    house = ((-22.0, -8.0, -18.0, -2.0), (-6.0, 6.0, -18.0, -2.0), (-22.0, -8.0, 0.0, 16.0),
             (-6.0, 6.0, 0.0, 16.0), (8.0, 22.0, 0.0, 16.0))
    for x0, x1, y0, y1 in house:
        for _ in range(random.randint(2, 3)):
            _floor_mark(world.root, world.blood_floor_tex, random.uniform(x0, x1), random.uniform(y0, y1),
                        random.uniform(0.9, 1.6), random.uniform(0, 360))
    for _ in range(3):  # cellar, away from the stairs
        x = random.choice((random.uniform(-21.0, -3.0), random.uniform(3.0, 21.0)))
        _floor_mark(world.basement_root, world.blood_floor_tex, x, random.uniform(24.0, 31.0),
                    random.uniform(1.0, 1.8), random.uniform(0, 360))
    # trail: something was dragged from the hall door to the cellar door
    y = 0.6
    while y < 16.0:
        x = 0.35 * math.sin(y * 0.45)
        _floor_mark(world.root, world.blood_wall_texs["hand"], x, y + 0.6, 1.25, 90.0 + random.uniform(-8, 8),
                    aspect=0.55)
        y += 1.15


def _floor_mark(parent, tex, x, y, size, heading, aspect=1.0):
    a = math.radians(heading)
    right = Vec3(math.cos(a), math.sin(a), 0)
    up = Vec3(-math.sin(a), math.cos(a), 0)
    return _decal(parent, "floor_blood", Vec3(x, y, 0.006), right, up, UP, size, size * aspect, tex)


# =================================================================================================
# windows, furniture, bulbs
# =================================================================================================
def _box(world, parent, name, pos, scale, color, tex=None, tex_scale=(1.0, 1.0)):
    W = _w()
    node = W.create_3d_box_node(name, parent, color=color)
    node.setPos(pos)
    node.setScale(scale)
    if tex is not None:
        node.setTexture(tex)
        node.setTexScale(W.TextureStage.getDefault(), *tex_scale)
    return node


def build_windows(world, windows=WINDOWS, parent=None):
    """Bloody windows on the wall surfaces in `windows` (x, y, inward normal) of a layer."""
    paint = (0.60, 0.58, 0.54, 1)
    parent = parent if parent is not None else world.root
    for x, y, nx, ny in windows:
        n = Vec3(nx, ny, 0)
        right = _right_of(n)
        root = parent.attachNewNode("window")
        root.setPos(x, y, WINDOW_Z)
        root.setH(math.degrees(math.atan2(n.x, -n.y)))  # local -Y faces into the room
        w, h, t, d = WINDOW_W, WINDOW_H, 0.10, 0.10
        center = Vec3(x, y, WINDOW_Z) + n * 0.02
        _decal(parent, "window_glass", center, right, UP, n, w, h, world.glass_tex, blend=False)
        for name, pos, scale in (
            ("frame_top", (0, -d * 0.5, h * 0.5), (w + 2 * t, d, t)),
            ("frame_bottom", (0, -d * 0.5, -h * 0.5), (w + 2 * t, d, t)),
            ("frame_left", (-w * 0.5, -d * 0.5, 0), (t, d, h)),
            ("frame_right", (w * 0.5, -d * 0.5, 0), (t, d, h)),
            ("mullion_v", (0, -d * 0.4, 0), (0.05, d * 0.8, h)),
            ("mullion_h", (0, -d * 0.4, 0), (w, d * 0.8, 0.05)),
            ("sill", (0, -0.12, -h * 0.5 - 0.06), (w + 0.35, 0.24, 0.06)),
        ):
            _box(world, root, name, Vec3(*pos), scale, paint, world.paint_tex)


def _place(world, name, x, y, heading):
    root = world.root.attachNewNode(name)
    root.setPos(x, y, 0)
    root.setH(heading)
    return root


def _upholstered(world, root, length, depth, arm=0.24, back_h=0.62, seats=3):
    fab, fab_dark = (0.82, 0.78, 0.76, 1), (0.66, 0.62, 0.60, 1)
    leg = (0.16, 0.11, 0.08, 1)
    tx = (length / 1.2, 1.0)
    _box(world, root, "base", Vec3(0, 0, 0.27), (length, depth, 0.30), fab_dark, world.fabric_tex, tx)
    inner = length - 2 * arm
    for i in range(seats):
        cw = inner / seats
        x = -inner * 0.5 + cw * (i + 0.5)
        _box(world, root, "seat", Vec3(x, 0.06, 0.50), (cw - 0.025, depth - 0.26, 0.17), fab, world.fabric_tex, (0.8, 0.8))
        bc = _box(world, root, "back_cushion", Vec3(x, -depth * 0.5 + 0.27, 0.78), (cw - 0.03, 0.20, 0.42), fab,
                  world.fabric_tex, (0.8, 0.8))
        bc.setP(-8)
    _box(world, root, "back", Vec3(0, -depth * 0.5 + 0.1, 0.42 + back_h * 0.5), (length, 0.2, back_h + 0.24),
         fab_dark, world.fabric_tex, tx)
    for sx in (-1, 1):
        _box(world, root, "arm", Vec3(sx * (length * 0.5 - arm * 0.5), 0.0, 0.40), (arm, depth, 0.56), fab,
             world.fabric_tex, (0.6, 1.0))
        _box(world, root, "arm_roll", Vec3(sx * (length * 0.5 - arm * 0.5), 0.02, 0.70), (arm + 0.04, depth - 0.02, 0.09),
             fab, world.fabric_tex, (0.6, 1.0))
        for sy in (-1, 1):
            _box(world, root, "leg", Vec3(sx * (length * 0.5 - 0.08), sy * (depth * 0.5 - 0.08), 0.06),
                 (0.07, 0.07, 0.12), leg)


def _vlathe(parent, name, profile, color, tex=None, seg=18):
    """Round thing standing up: profile [(z, radius), ...] bottom to top. UV wraps around."""
    m = Mesh(name)
    for (z0, r0), (z1, r1) in zip(profile, profile[1:]):
        for i in range(seg):
            a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
            p00 = Vec3(math.cos(a0) * r0, math.sin(a0) * r0, z0)
            p10 = Vec3(math.cos(a1) * r0, math.sin(a1) * r0, z0)
            p01 = Vec3(math.cos(a0) * r1, math.sin(a0) * r1, z1)
            am = (a0 + a1) * 0.5
            slope = (r0 - r1) / max(1e-6, math.hypot(z1 - z0, r1 - r0))
            nrm = Vec3(math.cos(am), math.sin(am), slope)
            nrm.normalize()
            u0, u1 = i / seg * 3.0, (i + 1) / seg * 3.0
            m.quad(p00, p10 - p00, p01 - p00, nrm, color, u0, u1)
    node = m.node(parent)
    node.setTwoSided(True)
    if tex is not None:
        node.setTexture(tex)
    return node


def build_living_room(world):
    """Sofa under the painting, an armchair, an old TV on a cabinet, a floor lamp and a rug.
    All kept off the straight walking lines between the Living Room's doors."""
    cols = world.colliders
    # rug in the middle of the room (flat)
    rug = Mesh("rug")
    rug.grid(Vec3(-1.8, 8.4, 0.004), Vec3(1, 0, 0), Vec3(0, 1, 0), 3.6, 2.4, UP, (0.9, 0.9, 0.9, 1),
             lambda p, a, b: (a / 3.6, b / 2.4), step=0.6)
    rug.node(world.root).setTexture(world.rug_tex)

    sofa = _place(world, "sofa", -6.12, 8.0, -90.0)        # back to the west wall, faces east
    _upholstered(world, sofa, 2.3, 0.95)
    cols.append((-6.62, -5.62, 6.82, 9.18))

    chair = _place(world, "armchair", -5.1, 11.7, -110.0)  # angled toward the room
    _upholstered(world, chair, 1.05, 0.92, arm=0.22, seats=1)
    cols.append((-5.74, -4.46, 11.06, 12.34))

    # cabinet + old TV against the east wall, facing west
    cab = _place(world, "tv_cabinet", 6.27, 11.0, 90.0)
    paint = (0.70, 0.68, 0.64, 1)
    _box(world, cab, "cabinet", Vec3(0, 0, 0.38), (1.4, 0.55, 0.72), paint, world.paint_tex, (1.2, 0.8))
    _box(world, cab, "cabinet_top", Vec3(0, 0.0, 0.755), (1.46, 0.6, 0.04), paint, world.paint_tex, (1.2, 0.4))
    for sx in (-0.34, 0.34):
        _box(world, cab, "drawer", Vec3(sx, 0.285, 0.40), (0.62, 0.02, 0.50), (0.55, 0.53, 0.50, 1), world.paint_tex)
        _box(world, cab, "knob", Vec3(sx, 0.31, 0.52), (0.05, 0.04, 0.05), (0.18, 0.15, 0.12, 1))
    tv_c = (0.20, 0.19, 0.18, 1)
    _box(world, cab, "tv", Vec3(0, -0.02, 1.07), (0.80, 0.56, 0.60), tv_c, world.paint_tex, (0.6, 0.6))
    _box(world, cab, "tv_back", Vec3(0, -0.34, 1.05), (0.56, 0.22, 0.44), tv_c)
    screen = Mesh("tv_screen")
    screen.grid(Vec3(-0.30, 0.265, 0.84), Vec3(1, 0, 0), Vec3(0, 0, 1), 0.52, 0.42, Vec3(0, 1, 0), (1, 1, 1, 1),
                lambda p, a, b: (a / 0.52, b / 0.42), step=0.3)
    screen.node(cab).setTexture(world.crt_tex)
    for kz in (1.20, 1.08):
        _box(world, cab, "tv_knob", Vec3(0.32, 0.27, kz), (0.05, 0.03, 0.05), (0.08, 0.08, 0.08, 1))
    for sgn in (-1, 1):  # rabbit-ear antenna
        ant = _box(world, cab, "antenna", Vec3(sgn * 0.12, -0.05, 1.62), (0.012, 0.012, 0.62), (0.15, 0.15, 0.15, 1))
        ant.setR(sgn * 25)
    cols.append((5.95, 6.62, 10.25, 11.75))

    # floor lamp with a faded plaid shade
    lamp = _place(world, "floor_lamp", -6.2, 9.85, 0.0)
    metal = (0.14, 0.12, 0.11, 1)
    _vlathe(lamp, "lamp_base", [(0.0, 0.17), (0.04, 0.17), (0.06, 0.04)], metal)
    _vlathe(lamp, "lamp_pole", [(0.05, 0.018), (1.55, 0.018)], metal, seg=8)
    _vlathe(lamp, "lamp_shade", [(1.38, 0.26), (1.72, 0.15)], (0.95, 0.92, 0.88, 1), world.plaid_tex)
    cols.append((-6.42, -5.98, 9.63, 10.07))


def hanging_bulb(world, x, y, ceiling_z, drop=0.85):
    """A bare bulb on a cord (replaces the old bright light panels)."""
    root = world._layer.attachNewNode("hanging_bulb")
    root.setPos(x, y, ceiling_z - 0.3)
    _box(world, root, "cord", Vec3(0, 0, -drop * 0.5), (0.015, 0.015, drop), (0.06, 0.06, 0.06, 1))
    _vlathe(root, "socket", [(-drop - 0.08, 0.035), (-drop, 0.035), (-drop + 0.02, 0.02)], (0.12, 0.11, 0.10, 1), seg=10)
    _vlathe(root, "bulb", [(-drop - 0.26, 0.0), (-drop - 0.24, 0.05), (-drop - 0.18, 0.075), (-drop - 0.12, 0.06),
                           (-drop - 0.08, 0.03)], (0.55, 0.52, 0.42, 1), seg=12)
    return root