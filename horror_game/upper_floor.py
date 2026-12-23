"""The first floor of the haveli and the grand staircase up to it (used by world.py).

Ground floor -> first floor: a wide wooden staircase along the Entrance Hall's east wall
(bottom at y=-5, top at y=-13). Upstairs (floor at World.UPPER_Z = 4.2, ceiling 4.2 higher):

    +---------------+-------------+-----------------+   y = 17
    |   Nursery     |   Gallery   |  Master Bedroom |
    |               |             |                 |
    +---------------+---- door ---+-----------------+   y = -1
    |    Study      |   Landing   |    Bathroom     |
    |               |  (stairs)   |                 |
    +---------------+-------------+-----------------+   y = -19
   x=-23          x=-7          x=7               x=23

Each floor has its own monster; a monster never takes the stairs (World.monster_blocks).
Everything here is built inside `with world.upper_level():`, so world._layer is the first-floor
node (local z 0 = its floor) and world.colliders is the first-floor collider list.
"""
import math
import random

from panda3d.core import Vec3

import furnish as FN
import house_look as HL
import rooftop as RT

UPPER_WINDOWS = (
    (-3.0, -18.6, 0.0, 1.0),     # Landing, south wall
    (-22.6, -12.0, 1.0, 0.0),    # Study, west wall
    (-22.6, 6.0, 1.0, 0.0),      # Nursery, west wall
    (22.6, 6.0, -1.0, 0.0),      # Master Bedroom, east wall
    (22.6, -12.0, -1.0, 0.0),    # Bathroom, east wall
)

# (name, kind, x, y, heading so the front faces into the room, prompt)
UPPER_HIDE_DEFS = (
    ("wardrobe_master", "wardrobe", 22.25, 13.5, -90, "in the wardrobe"),
    ("bed_nursery", "bed", -15.0, 15.45, 0, "under the little bed"),
    ("cabinet_study", "wardrobe", -22.25, -4.0, 90, "in the old cabinet"),
    ("linen_bathroom", "pantry", 16.0, -18.27, 180, "in the linen cupboard"),
)

# Free floor spots for items in the 4 rooms (the cellar key and a battery go here)
ITEM_SPOTS = {
    "Study": ((-15.0, -9.0), (-12.0, -6.0), (-18.5, -11.5)),
    "Nursery": ((-15.0, 8.0), (-12.0, 5.0), (-17.5, 11.0)),
    "Master Bedroom": ((14.0, 6.0), (11.5, 10.0), (17.5, 3.5)),
    "Bathroom": ((15.0, -9.0), (12.0, -6.5), (17.5, -12.5)),
}

WOOD = (0.50, 0.40, 0.33, 1)
DARK_WOOD = (0.24, 0.17, 0.13, 1)
IRON = (0.12, 0.11, 0.10, 1)


def around_stair_hole(world, x0, x1, y0, y1):
    """Rectangles that cover (x0..x1, y0..y1) except the opening above the grand staircase."""
    hx0, hx1, hy0, hy1 = world.UP_X0, world.UP_X1, world.UP_Y_TOP, world.UP_Y_BOTTOM
    return [
        (x0, x1, y0, hy0),      # south of the hole
        (x0, x1, hy1, y1),      # north of the hole
        (x0, hx0, hy0, hy1),    # west of the hole
        (hx1, x1, hy0, hy1),    # east of the hole
    ]


def _box(world, parent, name, pos, scale, color, tex=None, tex_scale=(1.0, 1.0)):
    return HL._box(world, parent, name, Vec3(*pos), scale, color, tex, tex_scale)


def _place(parent, name, x, y, heading):
    root = parent.attachNewNode(name)
    root.setPos(x, y, 0)
    root.setH(heading)
    return root


# =================================================================================================
# the grand staircase (ground layer)
# =================================================================================================
def build_staircase(world):
    root = world.root.attachNewNode("grand_staircase")
    x0, x1 = world.UP_X0, world.UP_X1
    yb, yt, n = world.UP_Y_BOTTOM, world.UP_Y_TOP, world.UP_STEPS
    depth = (yb - yt) / n
    rise = world.UPPER_Z / n
    for i in range(n):
        top = rise * (i + 1)
        yc = yb - depth * (i + 0.5)
        _box(world, root, "stair_step", (0.5 * (x0 + x1), yc, top * 0.5), (x1 - x0, depth, top),
             (0.62, 0.52, 0.44, 1), world.house_floor_tex, (0.8, max(0.3, top / 3.0)))
        _box(world, root, "stair_nosing", (0.5 * (x0 + x1), yc + depth * 0.5 - 0.03, top + 0.015),
             (x1 - x0 + 0.02, 0.08, 0.04), DARK_WOOD)
        if i % 2 == 0:  # balusters on the open side
            _box(world, root, "baluster", (x0 + 0.06, yc, top + 0.45), (0.05, 0.05, 0.9), DARK_WOOD)
    # sloped handrail on the open side
    length = math.hypot(yb - yt, world.UPPER_Z)
    rail = _box(world, root, "handrail", (x0 + 0.06, 0.5 * (yb + yt), world.UPPER_Z * 0.5 + 0.92),
                (0.09, length, 0.07), DARK_WOOD)
    rail.setP(math.degrees(math.atan2(world.UPPER_Z, yb - yt)) * -1.0)
    _box(world, root, "newel", (x0 + 0.06, yb - 0.1, 0.6), (0.14, 0.14, 1.2), DARK_WOOD)
    # the edge of the first-floor slab around the opening (seen from the stairs)
    _box(world, root, "slab_edge_w", (x0 - 0.06, 0.5 * (yb + yt), 4.05), (0.12, yb - yt, 0.3), WOOD, world.roof_tex)
    _box(world, root, "slab_edge_n", (0.5 * (x0 + x1), yb + 0.06, 4.05), (x1 - x0 + 0.12, 0.12, 0.3), WOOD, world.roof_tex)
    # ground floor: closed under the stairs (side + high end); monsters can't climb them
    world.colliders.append((x0 - 0.25, x0 + 0.05, yt, yb))
    world.colliders.append((x0 - 0.25, x1, yt - 0.3, yt + 0.1))
    world.monster_blocks[0].append((x0 - 0.25, x1, yb - 0.4, yb + 0.2))
    # first floor: railing round the opening; the upstairs monster can't go down
    world.upper_colliders.append((x0 - 0.25, x0 + 0.05, yt, yb))
    world.upper_colliders.append((x0 - 0.25, x1, yb - 0.3, yb))
    world.monster_blocks[1].append((x0 - 0.25, x1, yt - 0.2, yt + 0.4))


# =================================================================================================
# the first floor (inside world.upper_level())
# =================================================================================================
def build_first_floor(world):
    world.UPPER_WINDOWS_XY = UPPER_WINDOWS
    L = world._layer
    Z = world.UPPER_Z
    # floor (with the stair opening) and ceiling
    for x0, x1, y0, y1 in around_stair_hole(world, -23.0, 23.0, -19.0, 17.0):
        world._make_floor_or_ceiling(((x0 + x1) * 0.5, (y0 + y1) * 0.5, 0.0), (0, -90, 0), (x1 - x0, y1 - y0, 1),
                                     (0.92, 0.92, 0.92, 1), is_floor=True)
    # ceiling, with the opening for the stairs up to the roof (rooftop.py)
    for x0, x1, y0, y1 in RT.around_roof_hole(-23.0, 23.0, -19.0, 17.0):
        world._make_floor_or_ceiling(((x0 + x1) * 0.5, (y0 + y1) * 0.5, Z), (0, 90, 0), (x1 - x0, y1 - y0, 1),
                                     (0.85, 0.85, 0.85, 1), is_floor=False)
    beam_c, beam_y_c = (0.40, 0.38, 0.38, 1), (0.36, 0.34, 0.34, 1)
    hx0, hx1 = RT.RS_X0 - 0.05, RT.RS_X1 + 0.05
    for by in (-15.0, -9.0, -3.0, 4.0, 11.0):
        if RT.RS_Y_BOTTOM < by < RT.RS_Y_TOP:  # crosses the roof-stair opening: two pieces
            world._add_ceiling_beam((-22.6 + hx0) * 0.5, by, hx0 + 22.6, 0.40, sz=0.28, ceiling_z=Z, color=beam_c)
            world._add_ceiling_beam((hx1 + 22.6) * 0.5, by, 22.6 - hx1, 0.40, sz=0.28, ceiling_z=Z, color=beam_c)
        else:
            world._add_ceiling_beam(0.0, by, 45.2, 0.40, sz=0.28, ceiling_z=Z, color=beam_c)
    for bx in (-14.0, -7.0, 7.0, 14.0):
        world._add_ceiling_beam(bx, -1.0, 35.6, 0.34, sz=0.24, ceiling_z=Z, color=beam_y_c, hpr=(90, 0, 0))
    y_a, y_b = RT.RS_Y_BOTTOM - 0.05, RT.RS_Y_TOP + 0.05  # the middle beam stops at the opening
    world._add_ceiling_beam(0.0, (-18.8 + y_a) * 0.5, y_a + 18.8, 0.34, sz=0.24, ceiling_z=Z, color=beam_y_c, hpr=(90, 0, 0))
    world._add_ceiling_beam(0.0, (y_b + 16.8) * 0.5, 16.8 - y_b, 0.34, sz=0.24, ceiling_z=Z, color=beam_y_c, hpr=(90, 0, 0))
    for x, y in ((0.0, -10.0), (0.0, 8.0), (-15.0, -9.0), (-15.0, 8.0), (15.0, 8.0), (15.0, -9.0)):
        HL.hanging_bulb(world, x, y, Z)

    # walls: outer, then the inner walls cut at the doors
    st, sd = world.STONE_TINT, world.STONE_TINT_DARK
    world._add_wall_collider(0, -19, 46, 0.8, thickness=0.8, hpr=(180, 0, 0), scale=(46, 4.2, 1), color=st)
    world._add_wall_collider(-23, -1, 0.8, 36, thickness=0.8, hpr=(90, 0, 90), scale=(36, 4.2, 1), color=sd)
    world._add_wall_collider(23, -1, 0.8, 36, thickness=0.8, hpr=(-90, 0, 90), scale=(36, 4.2, 1), color=sd)
    world._add_wall_collider(0, 17, 46, 0.7, thickness=0.7, hpr=(0, 0, 0), scale=(46, 4.2, 1), color=st)
    gaps = world.UPPER_DOORWAYS
    world._add_h_wall_with_gaps(-1.0, -23.0, 23.0, world._gaps("h", -1.0, gaps), thickness=0.7, color=st)
    world._add_v_wall_with_gaps(-7.0, -19.0, 17.0, world._gaps("v", -7.0, gaps), thickness=0.7, color=sd)
    world._add_v_wall_with_gaps(7.0, -19.0, 17.0, world._gaps("v", 7.0, gaps), thickness=0.7, color=sd)
    world._build_doors(gaps)
    for px, py in ((-3.5, -6.0), (-3.5, 8.0), (3.5, 8.0)):
        world._add_3d_pillar(px, py, width=0.95, depth=0.95, height=4.2, color=st)

    _railing(world, L)
    HL.build_windows(world, UPPER_WINDOWS, parent=L)
    world._build_upper_hiding_spots(UPPER_HIDE_DEFS)
    fixed = len(world.colliders)      # walls, pillars, hiding places; everything after this is furniture
    for name, pos, hpr in (("art_gallery_w", Vec3(-6.55, 2.5, 2.05), (-90, 0, 0)),
                           ("art_gallery_e", Vec3(6.55, 3.0, 2.05), (90, 0, 0)),
                           ("art_landing", Vec3(-6.55, -15.0, 2.05), (-90, 0, 0))):
        world._add_wall_painting(name, pos, hpr=hpr, sx=1.3, sz=1.6)

    _master_bedroom(world, L)
    _nursery(world, L)
    _study(world, L)
    _bathroom(world, L)
    _gallery_and_landing(world, L)
    _floor_blood(world, L)
    FN.dress_upper(world)   # the Granny look: tiles, blood, cobwebs and more furniture (furnish.py)
    world.upper_furniture = list(world.colliders[fixed:])   # tech_floor.py puts machines there later


def _railing(world, L):
    """Wooden railing round the stair opening (south end open: that is where the stairs arrive)."""
    x0, x1, yt, yb = world.UP_X0, world.UP_X1, world.UP_Y_TOP, world.UP_Y_BOTTOM
    y = yt + 0.25
    while y < yb:
        _box(world, L, "baluster", (x0 - 0.1, y, 0.45), (0.05, 0.05, 0.9), DARK_WOOD)
        y += 0.5
    x = x0
    while x < x1:
        _box(world, L, "baluster", (x, yb - 0.15, 0.45), (0.05, 0.05, 0.9), DARK_WOOD)
        x += 0.5
    _box(world, L, "rail_w", (x0 - 0.1, 0.5 * (yt + yb), 0.93), (0.09, yb - yt, 0.07), DARK_WOOD)
    _box(world, L, "rail_n", (0.5 * (x0 + x1), yb - 0.15, 0.93), (x1 - x0, 0.09, 0.07), DARK_WOOD)
    _box(world, L, "newel_top", (x0 - 0.1, yt + 0.05, 0.6), (0.14, 0.14, 1.2), DARK_WOOD)


# ---- rooms ---------------------------------------------------------------------------------------
def _bed_frame(world, parent, w, length, stained=True):
    sheet = (0.78, 0.74, 0.70, 1)
    _box(world, parent, "bed_frame", (0, 0, 0.25), (w, length, 0.3), DARK_WOOD, world.roof_tex)
    _box(world, parent, "mattress", (0, 0.05, 0.5), (w - 0.1, length - 0.2, 0.22), sheet, world.fabric_tex, (1.2, 1.5))
    _box(world, parent, "headboard", (0, -length * 0.5 + 0.05, 0.75), (w + 0.1, 0.1, 1.1), DARK_WOOD, world.roof_tex)
    for sx in (-0.45, 0.45):
        _box(world, parent, "pillow", (sx * w * 0.5, -length * 0.5 + 0.35, 0.66), (w * 0.38, 0.4, 0.12), sheet, world.fabric_tex)
    if stained:  # a dark stain on the sheet
        HL._decal(parent, "bed_stain", Vec3(0.1, 0.15, 0.615), Vec3(1, 0, 0), Vec3(0, 1, 0), Vec3(0, 0, 1),
                  w * 0.7, w * 0.7, world.blood_floor_tex)


def _master_bedroom(world, L):
    bed = _place(L, "master_bed", 16.5, 15.4, 180.0)  # headboard against the north wall
    _bed_frame(world, bed, 2.0, 2.4)
    world.colliders.append((15.45, 17.55, 14.15, 16.65))
    dr = _place(L, "dresser", 15.0, -0.35, 0.0)         # against the wall to the bathroom, faces north
    paint = (0.66, 0.63, 0.58, 1)
    _box(world, dr, "dresser", (0, 0, 0.45), (1.6, 0.55, 0.9), paint, world.paint_tex)
    for z in (0.25, 0.6):
        _box(world, dr, "drawer", (0, 0.285, z), (1.45, 0.02, 0.28), (0.55, 0.52, 0.48, 1), world.paint_tex)
    mirror = HL._decal(dr, "mirror", Vec3(0, 0.0, 1.55), Vec3(-1, 0, 0), Vec3(0, 0, 1), Vec3(0, 1, 0),
                       0.9, 1.0, world.glass_tex, blend=False)
    mirror.setY(-0.235)
    _box(world, dr, "mirror_frame", (0, -0.26, 1.55), (1.02, 0.04, 1.12), DARK_WOOD)
    world.colliders.append((14.15, 15.85, -0.65, 0.0))


def _nursery(world, L):
    crib = _place(L, "crib", -10.5, 15.9, 0.0)
    w, d, h = 1.3, 0.75, 1.0
    _box(world, crib, "crib_base", (0, 0, 0.35), (w, d, 0.08), (0.70, 0.66, 0.60, 1), world.paint_tex)
    _box(world, crib, "crib_mattress", (0, 0, 0.42), (w - 0.1, d - 0.1, 0.08), (0.60, 0.56, 0.52, 1), world.fabric_tex)
    for sx in (-1, 1):
        _box(world, crib, "crib_post", (sx * w * 0.5, -d * 0.5, h * 0.5), (0.06, 0.06, h), (0.70, 0.66, 0.60, 1))
        _box(world, crib, "crib_post", (sx * w * 0.5, d * 0.5, h * 0.5), (0.06, 0.06, h), (0.70, 0.66, 0.60, 1))
    for i in range(12):
        x = -w * 0.5 + w * (i + 0.5) / 12
        for sy in (-1, 1):
            _box(world, crib, "crib_bar", (x, sy * d * 0.5, 0.68), (0.025, 0.025, 0.56), (0.70, 0.66, 0.60, 1))
    for sy in (-1, 1):
        _box(world, crib, "crib_rail", (0, sy * d * 0.5, 0.97), (w, 0.05, 0.05), (0.70, 0.66, 0.60, 1))
    world.colliders.append((-11.2, -9.8, 15.45, 16.65))
    chest = _place(L, "toy_chest", -11.0, -0.35, 0.0)
    _box(world, chest, "chest", (0, 0, 0.3), (1.1, 0.55, 0.6), (0.55, 0.30, 0.26, 1), world.paint_tex)
    _box(world, chest, "chest_lid", (0, 0.05, 0.62), (1.14, 0.6, 0.05), (0.45, 0.24, 0.20, 1), world.paint_tex)
    world.colliders.append((-11.6, -10.4, -0.65, 0.0))
    for i, (x, y) in enumerate(((-13.2, 13.2), (-12.6, 13.6), (-13.0, 12.6))):  # toy blocks on the floor
        blk = _box(world, L, "toy_block", (x, y, 0.09), (0.18, 0.18, 0.18),
                   ((0.55, 0.12, 0.10, 1), (0.20, 0.30, 0.45, 1), (0.60, 0.55, 0.30, 1))[i])
        blk.setH(random.uniform(0, 90))


def _study(world, L):
    shelf = _place(L, "bookshelf", -15.0, -1.6, 180.0)  # against the wall to the nursery
    _box(world, shelf, "shelf_case", (0, 0, 1.2), (3.0, 0.45, 2.4), DARK_WOOD, world.roof_tex, (2.0, 1.5))
    rng = random.Random(21)
    for z in (0.35, 0.95, 1.55, 2.1):
        _box(world, shelf, "shelf", (0, 0.03, z - 0.06), (2.9, 0.42, 0.04), WOOD)
        x = -1.4
        while x < 1.35:
            bw = rng.uniform(0.05, 0.11)
            bh = rng.uniform(0.32, 0.46)
            col = rng.choice(((0.35, 0.10, 0.08, 1), (0.18, 0.20, 0.14, 1), (0.40, 0.33, 0.22, 1), (0.15, 0.12, 0.10, 1)))
            book = _box(world, shelf, "book", (x + bw * 0.5, 0.06, z + bh * 0.5 - 0.04), (bw, 0.3, bh), col)
            if rng.random() < 0.12:
                book.setR(rng.uniform(-18, 18))
            x += bw + 0.01
    world.colliders.append((-16.55, -13.45, -1.85, -1.35))
    desk = _place(L, "desk", -15.5, -15.0, 0.0)
    _box(world, desk, "desk_top", (0, 0, 0.76), (1.6, 0.8, 0.05), DARK_WOOD, world.roof_tex)
    for sx in (-0.72, 0.72):
        _box(world, desk, "desk_side", (sx, 0, 0.37), (0.08, 0.75, 0.74), DARK_WOOD, world.roof_tex)
    paper = HL._decal(desk, "papers", Vec3(0.2, 0.0, 0.79), Vec3(1, 0, 0), Vec3(0, 1, 0), Vec3(0, 0, 1),
                      0.5, 0.4, world.paint_tex, blend=False)
    paper.setH(12)
    _chair(world, L, -15.5, -13.9, 180.0)
    world.colliders.append((-16.35, -14.65, -15.45, -14.55))


def _chair(world, L, x, y, heading, tipped=False):
    ch = _place(L, "chair", x, y, heading)
    _box(world, ch, "seat", (0, 0, 0.46), (0.48, 0.48, 0.05), DARK_WOOD, world.roof_tex)
    _box(world, ch, "back", (0, -0.22, 0.85), (0.46, 0.05, 0.75), DARK_WOOD, world.roof_tex)
    for sx in (-0.2, 0.2):
        for sy in (-0.2, 0.2):
            _box(world, ch, "leg", (sx, sy, 0.22), (0.05, 0.05, 0.45), DARK_WOOD)
    if tipped:
        ch.setR(84)
        ch.setZ(0.25)
    return ch


def _bathroom(world, L):
    tub = _place(L, "bathtub", 12.0, -18.17, 0.0)
    enamel = (0.72, 0.70, 0.66, 1)
    _box(world, tub, "tub_outer", (0, 0, 0.36), (1.9, 0.85, 0.55), enamel, world.paint_tex)
    _box(world, tub, "tub_rim", (0, 0, 0.645), (1.96, 0.9, 0.04), enamel, world.paint_tex)
    water = HL._decal(tub, "tub_water", Vec3(0, 0, 0.67), Vec3(1, 0, 0), Vec3(0, 1, 0), Vec3(0, 0, 1),
                      1.7, 0.66, world.blood_floor_tex, blend=False)  # dark red water...
    water.setColorScale(0.55, 0.30, 0.28, 1)
    for sx in (-0.8, 0.8):
        for sy in (-0.32, 0.32):
            _box(world, tub, "claw_foot", (sx, sy, 0.05), (0.1, 0.1, 0.1), IRON)
    world.colliders.append((11.0, 13.0, -18.65, -17.7))
    sink = _place(L, "sink", 12.0, -1.6, 180.0)  # against the wall to the master bedroom
    _box(world, sink, "sink_bowl", (0, 0, 0.82), (0.6, 0.45, 0.16), enamel, world.paint_tex)
    _box(world, sink, "sink_leg", (0, 0.05, 0.4), (0.16, 0.16, 0.8), enamel, world.paint_tex)
    m = HL._decal(sink, "bath_mirror", Vec3(0, 0, 1.6), Vec3(-1, 0, 0), Vec3(0, 0, 1), Vec3(0, 1, 0),
                  0.55, 0.7, world.glass_tex, blend=False)
    m.setY(-0.2)
    _box(world, sink, "mirror_frame", (0, -0.22, 1.6), (0.63, 0.03, 0.78), IRON)
    world.colliders.append((11.65, 12.35, -1.9, -1.35))


def _gallery_and_landing(world, L):
    runner = HL.Mesh("gallery_runner")
    runner.grid(Vec3(-0.9, 0.5, 0.004), Vec3(1, 0, 0), Vec3(0, 1, 0), 1.8, 8.0, HL.UP, (0.9, 0.9, 0.9, 1),
                lambda p, a, b: (a / 1.8, b / 3.0), step=0.6)  # up to the roof stairs
    runner.node(L).setTexture(world.rug_tex)
    sb = _place(L, "sideboard", -6.35, 13.0, -90.0)
    _box(world, sb, "sideboard", (0, 0, 0.45), (2.0, 0.55, 0.9), DARK_WOOD, world.roof_tex, (1.5, 0.8))
    _vlathe_candle(world, sb)
    world.colliders.append((-6.65, -6.05, 11.95, 14.05))
    _clock(world, L, 6.32, 14.5)
    world.colliders.append((6.0, 6.65, 14.15, 14.85))
    _chair(world, L, -5.2, -17.6, 30.0, tipped=True)  # knocked over on the landing
    world.colliders.append((-5.9, -4.5, -18.3, -16.9))


def _vlathe_candle(world, sb):
    HL._vlathe(sb, "candlestick", [(0.9, 0.07), (0.93, 0.07), (0.95, 0.02), (1.2, 0.02), (1.22, 0.05), (1.24, 0.05)],
               (0.45, 0.38, 0.22, 1))
    HL._vlathe(sb, "candle", [(1.24, 0.022), (1.42, 0.022)], (0.80, 0.76, 0.66, 1), seg=8)


def _clock(world, L, x, y):
    """Grandfather clock against the gallery's east wall, facing west."""
    c = _place(L, "clock", x, y, 90.0)
    _box(world, c, "clock_case", (0, 0, 1.05), (0.55, 0.42, 2.1), DARK_WOOD, world.roof_tex, (0.6, 2.0))
    _box(world, c, "clock_hood", (0, 0, 2.2), (0.62, 0.46, 0.2), DARK_WOOD, world.roof_tex)
    face = HL._decal(c, "clock_face", Vec3(0, 0.215, 1.78), Vec3(-1, 0, 0), Vec3(0, 0, 1), Vec3(0, 1, 0),
                     0.4, 0.4, world.paint_tex, blend=False)
    face.setColorScale(1.15, 1.1, 1.0, 1)
    for ang in (35.0, 160.0):  # stopped hands
        hand = _box(world, c, "clock_hand", (0, 0.225, 1.78), (0.015, 0.01, 0.15), IRON)
        hand.setR(ang)
        hand.setPos(hand, 0, 0, 0.07)
    _box(world, c, "pendulum_window", (0, 0.215, 1.0), (0.3, 0.01, 0.7), (0.05, 0.05, 0.05, 1))


def _floor_blood(world, L):
    rooms = ((-21.0, -9.0, -17.0, -3.0), (-21.0, -9.0, 1.0, 13.0), (9.0, 21.0, 1.0, 12.0),
             (9.0, 21.0, -16.0, -3.0), (-5.0, 3.0, 1.0, 15.0), (-6.0, 3.0, -18.0, -3.0))
    for x0, x1, y0, y1 in rooms:
        for _ in range(random.randint(1, 2)):
            HL._floor_mark(L, world.blood_floor_tex, random.uniform(x0, x1), random.uniform(y0, y1),
                           random.uniform(0.9, 1.5), random.uniform(0, 360))
    # small footprints of blood leading from the nursery door along the gallery
    for i in range(7):
        HL._floor_mark(L, world.blood_wall_texs["splat"], -5.6 + i * 0.75, 8.0 + (0.18 if i % 2 else -0.18),
                       0.32, random.uniform(0, 360))