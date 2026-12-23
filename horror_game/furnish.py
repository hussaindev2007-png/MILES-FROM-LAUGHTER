"""furnish.py - every room of the haveli dressed like Granny's house (used by world.py and
upper_floor.py).

- Tiled floors: octagon tiles in the Kitchen, small bloody square tiles in the upstairs Bathroom.
- Old blood sprayed over the Bathroom walls, less in the Kitchen and the bedrooms.
- Cobwebs in the corners under the ceiling.
- Furniture and junk along the walls of every room (shelves with jars, kitchen units, fridge,
  stove, table and chairs, wardrobes, beds, sinks, toilet, barrels, crates, boxes, sheets over
  old furniture, a doll in a rocking chair, pictures...).

Everything stands against a wall. A small planner checks every piece before it is placed: never in
a doorway or the room a door needs, never on the walking line from a door to the middle of the
room (where items lie and the monsters walk), never in front of a hiding place, the fuse-box /
code / safe spots, a window (tall things), a picture or skeleton on the wall, the stairs or where
you wake up. A piece that does not fit is left out (DEBUG = True prints which and why). Things you
can bump into get a collision box. Each room's furniture is flattened into a few meshes (fast).

Needs the Granny textures (texture_pack.py); without them it does nothing (FURNISH is ignored).
"""
import math
import random

from panda3d.core import Vec3

import house_look as HL

FURNISH = True          # False = the rooms stay as they were (only the new textures)
DEBUG = False           # True = print every piece that was left out, and why

UP = Vec3(0, 0, 1)

# inner faces of the walls of each room: (x0, x1, y0, y1)
GROUND_ROOMS = {
    "Store Room": (-22.6, -7.35, -18.6, -1.35),
    "Entrance Hall": (-6.65, 6.65, -18.6, -1.35),
    "Kitchen": (-22.6, -7.35, -0.65, 16.65),
    "Living Room": (-6.65, 6.65, -0.65, 16.65),
    "Bedroom/Bath": (7.35, 22.6, -0.65, 16.65),
}
CELLAR = (-22.6, 22.6, 17.35, 32.6)
UPPER_ROOMS = {
    "Study": (-22.6, -7.35, -18.6, -1.35),
    "Upper Landing": (-6.65, 6.65, -18.6, -1.35),
    "Bathroom": (7.35, 22.6, -18.6, -1.35),
    "Nursery": (-22.6, -7.35, -0.65, 16.65),
    "Gallery": (-6.65, 6.65, -0.65, 16.65),
    "Master Bedroom": (7.35, 22.6, -0.65, 16.65),
}
# the floor spots items are dropped on downstairs (World._spawn_items: room middle +-1.3 m)
GROUND_ITEM_SPOTS = ((0, -6), (0, 8), (-14, 8), (14, 8), (-14, -10), (0, 24))

# colours (the textures carry most of the colour; these only tint them)
WHITE = (1.0, 1.0, 1.0, 1)
GREY_WOOD = (0.95, 0.93, 0.90, 1)
DARK_WOOD = (0.62, 0.58, 0.55, 1)
BROWN = (0.92, 0.88, 0.84, 1)
PAINT = (1.0, 0.99, 0.97, 1)
ENAMEL = (1.0, 1.0, 0.98, 1)
IRON = (0.12, 0.115, 0.11, 1)
METAL = (0.30, 0.30, 0.31, 1)
BLACK = (0.05, 0.05, 0.05, 1)
CARDBOARD = (0.58, 0.47, 0.34, 1)
SHEET = (0.88, 0.87, 0.84, 1)


# =================================================================================================
# small helpers
# =================================================================================================
def _tb(W, parent, name, pos, size, color, tex=None, dens=1.0):
    """Box with the texture scaled to its size (dens = repeats per metre)."""
    ts = (max(size[0], size[1]) * dens, size[2] * dens) if tex is not None else (1.0, 1.0)
    return HL._box(W, parent, name, Vec3(*pos), size, color, tex, ts)


def _cyl(parent, name, z0, z1, r, color, tex=None, seg=10):
    return HL._vlathe(parent, name, [(z0, r), (z1, r), (z1, 0.0)], color, tex, seg=seg)


def _decal_on(parent, name, pos, normal, w, h, tex, color=WHITE, blend=True, flip=False):
    n = Vec3(*normal)
    right = HL._right_of(n)
    if flip:
        right = -right
    node = HL._decal(parent, name, Vec3(*pos) + n * 0.012, right, UP, n, w, h, tex, color, blend)
    if flip:
        node.setTwoSided(True)
    return node


# =================================================================================================
# the planner
# =================================================================================================
class Planner:
    def __init__(self, W, level, layer, rooms):
        self.W = W
        self.level = level
        self.layer = layer
        self.rooms = rooms
        self.cols = W.colliders      # the collider list of the level being built
        self.zones = []              # (x0, x1, y0, y1, why)
        self.circles = []            # (x, y, r, why, tall_only)
        self.skipped = []
        self.placed = 0
        self.roots = {}              # room -> node with that room's furniture (flattened at the end)
        doors = W.UPPER_DOORWAYS if level == 1 else W.DOORWAYS
        centers = self._centers()
        for name, d in doors.items():
            cx, cy, wd = d["cx"], d["cy"], d["width"]
            a, dep = wd * 0.5 + 0.9, 2.4
            if d["orientation"] == "h":
                self.zones.append((cx - a, cx + a, cy - dep, cy + dep, name))
                sides = ((cx, cy - 1.3), (cx, cy + 1.3))
            else:
                self.zones.append((cx - dep, cx + dep, cy - a, cy + a, name))
                sides = ((cx - 1.3, cy), (cx + 1.3, cy))
            for sx, sy in sides:   # the walking line from the door to the middle of the room
                room = self.room_at(sx, sy)
                if room is None or room not in centers:
                    continue
                mx, my = centers[room]
                steps = max(1, int(math.hypot(mx - sx, my - sy) / 0.5))
                for i in range(steps + 1):
                    t = i / steps
                    self.circles.append((sx + (mx - sx) * t, sy + (my - sy) * t, 1.05, f"path {name}", False))
        for room, (mx, my) in centers.items():
            self.circles.append((mx, my, 2.3, f"middle of {room}", False))
        if level == 0:
            for x, y in GROUND_ITEM_SPOTS:
                self.circles.append((x, y, 2.7, "item spot", False))
            sx, sy, _ = W.PLAYER_START
            self.circles.append((sx, sy, 2.0, "player start", False))
            # grand staircase + the floor in front of its bottom step; the cellar stairs and gate
            self.zones.append((W.UP_X0 - 1.3, W.UP_X1 + 0.2, W.UP_Y_TOP - 0.3, W.UP_Y_BOTTOM + 2.4, "grand stairs"))
            self.zones.append((-W.STAIR_HALF - 1.6, W.STAIR_HALF + 1.6, W.STAIR_Y0 - 0.5, W.STAIR_Y1 + 2.6, "cellar stairs"))
            self.zones.append((-W.GATE_HALF - 2.5, W.GATE_HALF + 2.5, W.GATE_Y - 3.5, W.GATE_Y + 1.0, "exit gate"))
            wall_spots = W.WALL_SPOTS
            windows = HL.WINDOWS
        else:
            import upper_floor as UF
            import rooftop as RT
            for pts in UF.ITEM_SPOTS.values():
                for x, y in pts:
                    self.circles.append((x, y, 1.4, "item spot", False))
            self.zones.append((W.UP_X0 - 1.4, W.UP_X1 + 0.2, W.UP_Y_TOP - 2.6, W.UP_Y_BOTTOM + 0.6, "stair top"))
            self.zones.append((RT.RS_X0 - 1.4, RT.RS_X1 + 1.4, RT.RS_Y_BOTTOM - 2.6, RT.RS_Y_TOP + 0.6, "roof stairs"))
            for _room, x, y, _hd in W.UPPER_SAFE_SPOTS:
                self.circles.append((x, y, 1.7, "safe spot", False))
            wall_spots = W.UPPER_WALL_SPOTS
            windows = UF.UPPER_WINDOWS
        for _room, x, y, hd in wall_spots:   # heading: the thing's back is to the room (-Y front)
            nx, ny = math.sin(math.radians(hd)), -math.cos(math.radians(hd))
            self.circles.append((x + nx * 0.8, y + ny * 0.8, 1.4, "fuse box / code spot", False))
        for wx, wy, _nx, _ny in windows:
            self.circles.append((wx, wy, 1.4, "window", True))
        for tx, ty in HL.WALL_THINGS:
            self.circles.append((tx, ty, 1.1, "picture on the wall", True))
        for s in getattr(W, "hide_spots", ()):
            if s.get("level", 0) == level and s.get("front") is not None:
                f = s["front"]
                self.circles.append((f.x, f.y, 1.3, f"hiding place {s.get('name')}", False))

    def _centers(self):
        out = {}
        for name, c in self.W.sections.items():
            if name in self.rooms and ((c.z > 1.0) == (self.level == 1)):
                out[name] = (c.x, c.y)
        if self.level == 0 and "Basement" in self.rooms:
            out["Basement"] = (0.0, 25.0)
        return out

    def room_at(self, x, y):
        for name, (x0, x1, y0, y1) in self.rooms.items():
            if x0 <= x <= x1 and y0 <= y <= y1:
                return name
        return None

    def why_not(self, r, tall):
        x0, x1, y0, y1 = r
        for c in self.cols:
            if c[0] < x1 - 0.03 and c[1] > x0 + 0.03 and c[2] < y1 - 0.03 and c[3] > y0 + 0.03:
                return f"hits {tuple(round(v, 2) for v in c[:4])}"
            cw, ch = c[1] - c[0], c[3] - c[2]
            if not (min(cw, ch) <= 0.85 and max(cw, ch) >= 1.5):      # furniture / pillar: keep a gap
                g = 0.45
                if c[0] < x1 + g and c[1] > x0 - g and c[2] < y1 + g and c[3] > y0 - g:
                    return f"too close to {tuple(round(v, 2) for v in c[:4])}"
        for zx0, zx1, zy0, zy1, why in self.zones:
            if zx0 < x1 and zx1 > x0 and zy0 < y1 and zy1 > y0:
                return why
        for cx, cy, rad, why, tall_only in self.circles:
            if tall_only and not tall:
                continue
            dx = max(x0 - cx, 0.0, cx - x1)
            dy = max(y0 - cy, 0.0, cy - y1)
            if dx * dx + dy * dy < rad * rad:
                return why
        return None

    def root_of(self, room):
        if room not in self.roots:
            self.roots[room] = self.layer.attachNewNode(f"furniture_{room}")
        return self.roots[room]

    def put(self, room, name, x, y, heading, piece, collide=True, jitter=0.0, quiet=False, check=True):
        """Place a piece (w, d, h, build) with its centre at x, y; heading 0 = its front faces +Y.
        check=False: part of a piece already placed (chairs round a table)."""
        w, d, h, build = piece
        if int(round(heading)) % 180 == 90:
            fx, fy = d, w
        else:
            fx, fy = w, d
        r = (x - fx * 0.5, x + fx * 0.5, y - fy * 0.5, y + fy * 0.5)
        why = self.why_not(r, h > 1.05) if check else None
        if why:
            if not quiet:
                self.skipped.append((room, name, why))
            return None
        node = self.root_of(room).attachNewNode(name)
        node.setPos(x, y, 0.0)
        node.setH(heading + (random.uniform(-jitter, jitter) if jitter else 0.0))
        build(self.W, node)
        if collide:
            self.cols.append(r)
        self.placed += 1
        return node

    def at_wall(self, room, side, ts, name, piece, collide=True, jitter=0.0, gap=0.03):
        """Back against the room's wall side ("N", "S", "E", "W"); tries each position t along the
        wall in turn and keeps the first one that fits."""
        x0, x1, y0, y1 = self.rooms[room]
        d = piece[1]
        for i, t in enumerate(ts):
            if side == "N":
                x, y, hd = t, y1 - d * 0.5 - gap, 180.0
            elif side == "S":
                x, y, hd = t, y0 + d * 0.5 + gap, 0.0
            elif side == "W":
                x, y, hd = x0 + d * 0.5 + gap, t, -90.0
            else:
                x, y, hd = x1 - d * 0.5 - gap, t, 90.0
            node = self.put(room, name, x, y, hd, piece, collide, jitter, quiet=i < len(ts) - 1)
            if node is not None:
                return node
        return None

    def corner(self, room, which, name, piece, collide=True, jitter=0.0, back="x"):
        """In a corner ("NE", "NW", "SE", "SW"), its back to the N/S wall (back="y") or E/W wall."""
        x0, x1, y0, y1 = self.rooms[room]
        w = piece[0]
        ns, ew = which[0], which[1]
        if back == "y":
            side = ns
            t = (x1 - w * 0.5 - 0.05) if ew == "E" else (x0 + w * 0.5 + 0.05)
        else:
            side = ew
            t = (y1 - w * 0.5 - 0.05) if ns == "N" else (y0 + w * 0.5 + 0.05)
        return self.at_wall(room, side, [t], name, piece, collide, jitter)

    def wall_thing(self, room, side, t, z, name, build, width=1.0, tall=True):
        """Something hung on a wall (picture, clock, shelf): no collision box, but it keeps clear of
        doors, windows and the fuse-box / code spots."""
        x0, x1, y0, y1 = self.rooms[room]
        half, dep = width * 0.5, 0.6     # the strip of floor in front of it
        if side == "N":
            x, y, hd = t, y1 - 0.02, 180.0
            r = (x - half, x + half, y1 - dep, y1 - 0.05)
        elif side == "S":
            x, y, hd = t, y0 + 0.02, 0.0
            r = (x - half, x + half, y0 + 0.05, y0 + dep)
        elif side == "W":
            x, y, hd = x0 + 0.02, t, -90.0
            r = (x0 + 0.05, x0 + dep, y - half, y + half)
        else:
            x, y, hd = x1 - 0.02, t, 90.0
            r = (x1 - dep, x1 - 0.05, y - half, y + half)
        why = None
        for zx0, zx1, zy0, zy1, zwhy in self.zones:
            if zx0 < r[1] and zx1 > r[0] and zy0 < r[3] and zy1 > r[2]:
                why = zwhy
        for cx, cy, rad, cwhy, _tall in self.circles:
            if cwhy.startswith(("window", "picture", "fuse", "safe", "hiding")):
                dx = max(r[0] - cx, 0.0, cx - r[1])
                dy = max(r[2] - cy, 0.0, cy - r[3])
                if dx * dx + dy * dy < (rad * 0.8) ** 2:
                    why = cwhy
        if z < 2.3:   # not hidden behind something tall standing there
            for c in self.cols:
                if c[0] < r[1] and c[1] > r[0] and c[2] < r[3] and c[3] > r[2]:
                    why = "furniture in front"
        if why:
            self.skipped.append((room, name, why))
            return None
        node = self.root_of(room).attachNewNode(name)
        node.setPos(x, y, z)
        node.setH(hd)
        build(self.W, node)
        self.W.wall_hung.append((x, y, self.level))   # lockdown.py hangs its paintings beside it
        self.placed += 1
        return node

    def finish(self, label):
        for room, node in self.roots.items():
            node.flattenStrong()
        if DEBUG:
            print(f"[furnish] {label}: {self.placed} pieces placed, {len(self.skipped)} left out")
            for room, name, why in self.skipped:
                print(f"    {room:15s} {name:22s} - {why}")


# =================================================================================================
# the pieces: each returns (width along the wall, depth, height, build(W, root)); front = +Y
# =================================================================================================
def shelf_unit(w=1.6, h=2.0, d=0.42, fill="pantry", seed=None):
    def build(W, root):
        rng = random.Random(seed)
        wood = W.wood_grey_tex
        for sx in (-1, 1):
            _tb(W, root, "side", (sx * (w * 0.5 - 0.025), 0, h * 0.5), (0.05, d, h), GREY_WOOD, wood, 1.2)
        _tb(W, root, "back", (0, -d * 0.5 + 0.015, h * 0.5), (w - 0.05, 0.03, h), DARK_WOOD, wood, 1.0)
        n = max(2, int(h / 0.48))
        for i in range(n + 1):
            z = 0.06 + (h - 0.1) * i / n
            _tb(W, root, "board", (0, 0.0, z), (w - 0.06, d - 0.02, 0.035), GREY_WOOD, wood, 1.2)
            if i == n:
                break
            _fill_shelf(W, root, rng, fill, w - 0.12, d, z + 0.02, min(0.40, (h - 0.1) / n - 0.06))
    return (w, d, h, build)


def _fill_shelf(W, root, rng, fill, width, d, z, space):
    x = -width * 0.5
    while x < width * 0.5 - 0.08:
        kind = rng.choice({"pantry": ("jar", "jar", "can", "can", "gap", "bottle", "box"),
                           "books": ("book", "book", "book", "book", "gap"),
                           "junk": ("box", "jar", "gap", "bottle", "can", "gap", "book"),
                           "toys": ("doll_head", "block", "block", "gap", "book"),
                           "bath": ("bottle", "bottle", "jar", "gap", "towel")}[fill])
        if kind == "gap":
            x += rng.uniform(0.08, 0.25)
            continue
        if kind == "jar":
            r = rng.uniform(0.045, 0.07)
            hh = min(space, rng.uniform(0.12, 0.22))
            col = rng.choice(((0.42, 0.40, 0.28, 1), (0.30, 0.22, 0.14, 1), (0.36, 0.12, 0.08, 1), (0.50, 0.48, 0.40, 1)))
            n = HL._vlathe(root, "jar", [(z, r * 0.8), (z + 0.01, r), (z + hh * 0.85, r), (z + hh * 0.9, r * 0.7),
                                         (z + hh, r * 0.7), (z + hh, 0.0)], col, seg=8)
            n.setPos(x + r, rng.uniform(-0.05, 0.05), 0)
            x += r * 2 + 0.03
        elif kind == "can":
            r = rng.uniform(0.035, 0.05)
            hh = min(space, rng.uniform(0.09, 0.14))
            col = rng.choice(((0.55, 0.15, 0.12, 1), (0.62, 0.58, 0.50, 1), (0.30, 0.34, 0.28, 1), (0.45, 0.40, 0.30, 1)))
            n = _cyl(root, "can", z, z + hh, r, col, seg=8)
            n.setPos(x + r, rng.uniform(-0.06, 0.06), 0)
            x += r * 2 + 0.02
        elif kind == "bottle":
            r = rng.uniform(0.03, 0.045)
            hh = min(space, rng.uniform(0.22, 0.32))
            col = rng.choice(((0.12, 0.20, 0.12, 1), (0.25, 0.14, 0.06, 1), (0.40, 0.42, 0.40, 1)))
            n = HL._vlathe(root, "bottle", [(z, r), (z + hh * 0.6, r), (z + hh * 0.75, r * 0.4), (z + hh, r * 0.35),
                                            (z + hh, 0.0)], col, seg=8)
            n.setPos(x + r, rng.uniform(-0.05, 0.05), 0)
            x += r * 2 + 0.03
        elif kind == "box":
            bw = rng.uniform(0.15, 0.3)
            bh = min(space, rng.uniform(0.10, 0.25))
            b = _tb(W, root, "box", (x + bw * 0.5, rng.uniform(-0.04, 0.04), z + bh * 0.5), (bw, d * 0.7, bh),
                    CARDBOARD, W.paint_tex)
            b.setH(rng.uniform(-6, 6))
            x += bw + 0.03
        elif kind == "book":
            bw = rng.uniform(0.035, 0.07)
            bh = min(space, rng.uniform(0.20, 0.30))
            col = rng.choice(((0.30, 0.10, 0.08, 1), (0.16, 0.17, 0.13, 1), (0.38, 0.31, 0.22, 1), (0.14, 0.11, 0.09, 1),
                              (0.45, 0.42, 0.36, 1)))
            b = _tb(W, root, "book", (x + bw * 0.5, rng.uniform(-0.02, 0.03), z + bh * 0.5), (bw, d * 0.72, bh), col)
            if rng.random() < 0.12:
                b.setR(rng.uniform(-20, 20))
            x += bw + 0.008
        elif kind == "doll_head":
            r = 0.07
            n = HL._vlathe(root, "doll_head", [(z, 0.0), (z + 0.02, r * 0.7), (z + r, r), (z + r * 1.7, r * 0.7),
                                               (z + r * 2, 0.0)], (0.86, 0.80, 0.74, 1), W.porcelain_tex, seg=10)
            n.setPos(x + r, 0, 0)
            for ex in (-0.025, 0.025):
                _tb(W, root, "eye", (x + r + ex, r * 0.95, z + r * 1.15), (0.018, 0.01, 0.018), BLACK)
            x += r * 2 + 0.06
        elif kind == "block":
            s = rng.uniform(0.07, 0.11)
            col = rng.choice(((0.50, 0.14, 0.12, 1), (0.20, 0.28, 0.40, 1), (0.58, 0.52, 0.30, 1)))
            b = _tb(W, root, "block", (x + s * 0.5, rng.uniform(-0.05, 0.05), z + s * 0.5), (s, s, s), col)
            b.setH(rng.uniform(0, 40))
            x += s + 0.03
        elif kind == "towel":
            tw = rng.uniform(0.25, 0.35)
            _tb(W, root, "towel", (x + tw * 0.5, 0, z + 0.06), (tw, d * 0.7, 0.12), (0.70, 0.64, 0.58, 1), W.paint_tex)
            x += tw + 0.03


def kitchen_units(length=3.0, sink_at=None, cabinets=True, seed=None):
    """Base units with doors and drawers, a worktop, a sink, wall cupboards above."""
    d, h = 0.62, 0.90

    def build(W, root):
        rng = random.Random(seed)
        paint = W.paint_tex
        _tb(W, root, "units", (0, -0.03, h * 0.5 + 0.05), (length, d - 0.06, h - 0.1), PAINT, paint, 1.2)
        _tb(W, root, "kick", (0, -0.08, 0.05), (length - 0.02, d - 0.18, 0.1), (0.2, 0.19, 0.18, 1))
        n = max(1, int(round(length / 0.6)))
        uw = length / n
        for i in range(n):
            x = -length * 0.5 + uw * (i + 0.5)
            _tb(W, root, "door", (x, d * 0.5 - 0.025, 0.43), (uw - 0.05, 0.03, 0.58), (0.93, 0.92, 0.89, 1), paint, 1.5)
            _tb(W, root, "drawer", (x, d * 0.5 - 0.025, 0.81), (uw - 0.05, 0.03, 0.13), (0.93, 0.92, 0.89, 1), paint, 1.5)
            _tb(W, root, "knob", (x + uw * 0.32, d * 0.5 + 0.005, 0.62), (0.03, 0.03, 0.06), METAL)
            _tb(W, root, "pull", (x, d * 0.5 + 0.005, 0.81), (0.12, 0.02, 0.02), METAL)
            if rng.random() < 0.18:   # a door hanging open
                dr = _tb(W, root, "open_door", (x - uw * 0.45, d * 0.5 + 0.2, 0.43), (0.03, uw - 0.05, 0.58),
                         (0.93, 0.92, 0.89, 1), paint, 1.5)
                dr.setH(rng.uniform(-20, 10))
        _tb(W, root, "worktop", (0, 0.01, h + 0.02), (length + 0.03, d + 0.03, 0.04), (0.52, 0.50, 0.48, 1), W.wood_grey_tex, 1.0)
        if sink_at is not None:
            sx = -length * 0.5 + sink_at
            _tb(W, root, "sink", (sx, 0.02, h + 0.045), (0.62, 0.46, 0.03), ENAMEL, W.porcelain_tex)
            _tb(W, root, "sink_hole", (sx, 0.02, h + 0.062), (0.50, 0.34, 0.005), (0.10, 0.09, 0.08, 1))
            _cyl(root, "tap", h + 0.04, h + 0.30, 0.016, METAL).setPos(sx, -d * 0.5 + 0.08, 0)
            _tb(W, root, "spout", (sx, -d * 0.5 + 0.16, h + 0.29), (0.025, 0.17, 0.025), METAL)
        # junk on the worktop
        for _ in range(rng.randint(2, 4)):
            kind = rng.choice(("pot", "bottle", "plate", "box"))
            x = rng.uniform(-length * 0.5 + 0.2, length * 0.5 - 0.2)
            if sink_at is not None and abs(x - (-length * 0.5 + sink_at)) < 0.45:
                continue
            z = h + 0.04
            if kind == "pot":
                _cyl(root, "pot", z, z + 0.16, 0.13, (0.22, 0.21, 0.20, 1)).setPos(x, rng.uniform(-0.1, 0.1), 0)
            elif kind == "bottle":
                HL._vlathe(root, "bottle", [(z, 0.04), (z + 0.18, 0.04), (z + 0.24, 0.015), (z + 0.3, 0.015), (z + 0.3, 0)],
                           (0.16, 0.22, 0.14, 1), seg=8).setPos(x, rng.uniform(-0.15, 0.1), 0)
            elif kind == "plate":
                for k in range(rng.randint(1, 4)):
                    _cyl(root, "plate", z + k * 0.02, z + k * 0.02 + 0.015, 0.12, ENAMEL, W.porcelain_tex).setPos(x, 0.05, 0)
            else:
                _tb(W, root, "box", (x, -0.05, z + 0.12), (0.22, 0.16, 0.24), CARDBOARD, W.paint_tex).setH(rng.uniform(-10, 10))
        if cabinets:
            zc, ch, cd = 1.95, 0.70, 0.34
            _tb(W, root, "wall_units", (0, -d * 0.5 + cd * 0.5, zc), (length, cd, ch), PAINT, paint, 1.2)
            for i in range(n):
                x = -length * 0.5 + uw * (i + 0.5)
                _tb(W, root, "wall_door", (x, -d * 0.5 + cd + 0.012, zc), (uw - 0.05, 0.025, ch - 0.06),
                    (0.93, 0.92, 0.89, 1), paint, 1.5)
                _tb(W, root, "knob", (x + uw * 0.32, -d * 0.5 + cd + 0.03, zc - 0.22), (0.03, 0.03, 0.05), METAL)
    return (length, d, h, build)


def fridge():
    w, d, h = 0.74, 0.70, 1.82

    def build(W, root):
        _tb(W, root, "fridge", (0, 0, h * 0.5 + 0.04), (w, d, h - 0.08), (0.90, 0.89, 0.86, 1), W.paint_tex, 1.0)
        _tb(W, root, "fridge_top", (0, 0, h - 0.02), (w - 0.04, d - 0.04, 0.04), (0.84, 0.83, 0.80, 1), W.paint_tex)
        _tb(W, root, "split", (0, d * 0.5 + 0.003, 1.28), (w - 0.02, 0.01, 0.02), (0.2, 0.2, 0.2, 1))
        for z0, z1 in ((1.36, 1.70), (0.55, 1.15)):
            _tb(W, root, "handle", (w * 0.36, d * 0.5 + 0.035, (z0 + z1) * 0.5), (0.03, 0.04, z1 - z0), METAL)
        _tb(W, root, "feet", (0, 0, 0.04), (w - 0.1, d - 0.1, 0.08), BLACK)
        _decal_on(root, "fridge_blood", (-0.05, d * 0.5 + 0.003, 0.95), (0, 1, 0), 0.6, 0.7, W.spatter_tex)
    return (w, d, h, build)


def stove():
    w, d, h = 0.74, 0.64, 0.90

    def build(W, root):
        dark = (0.30, 0.29, 0.28, 1)
        _tb(W, root, "stove", (0, 0, h * 0.5), (w, d, h), dark, W.paint_tex)
        _tb(W, root, "hob", (0, 0, h + 0.015), (w + 0.01, d + 0.01, 0.03), (0.14, 0.13, 0.13, 1))
        for bx in (-0.17, 0.17):
            for by in (-0.14, 0.12):
                _cyl(root, "burner", h + 0.03, h + 0.045, 0.085, BLACK, seg=12).setPos(bx, by, 0)
        _tb(W, root, "oven_door", (0, d * 0.5 + 0.015, 0.42), (w - 0.1, 0.03, 0.5), (0.24, 0.23, 0.22, 1), W.paint_tex)
        _tb(W, root, "oven_glass", (0, d * 0.5 + 0.032, 0.40), (w - 0.3, 0.01, 0.24), (0.04, 0.035, 0.03, 1))
        _tb(W, root, "oven_handle", (0, d * 0.5 + 0.06, 0.70), (w - 0.2, 0.03, 0.03), METAL)
        for i in range(4):
            _cyl(root, "knob", 0, 0.03, 0.022, BLACK, seg=8).setPosHpr(-0.24 + i * 0.16, d * 0.5 + 0.0, 0.82, 0, -90, 0)
        pot = _cyl(root, "pot", h + 0.045, h + 0.26, 0.13, (0.20, 0.19, 0.18, 1), seg=12)
        pot.setPos(0.17, 0.12, 0)
    return (w, d, h, build)


def table(w=1.5, d=0.85, h=0.78, things=True, seed=None, tex="brown"):
    def build(W, root):
        rng = random.Random(seed)
        wood = W.wood_brown_tex if tex == "brown" else W.wood_grey_tex
        _tb(W, root, "top", (0, 0, h - 0.025), (w, d, 0.05), BROWN, wood, 1.0)
        for sx in (-1, 1):
            for sy in (-1, 1):
                _tb(W, root, "leg", (sx * (w * 0.5 - 0.07), sy * (d * 0.5 - 0.07), (h - 0.05) * 0.5),
                    (0.07, 0.07, h - 0.05), DARK_WOOD, wood, 1.5)
        _tb(W, root, "apron", (0, 0, h - 0.11), (w - 0.12, d - 0.12, 0.10), DARK_WOOD, wood, 1.0)
        if things:
            for _ in range(rng.randint(2, 4)):
                x, y = rng.uniform(-w * 0.4, w * 0.4), rng.uniform(-d * 0.35, d * 0.35)
                kind = rng.choice(("plate", "cup", "bottle", "candle", "knife"))
                z = h
                if kind == "plate":
                    _cyl(root, "plate", z, z + 0.015, 0.12, ENAMEL, W.porcelain_tex, seg=12).setPos(x, y, 0)
                elif kind == "cup":
                    _cyl(root, "cup", z, z + 0.09, 0.04, ENAMEL, W.porcelain_tex, seg=8).setPos(x, y, 0)
                elif kind == "bottle":
                    HL._vlathe(root, "bottle", [(z, 0.04), (z + 0.2, 0.04), (z + 0.26, 0.015), (z + 0.32, 0.015), (z + 0.32, 0)],
                               (0.15, 0.20, 0.13, 1), seg=8).setPos(x, y, 0)
                elif kind == "candle":
                    _cyl(root, "candle", z, z + rng.uniform(0.08, 0.2), 0.022, (0.80, 0.76, 0.66, 1), seg=8).setPos(x, y, 0)
                else:
                    k = _tb(W, root, "knife", (x, y, z + 0.008), (0.26, 0.03, 0.012), (0.55, 0.55, 0.56, 1))
                    k.setH(rng.uniform(0, 180))
                    _decal_on(root, "table_blood", (x, y, z - 0.01), (0, 0, 1), 0.3, 0.3, W.blood_floor_tex)
    return (w, d, h, build)


def chair(tipped=False):
    def build(W, root):
        wood = W.wood_brown_tex
        c = root.attachNewNode("chair")
        _tb(W, c, "seat", (0, 0, 0.46), (0.46, 0.46, 0.05), BROWN, wood)
        _tb(W, c, "back", (0, -0.21, 0.86), (0.44, 0.04, 0.38), BROWN, wood)
        for sx in (-0.19, 0.19):
            _tb(W, c, "post", (sx, -0.21, 0.65), (0.045, 0.045, 0.42), DARK_WOOD, wood)
            for sy in (-0.19, 0.19):
                _tb(W, c, "leg", (sx, sy, 0.22), (0.045, 0.045, 0.44), DARK_WOOD, wood)
        if tipped:
            c.setR(88)
            c.setZ(0.24)
    return (0.5, 0.5, 0.95, build)


def wardrobe(w=1.3, d=0.62, h=2.1):
    def build(W, root):
        wood = W.wood_grey_tex
        _tb(W, root, "body", (0, 0, h * 0.5 + 0.06), (w, d, h - 0.12), GREY_WOOD, wood, 1.0)
        _tb(W, root, "cornice", (0, 0.02, h + 0.0), (w + 0.08, d + 0.06, 0.08), DARK_WOOD, wood)
        for sx in (-1, 1):
            _tb(W, root, "door", (sx * w * 0.25, d * 0.5 + 0.012, h * 0.5 + 0.06), (w * 0.5 - 0.04, 0.025, h - 0.24),
                (0.86, 0.84, 0.82, 1), wood, 1.0)
            _tb(W, root, "handle", (sx * 0.06, d * 0.5 + 0.04, h * 0.5), (0.025, 0.03, 0.16), METAL)
            for sy in (-1, 1):
                _tb(W, root, "foot", (sx * (w * 0.5 - 0.06), sy * (d * 0.5 - 0.06), 0.03), (0.08, 0.08, 0.06), BLACK)
    return (w, d, h, build)


def drawers(w=1.1, d=0.5, h=0.9, mirror=False, things=True, seed=None):
    def build(W, root):
        rng = random.Random(seed)
        wood = W.wood_grey_tex
        _tb(W, root, "body", (0, 0, h * 0.5), (w, d, h), GREY_WOOD, wood, 1.2)
        for i in range(3):
            z = 0.15 + i * (h - 0.2) / 3 + 0.08
            dr = _tb(W, root, "drawer", (0, d * 0.5 + 0.012, z), (w - 0.08, 0.025, (h - 0.2) / 3 - 0.04),
                     (0.85, 0.83, 0.80, 1), wood, 1.2)
            if rng.random() < 0.25:
                dr.setY(dr.getY() + rng.uniform(0.08, 0.22))   # pulled out
            for sx in (-0.25, 0.25):
                _tb(W, root, "knob", (sx * w, d * 0.5 + 0.035, z), (0.04, 0.03, 0.04), METAL)
        if mirror:
            _tb(W, root, "mirror_frame", (0, -d * 0.5 + 0.03, h + 0.55), (w * 0.7, 0.04, 0.9), DARK_WOOD, wood)
            HL._decal(root, "mirror", Vec3(0, -d * 0.5 + 0.055, h + 0.55), Vec3(1, 0, 0), UP, Vec3(0, 1, 0),
                      w * 0.6, 0.8, W.glass_tex, blend=False)
        if things:
            for _ in range(rng.randint(1, 3)):
                x = rng.uniform(-w * 0.4, w * 0.4)
                kind = rng.choice(("candle", "bottle", "box", "frame"))
                if kind == "candle":
                    _cyl(root, "candle", h, h + rng.uniform(0.08, 0.2), 0.022, (0.80, 0.76, 0.66, 1), seg=8).setPos(x, 0, 0)
                elif kind == "bottle":
                    HL._vlathe(root, "bottle", [(h, 0.035), (h + 0.16, 0.035), (h + 0.22, 0.012), (h + 0.26, 0.012), (h + 0.26, 0)],
                               (0.30, 0.18, 0.10, 1), seg=8).setPos(x, 0.05, 0)
                elif kind == "box":
                    _tb(W, root, "box", (x, 0, h + 0.06), (0.18, 0.12, 0.12), (0.30, 0.12, 0.10, 1)).setH(rng.uniform(-20, 20))
                else:
                    f = _tb(W, root, "frame", (x, -0.05, h + 0.13), (0.18, 0.02, 0.24), DARK_WOOD)
                    f.setP(-12)
    return (w, d, h + (1.0 if mirror else 0.0), build)


def bed(w=1.5, length=2.05, blood=True):
    def build(W, root):
        wood = W.wood_brown_tex
        y0 = -length * 0.5
        _tb(W, root, "headboard", (0, y0 + 0.04, 0.6), (w + 0.08, 0.08, 1.2), BROWN, wood)
        _tb(W, root, "footboard", (0, -y0 - 0.04, 0.35), (w + 0.08, 0.08, 0.7), BROWN, wood)
        for sx in (-1, 1):
            _tb(W, root, "rail", (sx * w * 0.5, 0, 0.32), (0.06, length - 0.1, 0.18), DARK_WOOD, wood)
        _tb(W, root, "mattress", (0, 0.02, 0.50), (w - 0.06, length - 0.2, 0.2), (0.80, 0.76, 0.70, 1), W.paint_tex, 0.8)
        _tb(W, root, "pillow", (0, y0 + 0.35, 0.65), (w * 0.6, 0.35, 0.12), (0.85, 0.82, 0.76, 1), W.paint_tex)
        bl = _tb(W, root, "blanket", (0.05, 0.35, 0.62), (w - 0.02, length * 0.55, 0.06), (0.62, 0.58, 0.56, 1), W.fabric_tex, 1.2)
        bl.setR(2)
        if blood:
            _decal_on(root, "bed_blood", (0.1, -0.1, 0.62), (0, 0, 1), 0.9, 0.9, W.blood_floor_tex)
    return (w + 0.1, length, 1.2, build)


def nightstand(seed=None):
    def build(W, root):
        rng = random.Random(seed)
        _tb(W, root, "body", (0, 0, 0.3), (0.45, 0.4, 0.6), GREY_WOOD, W.wood_grey_tex, 1.5)
        _tb(W, root, "drawer", (0, 0.205, 0.45), (0.38, 0.02, 0.14), (0.85, 0.83, 0.80, 1), W.wood_grey_tex)
        _tb(W, root, "knob", (0, 0.225, 0.45), (0.035, 0.03, 0.035), METAL)
        if rng.random() < 0.7:   # an old lamp
            HL._vlathe(root, "lamp", [(0.6, 0.07), (0.63, 0.07), (0.65, 0.02), (0.9, 0.02)], (0.20, 0.18, 0.15, 1), seg=8)
            HL._vlathe(root, "shade", [(0.84, 0.15), (1.02, 0.09)], (0.80, 0.74, 0.62, 1), W.plaid_tex, seg=12)
        else:
            _cyl(root, "candle", 0.6, 0.72, 0.02, (0.80, 0.76, 0.66, 1), seg=8)
    return (0.45, 0.42, 1.0, build)


def crate(s=0.8):
    def build(W, root):
        _tb(W, root, "crate", (0, 0, s * 0.5), (s, s, s), GREY_WOOD, W.wood_grey_tex, 1.2)
        for z in (0.06, s - 0.06):   # slats
            _tb(W, root, "slat", (0, s * 0.5 + 0.012, z), (s + 0.02, 0.025, 0.1), DARK_WOOD, W.wood_grey_tex)
            _tb(W, root, "slat", (s * 0.5 + 0.012, 0, z), (0.025, s + 0.02, 0.1), DARK_WOOD, W.wood_grey_tex)
    return (s, s, s, build)


def crate_stack(seed=None):
    def build(W, root):
        rng = random.Random(seed)
        crate(0.8)[3](W, root)
        top = root.attachNewNode("top")
        top.setPos(rng.uniform(-0.08, 0.08), rng.uniform(-0.06, 0.06), 0.8)
        top.setH(rng.uniform(-12, 12))
        crate(0.62)[3](W, top)
        side = root.attachNewNode("side")
        side.setPos(0.75, 0.05, 0)
        side.setH(rng.uniform(-15, 15))
        crate(0.55)[3](W, side)
    return (1.4, 0.85, 1.42, build)


def barrel(r=0.32, h=0.95):
    def build(W, root):
        prof = [(0.0, r * 0.86), (h * 0.15, r * 0.95), (h * 0.5, r), (h * 0.85, r * 0.95), (h, r * 0.86), (h, 0.0)]
        HL._vlathe(root, "barrel", prof, (0.72, 0.66, 0.60, 1), W.wood_brown_tex, seg=14)
        for z, rr in ((h * 0.12, r * 0.94), (h * 0.88, r * 0.94), (h * 0.5, r * 1.0)):
            HL._vlathe(root, "hoop", [(z - 0.025, rr + 0.01), (z + 0.025, rr + 0.01)], IRON, seg=14)
    return (r * 2 + 0.05, r * 2 + 0.05, h, build)


def barrels(n=3, seed=None):
    def build(W, root):
        rng = random.Random(seed)
        for i in range(n):
            b = root.attachNewNode("b")
            b.setPos(-0.75 * (n - 1) * 0.5 + 0.75 * i, rng.uniform(-0.04, 0.04), 0)
            barrel(0.32, rng.uniform(0.85, 1.0))[3](W, b)
    return (0.75 * n, 0.72, 1.0, build)


def boxes(seed=None):
    """A pile of old cardboard boxes."""
    def build(W, root):
        rng = random.Random(seed)
        z = 0.0
        for i in range(rng.randint(2, 3)):
            bw, bd, bh = rng.uniform(0.45, 0.65), rng.uniform(0.35, 0.5), rng.uniform(0.28, 0.42)
            b = _tb(W, root, "box", (rng.uniform(-0.1, 0.1), rng.uniform(-0.05, 0.05), z + bh * 0.5), (bw, bd, bh),
                    (CARDBOARD[0] * rng.uniform(0.85, 1.1), CARDBOARD[1], CARDBOARD[2], 1), W.paint_tex)
            b.setH(rng.uniform(-14, 14))
            _tb(W, root, "flap", (b.getX(), b.getY() - bd * 0.25, z + bh + 0.01), (bw * 0.95, 0.01, bd * 0.45),
                (0.5, 0.40, 0.28, 1)).setP(70)
            z += bh
        side = _tb(W, root, "box", (0.55, 0.0, 0.17), (0.42, 0.36, 0.34), CARDBOARD, W.paint_tex)
        side.setH(rng.uniform(-25, 25))
    return (1.1, 0.6, 1.2, build)


def sheet_covered(w=1.6, d=0.8, h=0.95, seed=None):
    """Old furniture under a dusty white sheet."""
    def build(W, root):
        rng = random.Random(seed)
        _tb(W, root, "under", (0, 0, h * 0.5), (w, d, h), SHEET, W.paint_tex, 0.8)
        _tb(W, root, "drape", (0, 0, 0.16), (w + 0.08, d + 0.08, 0.32), (0.84, 0.83, 0.80, 1), W.paint_tex, 0.8)
        top = _tb(W, root, "top_fold", (rng.uniform(-0.1, 0.1), 0, h + 0.03), (w * 0.9, d * 0.85, 0.06), SHEET, W.paint_tex, 0.8)
        top.setR(rng.uniform(-3, 3))
        for sx in (-1, 1):
            f = _tb(W, root, "fold", (sx * w * 0.5, 0, h * 0.55), (0.06, d * 0.9, h * 0.8), (0.82, 0.81, 0.78, 1), W.paint_tex)
            f.setR(sx * 4)
    return (w + 0.1, d + 0.1, h, build)


def tall_sheet(seed=None):
    """A tall shape under a sheet (a mirror? a person?)."""
    def build(W, root):
        HL._vlathe(root, "shape", [(0.0, 0.36), (0.25, 0.30), (1.2, 0.22), (1.55, 0.20), (1.75, 0.16), (1.9, 0.0)],
                   SHEET, W.paint_tex, seg=12)
    return (0.8, 0.8, 1.9, build)


def pedestal_sink(mirror=True):
    def build(W, root):
        HL._vlathe(root, "pedestal", [(0.0, 0.13), (0.06, 0.10), (0.7, 0.08), (0.78, 0.12)], ENAMEL, W.porcelain_tex, seg=12)
        HL._vlathe(root, "basin", [(0.74, 0.10), (0.80, 0.24), (0.88, 0.28), (0.89, 0.27), (0.84, 0.0)],
                   ENAMEL, W.porcelain_tex, seg=16).setY(0.02)
        _cyl(root, "tap", 0.86, 1.02, 0.014, METAL, seg=8).setPos(0, -0.2, 0)
        _tb(W, root, "spout", (0, -0.14, 1.0), (0.02, 0.12, 0.02), METAL)
        if mirror:
            _tb(W, root, "mirror_frame", (0, -0.27, 1.62), (0.62, 0.03, 0.8), IRON)
            HL._decal(root, "mirror", Vec3(0, -0.25, 1.62), Vec3(1, 0, 0), UP, Vec3(0, 1, 0), 0.54, 0.72, W.glass_tex, blend=False)
            for i in range(5):   # cracks
                c = _tb(W, root, "crack", (random.uniform(-0.15, 0.15), -0.24, 1.62 + random.uniform(-0.2, 0.2)),
                        (0.006, 0.004, random.uniform(0.15, 0.4)), (0.85, 0.85, 0.85, 1))
                c.setR(random.uniform(-70, 70))
    return (0.6, 0.56, 1.0, build)


def toilet():
    def build(W, root):
        _tb(W, root, "tank", (0, -0.24, 0.62), (0.46, 0.18, 0.40), ENAMEL, W.porcelain_tex)
        _tb(W, root, "tank_lid", (0, -0.24, 0.835), (0.49, 0.2, 0.03), ENAMEL, W.porcelain_tex)
        bowl = HL._vlathe(root, "bowl", [(0.0, 0.13), (0.3, 0.15), (0.38, 0.19), (0.41, 0.20), (0.41, 0.16), (0.30, 0.0)],
                          ENAMEL, W.porcelain_tex, seg=14)
        bowl.setY(0.06)
        bowl.setSy(1.25)
        HL._vlathe(root, "seat", [(0.41, 0.2), (0.44, 0.2), (0.44, 0.15)], (0.78, 0.76, 0.72, 1), W.paint_tex, seg=14).setPos(0, 0.06, 0)
        lid = _tb(W, root, "lid", (0, -0.12, 0.66), (0.38, 0.03, 0.45), (0.78, 0.76, 0.72, 1), W.paint_tex)
        lid.setP(-8)
        _decal_on(root, "toilet_blood", (0.0, 0.08, 0.445), (0, 0, 1), 0.36, 0.42, W.blood_floor_tex)
    return (0.5, 0.75, 0.86, build)


def bathtub():
    def build(W, root):
        HL._vlathe(root, "tub", [(0.12, 0.0), (0.14, 0.55), (0.55, 0.62), (0.62, 0.66), (0.64, 0.62), (0.2, 0.55)],
                   ENAMEL, W.porcelain_tex, seg=20).setSx(1.45)
        water = HL._decal(root, "tub_water", Vec3(0, 0, 0.5), Vec3(1, 0, 0), Vec3(0, 1, 0), UP, 1.6, 0.95,
                          W.blood_floor_tex, blend=False)
        water.setColorScale(0.55, 0.30, 0.28, 1)
        for sx in (-0.7, 0.7):
            for sy in (-0.35, 0.35):
                _tb(W, root, "claw_foot", (sx, sy, 0.07), (0.09, 0.09, 0.14), IRON)
    return (1.9, 0.95, 0.66, build)


def towel_rail():
    def build(W, root):
        for sx in (-0.3, 0.3):
            _tb(W, root, "bracket", (sx, -0.05, 1.2), (0.03, 0.1, 0.03), METAL)
        _tb(W, root, "bar", (0, 0.0, 1.2), (0.66, 0.025, 0.025), METAL)
        t = _tb(W, root, "towel", (0.05, 0.01, 0.95), (0.42, 0.03, 0.55), (0.72, 0.66, 0.60, 1), W.paint_tex)
        _decal_on(root, "towel_blood", (0.05, 0.03, 0.9), (0, 1, 0), 0.4, 0.4, W.blood_floor_tex)
        return t
    return (0.7, 0.15, 1.3, build)


def bucket_mop():
    def build(W, root):
        HL._vlathe(root, "bucket", [(0.0, 0.13), (0.32, 0.16), (0.32, 0.15), (0.04, 0.12)], METAL, W.paint_tex, seg=12)
        _decal_on(root, "bucket_water", (0, 0, 0.28), (0, 0, 1), 0.28, 0.28, W.blood_floor_tex)
        mop = _tb(W, root, "mop", (0.25, -0.1, 0.8), (0.03, 0.03, 1.5), BROWN, W.wood_brown_tex)
        mop.setR(-12)
        _tb(W, root, "mop_head", (0.42, -0.1, 0.06), (0.22, 0.12, 0.1), (0.55, 0.50, 0.44, 1), W.paint_tex)
    return (0.7, 0.4, 1.5, build)


def rocking_chair_doll():
    def build(W, root):
        wood = W.wood_brown_tex
        c = root.attachNewNode("rocker")
        c.setP(-6)
        _tb(W, c, "seat", (0, 0, 0.42), (0.5, 0.48, 0.05), BROWN, wood)
        _tb(W, c, "back", (0, -0.24, 0.85), (0.48, 0.04, 0.8), BROWN, wood)
        for sx in (-0.22, 0.22):
            _tb(W, c, "arm", (sx, -0.02, 0.62), (0.05, 0.46, 0.04), DARK_WOOD, wood)
            for sy in (-0.2, 0.2):
                _tb(W, c, "leg", (sx, sy, 0.24), (0.04, 0.04, 0.38), DARK_WOOD, wood)
            r = _tb(W, c, "rocker", (sx, 0, 0.04), (0.05, 0.75, 0.05), DARK_WOOD, wood)
            r.setP(4)
        doll = c.attachNewNode("doll")
        doll.setPos(0, -0.05, 0.45)
        HL._vlathe(doll, "dress", [(0.0, 0.16), (0.08, 0.15), (0.32, 0.08), (0.36, 0.0)], (0.55, 0.50, 0.52, 1), W.fabric_tex, seg=12)
        HL._vlathe(doll, "head", [(0.34, 0.0), (0.36, 0.06), (0.43, 0.085), (0.5, 0.07), (0.54, 0.0)],
                   (0.88, 0.82, 0.76, 1), W.porcelain_tex, seg=12)
        for ex in (-0.03, 0.03):
            _tb(W, doll, "eye", (ex, 0.08, 0.45), (0.022, 0.01, 0.022), BLACK)
        _tb(W, doll, "mouth", (0, 0.082, 0.395), (0.03, 0.01, 0.008), (0.4, 0.05, 0.05, 1))
        _tb(W, doll, "hair", (0, -0.02, 0.5), (0.17, 0.14, 0.08), (0.12, 0.08, 0.06, 1))
        _tb(W, doll, "hair_back", (0, -0.06, 0.42), (0.16, 0.06, 0.16), (0.12, 0.08, 0.06, 1))
        for sx in (-0.06, 0.06):
            _tb(W, doll, "leg", (sx, 0.12, 0.03), (0.04, 0.2, 0.04), (0.86, 0.80, 0.74, 1), W.porcelain_tex)
    return (0.6, 0.8, 1.3, build)


def coat_rack():
    def build(W, root):
        HL._vlathe(root, "base", [(0.0, 0.2), (0.04, 0.2), (0.06, 0.03)], IRON, seg=10)
        _cyl(root, "pole", 0.05, 1.8, 0.025, BROWN, W.wood_brown_tex, seg=8)
        for a in (0, 120, 240):
            hook = root.attachNewNode("hook")
            hook.setH(a)
            _tb(W, hook, "peg", (0, 0.12, 1.72), (0.03, 0.22, 0.03), IRON)
        coat = _tb(W, root, "coat", (0, 0.16, 1.15), (0.42, 0.12, 0.95), (0.28, 0.26, 0.25, 1), W.fabric_tex)
        coat.setP(4)
        _tb(W, root, "hat", (0.12, -0.1, 1.78), (0.25, 0.25, 0.08), (0.10, 0.09, 0.09, 1))
    return (0.5, 0.5, 1.85, build)


def bench(w=1.5):
    def build(W, root):
        _tb(W, root, "seat", (0, 0, 0.45), (w, 0.42, 0.05), BROWN, W.wood_brown_tex)
        for sx in (-1, 1):
            _tb(W, root, "end", (sx * (w * 0.5 - 0.08), 0, 0.22), (0.06, 0.38, 0.44), DARK_WOOD, W.wood_brown_tex)
        _tb(W, root, "shoes", (-w * 0.25, 0.05, 0.06), (0.28, 0.12, 0.1), (0.10, 0.08, 0.07, 1)).setH(15)
    return (w, 0.45, 0.5, build)


def planks():
    """Old boards leaning against the wall."""
    def build(W, root):
        for i in range(4):
            p = _tb(W, root, "plank", (-0.4 + i * 0.25, 0.25, 1.0), (0.2, 0.03, 2.1), GREY_WOOD, W.wood_grey_tex, 1.0)
            p.setP(-12 + random.uniform(-2, 2))
            p.setR(random.uniform(-4, 4))
    return (1.2, 0.55, 2.1, build)


def workbench(w=2.0):
    def build(W, root):
        table(w, 0.75, 0.9, things=False, tex="grey")[3](W, root)
        _tb(W, root, "shelf", (0, 0, 0.18), (w - 0.15, 0.65, 0.03), DARK_WOOD, W.wood_grey_tex)
        _tb(W, root, "vise", (w * 0.38, 0.32, 0.98), (0.16, 0.12, 0.12), IRON)
        saw = _tb(W, root, "saw", (-0.3, 0.05, 0.905), (0.55, 0.12, 0.006), (0.50, 0.50, 0.52, 1))
        saw.setH(20)
        _tb(W, root, "saw_handle", (-0.05, 0.14, 0.92), (0.12, 0.05, 0.03), BROWN).setH(20)
        for i in range(3):
            HL._vlathe(root, "jar", [(0.9, 0.05), (1.05, 0.05), (1.1, 0.035), (1.12, 0.035), (1.12, 0)],
                       (0.36, 0.30, 0.20, 1), seg=8).setPos(-w * 0.4 + i * 0.13, -0.25, 0)
        _tb(W, root, "rag", (0.25, -0.05, 0.915), (0.3, 0.22, 0.02), (0.40, 0.08, 0.06, 1)).setH(-10)
        for i in range(3):
            _tb(W, root, "board", (-0.4 + i * 0.3, 0, 0.21), (0.2, 0.55, 0.03), CARDBOARD, W.paint_tex)
    return (w, 0.75, 1.1, build)


def armchair(seed=None):
    def build(W, root):
        HL._upholstered(W, root, 1.05, 0.92, arm=0.22, seats=1)
    return (1.05, 0.92, 1.0, build)


def sofa(length=2.2):
    def build(W, root):
        HL._upholstered(W, root, length, 0.95)
    return (length, 0.95, 1.0, build)


def tv_cabinet():
    def build(W, root):
        _tb(W, root, "cabinet", (0, 0, 0.36), (1.2, 0.5, 0.72), GREY_WOOD, W.wood_grey_tex, 1.2)
        tv_c = (0.20, 0.19, 0.18, 1)
        _tb(W, root, "tv", (0, -0.02, 1.02), (0.72, 0.5, 0.56), tv_c, W.paint_tex, 0.6)
        HL._decal(root, "screen", Vec3(0, 0.235, 1.02), Vec3(1, 0, 0), UP, Vec3(0, 1, 0), 0.5, 0.4, W.crt_tex, blend=False)
    return (1.2, 0.52, 1.35, build)


def grandfather_clock():
    def build(W, root):
        wood = W.wood_brown_tex
        _tb(W, root, "case", (0, 0, 1.05), (0.55, 0.42, 2.1), DARK_WOOD, wood, 0.8)
        _tb(W, root, "hood", (0, 0, 2.2), (0.62, 0.46, 0.2), DARK_WOOD, wood)
        HL._decal(root, "face", Vec3(0, 0.215, 1.78), Vec3(1, 0, 0), UP, Vec3(0, 1, 0), 0.4, 0.4, W.paint_tex, blend=False)
        for ang in (35.0, 160.0):
            hand = _tb(W, root, "hand", (0, 0.225, 1.78), (0.015, 0.01, 0.15), IRON)
            hand.setR(ang)
        _tb(W, root, "window", (0, 0.215, 1.0), (0.3, 0.01, 0.7), (0.05, 0.05, 0.05, 1))
    return (0.62, 0.46, 2.3, build)


# ---------------------------------------------------------------------------------- on the walls
def picture(w=0.7, h=0.9, tilt=None):
    def build(W, root):
        t = random.uniform(-9, 9) if tilt is None else tilt
        p = root.attachNewNode("pic")
        p.setR(t)
        _tb(W, p, "frame", (0, 0.025, 0), (w, 0.04, h), DARK_WOOD, W.wood_brown_tex)
        HL._decal(p, "art", Vec3(0, 0.047, 0), Vec3(1, 0, 0), UP, Vec3(0, 1, 0), w - 0.12, h - 0.12,
                  W.creepy_art_tex, blend=False).setColorScale(0.8, 0.78, 0.76, 1)
    return build


def wall_clock():
    def build(W, root):
        c = HL._vlathe(root, "clock", [(0.0, 0.2), (0.05, 0.2), (0.05, 0.0)], DARK_WOOD, W.wood_brown_tex, seg=16)
        c.setP(90)
        face = HL._vlathe(root, "face", [(0.0, 0.17), (0.003, 0.17), (0.003, 0.0)], (0.85, 0.82, 0.74, 1), W.paint_tex, seg=16)
        face.setPos(0, 0.05, 0)
        face.setP(90)
        for ang in (300.0, 70.0):
            hand = _tb(W, root, "hand", (0, 0.056, 0), (0.012, 0.006, 0.13), BLACK)
            hand.setR(ang)
    return build


def wall_shelf(w=1.0, fill="junk", seed=None):
    def build(W, root):
        rng = random.Random(seed)
        _tb(W, root, "board", (0, 0.13, 0), (w, 0.26, 0.03), GREY_WOOD, W.wood_grey_tex)
        for sx in (-0.4, 0.4):
            _tb(W, root, "bracket", (sx * w, 0.08, -0.08), (0.03, 0.16, 0.16), IRON)
        _fill_shelf(W, root, rng, fill, w - 0.1, 0.26, 0.015, 0.3)
        for n in root.getChildren():
            if n.getName() in ("jar", "can", "bottle", "doll_head"):
                n.setY(n.getY() + 0.13)
    return build


def round_table(r=0.45, h=0.75, seed=None):
    def build(W, root):
        rng = random.Random(seed)
        _cyl(root, "top", h - 0.04, h, r, BROWN, W.wood_brown_tex, seg=16)
        HL._vlathe(root, "stem", [(0.0, 0.22), (0.05, 0.2), (0.08, 0.05), (h - 0.04, 0.05)], DARK_WOOD, W.wood_brown_tex, seg=10)
        for _ in range(rng.randint(1, 3)):
            a, d = rng.uniform(0, 6.28), rng.uniform(0, r * 0.6)
            x, y = math.cos(a) * d, math.sin(a) * d
            kind = rng.choice(("candle", "cup", "bottle", "book"))
            if kind == "candle":
                _cyl(root, "candle", h, h + rng.uniform(0.06, 0.18), 0.022, (0.80, 0.76, 0.66, 1), seg=8).setPos(x, y, 0)
            elif kind == "cup":
                _cyl(root, "cup", h, h + 0.09, 0.04, ENAMEL, W.porcelain_tex, seg=8).setPos(x, y, 0)
            elif kind == "bottle":
                HL._vlathe(root, "bottle", [(h, 0.035), (h + 0.18, 0.035), (h + 0.24, 0.013), (h + 0.29, 0.013), (h + 0.29, 0)],
                           (0.15, 0.20, 0.13, 1), seg=8).setPos(x, y, 0)
            else:
                _tb(W, root, "book", (x, y, h + 0.025), (0.22, 0.16, 0.05), (0.30, 0.10, 0.08, 1)).setH(rng.uniform(0, 90))
    return (r * 2, r * 2, h, build)


def side_table():
    def build(W, root):
        _tb(W, root, "top", (0, 0, 0.6), (0.5, 0.5, 0.04), BROWN, W.wood_brown_tex)
        for sx in (-0.2, 0.2):
            for sy in (-0.2, 0.2):
                _tb(W, root, "leg", (sx, sy, 0.29), (0.04, 0.04, 0.58), DARK_WOOD, W.wood_brown_tex)
        HL._vlathe(root, "lamp", [(0.62, 0.07), (0.65, 0.07), (0.67, 0.02), (0.9, 0.02)], (0.20, 0.18, 0.15, 1), seg=8)
        HL._vlathe(root, "shade", [(0.84, 0.15), (1.02, 0.09)], (0.80, 0.74, 0.62, 1), W.plaid_tex, seg=12)
    return (0.5, 0.5, 1.0, build)


def trash_bags(seed=None):
    def build(W, root):
        rng = random.Random(seed)
        for i in range(rng.randint(2, 4)):
            r = rng.uniform(0.22, 0.32)
            HL._vlathe(root, "bag", [(0.0, r * 0.6), (r * 0.5, r), (r * 1.3, r * 0.9), (r * 1.8, r * 0.3), (r * 2.0, 0.05),
                                     (r * 2.1, 0.0)], (0.07, 0.07, 0.07, 1), seg=10).setPos(
                rng.uniform(-0.45, 0.45), rng.uniform(-0.2, 0.2), 0)
    return (1.1, 0.6, 0.7, build)


def rocking_horse():
    def build(W, root):
        wood = W.wood_brown_tex
        for sx in (-0.18, 0.18):
            r = _tb(W, root, "rocker", (sx, 0, 0.06), (0.04, 1.0, 0.06), DARK_WOOD, wood)
            r.setP(3)
            for sy in (-0.3, 0.3):
                leg = _tb(W, root, "leg", (sx * 0.6, sy, 0.3), (0.05, 0.05, 0.45), DARK_WOOD, wood)
                leg.setP(-sy * 25)
        _tb(W, root, "body", (0, 0, 0.6), (0.24, 0.7, 0.24), (0.85, 0.80, 0.72, 1), W.paint_tex)
        neck = _tb(W, root, "neck", (0, 0.36, 0.8), (0.14, 0.14, 0.4), (0.85, 0.80, 0.72, 1), W.paint_tex)
        neck.setP(-25)
        _tb(W, root, "head", (0, 0.5, 0.98), (0.14, 0.32, 0.16), (0.85, 0.80, 0.72, 1), W.paint_tex)
        _tb(W, root, "mane", (0, 0.32, 0.92), (0.05, 0.25, 0.3), (0.15, 0.10, 0.08, 1)).setP(-25)
        for ex in (-0.075, 0.075):
            _tb(W, root, "eye", (ex, 0.56, 1.02), (0.01, 0.04, 0.04), BLACK)
        _tb(W, root, "saddle", (0, -0.02, 0.73), (0.26, 0.28, 0.04), (0.40, 0.08, 0.06, 1))
    return (0.5, 1.05, 1.1, build)


def kids_table(seed=None):
    """A little table set for tea, two tiny chairs and a teddy."""
    def build(W, root):
        rng = random.Random(seed)
        h = 0.48
        _tb(W, root, "top", (0, 0, h), (0.8, 0.6, 0.04), (0.85, 0.82, 0.76, 1), W.paint_tex)
        for sx in (-0.34, 0.34):
            for sy in (-0.24, 0.24):
                _tb(W, root, "leg", (sx, sy, h * 0.5), (0.04, 0.04, h), (0.80, 0.76, 0.70, 1), W.paint_tex)
        for i in range(4):
            _cyl(root, "cup", h + 0.02, h + 0.07, 0.03, ENAMEL, W.porcelain_tex, seg=8).setPos(
                rng.uniform(-0.3, 0.3), rng.uniform(-0.2, 0.2), 0)
        for sy in (-1, 1):
            c = root.attachNewNode("kid_chair")
            c.setPos(0, sy * 0.55, 0)
            c.setH(0 if sy < 0 else 180)
            _tb(W, c, "seat", (0, 0, 0.28), (0.3, 0.3, 0.03), (0.80, 0.76, 0.70, 1), W.paint_tex)
            _tb(W, c, "back", (0, -0.14, 0.45), (0.3, 0.03, 0.3), (0.80, 0.76, 0.70, 1), W.paint_tex)
            for lx in (-0.12, 0.12):
                for ly in (-0.12, 0.12):
                    _tb(W, c, "leg", (lx, ly, 0.14), (0.03, 0.03, 0.28), (0.80, 0.76, 0.70, 1), W.paint_tex)
        teddy = root.attachNewNode("teddy")
        teddy.setPos(0, 0.55, 0.3)
        fur = (0.40, 0.30, 0.20, 1)
        HL._vlathe(teddy, "body", [(0.0, 0.0), (0.02, 0.09), (0.1, 0.11), (0.2, 0.08), (0.24, 0.0)], fur, W.fabric_tex, seg=10)
        HL._vlathe(teddy, "head", [(0.22, 0.0), (0.24, 0.07), (0.31, 0.08), (0.38, 0.05), (0.4, 0.0)], fur, W.fabric_tex, seg=10)
        for ex in (-0.06, 0.06):
            _cyl(teddy, "ear", 0.36, 0.39, 0.03, fur, seg=6).setPos(ex, 0, 0)
        _tb(W, teddy, "eye", (-0.025, -0.075, 0.33), (0.015, 0.01, 0.015), BLACK)   # one eye missing
        _decal_on(teddy, "teddy_blood", (0, -0.1, 0.12), (0, -1, 0), 0.12, 0.12, W.blood_floor_tex)
    return (0.85, 1.4, 0.75, build)


# =================================================================================================
# floors, blood and cobwebs
# =================================================================================================
def rug(P, room, x, y, w, length, heading=0.0, tint=(0.75, 0.72, 0.70, 1)):
    """A dirty old rug on the floor (flat, nothing to bump into)."""
    a = math.radians(heading)
    right, up = Vec3(math.cos(a), math.sin(a), 0), Vec3(-math.sin(a), math.cos(a), 0)
    m = HL.Mesh("rug")
    origin = Vec3(x, y, 0.005) - right * (w * 0.5) - up * (length * 0.5)
    m.grid(origin, right, up, w, length, UP, tint, lambda p, aa, bb: (aa / w, bb / length), step=0.6)
    node = m.node(P.root_of(room))
    node.setTexture(P.W.rug_tex)
    node.setDepthOffset(1)
    return node


def debris(P, room, n=10, seed=None):
    """Junk on the floor: papers, bits of wood, bottles and cans lying around, rags. Kept off the
    doors, the stairs and the item spots (so items are still easy to see)."""
    rng = random.Random(seed)
    W = P.W
    x0, x1, y0, y1 = P.rooms[room]
    placed = 0
    for _try in range(n * 6):
        if placed >= n:
            break
        x, y = rng.uniform(x0 + 0.4, x1 - 0.4), rng.uniform(y0 + 0.4, y1 - 0.4)
        r = (x - 0.25, x + 0.25, y - 0.25, y + 0.25)
        if any(zx0 < r[1] and zx1 > r[0] and zy0 < r[3] and zy1 > r[2] for zx0, zx1, zy0, zy1, _w in P.zones):
            continue
        if any(why.startswith("item") and math.hypot(cx - x, cy - y) < rad for cx, cy, rad, why, _t in P.circles):
            continue
        if any(c[0] - 0.1 < x < c[1] + 0.1 and c[2] - 0.1 < y < c[3] + 0.1 for c in P.cols):
            continue
        node = P.root_of(room).attachNewNode("debris")
        node.setPos(x, y, 0)
        node.setH(rng.uniform(0, 360))
        kind = rng.choice(("paper", "paper", "paper", "wood", "bottle", "can", "rag", "glass"))
        if kind == "paper":
            for k in range(rng.randint(1, 4)):
                pc = _tb(W, node, "paper", (rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), 0.008 + k * 0.002),
                         (0.21, 0.29, 0.003), (0.82, 0.80, 0.74, 1), W.paint_tex)
                pc.setH(rng.uniform(0, 360))
        elif kind == "wood":
            _tb(W, node, "plank_bit", (0, 0, 0.02), (0.12, rng.uniform(0.4, 0.9), 0.03), GREY_WOOD, W.wood_grey_tex)
        elif kind == "bottle":
            b = HL._vlathe(node, "bottle", [(0, 0.035), (0.18, 0.035), (0.24, 0.013), (0.29, 0.013), (0.29, 0)],
                           (0.14, 0.20, 0.12, 1), seg=8)
            b.setPosHpr(0, 0, 0.035, 0, 0, 90)
        elif kind == "can":
            c = _cyl(node, "can", 0, 0.12, 0.035, (0.45, 0.40, 0.32, 1), seg=8)
            c.setPosHpr(0, 0, 0.035, 0, 0, 90)
        elif kind == "rag":
            _tb(W, node, "rag", (0, 0, 0.01), (0.35, 0.28, 0.015), (0.42, 0.10, 0.08, 1), W.paint_tex)
        else:
            for k in range(5):
                g = _tb(W, node, "glass", (rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15), 0.006),
                        (rng.uniform(0.03, 0.08), rng.uniform(0.03, 0.08), 0.004), (0.55, 0.60, 0.58, 1))
                g.setH(rng.uniform(0, 90))
        placed += 1


def tile_floor(W, layer, rect, tex, tile_m):
    x0, x1, y0, y1 = rect
    node = HL.flat_grid(layer, "tiles", (x0 + x1) * 0.5, (y0 + y1) * 0.5, 0.004, x1 - x0, y1 - y0, True,
                        (0.95, 0.95, 0.95, 1), tex, 1.0 / tile_m)
    node.setDepthOffset(1)
    return node


def wall_blood(P, room, step=1.4, chance=0.9, size=(1.6, 2.4), seed=None):
    """Old blood sprayed over a room's walls (big soft spatter decals), off the doors and windows."""
    rng = random.Random(seed)
    W = P.W
    x0, x1, y0, y1 = P.rooms[room]
    faces = (("S", y0, x0, x1, Vec3(0, 1, 0)), ("N", y1, x0, x1, Vec3(0, -1, 0)),
             ("W", x0, y0, y1, Vec3(1, 0, 0)), ("E", x1, y0, y1, Vec3(-1, 0, 0)))
    doors = W.UPPER_DOORWAYS if P.level == 1 else W.DOORWAYS
    for side, plane, a, b, normal in faces:
        t = a + rng.uniform(0.6, 1.2)
        while t < b - 0.6:
            if rng.random() < chance:
                sz = rng.uniform(*size)
                x, y = (t, plane) if side in "NS" else (plane, t)
                ok = True
                for d in doors.values():
                    if (d["orientation"] == "h") == (side in "NS"):
                        along = d["cx"] if side in "NS" else d["cy"]
                        line = d["cy"] if side in "NS" else d["cx"]
                        if abs(line - plane) < 0.5 and abs(along - t) < d["width"] * 0.5 + sz * 0.5 + 0.1:
                            ok = False
                for cx, cy, rad, why, _tall in P.circles:
                    if why.startswith(("window", "picture", "fuse", "safe")) and math.hypot(cx - x, cy - y) < rad * 0.9 + sz * 0.4:
                        ok = False
                if ok:
                    z = rng.uniform(0.9, 2.7)
                    _decal_on(P.layer, "wall_spatter", (x, y, z), normal, sz, sz * rng.uniform(0.8, 1.1), W.spatter_tex)
            t += step * rng.uniform(0.7, 1.3)


def cobwebs(P, room, n=3, ceiling=4.2, seed=None):
    """Cobwebs in some top corners of a room."""
    rng = random.Random(seed)
    W = P.W
    if W.cobweb_tex is None:
        return
    x0, x1, y0, y1 = P.rooms[room]
    corners = [("SW", x0, y0), ("SE", x1, y0), ("NW", x0, y1), ("NE", x1, y1)]
    rng.shuffle(corners)
    for name, cx, cy in corners[:n]:
        s = rng.uniform(0.9, 1.5)
        # on the N/S wall of that corner, its corner at the corner of the room
        normal = Vec3(0, 1, 0) if name[0] == "S" else Vec3(0, -1, 0)
        right = HL._right_of(normal)
        sign = 1.0 if (cx - (x0 + x1) * 0.5) * right.x < 0 else -1.0   # +right goes into the room
        center = Vec3(cx, cy, ceiling - s * 0.5 - 0.02) + right * (sign * s * 0.5) + normal * 0.015
        r = right * sign
        node = HL._decal(P.layer, "cobweb", center, r, UP, normal, s, s, W.cobweb_tex)
        node.setTwoSided(True)
        # and a second one on the other wall of the corner
        normal2 = Vec3(1, 0, 0) if name[1] == "W" else Vec3(-1, 0, 0)
        right2 = HL._right_of(normal2)
        sign2 = 1.0 if (cy - (y0 + y1) * 0.5) * right2.y < 0 else -1.0
        s2 = s * rng.uniform(0.6, 0.9)
        center2 = Vec3(cx, cy, ceiling - s2 * 0.5 - 0.02) + right2 * (sign2 * s2 * 0.5) + normal2 * 0.015
        node2 = HL._decal(P.layer, "cobweb", center2, right2 * sign2, UP, normal2, s2, s2, W.cobweb_tex)
        node2.setTwoSided(True)


def floor_pools(P, room, n=2, seed=None):
    rng = random.Random(seed)
    x0, x1, y0, y1 = P.rooms[room]
    for _ in range(n):
        HL._floor_mark(P.layer, P.W.blood_floor_tex, rng.uniform(x0 + 1, x1 - 1), rng.uniform(y0 + 1, y1 - 1),
                       rng.uniform(0.8, 1.5), rng.uniform(0, 360))


# =================================================================================================
# the rooms
# =================================================================================================
def _ok(W):
    return FURNISH and getattr(W, "GRANNY_LOOK", False)


def dress_ground(W):
    """Ground floor + cellar (call at the end of World._build_layout, world._layer = root)."""
    if not _ok(W):
        return
    rnd = random.getstate()
    random.seed(4471)   # the same rooms every game
    # the old free-standing props become solid (they were walk-through)
    W.colliders.append((-18.15, -16.85, 6.7, 10.3))            # kitchen island
    W.colliders.append((-18.05, -16.95, -14.55, -13.45))        # store room crates
    W.colliders.append((-16.58, -15.82, -15.18, -14.42))

    P = Planner(W, 0, W.root, GROUND_ROOMS)
    tile_floor(W, W.root, GROUND_ROOMS["Kitchen"], W.tile_oct_tex, 1.8)

    # ---- Entrance Hall: coat rack, bench, a tall cabinet, boxes, pictures
    P.at_wall("Entrance Hall", "S", [-5.2, -4.6], "coat_rack", coat_rack())
    P.at_wall("Entrance Hall", "W", [-13.0, -12.4, -17.0], "hall_bench", bench(1.6))
    P.at_wall("Entrance Hall", "W", [-2.4], "hall_wardrobe", wardrobe(1.2, 0.6, 2.2))  # (by the hall door)
    P.at_wall("Entrance Hall", "S", [5.5, 5.9], "hall_boxes", boxes(seed=3))
    P.at_wall("Entrance Hall", "N", [-4.8, -5.4], "hall_drawers", drawers(1.0, 0.45, 0.85, mirror=True, seed=4))
    P.wall_thing("Entrance Hall", "W", -13.2, 2.0, "hall_picture", picture(0.7, 0.9))
    P.wall_thing("Entrance Hall", "S", 1.5, 2.3, "hall_clock", wall_clock())
    P.wall_thing("Entrance Hall", "N", -2.8, 2.0, "hall_picture2", picture(0.6, 0.8))
    cobwebs(P, "Entrance Hall", 3, seed=5)
    rug(P, "Entrance Hall", -3.6, -15.4, 2.4, 3.4)
    if P.put("Entrance Hall", "hall_table", -4.6, -3.6, 0.0, round_table(seed=64)) is not None:
        P.put("Entrance Hall", "hall_chair", -5.5, -3.4, -90.0, chair(), collide=False, jitter=15, check=False)
    P.wall_thing("Entrance Hall", "W", -16.5, 2.1, "hall_picture3", picture(0.5, 0.7))
    debris(P, "Entrance Hall", 8, seed=65)
    P.at_wall("Entrance Hall", "S", [0.4, -0.4], "hall_clock_tall", grandfather_clock())
    P.at_wall("Entrance Hall", "W", [-18.0, -17.8], "hall_cabinet", drawers(1.0, 0.45, 0.9, seed=97))
    P.put("Entrance Hall", "hall_crates", 3.3, -17.5, 0.0, crate_stack(seed=98), jitter=8)
    P.put("Entrance Hall", "hall_barrel", 1.8, -17.9, 0.0, barrel(), jitter=10)
    P.wall_thing("Entrance Hall", "N", 4.6, 2.2, "hall_picture4", picture(0.8, 0.6))

    # ---- Store Room: shelves of jars, crates, barrels, boxes, planks, a sheet
    P.at_wall("Store Room", "W", [-3.5, -4.5, -6.0], "store_shelf1", shelf_unit(2.0, 2.1, 0.45, "pantry", seed=6))
    P.at_wall("Store Room", "N", [-18.5, -20.0], "store_shelf2", shelf_unit(1.8, 2.0, 0.42, "junk", seed=7))
    P.at_wall("Store Room", "N", [-11.0, -11.4], "store_barrels", barrels(3, seed=8))
    P.at_wall("Store Room", "S", [-20.5, -21.0], "store_crates", crate_stack(seed=9))
    P.at_wall("Store Room", "S", [-15.5, -16.5], "store_boxes", boxes(seed=10))
    P.at_wall("Store Room", "W", [-15.0, -16.5, -8.5], "store_planks", planks())
    P.at_wall("Store Room", "E", [-4.0, -3.2], "store_sheet", sheet_covered(1.8, 0.8, 1.0, seed=11))
    P.corner("Store Room", "SW", "store_barrel", barrel(), back="y")
    cobwebs(P, "Store Room", 4, seed=12)
    floor_pools(P, "Store Room", 1, seed=13)
    P.put("Store Room", "store_crates_nw", -19.0, -6.0, 0.0, crate_stack(seed=70), jitter=12)
    if P.put("Store Room", "store_table", -10.5, -5.0, 0.0, table(1.4, 0.8, seed=71, tex="grey"), jitter=5) is not None:
        P.put("Store Room", "store_chair", -10.4, -5.8, 0.0, chair(tipped=True), collide=False, jitter=20, check=False)
    P.put("Store Room", "store_barrels_se", -10.4, -15.6, 0.0, barrels(2, seed=72))
    P.wall_thing("Store Room", "S", -9.5, 1.9, "store_wall_shelf", wall_shelf(1.2, "junk", seed=73))
    debris(P, "Store Room", 12, seed=74)

    # ---- Kitchen: units with a sink along the north wall, fridge and stove, a table, shelves
    P.at_wall("Kitchen", "N", [-17.2, -16.6, -18.0], "kitchen_units", kitchen_units(3.6, sink_at=1.6, seed=14))
    P.at_wall("Kitchen", "W", [15.2, 14.8], "fridge", fridge())
    P.at_wall("Kitchen", "W", [9.6, 10.4, 6.0], "stove", stove())
    P.at_wall("Kitchen", "W", [7.0, 5.0, 4.4], "kitchen_units2", kitchen_units(1.8, seed=15, cabinets=False))
    P.at_wall("Kitchen", "S", [-19.0, -20.0], "kitchen_shelf", shelf_unit(1.6, 2.0, 0.4, "pantry", seed=16))
    P.at_wall("Kitchen", "S", [-13.5, -14.5], "kitchen_drawers", drawers(1.1, 0.5, 0.9, seed=17))
    tbl = P.put("Kitchen", "kitchen_table", -18.8, 3.4, 0.0, table(1.5, 0.9, seed=18), jitter=4)
    if tbl is not None:
        for cx, cy, hd, tip in ((-19.0, 2.55, 0.0, False), (-18.6, 4.3, 180.0, False), (-20.0, 3.5, -100.0, True)):
            P.put("Kitchen", "kitchen_chair", cx, cy, hd, chair(tip), collide=False, jitter=10, check=False)
    P.wall_thing("Kitchen", "E", 13.0, 1.9, "kitchen_shelf_w", wall_shelf(1.2, "pantry", seed=19))
    P.wall_thing("Kitchen", "S", -15.5, 2.1, "kitchen_clock", wall_clock())
    wall_blood(P, "Kitchen", step=3.0, chance=0.55, seed=20)
    cobwebs(P, "Kitchen", 3, seed=21)
    P.put("Kitchen", "kitchen_bags", -11.0, 13.6, 0.0, trash_bags(seed=75), jitter=20)
    P.at_wall("Kitchen", "E", [14.6, 14.0, 10.8], "kitchen_shelf2", shelf_unit(1.4, 1.9, 0.38, "pantry", seed=76))
    debris(P, "Kitchen", 10, seed=77)

    # ---- Living Room (it already has a sofa, armchair, TV, lamp and rug): more of it
    P.at_wall("Living Room", "N", [-5.6, -5.4], "living_shelf", shelf_unit(1.8, 2.1, 0.42, "books", seed=22))
    P.at_wall("Living Room", "E", [15.6, 15.2], "living_clock", grandfather_clock())
    P.at_wall("Living Room", "E", [6.0, 5.4, 14.6], "living_armchair", armchair())
    P.at_wall("Living Room", "S", [-4.6, -5.2, 4.6], "living_sheet", sheet_covered(1.6, 0.8, 0.9, seed=23))
    P.at_wall("Living Room", "S", [4.8, 4.2], "living_drawers", drawers(1.0, 0.45, 0.85, seed=24))
    P.wall_thing("Living Room", "W", 12.8, 2.1, "living_picture", picture(0.8, 1.0))
    P.wall_thing("Living Room", "E", 4.8, 2.0, "living_picture2", picture(0.6, 0.8))
    cobwebs(P, "Living Room", 3, seed=25)
    if P.put("Living Room", "living_rtable", 3.4, 13.2, 0.0, round_table(seed=78)) is not None:
        P.put("Living Room", "living_chair2", 4.6, 14.4, 180.0, armchair(), jitter=18, check=False)
    rug(P, "Living Room", -3.4, 13.8, 2.0, 1.5, 0.0, (0.70, 0.66, 0.64, 1))
    P.put("Living Room", "living_side", -4.2, 14.9, 0.0, side_table())
    debris(P, "Living Room", 8, seed=79)

    # ---- Bedroom (ground): dresser, nightstands, chair, a bath corner, boxes
    P.at_wall("Bedroom/Bath", "N", [13.9, 13.6], "bed_nightstand", nightstand(seed=26))
    P.at_wall("Bedroom/Bath", "N", [18.5, 18.8], "bed_nightstand2", nightstand(seed=27))
    P.at_wall("Bedroom/Bath", "N", [10.0, 9.4], "bed_drawers", drawers(1.1, 0.5, 0.9, mirror=True, seed=28))
    P.at_wall("Bedroom/Bath", "S", [21.7, 21.4], "bath_toilet", toilet())
    P.at_wall("Bedroom/Bath", "S", [20.3, 20.0], "bath_sink", pedestal_sink())
    P.at_wall("Bedroom/Bath", "E", [7.0, 6.4], "bed_rocker", rocking_chair_doll(), collide=True)
    P.at_wall("Bedroom/Bath", "W", [13.0, 13.8, 11.0], "bed_wardrobe", wardrobe(1.2, 0.6, 2.1))
    P.at_wall("Bedroom/Bath", "S", [10.0, 9.0], "bed_boxes", boxes(seed=29))
    P.wall_thing("Bedroom/Bath", "N", 11.5, 2.2, "bed_picture", picture(0.7, 0.9))
    wall_blood(P, "Bedroom/Bath", step=4.0, chance=0.45, seed=30)
    cobwebs(P, "Bedroom/Bath", 3, seed=31)
    rug(P, "Bedroom/Bath", 10.4, 10.8, 2.2, 3.0, 90.0)
    if P.put("Bedroom/Bath", "bed_armchair", 9.0, 11.0, -90.0, armchair(), jitter=12) is not None:
        P.put("Bedroom/Bath", "bed_side", 9.0, 12.3, 0.0, side_table(), check=False)
    P.at_wall("Bedroom/Bath", "E", [14.5, 14.0], "bed_vanity", drawers(1.0, 0.45, 0.8, mirror=True, seed=80))
    debris(P, "Bedroom/Bath", 8, seed=81)
    P.finish("ground floor")

    # ---- the cellar (its own layer)
    W._layer = W.basement_root
    C = Planner(W, 0, W.basement_root, {"Basement": CELLAR})
    C.at_wall("Basement", "N", [-12.0, -14.0, -8.0], "cellar_shelf", shelf_unit(2.2, 2.2, 0.45, "pantry", seed=32))
    C.at_wall("Basement", "N", [8.0, 9.0], "cellar_barrels", barrels(3, seed=33))
    C.at_wall("Basement", "W", [21.0, 22.5], "cellar_crates", crate_stack(seed=34))
    C.at_wall("Basement", "W", [27.5, 28.5], "cellar_bench", workbench(2.0))
    C.at_wall("Basement", "E", [21.5, 20.5], "cellar_crates2", crate_stack(seed=35))
    C.at_wall("Basement", "S", [-12.0, -10.0], "cellar_barrels2", barrels(2, seed=36))
    C.at_wall("Basement", "S", [9.0, 10.0], "cellar_boxes", boxes(seed=37))
    C.at_wall("Basement", "N", [-19.5, -20.5], "cellar_planks", planks())
    C.at_wall("Basement", "E", [30.0, 25.5], "cellar_shelf2", shelf_unit(1.6, 2.0, 0.42, "junk", seed=38))
    cobwebs(C, "Basement", 4, ceiling=3.35, seed=39)
    C.put("Basement", "cellar_crates3", -15.0, 26.5, 0.0, crate_stack(seed=82), jitter=15)
    C.put("Basement", "cellar_barrels3", 15.0, 22.5, 0.0, barrels(2, seed=83), jitter=10)
    if C.put("Basement", "cellar_table", -9.0, 29.8, 0.0, table(1.6, 0.85, seed=84, tex="grey"), jitter=6) is not None:
        C.put("Basement", "cellar_chair", -9.2, 28.9, 0.0, chair(), collide=False, jitter=25, check=False)
    debris(C, "Basement", 12, seed=85)
    C.finish("cellar")
    W._layer = W.root
    random.setstate(rnd)


def dress_upper(W):
    """First floor (call at the end of upper_floor.build_first_floor, inside world.upper_level())."""
    if not _ok(W):
        return
    rnd = random.getstate()
    random.seed(9187)
    P = Planner(W, 1, W._layer, UPPER_ROOMS)
    tile_floor(W, W._layer, UPPER_ROOMS["Bathroom"], W.tile_bath_tex, 3.2)

    # ---- Bathroom: blood everywhere, two sinks under cracked mirrors, a toilet, a tub, a towel
    P.at_wall("Bathroom", "S", [19.5, 20.0], "bath_tub2", bathtub())
    P.at_wall("Bathroom", "E", [-15.5, -16.0], "bath_toilet", toilet())
    P.at_wall("Bathroom", "N", [9.6, 10.0], "bath_sink2", pedestal_sink())
    P.at_wall("Bathroom", "N", [19.6, 20.2], "bath_shelf", shelf_unit(1.0, 1.8, 0.35, "bath", seed=40))
    P.at_wall("Bathroom", "E", [-3.6, -4.2], "bath_bucket", bucket_mop())
    P.wall_thing("Bathroom", "S", 14.2, 0.0, "bath_towel", lambda W2, r: towel_rail()[3](W2, r))
    wall_blood(P, "Bathroom", step=1.3, chance=0.95, size=(1.7, 2.6), seed=41)
    floor_pools(P, "Bathroom", 2, seed=42)
    cobwebs(P, "Bathroom", 3, seed=43)
    P.put("Bathroom", "bath_chair", 19.5, -5.2, 180.0, chair(tipped=True), jitter=20)
    debris(P, "Bathroom", 6, seed=86)

    # ---- Study: shelves, armchair, sheets, boxes of papers
    P.at_wall("Study", "S", [-20.0, -19.0], "study_shelf", shelf_unit(2.0, 2.2, 0.42, "books", seed=44))
    P.at_wall("Study", "W", [-15.0, -16.0, -8.5], "study_armchair", armchair())
    P.at_wall("Study", "N", [-10.0, -9.6, -20.5], "study_sheet", sheet_covered(1.6, 0.9, 1.1, seed=45))
    P.at_wall("Study", "E", [-4.0, -4.6, -12.5], "study_boxes", boxes(seed=46))
    P.at_wall("Study", "W", [-7.5, -8.0], "study_tall_sheet", tall_sheet())
    P.wall_thing("Study", "E", -12.8, 2.0, "study_picture", picture(0.7, 0.9))
    P.wall_thing("Study", "S", -14.0, 2.4, "study_clock", wall_clock())
    cobwebs(P, "Study", 4, seed=47)
    rug(P, "Study", -19.0, -15.4, 2.4, 3.0)
    if P.put("Study", "study_reading_chair", -19.6, -16.4, 0.0, armchair(), jitter=15) is not None:
        P.put("Study", "study_lamp_table", -18.3, -16.9, 0.0, side_table(), check=False)
    if P.put("Study", "study_long_table", -10.5, -14.2, 0.0, table(1.8, 0.9, seed=87), jitter=4) is not None:
        P.put("Study", "study_chair2", -10.8, -13.4, 180.0, chair(), collide=False, jitter=15, check=False)
        P.put("Study", "study_chair3", -10.2, -15.0, 0.0, chair(tipped=True), collide=False, jitter=15, check=False)
    debris(P, "Study", 12, seed=88)

    # ---- Nursery: rocking chair with a doll, shelves of toys, a little wardrobe
    P.at_wall("Nursery", "N", [-19.5, -20.0], "nursery_rocker", rocking_chair_doll())
    P.at_wall("Nursery", "S", [-15.5, -16.5, -19.5], "nursery_shelf", shelf_unit(1.4, 1.6, 0.38, "toys", seed=48))
    P.at_wall("Nursery", "W", [9.5, 10.0], "nursery_wardrobe", wardrobe(1.0, 0.55, 1.8))
    P.at_wall("Nursery", "E", [14.0, 13.0], "nursery_drawers", drawers(0.9, 0.45, 0.8, seed=49))
    P.wall_thing("Nursery", "E", 12.0, 1.9, "nursery_toys", wall_shelf(1.0, "toys", seed=50))
    P.wall_thing("Nursery", "N", -17.0, 2.0, "nursery_picture", picture(0.6, 0.7))
    wall_blood(P, "Nursery", step=5.0, chance=0.4, seed=51)
    cobwebs(P, "Nursery", 3, seed=52)
    rug(P, "Nursery", -11.0, 12.0, 2.2, 2.8, 0.0, (0.80, 0.70, 0.70, 1))
    P.put("Nursery", "nursery_tea", -10.6, 12.0, 0.0, kids_table(seed=89))
    P.put("Nursery", "nursery_horse", -19.5, 4.2, 0.0, rocking_horse(), jitter=10)
    debris(P, "Nursery", 6, seed=90)

    # ---- Master Bedroom: nightstands, chest, armchair, a second wardrobe, pictures
    P.at_wall("Master Bedroom", "N", [14.6, 14.4], "master_nightstand", nightstand(seed=53))
    P.at_wall("Master Bedroom", "N", [18.4, 18.6], "master_nightstand2", nightstand(seed=54))
    P.at_wall("Master Bedroom", "E", [2.0, 2.6], "master_armchair", armchair())
    P.at_wall("Master Bedroom", "S", [19.5, 20.5], "master_wardrobe", wardrobe(1.3, 0.62, 2.15))
    P.at_wall("Master Bedroom", "W", [3.5, 4.0], "master_sheet", sheet_covered(1.4, 0.8, 0.9, seed=55))
    P.at_wall("Master Bedroom", "N", [12.6, 13.0], "master_boxes", boxes(seed=56))
    P.wall_thing("Master Bedroom", "N", 16.5, 2.5, "master_picture", picture(1.0, 0.7, tilt=-4))
    P.wall_thing("Master Bedroom", "E", 10.0, 2.0, "master_picture2", picture(0.6, 0.8))
    wall_blood(P, "Master Bedroom", step=4.5, chance=0.45, seed=57)
    cobwebs(P, "Master Bedroom", 3, seed=58)
    rug(P, "Master Bedroom", 18.8, 10.6, 3.2, 2.4)
    if P.put("Master Bedroom", "master_sofa", 19.9, 10.6, 90.0, sofa(2.0)) is not None:
        P.put("Master Bedroom", "master_table", 18.3, 10.6, 0.0, round_table(seed=91), check=False)
    debris(P, "Master Bedroom", 6, seed=92)

    # ---- Gallery and Landing: sheets, a bench, boxes, pictures
    P.at_wall("Gallery", "W", [3.5, 4.0], "gallery_sheet", sheet_covered(1.5, 0.7, 1.0, seed=59))
    P.at_wall("Gallery", "E", [11.0, 3.0], "gallery_bench", bench(1.4))
    P.at_wall("Gallery", "N", [-4.5, -5.0, 4.5], "gallery_tall_sheet", tall_sheet())
    P.at_wall("Upper Landing", "W", [-14.0, -5.0], "landing_drawers", drawers(1.0, 0.45, 0.85, seed=60))
    P.at_wall("Upper Landing", "S", [2.0, 1.4], "landing_boxes", boxes(seed=61))
    P.wall_thing("Gallery", "W", 9.5, 2.1, "gallery_picture", picture(0.7, 0.9))
    P.wall_thing("Upper Landing", "W", -5.0, 2.0, "landing_picture", picture(0.6, 0.8))
    cobwebs(P, "Gallery", 2, seed=62)
    cobwebs(P, "Upper Landing", 3, seed=63)
    P.put("Gallery", "gallery_sheet2", -4.2, 14.6, 0.0, sheet_covered(1.5, 0.8, 0.9, seed=93))
    if P.put("Gallery", "gallery_table", 4.2, 11.6, 0.0, round_table(seed=94)) is not None:
        P.put("Gallery", "gallery_chair", 4.9, 12.4, 180.0, chair(), collide=False, jitter=15, check=False)
    rug(P, "Upper Landing", -4.2, -14.4, 2.0, 3.0)
    debris(P, "Gallery", 6, seed=95)
    debris(P, "Upper Landing", 6, seed=96)
    P.at_wall("Upper Landing", "S", [-0.8], "landing_clock", grandfather_clock())
    P.at_wall("Upper Landing", "W", [-6.6, -6.9], "landing_tall_sheet", tall_sheet())
    P.at_wall("Upper Landing", "N", [-4.5, -5.0], "landing_shelf", shelf_unit(1.6, 1.9, 0.38, "junk", seed=99))
    P.put("Upper Landing", "landing_crates", 4.8, -2.6, 0.0, crate_stack(seed=100), jitter=10)
    P.at_wall("Gallery", "E", [0.4, 0.6], "gallery_drawers", drawers(1.0, 0.45, 0.85, mirror=True, seed=101))
    P.at_wall("Gallery", "S", [-4.5, 4.5], "gallery_boxes", boxes(seed=102))
    P.finish("first floor")
    random.setstate(rnd)