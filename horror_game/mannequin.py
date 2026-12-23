"""The Mannequin: the first-floor monster, built in code (no model file needed).

An old tailor's dress form that walks: a stained linen torso stuck with pins, a stitched
sack for a head (crossed stitches for eyes, a sewn-up mouth), long thin wooden legs and arms
with plaster hands. It stands dead still, then its head snaps to one side; it walks with
long stiff steps and reaches out with both arms when it hunts you.

monster.py calls build(monster) from _build_character() and animate(...) from
_animate_character() when the Monster was made with procedural="mannequin".
The front of the body is local -Y (the Monster turns its node so -Y faces its target).
"""
import math
import random


import house_look as HL

HIP = 1.30
THIGH, SHIN = 0.64, 0.62
UPPER_ARM, FOREARM = 0.52, 0.50

WOOD = (0.30, 0.21, 0.15, 1)
JOINT = (0.42, 0.34, 0.22, 1)
LINEN = (0.80, 0.76, 0.70, 1)
SACK = (0.50, 0.45, 0.38, 1)
PLASTER = (0.80, 0.77, 0.72, 1)
THREAD = (0.08, 0.05, 0.04, 1)
PIN = (0.55, 0.55, 0.58, 1)


def _tex(monster, name):
    world = getattr(monster, "world", None)
    return getattr(world, name, None) if world is not None else None


def _box(parent, name, pos, scale, color, hpr=None):
    import world as W  # late import (world imports monster users)
    node = W.create_3d_box_node(name, parent, color=color)
    node.setPos(*pos)
    node.setScale(*scale)
    if hpr:
        node.setHpr(*hpr)
    return node


def _limb(parent, name, length, r_top, r_bottom, color, tex=None):
    """A round wooden limb hanging down from its pivot (z 0 .. -length)."""
    return HL._vlathe(parent, name, [(-length, r_bottom), (0.0, r_top)], color, tex, seg=10)


def _ball(parent, name, z, r, color):
    return HL._vlathe(parent, name, [(z - r, 0.0), (z - r * 0.7, r * 0.7), (z, r), (z + r * 0.7, r * 0.7), (z + r, 0.0)],
                      color, seg=10)


def build(m):
    fabric = _tex(m, "fabric_tex")
    wood_tex = _tex(m, "roof_tex")
    st = {"phase": 0.0, "twitch_t": random.uniform(1.0, 3.0), "tilt": 0.0, "tilt_goal": 0.0, "reach": 0.0}
    m._mq = st

    # ---- legs (pivots at the hips) -------------------------------------------------------------
    for side, sx in (("left", -0.13), ("right", 0.13)):
        hip = m.node.attachNewNode(f"{side}_leg_pivot")
        hip.setPos(sx, 0, HIP)
        _limb(hip, "thigh", THIGH, 0.065, 0.045, WOOD, wood_tex)
        _ball(hip, "knee", -THIGH, 0.06, JOINT)
        knee = hip.attachNewNode(f"{side}_knee")
        knee.setZ(-THIGH)
        _limb(knee, "shin", SHIN, 0.045, 0.035, WOOD, wood_tex)
        _box(knee, "foot", (0, -0.06, -SHIN - 0.02), (0.09, 0.2, 0.05), WOOD)
        setattr(m, f"{side}_leg", hip)
        st[f"{side}_knee"] = knee

    # ---- body ----------------------------------------------------------------------------------
    m.body_pivot = m.node.attachNewNode("body_pivot")
    m.body_pivot.setPos(0, 0, HIP)
    _box(m.body_pivot, "pelvis", (0, 0, 0.02), (0.34, 0.2, 0.12), PLASTER)
    torso = HL._vlathe(m.body_pivot, "dress_form", [
        (0.0, 0.17), (0.12, 0.21), (0.30, 0.15), (0.52, 0.20), (0.70, 0.23), (0.86, 0.19), (0.95, 0.07)],
        LINEN, fabric, seg=16)
    torso.setSy(0.72)  # flatter front to back, like a dress form
    _box(m.body_pivot, "seam", (0, -0.155, 0.45), (0.012, 0.01, 0.85), THREAD)
    rng = random.Random(3)
    for _ in range(7):  # pins stuck in the torso
        a = rng.uniform(-2.4, -0.7)
        z = rng.uniform(0.25, 0.85)
        r = 0.15
        pin = _box(m.body_pivot, "pin", (math.cos(a) * r, math.sin(a) * r * 0.72, z), (0.008, 0.008, 0.16), PIN,
                   hpr=(math.degrees(a) + 90, rng.uniform(55, 80), 0))
        pin.setTwoSided(True)
        _box(m.body_pivot, "pin_head", (math.cos(a) * (r + 0.07), math.sin(a) * (r + 0.07) * 0.72, z + 0.02),
             (0.022, 0.022, 0.022), (0.55, 0.06, 0.05, 1))
    _limb(m.body_pivot, "neck", 0.2, 0.035, 0.035, WOOD).setZ(1.12)

    # ---- head: a stitched sack ---------------------------------------------------------------
    m.head_node = m.body_pivot.attachNewNode("head")
    m.head_node.setPos(0, 0, 1.24)
    r = 0.17
    sack = HL._vlathe(m.head_node, "sack", [(-r, 0.0), (-r * 0.85, r * 0.55), (-r * 0.4, r * 0.95), (0.0, r),
                                            (r * 0.45, r * 0.92), (r * 0.85, r * 0.55), (r * 1.05, 0.03)],
                      SACK, fabric, seg=14)
    sack.setColorScale(0.92, 0.88, 0.82, 1)  # dull grey-brown burlap
    _box(m.head_node, "twine", (0, 0, -r * 0.8), (0.2, 0.16, 0.025), THREAD)
    for ex in (-0.06, 0.06):  # crossed stitches for eyes
        for ang in (45, -45):
            _box(m.head_node, "eye_stitch", (ex, -r * 0.97, 0.03), (0.075, 0.012, 0.012), THREAD, hpr=(0, 0, ang))
    _box(m.head_node, "mouth_seam", (0, -r * 0.93, -0.065), (0.15, 0.012, 0.008), THREAD)
    for i in range(6):  # sewn-up mouth
        _box(m.head_node, "mouth_stitch", (-0.065 + i * 0.026, -r * 0.94, -0.065), (0.008, 0.012, 0.04), THREAD)

    # ---- arms (pivots at the shoulders) --------------------------------------------------------
    for side, sx in (("left", -0.27), ("right", 0.27)):
        sh = m.body_pivot.attachNewNode(f"{side}_arm_pivot")
        sh.setPos(sx, 0, 0.86)
        _ball(sh, "shoulder", 0.0, 0.055, JOINT)
        _limb(sh, "upper_arm", UPPER_ARM, 0.04, 0.032, WOOD, wood_tex)
        elbow = sh.attachNewNode(f"{side}_elbow")
        elbow.setZ(-UPPER_ARM)
        _ball(elbow, "elbow", 0.0, 0.045, JOINT)
        _limb(elbow, "forearm", FOREARM, 0.032, 0.026, WOOD, wood_tex)
        hand = elbow.attachNewNode("hand")
        hand.setZ(-FOREARM)
        _box(hand, "palm", (0, 0, -0.06), (0.05, 0.09, 0.12), PLASTER)
        for i in range(4):
            _box(hand, "finger", (0, -0.035 + i * 0.024, -0.2), (0.018, 0.016, 0.17), PLASTER)
        setattr(m, f"{side}_arm", sh)
        st[f"{side}_elbow"] = elbow


def animate(m, dt, speed, intensity, dancing):
    st = getattr(m, "_mq", None)
    if st is None or m.body_pivot is None:
        return
    t = m._anim_time
    moving = speed > 0.05
    hunting = m.state in ("Chase", "Lunge", "Caught", "Aim") or dancing

    # long stiff strides
    if moving:
        st["phase"] += dt * (1.4 + speed * 0.5)
    ph = st["phase"]
    amp = (22.0 + 5.0 * speed) if moving else 0.0
    swing = math.sin(ph) * amp
    m.left_leg.setP(-swing)
    m.right_leg.setP(swing)
    st["left_knee"].setP(32.0 * max(0.0, math.sin(ph + 0.6)) if moving else 0.0)
    st["right_knee"].setP(32.0 * max(0.0, -math.sin(ph + 0.6)) if moving else 0.0)
    m.body_pivot.setZ(HIP + (0.035 * abs(math.sin(ph)) if moving else 0.0))
    m.body_pivot.setR(2.5 * math.sin(ph) if moving else 0.0)
    m.body_pivot.setP(-6.0 if hunting else 0.0)

    # arms: hang and swing a little; when hunting they lift and reach toward you
    goal = 1.0 if hunting else 0.0
    st["reach"] += (goal - st["reach"]) * min(1.0, dt * 4.0)
    reach = st["reach"]
    arm_swing = swing * 0.45 * (1.0 - reach)
    jitter = (random.uniform(-6, 6) if hunting else 0.0)
    m.left_arm.setP(arm_swing - 78.0 * reach + jitter)
    m.right_arm.setP(-arm_swing - 74.0 * reach - jitter)
    m.left_arm.setR(-4.0 - 6.0 * reach)
    m.right_arm.setR(4.0 + 6.0 * reach)
    st["left_elbow"].setP(-8.0 - 10.0 * reach)
    st["right_elbow"].setP(-8.0 - 14.0 * reach)

    # the weapon (weapons.py): the hammer raised over its head, the shotgun held out / aimed at you
    weapon = getattr(m, "weapon", None)
    aim = getattr(m, "_aim_pitch", None)
    if weapon == "shotgun" and aim is not None:
        body = m.body_pivot.getP()
        arm = -(90.0 + aim) - body               # the arm (and the barrels) straight at your chest
        m.right_arm.setP(arm)
        m.right_arm.setR(0.0)
        st["right_elbow"].setP(0.0)
        m.left_arm.setP(arm + 4.0)               # the other hand comes under the barrels
        m.left_arm.setR(-16.0)
        st["left_elbow"].setP(-30.0)
    elif weapon == "shotgun" and reach > 0.05:
        m.right_arm.setP(-80.0 * reach - arm_swing * (1.0 - reach))
        st["right_elbow"].setP(-6.0 * reach)
    elif weapon == "hammer" and reach > 0.05:
        m.right_arm.setP(-arm_swing * (1.0 - reach) - 168.0 * reach + jitter * 0.4)   # up over its head
        m.right_arm.setR(4.0 + 8.0 * reach)
        st["right_elbow"].setP(-8.0 - 32.0 * reach)

    # the hammer kill (monster._hammer_attack): the arm goes up and back over its head, then comes
    # down on your face while the body leans into the blow
    swing = getattr(m, "_swing", None)
    if weapon == "hammer" and swing is not None:
        wind, strike = swing
        down = -(90.0 + getattr(m, "_swing_aim", -16.0))      # arm pitch that points straight at your face
        if strike <= 0.0:
            e = wind * wind * (3.0 - 2.0 * wind)
            body = -10.0 * e
            arm_world = -176.0 - 22.0 * e
            elbow = -8.0 - 32.0 * e
        else:
            e = strike * strike
            body = -10.0 + 24.0 * e
            arm_world = -198.0 + (down + 198.0) * e
            elbow = -40.0 + 36.0 * e
        m.body_pivot.setP(body)
        m.right_arm.setP(arm_world - body)
        m.right_arm.setR(4.0 + 8.0 * (1.0 - min(1.0, strike * 2.0)))
        st["right_elbow"].setP(elbow)

    # the head: dead still, then it snaps to one side (much faster when it has seen you)
    st["twitch_t"] -= dt
    if st["twitch_t"] <= 0.0:
        if dancing or intensity > 1.6:
            st["tilt_goal"] = random.choice((-38.0, 38.0, -22.0, 22.0))
            st["twitch_t"] = random.uniform(0.08, 0.18)
        else:
            st["tilt_goal"] = 0.0 if st["tilt_goal"] else random.choice((-30.0, 30.0))
            st["twitch_t"] = random.uniform(0.6, 1.6) if st["tilt_goal"] else random.uniform(2.0, 4.5)
    st["tilt"] += (st["tilt_goal"] - st["tilt"]) * min(1.0, dt * 22.0)  # a snap, not a turn
    m.head_node.setR(st["tilt"])
    m.head_node.setP(-8.0 * reach + 3.0 * math.sin(t * 0.7))
    m.head_node.setH(0.0)   