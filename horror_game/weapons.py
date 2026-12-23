"""weapons.py - the monsters' weapons: a bloody hammer and a shotgun.

One monster carries the hammer, the other the shotgun; main.py deals them out again (at random)
every time you die. The hammer one has to catch you; the shotgun one stops, aims and fires when it
has a clear line to you (see Monster._shotgun in monster.py).

    make_hammer(world, parent)   the hammer: its grip at the node, +Y runs up the handle to the head
    make_shotgun(world, parent)  the gun: "THE PAN FLUTE" from gun_pack.py (the old shotgun without that
                                 file): grip at the node, +Y = where the barrels point;
                                 child nodes "muzzle" (end of the barrels) and "muzzle_flash"
    fire(monster, target, hit)   red bullets out of the barrels at a point (monster.py, when it fires)
    update_bullets(monster, dt)  moves them (every frame); clear_bullets(monster) removes them
    label(kind)                  the word for it in the messages ("gun" / "shotgun" / "hammer")
    attach(monster, kind)        put the weapon in the monster's right hand ("hammer", "shotgun" or None)
    aim(monster, target)         point the shotgun at a point in the world (the Mimicer)
    rest(monster)                back to how it carries it
    show_flash(monster, on)      the muzzle flash
    recoil(monster, amount)      the shotgun's kick after a shot (amount 1 -> 0)
    prepare_swing / swing        the hammer kill: the monster swings its own hammer at your face
    make_view_hammer(parent)     the hammer that comes down at your face when it kills you (camera)

The Mimicer's model is one stiff piece whose long arms hang to the floor (claws at x +-0.75 m,
0-0.5 m high, it faces -Y so its right claw is at -X): the weapon sits in its right claw, inside the
model's jerk node so it hops with it. The Mannequin has jointed arms: the weapon goes into its right
hand and mannequin.animate() lifts the arm (hammer raised over its head, shotgun pointed at you).
"""
import base64
import math
import random

from panda3d.core import (
    CardMaker,
    ColorBlendAttrib,
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    Material,
    PNMImage,
    Point3,
    SamplerState,
    StringStream,
    Texture,
    TransparencyAttrib,
    Vec3,
)

import house_look as HL

WOOD = (0.95, 0.90, 0.86, 1)
DARK_WOOD = (0.55, 0.45, 0.38, 1)
STEEL = (0.20, 0.20, 0.21, 1)
DARK_STEEL = (0.10, 0.10, 0.11, 1)
BLOOD = (0.36, 0.02, 0.02, 1)

# where the Mimicer holds them (in its node, for a 2.7 m tall Mimicer; scaled with its height)
MIMICER_GRIP = (-0.80, -0.12, 0.50)
MIMICER_HAMMER_HEAD = (-0.52, -0.38, 1.18)     # the hammer held up in front of its body
MIMICER_GUN_POINT = (-0.70, -1.80, 0.60)       # the shotgun pointing ahead, low, when it walks
MIMICER_GUN_SCALE = 1.15

# ---- the red bullets ("THE PAN FLUTE" fires a burst of them out of its barrels)
BULLETS = 6                     # bullets in one shot
BULLET_SPEED = 34.0             # metres a second (fast, but you see them fly)
BULLET_COLOR = (1.0, 0.07, 0.04)
BULLET_RANGE = 30.0             # a miss flies on until it hits a wall (or this far)


def _box(world, parent, name, pos, size, color, tex=None):
    import world as W
    node = W.create_3d_box_node(name, parent, color=color)
    node.setPos(*pos)
    node.setScale(*size)
    if tex is not None:
        node.setTexture(tex)
    return node


def _bar_y(parent, name, y0, y1, r, color, x=0.0, z=0.0, tex=None, seg=10):
    """A round bar along +Y from y0 to y1."""
    n = HL._vlathe(parent, name, [(0.0, r), (y1 - y0, r), (y1 - y0, 0.0)], color, tex, seg=seg)
    n.setPos(x, y0, z)
    n.setP(-90)       # the lathe runs up +Z; turned so it runs along +Y
    return n


# ------------------------------------------------------------------------------------ models
def make_hammer(world, parent, length=0.82):
    """Grip at the node origin, the handle runs along +Y to the head."""
    root = parent.attachNewNode("weapon_hammer")
    wood = getattr(world, "wood_brown_tex", None)
    metal = getattr(world, "paint_tex", None)
    _bar_y(root, "handle", -0.06, length + 0.04, 0.028, WOOD, tex=wood)
    _bar_y(root, "grip_wrap", -0.06, 0.20, 0.034, (0.12, 0.08, 0.05, 1))
    _box(world, root, "head", (0.0, length, 0.0), (0.34, 0.14, 0.13), STEEL, metal)
    _box(world, root, "face", (-0.19, length, 0.0), (0.05, 0.15, 0.15), DARK_STEEL)
    _box(world, root, "claw", (0.20, length, 0.03), (0.10, 0.10, 0.08), STEEL, metal)
    _box(world, root, "blood", (-0.172, length, 0.0), (0.012, 0.155, 0.155), BLOOD)
    _box(world, root, "blood_drip", (-0.12, length - 0.10, -0.06), (0.05, 0.04, 0.12), BLOOD)
    _box(world, root, "blood_handle", (0.0, length - 0.22, 0.0), (0.06, 0.18, 0.06), (0.30, 0.02, 0.02, 1))
    return root


def make_shotgun(world, parent):
    """The gun: "THE PAN FLUTE" (gun_pack.py), held at its grip (the node origin), the barrels along
    +Y. Children "muzzle" (the middle of the barrel ends) and "muzzle_flash" (red, hidden)."""
    gun = _gun()
    if gun is None:
        return _make_old_shotgun(world, parent)
    geom, tex, mat, pack = gun
    root = parent.attachNewNode("weapon_shotgun")
    gn = GeomNode("pan_flute")
    gn.addGeom(geom)          # one Geom shared by every copy
    body = root.attachNewNode(gn)
    body.setTexture(tex)
    body.setMaterial(mat)
    body.setTwoSided(True)
    muzzle = root.attachNewNode("muzzle")
    muzzle.setPos(*pack.MUZZLE)
    muzzle.setPythonTag("spread", tuple(pack.BARREL_SPREAD))
    # muzzle flash: red fire out of the barrels and a red glow round them, hidden until it fires
    flash = muzzle.attachNewNode("muzzle_flash")
    sx, sz = pack.BARREL_SPREAD
    for i, (fx, fz) in enumerate(((0.0, 0.0), (-sx, -sz * 0.5), (sx, -sz * 0.5), (-sx * 0.5, sz), (sx * 0.5, sz))):
        cone = HL._vlathe(flash, f"fire{i}", [(0.0, 0.035), (0.05, 0.07), (0.16, 0.045), (0.34 - 0.04 * i, 0.0)],
                          (1.0, 0.45, 0.30, 1), seg=8)
        cone.setP(-90)
        cone.setPos(fx, 0.0, fz)
    glow = _glow_card(flash, 0.9)
    glow.setY(0.12)
    flash.setLightOff(1)
    flash.setFogOff(1)
    flash.setShaderOff(1)      # no new shader to make at the first shot (no stutter)
    flash.setTransparency(TransparencyAttrib.MAlpha)
    flash.setColorScale(1.0, 0.55, 0.45, 0.95)
    flash.setBin("fixed", 30)
    flash.hide()
    return root


_GUN = None   # (Geom, Texture, Material, gun_pack) once built; False when gun_pack.py can't be used


def _gun():
    """The gun out of gun_pack.py, built once (its vertex rows are packed the way Panda keeps them)."""
    global _GUN
    if _GUN is None:
        _GUN = False
        try:
            import gun_pack as pack
            fmt = GeomVertexFormat.getV3n3t2()
            vdata = GeomVertexData("pan_flute", fmt, Geom.UHStatic)
            rows = base64.b64decode(pack.VERTICES)
            if len(rows) != pack.ROWS * fmt.getArray(0).getStride():
                raise ValueError("vertex data has the wrong size")
            vdata.uncleanSetNumRows(pack.ROWS)
            memoryview(vdata.modifyArray(0)).cast("B")[:] = rows
            tris = GeomTriangles(Geom.UHStatic)
            if pack.INDEX_WIDE:
                tris.setIndexType(Geom.NT_uint32)
            index = base64.b64decode(pack.INDICES)
            arr = tris.modifyVertices()
            arr.uncleanSetNumRows(len(index) // (4 if pack.INDEX_WIDE else 2))
            memoryview(arr).cast("B")[:] = index
            geom = Geom(vdata)
            geom.addPrimitive(tris)
            img = PNMImage()
            if not img.read(StringStream(base64.b64decode(pack.TEXTURE_JPG))):
                raise ValueError("the texture can't be read")
            tex = Texture("pan_flute_tex")
            tex.load(img)
            tex.setMinfilter(SamplerState.FT_linear_mipmap_linear)
            tex.setMagfilter(SamplerState.FT_linear)
            tex.setAnisotropicDegree(4)
            mat = Material("pan_flute_metal")
            mat.setAmbient((1, 1, 1, 1))
            mat.setDiffuse((1, 1, 1, 1))
            mat.setSpecular((0.55, 0.55, 0.6, 1))    # a metal glint in the torch light
            mat.setShininess(48.0)
            _GUN = (geom, tex, mat, pack)
        except Exception as e:
            print(f"[weapons] gun_pack.py can't be used ({e!r}): the monsters get the old shotgun")
    return _GUN or None


def label(kind):
    """The word for a weapon in the messages."""
    if kind == "shotgun":
        return "gun" if _gun() is not None else "shotgun"
    return kind


def _make_old_shotgun(world, parent):
    """The old shotgun (when gun_pack.py is missing). Grip (where the trigger hand holds it) at the
    node origin, the barrels point along +Y."""
    root = parent.attachNewNode("weapon_shotgun")
    wood = getattr(world, "wood_brown_tex", None)
    metal = getattr(world, "paint_tex", None)
    stock = _box(world, root, "stock", (0.0, -0.24, -0.06), (0.055, 0.40, 0.11), WOOD, wood)
    stock.setP(-9)
    _box(world, root, "butt_plate", (0.0, -0.44, -0.095), (0.06, 0.03, 0.15), DARK_STEEL)
    _box(world, root, "grip", (0.0, 0.0, -0.03), (0.05, 0.10, 0.10), WOOD, wood)
    _box(world, root, "receiver", (0.0, 0.14, 0.005), (0.065, 0.24, 0.085), STEEL, metal)
    _box(world, root, "trigger_guard", (0.0, 0.07, -0.06), (0.012, 0.10, 0.03), DARK_STEEL)
    for x in (-0.017, 0.017):
        _bar_y(root, "barrel", 0.24, 0.98, 0.016, DARK_STEEL, x=x, z=0.018)
    _bar_y(root, "magazine", 0.24, 0.78, 0.014, STEEL, z=-0.02)
    _box(world, root, "pump", (0.0, 0.50, -0.012), (0.06, 0.20, 0.055), DARK_WOOD, wood)
    _box(world, root, "bead", (0.0, 0.97, 0.042), (0.008, 0.008, 0.01), (0.8, 0.8, 0.7, 1))
    _box(world, root, "blood", (0.02, -0.10, 0.0), (0.04, 0.12, 0.08), (0.30, 0.02, 0.02, 1))
    muzzle = root.attachNewNode("muzzle")
    muzzle.setPos(0.0, 1.0, 0.012)
    # muzzle flash: a bright star of fire, hidden until it fires
    flash = muzzle.attachNewNode("muzzle_flash")
    for i, (sx, sz) in enumerate(((0.30, 0.09), (0.09, 0.30), (0.22, 0.22))):
        cone = HL._vlathe(flash, f"fire{i}", [(0.0, 0.05), (0.06, sz * 0.6), (0.18, sz * 0.3), (0.32, 0.0)],
                          (1.0, 0.85, 0.45, 1), seg=8)
        cone.setP(-90)
        cone.setR(i * 45)
        cone.setScale(1.0, 1.0, sx / 0.3 + 0.3)
    flash.setLightOff(1)
    flash.setFogOff(1)
    flash.setTransparency(TransparencyAttrib.MAlpha)
    flash.setColorScale(1.0, 0.9, 0.6, 0.9)
    flash.setBin("fixed", 30)
    flash.hide()
    return root


def make_view_hammer(parent):
    """A big hammer for the kill: it comes down at the camera (parented to the camera)."""
    root = parent.attachNewNode("view_hammer")
    make_hammer(None, root, length=0.82)
    root.setLightOff(1)
    root.setColorScale(0.55, 0.52, 0.50, 1)
    root.hide()
    return root


# ------------------------------------------------------------------------------------ on a monster
def _mannequin_hand(m):
    st = getattr(m, "_mq", None)
    if not st or "right_elbow" not in st:
        return None
    hand = st["right_elbow"].find("hand")
    return None if hand.isEmpty() else hand


def attach(m, kind):
    """Give the monster its weapon (removes the old one). kind: "hammer", "shotgun" or None."""
    old = getattr(m, "weapon_np", None)
    if old is not None and not old.isEmpty():
        old.removeNode()
    m.weapon = kind
    m.weapon_np = None
    m._swing = None
    m._swing_rest = None
    m._weapon_rest_pos = None
    if kind is None or m.node is None:
        return None
    world = m.world
    hand = _mannequin_hand(m) if m.procedural == "mannequin" else None
    if hand is not None:
        holder = hand.attachNewNode("weapon_holder")
        holder.setPos(0.0, 0.0, -0.11)
        holder.setP(-90)            # the weapon's +Y runs on down the arm (out of the fist)
        if kind == "hammer":
            w = make_hammer(world, holder)
            w.setPos(0, -0.12, 0)   # the end of the handle sticks out behind the fist
        else:
            w = make_shotgun(world, holder)
            w.setPos(0, 0.0, 0)
        m.weapon_np = holder
        m.weapon_model = w
        m._weapon_rest = None
        return holder
    # the Mimicer (or any one-piece model): in its right claw
    k = m.target_height / 2.7
    parent = m.mesh_np if m.mesh_np is not None else m.node
    holder = parent.attachNewNode("weapon_holder")
    holder.setPos(*(v * k for v in MIMICER_GRIP))
    if kind == "hammer":
        w = make_hammer(world, holder)
        holder.lookAt(Point3(*(v * k for v in MIMICER_HAMMER_HEAD)), Vec3(0, 0, 1))
        holder.setScale(k)
    else:
        w = make_shotgun(world, holder)
        holder.lookAt(Point3(*(v * k for v in MIMICER_GUN_POINT)), Vec3(0, 0, 1))
        holder.setScale(k * MIMICER_GUN_SCALE)
    m.weapon_np = holder
    m.weapon_model = w
    m._weapon_rest = holder.getHpr()
    m._weapon_rest_pos = holder.getPos()
    return holder


def aim(m, target):
    """Point the shotgun at a world point. The Mannequin aims with its arm (mannequin.animate reads
    m._aim_pitch), the Mimicer turns the gun in its claw."""
    if m.weapon_np is None:
        return
    if m.procedural == "mannequin":
        shoulder = m.right_arm.getPos(m.base.render) if m.right_arm is not None else m.pos + Vec3(0, 0, 2.1)
        d = Vec3(target) - shoulder
        flat = math.hypot(d.x, d.y)
        m._aim_pitch = math.degrees(math.atan2(d.z, max(flat, 0.01)))
        return
    m.weapon_np.lookAt(m.base.render, Point3(target), Vec3(0, 0, 1))


def rest(m):
    m._aim_pitch = None
    if m.weapon_np is not None and getattr(m, "_weapon_rest", None) is not None:
        m.weapon_np.setHpr(m._weapon_rest)
        if getattr(m, "_weapon_rest_pos", None) is not None:
            m.weapon_np.setPos(m._weapon_rest_pos)


def muzzle_pos(m):
    w = getattr(m, "weapon_model", None)
    muzzle = None if w is None or w.isEmpty() else w.find("**/muzzle")
    if muzzle is None or muzzle.isEmpty():
        return m.face_point()
    return muzzle.getPos(m.base.render)


def show_flash(m, on):
    w = getattr(m, "weapon_model", None)
    flash = None if w is None or w.isEmpty() else w.find("**/muzzle_flash")
    if flash is not None and not flash.isEmpty():
        if on:
            flash.show()
        else:
            flash.hide()


def recoil(m, amount):
    """The shotgun kicks back and the barrels climb right after a shot (amount goes 1 -> 0)."""
    w = getattr(m, "weapon_model", None)
    if w is None or w.isEmpty() or getattr(m, "weapon", None) != "shotgun":
        return
    w.setPos(0.0, -0.16 * amount, 0.0)
    w.setP(14.0 * amount)


# ------------------------------------------------------------------------------------ the hammer kill
def _ease(x):
    return x * x * (3.0 - 2.0 * x)


def prepare_swing(m, wind, strike, eye):
    """Step 1 of the hammer swing, before the body is animated. The Mannequin swings with its arm
    (mannequin.animate reads m._swing and m._swing_aim); the Mimicer's hammer is moved in swing()."""
    if m.weapon_np is None or getattr(m, "weapon", None) != "hammer":
        return
    m._swing = (wind, strike)
    if m.procedural == "mannequin":
        shoulder = m.right_arm.getPos(m.base.render) if m.right_arm is not None else m.pos + Vec3(0, 0, 2.1)
        d = Vec3(eye.x, eye.y, eye.z - 0.1) - shoulder           # your face
        flat = math.hypot(d.x, d.y)
        m._swing_aim = math.degrees(math.atan2(d.z, max(flat, 0.01)))


def swing(m, wind, strike, eye):
    """Step 2 (after the body was animated): the Mimicer is one stiff model without arms, so its
    hammer is moved by hand. windup 0..1: it rises from the claw to above and behind its head;
    strike 0..1: it comes down fast onto your face. The Mannequin does nothing here (its arm moves)."""
    holder = m.weapon_np
    if holder is None or getattr(m, "weapon", None) != "hammer" or m.procedural == "mannequin":
        return
    render = m.base.render
    if getattr(m, "_swing_rest", None) is None:
        pos = Vec3(holder.getPos(render))
        fwd = Vec3(render.getRelativeVector(holder, Vec3(0, 1, 0)))
        m._swing_rest = (pos, pos + fwd * (0.82 * holder.getScale(render)[0]))   # grip, and the hammer head
    rest_g, rest_h = m._swing_rest
    k = m.target_height / 2.7
    mp = m.pos
    a = Vec3(mp.x - eye.x, mp.y - eye.y, 0.0)                    # from you toward the monster
    if a.length() < 1e-3:
        a = Vec3(0, 1, 0)
    a.normalize()
    up_g = Vec3(mp.x, mp.y, mp.z + 2.9 * k)                      # raised: just above its head...
    up_h = up_g + a * (0.75 * k) + Vec3(0, 0, 0.45 * k)          # ...the head tipped back behind it
    hit_h = Vec3(eye.x, eye.y, eye.z - 0.12) + a * 0.30          # lands right in front of your face
    hit_g = hit_h + a * 0.75 + Vec3(0, 0, 0.60)
    if strike <= 0.0:
        e = _ease(wind)
        g = rest_g + (up_g - rest_g) * e
        h = rest_h + (up_h - rest_h) * e
    else:
        e = strike * strike                                       # it speeds up as it comes down
        g = up_g + (hit_g - up_g) * e
        h = up_h + (hit_h - up_h) * e
    holder.setPos(render, g)
    holder.lookAt(render, Point3(h), Vec3(0, 0, 1))


# ------------------------------------------------------------------------------------ red bullets
_SOFT = None


def _soft_texture():
    """A soft round glow (made once): white middle, fading to nothing at the edge."""
    global _SOFT
    if _SOFT is None:
        size = 64
        img = PNMImage(size, size, 4)
        c = (size - 1) * 0.5
        for y in range(size):
            for x in range(size):
                r = math.hypot(x - c, y - c) / c
                a = max(0.0, 1.0 - r) ** 1.8
                img.setXelA(x, y, 1.0, 1.0, 1.0, a)
        _SOFT = Texture("bullet_glow")
        _SOFT.load(img)
        _SOFT.setWrapU(Texture.WMClamp)
        _SOFT.setWrapV(Texture.WMClamp)
    return _SOFT


def _glowing(node):
    """Bright, unlit, adds its light to what is behind it (needs no light and no new shader)."""
    node.setAttrib(ColorBlendAttrib.make(ColorBlendAttrib.MAdd, ColorBlendAttrib.OIncomingAlpha,
                                         ColorBlendAttrib.OOne))
    node.setTransparency(TransparencyAttrib.MAlpha)
    node.setDepthWrite(False)
    node.setLightOff(1)
    node.setFogOff(1)
    node.setShaderOff(1)
    node.setBin("fixed", 25)
    return node


def _glow_card(parent, size):
    cm = CardMaker("glow")
    cm.setFrame(-0.5, 0.5, -0.5, 0.5)
    card = parent.attachNewNode(cm.generate())
    card.setScale(size)
    card.setBillboardPointEye()
    card.setTexture(_soft_texture())
    return _glowing(card)


def _make_bullet(render):
    """A red bolt: a long bright core along +Y and a soft red glow round it."""
    root = render.attachNewNode("red_bullet")
    import world as W
    core = W.create_3d_box_node("bullet_core", root, color=(1.0, 0.55, 0.45, 1))
    core.setScale(0.035, 0.55, 0.035)
    core.setY(-0.25)
    _glowing(core)
    trail = W.create_3d_box_node("bullet_trail", root, color=BULLET_COLOR + (1,))
    trail.setScale(0.09, 1.1, 0.09)
    trail.setY(-0.55)
    _glowing(trail)
    trail.setAlphaScale(0.55)
    glow = _glow_card(root, 0.55)
    glow.setColorScale(BULLET_COLOR[0], BULLET_COLOR[1], BULLET_COLOR[2], 1.0)
    return root


def _wall_distance(world, start, direction, level, limit):
    """How far a bullet flies along direction before a wall, a closed door or furniture stops it."""
    if world is None or not hasattr(world, "_blocked"):
        return limit
    d = 0.4
    while d < limit:
        p = start + direction * d
        if world._blocked(p.x, p.y, 0.02, level):
            return d
        d += 0.2
    return limit


def fire(m, target, hit):
    """A shot: BULLETS red bullets out of different barrels, one right after the other, at target
    (a point in the world). A hit stops at you; a miss flies on into the wall behind you."""
    w = getattr(m, "weapon_model", None)
    if w is None or w.isEmpty():
        return
    muzzle = w.find("**/muzzle")
    if muzzle.isEmpty():
        return
    render = m.base.render
    spread = muzzle.getPythonTag("spread") or (0.03, 0.02)
    bullets = getattr(m, "_bullets", None)
    if bullets is None:
        bullets = m._bullets = []
    floor = m.pos.z
    for k in range(BULLETS):
        local = Point3(random.uniform(-spread[0], spread[0]), 0.02, random.uniform(-spread[1], spread[1]))
        start = Vec3(render.getRelativePoint(muzzle, local))
        aim = Vec3(target) + Vec3(random.uniform(-0.12, 0.12), random.uniform(-0.12, 0.12), random.uniform(-0.1, 0.1))
        direction = aim - start
        dist = direction.length()
        if dist < 1e-3:
            continue
        direction /= dist
        if hit:
            length = dist
        else:
            length = _wall_distance(getattr(m, "world", None), start, direction, m.level, dist + BULLET_RANGE)
        node = _make_bullet(render)
        node.setPos(start)
        node.lookAt(render, Point3(start + direction), Vec3(0, 0, 1))
        node.hide()
        bullets.append({"node": node, "pos": start, "dir": direction, "left": length,
                        "wait": k * 0.035, "floor": floor, "impact": None})


def update_bullets(m, dt):
    """Moves the bullets; a miss ends in a red spark where it hits (call every frame)."""
    bullets = getattr(m, "_bullets", None)
    if not bullets:
        return
    keep = []
    for b in bullets:
        node = b["node"]
        if node.isEmpty():
            continue
        if b["impact"] is not None:            # the spark where it hit: flares and fades
            b["impact"] -= dt
            if b["impact"] <= 0.0:
                node.removeNode()
                continue
            node.setScale(1.0 + (0.18 - b["impact"]) * 6.0)
            node.setAlphaScale(b["impact"] / 0.18)
            keep.append(b)
            continue
        if b["wait"] > 0.0:
            b["wait"] -= dt
            if b["wait"] > 0.0:
                keep.append(b)
                continue
            node.show()
        step = min(b["left"], BULLET_SPEED * dt)
        b["pos"] = b["pos"] + b["dir"] * step
        b["left"] -= step
        p = b["pos"]
        if p.z < b["floor"] + 0.03 or p.z > b["floor"] + 4.15:   # into the floor or the ceiling
            b["left"] = 0.0
        node.setPos(p)
        if b["left"] <= 0.0:
            for child in node.getChildren():   # only the glow stays, as a spark
                if child.getName() != "glow":
                    child.removeNode()
            b["impact"] = 0.18
        keep.append(b)
    m._bullets = keep


def clear_bullets(m):
    """A new day: no bullets left in the air."""
    for b in getattr(m, "_bullets", None) or ():
        if not b["node"].isEmpty():
            b["node"].removeNode()
    m._bullets = []
    