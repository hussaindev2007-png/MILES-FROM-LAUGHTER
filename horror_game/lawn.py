"""The overgrown back lawn behind the cellar gate (used by world.py).

Once the 3 locks of the cellar gate are open, the steps behind it climb up into a dirty,
walled lawn at ground level (z 0). The monsters never come out here (World.in_safe_zone and a
monster block in the gateway). In the lawn: dead weeds and mud, a dead tree, old tyres, rusty
drums, a broken swing, a sheet on a washing line, the main gate (welded shut: no way out on
foot) and a small brick store room with the helicopter's ENGINE inside. A gap in the west wall
leads out to the cable car station on the cliff edge (cablecar.py).

    y = 62  +-------------- wall with the welded main gate --------------+
            |   swing                                                  |
            |                                          +------------+   |
            |   dead tree   washing line               | store room |   |
            |                                          |  (engine)  |   |
            |  tyres                                   +--- door ---+   |
            |                                                  drums    |
    y = 41.3 +--------- wall ---------+  steps up  +------- wall -------+
          x = -16                 cellar gate (y 32.7)                x = 16
"""
import random

from panda3d.core import Vec3

import house_look as HL

LAWN_X = 16.0
LAWN_Y0, LAWN_Y1 = 41.3, 62.0
WALL_H = 3.6
SHED_X, SHED_Y = 9.5, 56.5        # centre of the store room
SHED_W, SHED_D, SHED_H = 5.0, 4.0, 2.8
ENGINE_SPOT = (9.5, 57.0)         # where the engine lies inside the store room
MAIN_GATE_POS = Vec3(0.0, 61.3, 0.0)

WEED = (0.42, 0.40, 0.26, 1)
RUST = (0.36, 0.20, 0.12, 1)
BRICK = (0.62, 0.50, 0.44, 1)


def _box(world, parent, name, pos, scale, color, tex=None, tex_scale=(1.0, 1.0), hpr=None):
    node = HL._box(world, parent, name, Vec3(*pos), scale, color, tex, tex_scale)
    if hpr:
        node.setHpr(*hpr)
    return node


def build_lawn(world):
    """Everything in the lawn, on the world root (z 0 = the ground), lit by the moon."""
    root = world.root.attachNewNode("lawn")
    world.lawn_root = root
    for light in (getattr(world, "moon_light_np", None), getattr(world, "night_amb_np", None)):
        if light is not None:
            root.setLight(light)
    cols = world.colliders
    rng = random.Random(4141)

    # ground (small squares so the torch lights it) and mud
    HL.flat_grid(root, "lawn_ground", 0.0, (LAWN_Y0 + LAWN_Y1) * 0.5, 0.0, LAWN_X * 2, LAWN_Y1 - LAWN_Y0,
                 True, (0.55, 0.52, 0.42, 1), world.ground_tex, 0.25, step=0.8)
    for _ in range(9):
        x, y = rng.uniform(-14, 14), rng.uniform(43.5, 60)
        mud = HL._floor_mark(root, world.blood_floor_tex, x, y, rng.uniform(1.4, 2.6), rng.uniform(0, 360))
        if mud is not None:
            mud.setColorScale(0.45, 0.40, 0.30, 1)

    # boundary walls (old stone, too high to climb) + the welded main gate in the north wall
    wt = world.STONE_TINT
    walls = [(LAWN_X + 0.3, 51.65, 0.6, 21.3),
             (-9.5, LAWN_Y1 + 0.3, 13.0, 0.6), (9.5, LAWN_Y1 + 0.3, 13.0, 0.6),
             (-9.5, LAWN_Y0 - 0.3, 13.0, 0.6), (9.5, LAWN_Y0 - 0.3, 13.0, 0.6)]
    if getattr(world, "CABLE_CAR", False):
        # a gap in the west wall: out to the cable car station on the cliff (cablecar.py)
        import cablecar as CC
        y_lo, y_hi = LAWN_Y0 - 0.6, LAWN_Y1 + 0.6
        walls += [(-LAWN_X - 0.3, (y_lo + CC.GAP_Y0) * 0.5, 0.6, CC.GAP_Y0 - y_lo),
                  (-LAWN_X - 0.3, (CC.GAP_Y1 + y_hi) * 0.5, 0.6, y_hi - CC.GAP_Y1)]
        gap = root.attachNewNode("station_gap")
        _box(world, gap, "gap_lintel", (-LAWN_X - 0.3, (CC.GAP_Y0 + CC.GAP_Y1) * 0.5, 3.15),
             (0.7, CC.GAP_Y1 - CC.GAP_Y0 + 0.2, 0.9), wt, world.wall_tex, (1.0, 0.3))
        for y in (CC.GAP_Y0 + 0.12, CC.GAP_Y1 - 0.12):  # broken stones at the edges
            _box(world, gap, "gap_rubble", (-LAWN_X - 0.1 + random.uniform(-0.2, 0.2), y, 0.15),
                 (0.5, 0.35, 0.3), (0.40, 0.39, 0.38, 1), hpr=(random.uniform(0, 90), 0, 8))
    else:
        walls.append((-LAWN_X - 0.3, 51.65, 0.6, 21.3))
    for cx, cy, sx, sy in walls:
        HL.wall_box(root, "lawn_wall", cx, cy, 0.0, sx, sy, WALL_H, wt, world.wall_tex, "stone")
        cols.append((cx - sx * 0.5, cx + sx * 0.5, cy - sy * 0.5, cy + sy * 0.5))
    for sx in (-1, 1):  # short walls closing the gap beside the steps
        cx = sx * 3.0
        HL.wall_box(root, "lawn_wall", cx, LAWN_Y0 - 0.3, 0.0, 0.6, 0.6, WALL_H, wt, world.wall_tex, "stone")
    _main_gate(world, root, cols)

    _store_room(world, root, cols)
    _dead_tree(world, root, cols, -9.0, 51.5)
    _tyres(world, root, cols, -12.5, 45.0)
    for x, y, fallen in ((13.6, 44.2, False), (14.4, 45.3, False), (12.6, 46.4, True)):
        _drum(world, root, cols, x, y, fallen)
    _swing(world, root, cols, -12.0, 58.8)
    _washing_line(world, root, cols, -5.0, 55.5)
    _weeds(world, root, rng)


def _main_gate(world, root, cols):
    gate = root.attachNewNode("main_gate")
    gate.setPos(0.0, LAWN_Y1 + 0.05, 0.0)
    for sx in (-1, 1):
        _box(world, gate, "gate_pillar", (sx * 2.35, 0, 2.0), (0.8, 0.8, 4.0), world.STONE_TINT, world.wall_tex, (0.6, 1.2))
    iron = (0.10, 0.09, 0.09, 1)
    for i in range(15):  # bars
        x = -1.9 + i * (3.8 / 14)
        _box(world, gate, "gate_bar", (x, 0, 1.7), (0.05, 0.05, 3.3), iron)
    for z in (0.3, 1.6, 3.1):
        _box(world, gate, "gate_rail", (0, 0, z), (3.9, 0.07, 0.08), iron)
    _box(world, gate, "weld_seam", (0, -0.05, 1.7), (0.09, 0.06, 3.0), (0.30, 0.27, 0.22, 1))
    for z in (1.4, 1.75, 2.1):  # chain wrapped round the middle
        link = _box(world, gate, "chain", (0, -0.08, z), (0.5, 0.05, 0.05), (0.25, 0.22, 0.20, 1))
        link.setR(random.uniform(-20, 20))
    _box(world, gate, "padlock", (0, -0.12, 1.55), (0.16, 0.08, 0.2), (0.32, 0.26, 0.16, 1))
    cols.append((-2.0, 2.0, LAWN_Y1 - 0.1, LAWN_Y1 + 0.3))
    for sx in (-1, 1):  # the pillars close the gap to the walls
        cols.append((min(sx * 1.9, sx * 3.05), max(sx * 1.9, sx * 3.05), LAWN_Y1 - 0.4, LAWN_Y1 + 0.6))
    world.main_gate_pos = Vec3(MAIN_GATE_POS)


def _store_room(world, root, cols):
    """Small brick store room; its door hangs open. The engine lies inside (spawned as an item)."""
    shed = root.attachNewNode("store_room")
    x0, x1 = SHED_X - SHED_W * 0.5, SHED_X + SHED_W * 0.5
    y0, y1 = SHED_Y - SHED_D * 0.5, SHED_Y + SHED_D * 0.5
    t = 0.25
    door_w = 1.3
    walls = (
        (SHED_X, y1 - t * 0.5, SHED_W, t),                                  # back
        (x0 + t * 0.5, SHED_Y, t, SHED_D),                                  # left
        (x1 - t * 0.5, SHED_Y, t, SHED_D),                                  # right
        ((x0 + SHED_X - door_w * 0.5) * 0.5, y0 + t * 0.5, SHED_X - door_w * 0.5 - x0, t),   # front, left of door
        ((SHED_X + door_w * 0.5 + x1) * 0.5, y0 + t * 0.5, x1 - SHED_X - door_w * 0.5, t),   # front, right of door
    )
    for cx, cy, sx, sy in walls:
        HL.wall_box(shed, "shed_wall", cx, cy, 0.0, sx, sy, SHED_H, BRICK, world.plaster_tex, "plaster")
        cols.append((cx - sx * 0.5, cx + sx * 0.5, cy - sy * 0.5, cy + sy * 0.5))
    _box(world, shed, "shed_lintel", (SHED_X, y0 + t * 0.5, SHED_H - 0.3), (door_w + 0.1, t, 0.6), BRICK, world.plaster_tex)
    roof = _box(world, shed, "shed_roof", (SHED_X, SHED_Y, SHED_H + 0.08), (SHED_W + 0.5, SHED_D + 0.6, 0.06), RUST,
                world.roof_tex, (2.0, 1.0))
    roof.setP(-4)
    HL.flat_grid(shed, "shed_floor", SHED_X, SHED_Y, 0.01, SHED_W - 0.5, SHED_D - 0.5, True, (0.6, 0.58, 0.55, 1),
                 world.house_floor_tex, 0.3)
    # the door, hanging open on one hinge
    door = shed.attachNewNode("shed_door_hinge")
    door.setPos(SHED_X - door_w * 0.5, y0, 0)
    door.setHpr(-115, 0, 4)
    _box(world, door, "shed_door", (door_w * 0.5, 0, 1.0), (door_w - 0.05, 0.05, 2.0), (0.40, 0.30, 0.22, 1),
         world.roof_tex, (0.6, 1.0))
    # workbench along the back wall, a shelf with cans and tools
    _box(world, shed, "bench_top", (SHED_X, y1 - 0.6, 0.85), (2.4, 0.7, 0.07), (0.38, 0.28, 0.20, 1), world.roof_tex)
    for sx in (-1.1, 1.1):
        _box(world, shed, "bench_leg", (SHED_X + sx, y1 - 0.6, 0.42), (0.08, 0.6, 0.84), (0.30, 0.22, 0.16, 1))
    cols.append((SHED_X - 1.25, SHED_X + 1.25, y1 - 0.95, y1 - t))
    for i, (bx, col) in enumerate(((-0.8, (0.30, 0.30, 0.32, 1)), (-0.3, RUST), (0.5, (0.45, 0.12, 0.08, 1)))):
        _box(world, shed, "bench_junk", (SHED_X + bx, y1 - 0.6, 0.98), (0.22, 0.18, 0.2 + 0.05 * i), col)
    _box(world, shed, "shelf", (x1 - 0.45, SHED_Y - 0.3, 1.5), (0.45, 1.8, 0.05), (0.36, 0.27, 0.19, 1))
    _box(world, shed, "shelf", (x1 - 0.45, SHED_Y - 0.3, 0.8), (0.45, 1.8, 0.05), (0.36, 0.27, 0.19, 1))
    for i in range(5):
        _box(world, shed, "can", (x1 - 0.45, SHED_Y - 1.0 + i * 0.35, 1.62), (0.16, 0.16, 0.22),
             ((0.20, 0.25, 0.18, 1), RUST, (0.5, 0.45, 0.30, 1))[i % 3])
    cols.append((x1 - 0.7, x1 - t, SHED_Y - 1.2, SHED_Y + 0.6))
    # a chain hoist hanging over the spot where the engine was lifted off its stand
    _box(world, shed, "hoist_chain", (ENGINE_SPOT[0] + 0.6, ENGINE_SPOT[1], SHED_H - 0.7), (0.03, 0.03, 1.3),
         (0.25, 0.22, 0.20, 1))
    _box(world, shed, "hoist_hook", (ENGINE_SPOT[0] + 0.6, ENGINE_SPOT[1], SHED_H - 1.4), (0.1, 0.04, 0.12), RUST)


def _dead_tree(world, root, cols, x, y):
    tree = root.attachNewNode("dead_tree")
    tree.setPos(x, y, 0)
    bark = (0.22, 0.18, 0.15, 1)
    HL._vlathe(tree, "trunk", [(0.0, 0.42), (0.6, 0.30), (2.6, 0.22), (4.2, 0.12), (5.0, 0.04)], bark, world.roof_tex, seg=9)
    rng = random.Random(7)
    for i in range(7):
        b = tree.attachNewNode("branch_pivot")
        b.setPos(0, 0, rng.uniform(2.2, 4.3))
        b.setHpr(rng.uniform(0, 360), 0, rng.uniform(35, 70))
        HL._vlathe(b, "branch", [(0.0, 0.09), (rng.uniform(1.2, 2.2), 0.02)], bark, seg=6)
    rope = _box(world, tree, "noose_rope", (0.9, 0.3, 3.1), (0.025, 0.025, 1.0), (0.55, 0.48, 0.34, 1))
    rope.setR(3)
    cols.append((x - 0.45, x + 0.45, y - 0.45, y + 0.45))


def _tyres(world, root, cols, x, y):
    import world as W
    for i in range(3):
        t = W._make_torus("tyre", root, 0.38, 0.14, (0.07, 0.07, 0.07, 1), seg=16, tube_seg=6)
        t.setPos(x + random.uniform(-0.08, 0.08), y, 0.14 + i * 0.27)
        t.setP(90)
    t = W._make_torus("tyre", root, 0.38, 0.14, (0.07, 0.07, 0.07, 1), seg=16, tube_seg=6)
    t.setPos(x + 1.1, y + 0.4, 0.45)
    t.setHpr(30, 0, 12)
    cols.append((x - 0.55, x + 1.6, y - 0.55, y + 0.95))


def _drum(world, root, cols, x, y, fallen):
    d = root.attachNewNode("oil_drum")
    d.setPos(x, y, 0.3 if fallen else 0.0)
    HL._vlathe(d, "drum", [(0.0, 0.29), (0.02, 0.3), (0.45, 0.3), (0.47, 0.31), (0.9, 0.3), (0.92, 0.0)], RUST,
               world.roof_tex, seg=14)
    if fallen:
        d.setHpr(40, 90, 0)
    cols.append((x - 0.45, x + 0.45, y - 0.45, y + 0.45))


def _swing(world, root, cols, x, y):
    s = root.attachNewNode("swing")
    s.setPos(x, y, 0)
    iron = (0.18, 0.15, 0.13, 1)
    for sx in (-1.3, 1.3):
        for sy in (-0.5, 0.5):
            leg = _box(world, s, "swing_leg", (sx, sy * 0.6, 1.25), (0.08, 0.08, 2.6), iron)
            leg.setP(-sy * 22)
    _box(world, s, "swing_bar", (0, 0, 2.45), (2.8, 0.08, 0.08), iron)
    _box(world, s, "swing_chain", (-0.25, 0, 1.6), (0.02, 0.02, 1.7), iron)
    broken = _box(world, s, "swing_chain", (0.25, 0, 2.05), (0.02, 0.02, 0.8), iron)
    broken.setR(8)
    seat = _box(world, s, "swing_seat", (0.05, 0, 0.6), (0.6, 0.22, 0.04), (0.40, 0.30, 0.22, 1))
    seat.setR(-38)
    cols.append((x - 1.45, x - 1.15, y - 0.5, y + 0.5))
    cols.append((x + 1.15, x + 1.45, y - 0.5, y + 0.5))


def _washing_line(world, root, cols, x, y):
    for px in (x - 3.0, x + 3.0):
        _box(world, root, "line_pole", (px, y, 1.1), (0.08, 0.08, 2.2), (0.30, 0.25, 0.20, 1))
        cols.append((px - 0.2, px + 0.2, y - 0.2, y + 0.2))
    _box(world, root, "line", (x, y, 2.05), (6.0, 0.015, 0.015), (0.6, 0.6, 0.55, 1))
    sheet = HL.Mesh("sheet")
    sheet.grid(Vec3(x - 1.4, y, 0.65), Vec3(1, 0, 0), Vec3(0, 0, 1), 1.6, 1.4, Vec3(0, -1, 0), (0.78, 0.74, 0.68, 1),
               lambda p, a, b: (a / 1.6, b / 1.4), step=0.4)
    node = sheet.node(root)
    node.setTexture(world.fabric_tex)
    node.setTwoSided(True)
    node.setR(2)
    HL._decal(root, "sheet_blood", Vec3(x - 0.7, y - 0.01, 1.2), Vec3(1, 0, 0), Vec3(0, 0, 1), Vec3(0, -1, 0),
              0.9, 0.9, world.blood_wall_texs["hand"])


def _weeds(world, root, rng):
    """Clumps of tall dead weeds (merged into a few nodes so they stay cheap)."""
    holder = root.attachNewNode("weeds")
    for _ in range(46):
        x, y = rng.uniform(-15, 15), rng.uniform(42.2, 61.3)
        if abs(x - SHED_X) < 3.2 and abs(y - SHED_Y) < 2.8:
            continue
        if abs(x) < 2.2 and y < 44.5:
            continue  # keep the top of the steps clear
        clump = holder.attachNewNode("clump")
        clump.setPos(x, y, 0)
        for _b in range(rng.randint(5, 9)):
            h = rng.uniform(0.5, 1.3)
            blade = _box(world, clump, "weed", (rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), h * 0.5),
                         (0.025, 0.025, h), (WEED[0] * rng.uniform(0.8, 1.1), WEED[1] * rng.uniform(0.8, 1.1), WEED[2], 1))
            blade.setHpr(rng.uniform(0, 360), rng.uniform(-18, 18), rng.uniform(-18, 18))
    holder.flattenStrong()