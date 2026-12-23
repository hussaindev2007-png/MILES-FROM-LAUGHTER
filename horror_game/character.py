"""
character.py - the player as a real PERSON (Panda3D, everything procedural, no model files).

A man in a dark jacket and boots with a small backpack, built from boxes and ellipsoids:
  * head (hair, eyes, nose), neck, chest, pelvis, arms with gloves, legs with boots
  * walk / sprint / backwards / idle (breathing) animation, driven by how fast the player really moves
  * a flashlight in the right hand: the arm lifts it and aims it where you look (lowers when F turns it off)
  * the item you carry (hammer, fuse, gate key) is held up in the left hand
  * two views:  THIRD person (over the shoulder, default)  and  FIRST person (V switches)

Use from main.py:
    self.character = Character(self, third_person=True)
    ...every frame, after player.update():
    self.character.update(dt, self.player, self.world, held=self.held, hidden=..., drive_camera=..., camera_fresh=...)

The class never touches the player's movement. It only reads player.pos / heading / pitch / flashlight_on.
"""
import math

from panda3d.core import (
    AmbientLight,
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    Vec3,
)

from world import create_3d_box_node


# ---------------------------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------------------------
def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def _lerp(a, b, k):
    return a + (b - a) * k


def _ease(cur, target, rate, dt):
    """Frame-rate independent smoothing of cur toward target."""
    return cur + (target - cur) * (1.0 - math.exp(-rate * dt))


def _lerp_angle(a, b, k):
    d = (b - a + 180.0) % 360.0 - 180.0
    return a + d * k


def _box(parent, name, pos, size, color):
    node = create_3d_box_node(name, parent, color=color)
    node.setPos(*pos)
    node.setScale(*size)
    return node


def _ellipsoid(name, parent, rx, ry, rz, color, seg=14, rings=9):
    """Smooth egg shape (head, hair, shoulder pads). Centred on its own origin."""
    fmt = GeomVertexFormat.getV3n3c4()
    vdata = GeomVertexData(name, fmt, Geom.UHStatic)
    vw = GeomVertexWriter(vdata, "vertex")
    nw = GeomVertexWriter(vdata, "normal")
    cw = GeomVertexWriter(vdata, "color")
    for r in range(rings + 1):
        el = -math.pi * 0.5 + math.pi * r / rings
        ce, se = math.cos(el), math.sin(el)
        for s in range(seg + 1):
            az = 2.0 * math.pi * s / seg
            dx, dy, dz = ce * math.cos(az), ce * math.sin(az), se
            vw.addData3f(dx * rx, dy * ry, dz * rz)
            nx, ny, nz = dx / rx, dy / ry, dz / rz
            ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            nw.addData3f(nx / ln, ny / ln, nz / ln)
            cw.addData4f(*color)
    tris = GeomTriangles(Geom.UHStatic)
    for r in range(rings):
        for s in range(seg):
            a = r * (seg + 1) + s
            b = a + seg + 1
            tris.addVertices(a, a + 1, b)
            tris.addVertices(a + 1, b + 1, b)
    geom = Geom(vdata)
    geom.addPrimitive(tris)
    node = GeomNode(name)
    node.addGeom(geom)
    np = parent.attachNewNode(node)
    np.setTwoSided(True)
    return np


class Character:
    # ---- colours (a bit brighter than they look, the haveli is very dark) ----
    SKIN = (0.80, 0.62, 0.50, 1)
    SKIN_D = (0.70, 0.52, 0.42, 1)
    HAIR = (0.20, 0.13, 0.09, 1)
    JACKET = (0.24, 0.19, 0.15, 1)     # dark brown leather, like the man in the intro video
    JACKET_D = (0.15, 0.12, 0.10, 1)
    PANTS = (0.24, 0.27, 0.34, 1)
    PANTS_D = (0.20, 0.23, 0.29, 1)
    BOOT = (0.10, 0.09, 0.09, 1)
    GLOVE = (0.12, 0.11, 0.11, 1)
    PACK = (0.26, 0.28, 0.20, 1)

    # ---- camera / view settings ----
    FP_BODY_BACK = 0.20     # first person: the body stands this far behind the camera
    TP_DISTANCE = 2.7       # third person: camera distance behind the head
    TP_SIDE = 0.45          # ...and this far to the right (over the shoulder)
    TP_UP = 0.12

    # kind -> (World builder, scale, item x that sits in the palm, height in the hand)
    HELD = {
        "hammer": ("_make_hammer_model", 1.0, -0.15, -0.09),
        "fuse": ("_make_fuse_model", 1.5, 0.0, -0.08),
        "gate_key": ("_make_key", 2.2, -0.12, -0.07),
    }

    def __init__(self, base, third_person=True):
        self.base = base
        self.third_person = third_person
        self.root = base.render.attachNewNode("player_character")
        # a soft light only on the character, so the dark jacket can still be seen in the dark house
        fill = AmbientLight("character_fill")
        fill.setColor((0.20, 0.19, 0.20, 1))
        self.root.setLight(self.root.attachNewNode(fill))

        self.yaw = 0.0
        self.phase = 0.0       # walk cycle
        self.t = 0.0
        self.speed = 0.0       # smoothed horizontal speed (m/s)
        self.vf = 0.0          # smoothed forward / right speed (backwards walking)
        self.vr = 0.0
        self.torch_k = 1.0     # 1 = flashlight arm raised
        self.hold_k = 0.0      # 1 = left arm raised with an item
        self._prev = None
        self._tp_applied = False
        self._held_kind = None
        self._held_node = None
        self._visible = True
        self._head_visible = True
        self._build()

    # ------------------------------------------------------------------ model
    def _build(self):
        S, SD, H, J, JD = self.SKIN, self.SKIN_D, self.HAIR, self.JACKET, self.JACKET_D
        P, PD, BT, GL = self.PANTS, self.PANTS_D, self.BOOT, self.GLOVE

        self.hips = self.root.attachNewNode("hips")
        self.hips.setZ(0.95)
        _box(self.hips, "pelvis", (0, 0, 0.0), (0.36, 0.22, 0.16), P)
        _box(self.hips, "belt", (0, 0, 0.085), (0.38, 0.24, 0.045), (0.08, 0.07, 0.06, 1))
        _box(self.hips, "buckle", (0, 0.122, 0.085), (0.06, 0.012, 0.035), (0.70, 0.58, 0.28, 1))

        # legs: hip -> knee -> ankle
        self.legs = []
        for side in (-1, 1):
            hip = self.hips.attachNewNode("hip")
            hip.setPos(side * 0.095, 0, -0.04)
            _box(hip, "thigh", (0, 0, -0.22), (0.16, 0.18, 0.46), P)
            knee = hip.attachNewNode("knee")
            knee.setPos(0, 0, -0.45)
            _box(knee, "shin", (0, 0, -0.215), (0.135, 0.15, 0.43), PD)
            ankle = knee.attachNewNode("ankle")
            ankle.setPos(0, 0, -0.43)
            _box(ankle, "boot", (0, 0.04, 0.04), (0.125, 0.27, 0.12), BT)
            _box(ankle, "boot_sole", (0, 0.045, -0.012), (0.13, 0.285, 0.03), (0.05, 0.05, 0.05, 1))
            self.legs.append((hip, knee))

        # torso (jacket) with backpack
        self.torso = self.hips.attachNewNode("torso")
        self.torso.setZ(0.06)
        _box(self.torso, "jacket_lower", (0, 0, 0.12), (0.42, 0.25, 0.26), J)
        _box(self.torso, "jacket_upper", (0, 0, 0.40), (0.45, 0.25, 0.34), J)
        _box(self.torso, "jacket_zip", (0, 0.127, 0.30), (0.02, 0.005, 0.50), JD)
        _box(self.torso, "jacket_pocket", (0.13, 0.127, 0.16), (0.12, 0.006, 0.10), JD)
        _box(self.torso, "collar", (0, 0.0, 0.585), (0.33, 0.27, 0.06), JD)
        _box(self.torso, "neck", (0, 0.01, 0.635), (0.10, 0.10, 0.10), S)
        for sx in (-1, 1):  # open leather lapels over a dark shirt
            _box(self.torso, "lapel", (sx * 0.075, 0.13, 0.46), (0.085, 0.012, 0.20), JD)
        _box(self.torso, "shirt", (0, 0.128, 0.45), (0.09, 0.006, 0.22), (0.16, 0.17, 0.20, 1))

        # arms: shoulder -> elbow -> wrist (glove)
        self.arms = {}
        for side, name in ((-1, "l"), (1, "r")):     # +X is the character's right hand
            sh = self.torso.attachNewNode(f"shoulder_{name}")
            sh.setPos(side * 0.275, 0, 0.47)
            _ellipsoid("shoulder_pad", sh, 0.075, 0.08, 0.075, J)
            _box(sh, "upper_arm", (0, 0, -0.14), (0.105, 0.105, 0.30), J)
            elbow = sh.attachNewNode(f"elbow_{name}")
            elbow.setPos(0, 0, -0.29)
            _box(elbow, "forearm", (0, 0, -0.13), (0.09, 0.09, 0.27), J)
            _box(elbow, "cuff", (0, 0, -0.255), (0.098, 0.098, 0.03), JD)
            wrist = elbow.attachNewNode(f"wrist_{name}")
            wrist.setPos(0, 0, -0.27)
            _box(wrist, "glove", (0, 0, -0.05), (0.085, 0.10, 0.11), GL)
            self.arms[name] = (sh, elbow, wrist)

        # flashlight in the right hand (it points along the forearm)
        torch = self.arms["r"][2].attachNewNode("flashlight")
        _box(torch, "torch_body", (0, 0, -0.07), (0.04, 0.04, 0.17), (0.12, 0.12, 0.13, 1))
        _box(torch, "torch_ring", (0, 0, -0.145), (0.05, 0.05, 0.02), (0.55, 0.55, 0.57, 1))
        _box(torch, "torch_head", (0, 0, -0.17), (0.064, 0.064, 0.05), (0.25, 0.25, 0.27, 1))
        self.torch_lens = _box(torch, "torch_lens", (0, 0, -0.198), (0.05, 0.05, 0.008), (1, 1, 1, 1))
        self.torch_lens.setLightOff()
        self.hand_l = self.arms["l"][2]

        # head
        self.head = self.torso.attachNewNode("head")
        self.head.setPos(0, 0.01, 0.67)
        _ellipsoid("skull", self.head, 0.095, 0.105, 0.12, S)
        jaw = _ellipsoid("jaw", self.head, 0.075, 0.08, 0.065, S)
        jaw.setPos(0, 0.02, -0.085)
        _box(self.head, "nose", (0, 0.105, -0.015), (0.028, 0.045, 0.05), SD)
        for sx in (-1, 1):
            _box(self.head, "eye", (sx * 0.04, 0.098, 0.025), (0.032, 0.012, 0.016), (0.05, 0.05, 0.06, 1))
            _box(self.head, "brow", (sx * 0.042, 0.100, 0.052), (0.052, 0.014, 0.012), H)
            _box(self.head, "ear", (sx * 0.096, 0.0, 0.0), (0.02, 0.03, 0.05), SD)
            _box(self.head, "sideburn", (sx * 0.092, 0.03, 0.03), (0.02, 0.04, 0.06), H)
        _box(self.head, "mouth", (0, 0.097, -0.065), (0.05, 0.01, 0.008), (0.36, 0.18, 0.16, 1))
        hair = _ellipsoid("hair", self.head, 0.100, 0.108, 0.108, H)   # short, cropped hair
        hair.setPos(0, -0.02, 0.04)
        _box(self.head, "hairline", (0, 0.07, 0.098), (0.12, 0.03, 0.025), H)

    # ------------------------------------------------------------------ view
    def toggle_view(self):
        self.third_person = not self.third_person
        return self.third_person

    def reset(self):
        """New day / restart: forget the old position and put the arms down."""
        self._prev = None
        self.speed = self.vf = self.vr = 0.0
        self.phase = 0.0
        self.torch_k, self.hold_k = 1.0, 0.0
        self.set_held(None, None)

    def release_camera(self, eye):
        """Put the camera back at the player's eyes (call when the game takes the camera over)."""
        if self._tp_applied:
            self.base.camera.setPos(self.base.render, Vec3(eye))
            self._tp_applied = False

    # ------------------------------------------------------------------ item in the left hand
    def set_held(self, kind, world):
        if kind == self._held_kind:
            return
        self._held_kind = kind
        if self._held_node is not None:
            self._held_node.removeNode()
            self._held_node = None
        if not kind:
            return
        node = self.hand_l.attachNewNode("held_item")
        holder = node.attachNewNode("held_model")
        builder_name, scale, grip_x, z = self.HELD.get(kind, (None, 1.0, 0.0, -0.07))
        builder = getattr(world, builder_name, None) if (world is not None and builder_name) else None
        if builder is not None:
            builder(holder)
        else:
            _box(holder, "held_box", (0, 0, 0), (0.14, 0.06, 0.06), (0.7, 0.7, 0.7, 1))
        holder.setScale(scale)
        holder.setH(90)                       # item length (its X axis) now runs along the hand's Y (up)
        holder.setPos(0.0, -grip_x * scale, z)
        self._held_node = node

    # ------------------------------------------------------------------ per frame
    def update(self, dt, player, world, held=None, hidden=False, drive_camera=True, camera_fresh=True):
        """
        player        - Player (pos, heading, pitch, flashlight_on)
        held          - kind string of the item in the hand (or None)
        hidden        - True while hiding in a wardrobe etc. (the body is simply not shown)
        drive_camera  - False when main controls the camera (wake-up, jumpscare): first-person look
        camera_fresh  - True when player.update() ran this frame (camera is at the eyes + shake)
        """
        dt = max(1e-4, min(dt, 0.1))
        self.t += dt
        if hidden:
            self.root.hide()
            self._visible = False
            self._prev = None
            self._tp_applied = False  # the hiding code sets the camera itself every frame
            return

        pos = player.pos
        heading = player.heading
        pitch = _clamp(player.pitch, -60.0, 60.0)
        floor = world.floor_height(pos.x, pos.y) if world is not None else 0.0
        tp = self.third_person and drive_camera

        # ---- how fast and in which direction we really move (measured, so walls stop the legs too)
        hr = math.radians(heading)
        fx, fy = -math.sin(hr), math.cos(hr)      # forward on the floor
        rx, ry = math.cos(hr), math.sin(hr)       # right
        if self._prev is None:
            vx = vy = 0.0
        else:
            vx, vy = (pos.x - self._prev[0]) / dt, (pos.y - self._prev[1]) / dt
            if math.hypot(vx, vy) > 15.0:          # teleport (new day, stairs reset...)
                vx = vy = 0.0
        self._prev = (pos.x, pos.y)
        self.speed = _ease(self.speed, math.hypot(vx, vy), 14.0, dt)
        self.vf = _ease(self.vf, vx * fx + vy * fy, 14.0, dt)
        self.vr = _ease(self.vr, vx * rx + vy * ry, 14.0, dt)

        w = _clamp(self.speed / 1.2, 0.0, 1.0)                       # 0 = standing, 1 = moving
        amp = w * _clamp(self.speed / 5.0, 0.35, 1.5)                # stride size (sprint = bigger)
        direction = -1.0 if (self.vf < 0.0 and abs(self.vf) >= abs(self.vr)) else 1.0
        self.phase += direction * min(3.3, self.speed * 0.55) * 2.0 * math.pi * dt
        ph = self.phase
        sn = math.sin(ph)

        # ---- body direction
        self.yaw = _lerp_angle(self.yaw, heading, 1.0 - math.exp(-16.0 * dt)) if tp else heading
        if tp:
            self.root.setPos(pos.x, pos.y, floor)
        else:  # first person: stand a little behind the camera so we never look out of our own chest
            self.root.setPos(pos.x - fx * self.FP_BODY_BACK, pos.y - fy * self.FP_BODY_BACK, floor)
        self.root.setH(self.yaw)

        # ---- legs
        A = 32.0 * amp
        for i, (hip, knee) in enumerate(self.legs):
            sph = ph + (0.0 if i == 0 else math.pi)
            hip.setP(math.sin(sph) * A)
            knee.setP(-max(0.0, math.cos(sph)) * 42.0 * amp)
        drop = 0.91 * (1.0 - math.cos(math.radians(A) * abs(sn))) * 0.8   # legs spread -> hips go down
        breathe = 0.006 * math.sin(self.t * 1.7) * (1.0 - w)
        self.hips.setZ(0.95 - drop + breathe)
        self.torso.setP(-(3.0 + 5.0 * _clamp(self.speed / 8.5, 0.0, 1.0)) * w)
        self.torso.setH(-sn * 4.0 * amp)
        self.head.setP(_clamp(pitch * 0.7, -35.0, 35.0))
        self.head.setH(sn * 3.0 * amp)

        # ---- arms
        self.torch_k = _ease(self.torch_k, 1.0 if player.flashlight_on else 0.0, 8.0, dt)
        self.hold_k = _ease(self.hold_k, 1.0 if held else 0.0, 8.0, dt)
        idle = 1.5 * math.sin(self.t * 1.7) * (1.0 - w)
        free_elbow = 12.0 + 20.0 * w

        sh, el, _wr = self.arms["r"]
        k = self.torch_k
        sh.setP(_lerp(sn * A * 0.9 + idle, 55.0 + 0.5 * pitch + sn * 4.0 * amp, k))
        el.setP(_lerp(free_elbow, 35.0 + 0.5 * pitch, k))
        sh, el, _wr = self.arms["l"]
        k = self.hold_k
        sh.setP(_lerp(-sn * A * 0.9 - idle, 40.0 + 0.3 * pitch + sn * 3.0 * amp, k))
        el.setP(_lerp(free_elbow, 70.0, k))

        if player.flashlight_on:
            self.torch_lens.setColorScale(1.0, 0.95, 0.70, 1)
        else:
            self.torch_lens.setColorScale(0.15, 0.15, 0.15, 1)
        self.set_held(held, world)

        # ---- camera and visibility
        head_visible = tp
        visible = True
        if tp:
            dist = self._place_third_person_camera(player, world, camera_fresh)
            if dist < 0.9:
                head_visible = False      # camera squeezed against a wall: don't look through the head
            if dist < 0.45:
                visible = False
        elif self.third_person is False and drive_camera and self._tp_applied:
            self.release_camera(pos)      # just switched back to first person

        if head_visible != self._head_visible:
            self._head_visible = head_visible
            (self.head.show if head_visible else self.head.hide)()
        if visible != self._visible or self.root.isHidden() == visible:
            self._visible = visible
            (self.root.show if visible else self.root.hide)()

    def _place_third_person_camera(self, player, world, camera_fresh):
        """Over-the-shoulder camera behind the head, pulled in so it never goes through a wall.
        Returns the distance between the head and the camera."""
        cam, render = self.base.camera, self.base.render
        eye = Vec3(cam.getPos(render)) if camera_fresh else Vec3(player.pos)
        quat = cam.getQuat(render)
        fwd, right = quat.getForward(), quat.getRight()
        want = eye - fwd * self.TP_DISTANCE + right * self.TP_SIDE + Vec3(0, 0, self.TP_UP)
        best = Vec3(eye)
        steps = 14
        for i in range(1, steps + 1):
            p = eye + (want - eye) * (i / steps)
            if world is not None and world._blocked(p.x, p.y, 0.3):
                break
            best = p
        if world is not None:
            fl = world.floor_height(best.x, best.y)
            best.z = _clamp(best.z, fl + 0.25, fl + 4.0)
        cam.setPos(render, best)
        self._tp_applied = True
        return (best - eye).length()