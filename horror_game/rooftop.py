"""The roof, the stairs up to it, the helicopter and the ending (used by world.py and main.py).

New escape: the open cellar gate leads out to the back lawn (lawn.py), where the store room
holds the helicopter's ENGINE. Upstairs (the Mannequin's floor) lie the PETROL can and the
helicopter KEY. A second staircase in the Gallery climbs to the flat roof (a small stair hut,
the "mumty", stands over it). The helicopter on the roof needs all three (and its battery,
which sits in a locked box behind the cabin - the cable car can take it, see cablecar.py);
then E = take off. Both monsters burst out of the stair hut and can only watch you fly away.

Levels: 0 ground + cellar + lawn, 1 first floor, 2 roof (World.ROOF_Z = 8.4). Nobody hunts you
on the roof or in the lawn (World.in_safe_zone).
"""
import math
import random

from panda3d.core import PNMImage, Point3, Vec3

import house_look as HL

# Roof stairs in the Gallery: bottom (first floor) at y=9.0, top (roof) at y=15.0, x -1.1..1.1
RS_X0, RS_X1 = -1.1, 1.1
RS_Y_BOTTOM, RS_Y_TOP = 9.0, 15.0
RS_STEPS = 14
# Stair hut on the roof (outer walls), with two doorways in its south wall at x = +-2.0
HUT_X0, HUT_X1, HUT_Y0, HUT_Y1, HUT_H = -3.15, 3.15, 8.15, 16.65, 2.7
HUT_DOORS_X = (-2.0, 2.0)
HELI_POS = (0.0, -6.0)            # the helicopter stands here on the roof, nose to the north (+y)
HELI_REACH = 3.4

OLIVE = (0.31, 0.34, 0.25, 1)
OLIVE_DARK = (0.22, 0.24, 0.18, 1)
GLASS = (0.09, 0.11, 0.12, 1)
METAL = (0.30, 0.30, 0.31, 1)
DARK = (0.08, 0.08, 0.08, 1)
DARK_WOOD = (0.24, 0.17, 0.13, 1)


def _w():
    import world
    return world


def CC():
    import cablecar
    return cablecar


def _box(world, parent, name, pos, scale, color, tex=None, tex_scale=(1.0, 1.0), hpr=None):
    node = HL._box(world, parent, name, Vec3(*pos), scale, color, tex, tex_scale)
    if hpr:
        node.setHpr(*hpr)
    return node


def on_roof_stairs(x, y):
    return RS_X0 <= x <= RS_X1 and RS_Y_BOTTOM <= y <= RS_Y_TOP


def roof_stairs_height(world, y):
    return world.UPPER_Z + world.UPPER_Z * (y - RS_Y_BOTTOM) / (RS_Y_TOP - RS_Y_BOTTOM)


def around_roof_hole(x0, x1, y0, y1):
    """Rectangles covering (x0..x1, y0..y1) except the opening above the roof stairs."""
    return [(x0, x1, y0, RS_Y_BOTTOM), (x0, x1, RS_Y_TOP, y1), (x0, RS_X0, RS_Y_BOTTOM, RS_Y_TOP),
            (RS_X1, x1, RS_Y_BOTTOM, RS_Y_TOP)]


# =================================================================================================
# stairs from the first floor to the roof (built inside world.upper_level())
# =================================================================================================
def build_roof_stairs(world):
    L = world._layer
    depth = (RS_Y_TOP - RS_Y_BOTTOM) / RS_STEPS
    rise = world.UPPER_Z / RS_STEPS
    for i in range(RS_STEPS):
        top = rise * (i + 1)
        yc = RS_Y_BOTTOM + depth * (i + 0.5)
        _box(world, L, "roof_step", (0.0, yc, top * 0.5), (RS_X1 - RS_X0, depth, top), (0.62, 0.52, 0.44, 1),
             world.house_floor_tex, (0.8, max(0.3, top / 3.0)))
        _box(world, L, "roof_step_nosing", (0.0, yc - depth * 0.5 + 0.03, top + 0.015), (RS_X1 - RS_X0 + 0.02, 0.08, 0.04),
             DARK_WOOD)
        if i % 2 == 0:
            for x in (RS_X0 - 0.06, RS_X1 + 0.06):
                _box(world, L, "baluster", (x, yc, top + 0.45), (0.05, 0.05, 0.9), DARK_WOOD)
    length = math.hypot(RS_Y_TOP - RS_Y_BOTTOM, world.UPPER_Z)
    for x in (RS_X0 - 0.06, RS_X1 + 0.06):
        rail = _box(world, L, "handrail", (x, (RS_Y_BOTTOM + RS_Y_TOP) * 0.5, world.UPPER_Z * 0.5 + 0.92),
                    (0.09, length, 0.07), DARK_WOOD)
        rail.setP(math.degrees(math.atan2(world.UPPER_Z, RS_Y_TOP - RS_Y_BOTTOM)))
    # first floor: closed sides and the space under the high end; the Mannequin can't climb
    world.colliders.append((RS_X0 - 0.3, RS_X0, RS_Y_BOTTOM, RS_Y_TOP))
    world.colliders.append((RS_X1, RS_X1 + 0.3, RS_Y_BOTTOM, RS_Y_TOP))
    world.colliders.append((RS_X0 - 0.3, RS_X1 + 0.3, RS_Y_TOP - 0.1, 16.7))
    world.monster_blocks[1].append((RS_X0 - 0.3, RS_X1 + 0.3, RS_Y_BOTTOM - 0.3, RS_Y_BOTTOM - 0.05))


# =================================================================================================
# the roof (built inside world.roof_level(): world._layer = the roof node, local z 0 = roof floor)
# =================================================================================================
def build_roof(world):
    R = world._layer
    for light in (getattr(world, "moon_light_np", None), getattr(world, "night_amb_np", None)):
        if light is not None:
            R.setLight(light)
    cols = world.colliders
    concrete = (0.56, 0.54, 0.51, 1)
    for x0, x1, y0, y1 in around_roof_hole(-23.0, 23.0, -19.0, 17.0):
        HL.flat_grid(R, "roof_floor", (x0 + x1) * 0.5, (y0 + y1) * 0.5, 0.0, x1 - x0, y1 - y0, True, concrete,
                     world.paint_tex, 0.35, step=0.8)
    # parapet round the edge (on top of the outer walls)
    for cx, cy, sx, sy in ((0.0, -19.0, 46.0, 0.8), (-23.0, -1.0, 0.8, 36.0), (23.0, -1.0, 0.8, 36.0), (0.0, 17.0, 46.0, 0.7)):
        HL.wall_box(R, "parapet", cx, cy, 0.0, sx, sy, 1.1, HL.PLASTER_TINT, world.plaster_tex, "plaster")
        _box(world, R, "parapet_cap", (cx, cy, 1.13), (sx + 0.1, sy + 0.1, 0.06), (0.50, 0.48, 0.45, 1))
        cols.append((cx - sx * 0.5, cx + sx * 0.5, cy - sy * 0.5, cy + sy * 0.5))
    _stair_hut(world, R, cols)
    _helipad(world, R)
    build_helicopter(world, R)
    # rooftop clutter: a black water tank, an old TV antenna, a few broken crates
    tank = R.attachNewNode("water_tank")
    tank.setPos(17.5, 12.5, 0)
    HL._vlathe(tank, "tank", [(0.0, 0.85), (0.1, 0.9), (1.55, 0.9), (1.75, 0.55), (1.8, 0.2), (1.85, 0.0)],
               (0.10, 0.10, 0.10, 1), seg=18)
    cols.append((16.5, 18.5, 11.5, 13.5))
    _box(world, R, "antenna_mast", (-18.0, -14.0, 2.0), (0.06, 0.06, 4.0), METAL)
    for z, w in ((3.6, 1.6), (3.2, 1.3), (2.8, 1.0)):
        _box(world, R, "antenna_bar", (-18.0, -14.0, z), (w, 0.03, 0.03), METAL)
    cols.append((-18.3, -17.7, -14.3, -13.7))
    for x, y, h in ((-15.0, 10.5, 25), (-14.2, 11.2, 70), (14.0, -15.5, 10)):
        _box(world, R, "crate", (x, y, 0.3), (0.7, 0.7, 0.6), (0.40, 0.31, 0.22, 1), world.roof_tex, hpr=(h, 0, 0))
        cols.append((x - 0.5, x + 0.5, y - 0.5, y + 0.5))


def _stair_hut(world, R, cols):
    """The small room over the roof stairs (mumty). The monsters come out of its doorways."""
    t = 0.25
    door_w = 1.3
    segs = [(HUT_X0 + t * 0.5, (HUT_Y0 + HUT_Y1) * 0.5, t, HUT_Y1 - HUT_Y0),
            (HUT_X1 - t * 0.5, (HUT_Y0 + HUT_Y1) * 0.5, t, HUT_Y1 - HUT_Y0),
            (0.0, HUT_Y1 - t * 0.5, HUT_X1 - HUT_X0, t)]
    edges = [HUT_X0] + [v for dx in HUT_DOORS_X for v in (dx - door_w * 0.5, dx + door_w * 0.5)] + [HUT_X1]
    for a, b in zip(edges[0::2], edges[1::2]):
        segs.append(((a + b) * 0.5, HUT_Y0 + t * 0.5, b - a, t))
    for cx, cy, sx, sy in segs:
        HL.wall_box(R, "hut_wall", cx, cy, 0.0, sx, sy, HUT_H, HL.PLASTER_TINT, world.plaster_tex, "plaster")
        cols.append((cx - sx * 0.5, cx + sx * 0.5, cy - sy * 0.5, cy + sy * 0.5))
    for dx in HUT_DOORS_X:
        _box(world, R, "hut_lintel", (dx, HUT_Y0 + t * 0.5, HUT_H - 0.25), (door_w, t, 0.5), HL.PLASTER_TINT, world.plaster_tex)
    _box(world, R, "hut_roof", (0.0, (HUT_Y0 + HUT_Y1) * 0.5, HUT_H + 0.07), (HUT_X1 - HUT_X0 + 0.2, HUT_Y1 - HUT_Y0 + 0.2, 0.14),
         (0.45, 0.43, 0.40, 1), world.paint_tex)
    # railing round the opening inside the hut; it ends before the top, so you can step off
    # sideways onto the roof (and walk round to the doorways)
    y_end = RS_Y_TOP - 0.5
    for x in (RS_X0 - 0.1, RS_X1 + 0.1):
        y = RS_Y_BOTTOM + 0.2
        while y < y_end:
            _box(world, R, "baluster", (x, y, 0.45), (0.05, 0.05, 0.9), DARK_WOOD)
            y += 0.5
        _box(world, R, "rail", (x, (RS_Y_BOTTOM + y_end) * 0.5, 0.93), (0.08, y_end - RS_Y_BOTTOM, 0.07), DARK_WOOD)
    _box(world, R, "rail", (0.0, RS_Y_BOTTOM - 0.1, 0.93), (RS_X1 - RS_X0 + 0.2, 0.08, 0.07), DARK_WOOD)
    cols.append((RS_X0 - 0.25, RS_X0, RS_Y_BOTTOM, y_end))
    cols.append((RS_X1, RS_X1 + 0.25, RS_Y_BOTTOM, y_end))
    cols.append((RS_X0 - 0.25, RS_X1 + 0.25, RS_Y_BOTTOM - 0.25, RS_Y_BOTTOM))
    HL.hanging_bulb(world, -2.0, 12.0, HUT_H, drop=0.5)


def _helipad_image(size=128):
    img = PNMImage(size, size, 4)
    rng = random.Random(77)
    c = size / 2
    for y in range(size):
        for x in range(size):
            d = math.hypot(x + 0.5 - c, y + 0.5 - c) / c
            a = 1.0 if 0.82 < d < 0.92 else 0.0
            u, v = (x + 0.5 - c) / c, (y + 0.5 - c) / c
            if abs(v) < 0.42 and (0.18 < abs(u) < 0.3 or (abs(u) < 0.3 and abs(v) < 0.06)):
                a = 1.0  # the H
            a *= 0.55 if rng.random() < 0.55 else 0.1  # worn paint
            img.setXelA(x, y, 0.80, 0.78, 0.70, a)
    return img


def _helipad(world, R):
    tex = HL._texture("helipad", HL._cached("helipad", 128, 4, _helipad_image), clamp=True)
    HL._decal(R, "helipad", Vec3(HELI_POS[0], HELI_POS[1], 0.006), Vec3(1, 0, 0), Vec3(0, 1, 0), HL.UP, 7.0, 7.0, tex)


# =================================================================================================
# the helicopter
# =================================================================================================
def build_helicopter(world, R):
    """Old military helicopter. Built in a 'body' node with +X forward, then turned nose north.
    world.heli = dict of the parts the game changes (engine bay, fuel flap, key, rotors)."""
    W = _w()
    root = R.attachNewNode("helicopter")
    root.setPos(HELI_POS[0], HELI_POS[1], 0.0)
    body = root.attachNewNode("heli_body")
    body.setH(90)  # +X (forward) -> +Y (north)
    shell = body.attachNewNode("heli_shell")  # the outer skin (hidden for the cockpit view)
    cab = W._make_lathe("fuselage", shell, [
        (-1.45, 0.0, OLIVE), (-1.4, 0.55, OLIVE), (-0.95, 0.88, OLIVE), (0.25, 0.98, OLIVE), (0.85, 0.96, GLASS),
        (1.45, 0.84, GLASS), (1.9, 0.56, GLASS), (2.1, 0.25, OLIVE_DARK), (2.18, 0.0, OLIVE_DARK)], seg=20)
    cab.setZ(1.35)
    boom = W._make_lathe("tail_boom", shell, [(-5.65, 0.0, OLIVE), (-5.6, 0.12, OLIVE), (-1.35, 0.32, OLIVE),
                                             (-1.3, 0.0, OLIVE)], seg=12)
    boom.setZ(1.62)
    _box(world, shell, "tail_fin", (-5.3, 0.0, 2.1), (0.7, 0.06, 1.0), OLIVE_DARK, hpr=(0, 0, -18))
    _box(world, shell, "stabiliser", (-4.6, 0.0, 1.62), (0.45, 1.5, 0.05), OLIVE_DARK)
    _box(world, shell, "side_stripe", (0.0, 0.0, 1.35), (0.5, 1.99, 0.18), (0.55, 0.12, 0.08, 1))
    _box(world, shell, "rust", (-0.5, 0.0, 0.75), (1.6, 1.7, 0.35), (0.28, 0.20, 0.13, 1))
    # skids
    for side in (-1, 1):
        _box(world, body, "skid", (0.3, side * 0.95, 0.05), (3.5, 0.08, 0.08), METAL)
        _box(world, body, "skid_tip", (2.1, side * 0.95, 0.16), (0.35, 0.08, 0.08), METAL, hpr=(0, 0, -35))
        for sx in (-0.6, 1.0):
            _box(world, body, "strut", (sx, side * 0.82, 0.32), (0.08, 0.08, 0.6), METAL, hpr=(0, side * 18, 0))
    # inside: seats, dashboard, stick, the ignition key (hidden in the ending so the view is clear)
    interior = body.attachNewNode("heli_interior")
    for side in (-1, 1):
        _box(world, interior, "seat", (0.55, side * 0.38, 0.95), (0.5, 0.5, 0.12), DARK)
        _box(world, interior, "seat_back", (0.3, side * 0.38, 1.3), (0.1, 0.5, 0.65), DARK)
    _box(world, interior, "dashboard", (1.45, 0.0, 1.2), (0.35, 1.3, 0.35), (0.12, 0.12, 0.12, 1))
    for i in range(5):
        _box(world, interior, "gauge", (1.27, -0.45 + i * 0.22, 1.32), (0.02, 0.12, 0.12), (0.55, 0.52, 0.40, 1))
    _box(world, interior, "stick", (0.95, 0.38, 1.05), (0.04, 0.04, 0.5), DARK)
    # engine bay on top behind the mast: open + empty until the engine is fitted
    _box(world, body, "engine_bay", (-0.65, 0.0, 2.25), (1.1, 0.85, 0.3), DARK)
    hatch_pivot = body.attachNewNode("hatch_pivot")
    hatch_pivot.setPos(-1.2, 0.0, 2.42)
    _box(world, hatch_pivot, "hatch", (0.55, 0.0, 0.0), (1.1, 0.9, 0.05), OLIVE)
    hatch_pivot.setR(-70)  # standing open
    engine = body.attachNewNode("fitted_engine")
    engine.setPos(-0.65, 0.0, 2.15)
    make_engine(engine).setScale(1.25)
    engine.hide()
    # fuel flap on the left side: hanging open until the tank is filled
    flap = body.attachNewNode("fuel_flap")
    flap.setPos(-0.7, 0.95, 1.25)
    _box(world, flap, "flap", (0.0, 0.02, -0.1), (0.2, 0.03, 0.2), OLIVE_DARK)
    flap.setP(-75)
    _box(world, body, "fuel_neck", (-0.7, 0.93, 1.25), (0.1, 0.05, 0.1), DARK)
    # battery box on the left, just behind the cabin: its lid is locked (the helicopter key opens
    # it). The battery inside can be taken out for the cable car (cablecar.py).
    for name, pos, scale in (("battery_box_back", (-1.75, 0.37, 1.15), (0.62, 0.04, 0.46)),
                             ("battery_box_top", (-1.75, 0.5, 1.36), (0.62, 0.3, 0.04)),
                             ("battery_box_bottom", (-1.75, 0.5, 0.94), (0.62, 0.3, 0.04)),
                             ("battery_box_end", (-2.04, 0.5, 1.15), (0.04, 0.3, 0.46)),
                             ("battery_box_end", (-1.46, 0.5, 1.15), (0.04, 0.3, 0.46))):
        _box(world, body, name, pos, scale, OLIVE_DARK)   # open on the outside, under the lid
    lid = body.attachNewNode("battery_lid")
    lid.setPos(-1.75, 0.66, 1.38)  # hinge along the top of the box's outer face
    _box(world, lid, "battery_lid_plate", (0.0, 0.01, -0.22), (0.6, 0.03, 0.44), OLIVE)
    _box(world, lid, "battery_lid_lock", (0.2, 0.035, -0.32), (0.06, 0.02, 0.08), METAL)
    battery = body.attachNewNode("fitted_battery")
    battery.setPos(-1.75, 0.5, 0.96)
    CC().make_heli_battery(battery).setScale(0.8)
    # a steel strap bolted down over it: a spanner gets it off
    _box(world, battery, "battery_strap", (0.0, 0.0, 0.4), (0.06, 0.28, 0.025), METAL)
    for sy in (-0.13, 0.13):
        _box(world, battery, "battery_bolt", (0.0, sy, 0.42), (0.05, 0.05, 0.04), (0.55, 0.56, 0.58, 1))
    key = interior.attachNewNode("ignition_key")
    key.setPos(1.27, 0.25, 1.22)
    make_heli_key(key).setScale(1.2)
    key.hide()
    # side door, open
    door = body.attachNewNode("door_pivot")
    door.setPos(1.0, -0.92, 0.85)
    _box(world, door, "door", (-0.55, 0.0, 0.5), (1.1, 0.05, 1.0), OLIVE)
    door.setH(-60)
    # rotors
    _box(world, body, "mast", (0.15, 0.0, 2.6), (0.14, 0.14, 0.5), METAL)
    rotor = body.attachNewNode("main_rotor")
    rotor.setPos(0.15, 0.0, 2.88)
    _box(world, rotor, "hub", (0, 0, 0), (0.35, 0.35, 0.12), METAL)
    for k in range(4):
        arm = rotor.attachNewNode("blade_arm")
        arm.setH(k * 90 + 20)
        _box(world, arm, "blade", (2.55, 0.0, -0.04), (4.9, 0.28, 0.04), (0.12, 0.12, 0.11, 1), hpr=(0, 0, 2.5))
    tail_rotor = body.attachNewNode("tail_rotor")
    tail_rotor.setPos(-5.45, 0.2, 2.1)
    for k in range(2):
        b = _box(world, tail_rotor, "tail_blade", (0, 0, 0), (0.09, 0.03, 1.2), (0.12, 0.12, 0.11, 1))
        b.setP(k * 90)
    # it blocks the way: cabin and tail boom (north = +y)
    hx, hy = HELI_POS
    world.colliders.append((hx - 1.05, hx + 1.05, hy - 1.45, hy + 2.2))
    world.colliders.append((hx - 0.4, hx + 0.4, hy - 5.7, hy - 1.45))
    world.colliders.append((hx - 0.75, hx - 0.25, hy - 2.1, hy - 1.4))   # the battery box
    world.heli = {"root": root, "body": body, "shell": shell, "hatch": hatch_pivot, "engine": engine,
                  "flap": flap, "key": key, "rotor": rotor, "tail_rotor": tail_rotor, "door": door,
                  "interior": interior, "battery": battery, "battery_lid": lid,
                  "battery_use": Vec3(hx - 1.45, hy - 1.75, world.ROOF_Z),
                  "center": Vec3(hx, hy, world.ROOF_Z)}


def show_parts(world):
    """Make the helicopter show what has been fitted (engine, fuel, key) and its battery box."""
    h = getattr(world, "heli", None)
    if not h:
        return
    if "battery" in h:
        h["battery"].show() if getattr(world, "heli_battery", True) else h["battery"].hide()
        h["battery_lid"].setP(105 if getattr(world, "battery_box_open", False) else 0)
    h["tail_rotor"].show() if getattr(world, "heli_tail", True) else h["tail_rotor"].hide()
    if world.heli_engine:
        h["engine"].show()
        h["hatch"].setR(0)
    if world.heli_fuel:
        h["flap"].setP(0)
    if world.heli_key:
        h["key"].show()


# =================================================================================================
# item models (used on the floor and in the hand; character.py finds them on the World)
# =================================================================================================
def make_tail_rotor(parent):
    """The helicopter's tail rotor: two crossed black blades on a steel hub (about 1.2 m across),
    lying flat on the floor."""
    W = _w()
    root = parent.attachNewNode("tail_rotor_model")
    for k in range(2):
        b = W.create_3d_box_node("tail_blade_item", root, color=(0.12, 0.12, 0.11, 1))
        b.setPos(0, 0, 0.04)
        b.setScale(0.09, 1.2, 0.03)
        b.setH(k * 90)
    hub = W.create_3d_box_node("tail_hub_item", root, color=METAL)
    hub.setPos(0, 0, 0.06)
    hub.setScale(0.14, 0.14, 0.1)
    return root


def make_engine(parent):
    """A small turbine engine: grey block, intake ring, exhaust, pipes. About 0.75 m long."""
    W = _w()
    root = parent.attachNewNode("engine_model")
    grey, steel = (0.34, 0.35, 0.36, 1), (0.55, 0.56, 0.58, 1)
    W._make_lathe("engine_core", root, [(-0.38, 0.0, grey), (-0.37, 0.15, grey), (0.2, 0.17, grey), (0.3, 0.2, steel),
                                       (0.36, 0.2, steel), (0.37, 0.0, DARK)], seg=14).setZ(0.2)
    W._make_lathe("exhaust", root, [(-0.5, 0.0, DARK), (-0.49, 0.09, (0.25, 0.18, 0.12, 1)), (-0.36, 0.11, DARK),
                                   (-0.35, 0.0, DARK)], seg=10).setZ(0.2)
    for i, x in enumerate((-0.25, -0.05, 0.15)):
        b = create_box(root, "fins", (x, 0.0, 0.2), (0.05, 0.42, 0.42), (0.28, 0.28, 0.29, 1))
        b.setP(45 * (i % 2))
    create_box(root, "mount", (0.0, 0.0, 0.03), (0.6, 0.32, 0.06), (0.20, 0.20, 0.21, 1))
    create_box(root, "pipe", (0.0, 0.17, 0.33), (0.55, 0.035, 0.035), (0.55, 0.40, 0.20, 1))
    create_box(root, "box", (0.05, -0.16, 0.28), (0.22, 0.1, 0.14), (0.15, 0.15, 0.15, 1))
    return root


def make_petrol(parent):
    """Red jerry can with a handle on top and a spout cap."""
    root = parent.attachNewNode("petrol_model")
    red = (0.55, 0.10, 0.07, 1)
    create_box(root, "can", (0.0, 0.0, 0.24), (0.34, 0.16, 0.46), red)
    create_box(root, "can_rib", (0.0, 0.0, 0.24), (0.36, 0.13, 0.05), (0.45, 0.08, 0.06, 1))
    for x in (-0.1, 0.0, 0.1):
        create_box(root, "handle", (x, 0.0, 0.52), (0.03, 0.05, 0.1), red)
    create_box(root, "handle_bar", (0.0, 0.0, 0.57), (0.26, 0.05, 0.03), red)
    create_box(root, "spout", (0.14, 0.0, 0.5), (0.06, 0.06, 0.06), (0.2, 0.2, 0.2, 1))
    return root


def make_heli_key(parent):
    """Ignition key with a black head and a red tag, lying along +X."""
    root = parent.attachNewNode("heli_key_model")
    create_box(root, "key_head", (-0.06, 0.0, 0.0), (0.06, 0.012, 0.05), (0.06, 0.06, 0.06, 1))
    create_box(root, "key_blade", (0.03, 0.0, 0.0), (0.12, 0.006, 0.022), (0.72, 0.72, 0.74, 1))
    create_box(root, "key_ring", (-0.1, 0.0, 0.0), (0.03, 0.006, 0.03), (0.6, 0.6, 0.6, 1))
    create_box(root, "key_tag", (-0.16, 0.0, -0.02), (0.08, 0.008, 0.05), (0.62, 0.10, 0.06, 1))
    return root


def create_box(parent, name, pos, scale, color):
    node = _w().create_3d_box_node(name, parent, color=color)
    node.setPos(*pos)
    node.setScale(*scale)
    return node


# =================================================================================================
# the ending: take off while both monsters watch
# =================================================================================================
def _smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


class Takeoff:
    """Cutscene after pressing E in the ready helicopter. update(dt) returns True when it is over.
    Seen from the pilot's seat: the rotor spins up, the two monsters burst out of the stair hut,
    run at you and stop at the edge of the rotor... and watch the helicopter rise and drift away."""

    LENGTH = 11.0
    APPEAR = 2.3     # the monsters come out of the stair hut
    LIFT = 4.8       # the skids leave the roof

    def __init__(self, base, world, monsters, sounds):
        self.base, self.world, self.monsters, self.sounds = base, world, monsters, sounds
        self.t = 0.0
        h = world.heli
        self.h = h
        self.start = Vec3(h["root"].getPos(base.render))
        h["shell"].hide()                       # we sit inside: no skin in front of the camera
        h["interior"].hide()                    # ...and no dashboard in the way
        h["door"].setH(0)
        z = world.ROOF_Z
        self.doors = [Vec3(HUT_DOORS_X[0], HUT_Y0 - 0.6, z), Vec3(HUT_DOORS_X[1], HUT_Y0 - 0.6, z)]
        self.stops = [Vec3(-2.3, -0.3, z), Vec3(2.3, -0.3, z)]  # just outside the spinning blades
        for m, p in zip(monsters, self.doors):
            m.caught = False
            m.state = "Cutscene"
            m.pos = Vec3(p)
            m.node.setPos(m.pos)
            m.node.hide()
        self.look = None
        self.rotor_speed = 0.0
        self.appeared = False
        sounds.loop("rotor", 0.0, 0.5)

    def cockpit_point(self, x, y, z):
        """A point in the helicopter's body frame (+X forward) in world coordinates."""
        return self.base.render.getRelativePoint(self.h["body"], Point3(x, y, z))

    def update(self, dt):
        self.t += dt
        t = self.t
        h = self.h
        # rotor spins up
        spin = _smooth(t / 3.8)
        self.rotor_speed = 1150.0 * spin
        h["rotor"].setH(h["rotor"].getH() + self.rotor_speed * dt)
        h["tail_rotor"].setR(h["tail_rotor"].getR() + self.rotor_speed * 2.6 * dt)
        self.sounds.set_loop("rotor", 0.25 + 0.75 * spin, 0.55 + 0.55 * spin)
        # lift off, then drift back and up, away from the house
        up = _smooth((t - self.LIFT) / 4.5)
        back = _smooth((t - self.LIFT - 1.5) / 5.0)
        pos = self.start + Vec3(0.0, -16.0 * back, 24.0 * up ** 1.3)
        shake = 0.02 * spin * (1.0 - up)
        h["root"].setPos(self.base.render, pos + Vec3(random.uniform(-shake, shake), random.uniform(-shake, shake), 0.0))
        h["root"].setP(-6.0 * back)
        h["root"].setR(1.5 * math.sin(t * 1.3) * up)
        # the monsters
        if t >= self.APPEAR and not self.appeared:
            self.appeared = True
            self.sounds.play("sting", 0.9)
            for m in self.monsters:
                m.node.show()
        heli_c = Vec3(h["root"].getPos(self.base.render)) + Vec3(0, 0, 1.5)
        if self.appeared:
            for m, stop in zip(self.monsters, self.stops):
                d = stop - m.pos
                d.z = 0.0
                speed = 0.0
                if d.length() > 0.1:
                    step = min(d.length(), 4.8 * dt)
                    m.pos += d.normalized() * step
                    speed = 4.8
                    m._face_toward(stop)
                else:
                    m._face_toward(heli_c)
                m.node.setPos(m.pos)
                try:
                    m._animate_character(dt, speed, 1.7 if speed == 0.0 else 1.0, speed == 0.0)
                except Exception:
                    pass
        # camera: the pilot's seat; from looking ahead to staring down at them
        cam = self.cockpit_point(0.55, 0.38, 1.72)
        ahead = self.cockpit_point(12.0, 0.0, 0.2)
        if self.appeared:
            mid = (self.monsters[0].pos + self.monsters[1].pos) * 0.5 + Vec3(0, 0, 1.9)
            k = _smooth((t - self.APPEAR) / 1.2)
            target = ahead * (1.0 - k) + mid * k
        else:
            target = ahead
        self.look = target if self.look is None else self.look + (target - self.look) * min(1.0, dt * 3.0)
        self.base.camera.setPos(cam)
        self.base.camera.lookAt(self.look)
        if t >= self.LENGTH + 2.5:
            self.sounds.stop("rotor")
        return t >= self.LENGTH