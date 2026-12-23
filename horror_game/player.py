from panda3d.core import Spotlight, PerspectiveLens, Vec4, Vec3, WindowProperties
import math
import random


class Player:
    def __init__(self, base, bounds=(-23.0, 23.0, -19.0, 33.0)):
        self.base = base
        self.bounds = bounds
        self.pos = Vec3(0, -10, 1.7)
        self.heading = 0.0
        self.pitch = 0.0
        self.walk_speed = 5.0
        self.sprint_speed = 8.5

        # Flashlight & Battery
        self.flashlight_on = True
        self.battery = 100.0
        self.drain_rate = 1.8  # per second
        self._base_color = Vec4(1.0, 0.95, 0.82, 1.0)
        self._flicker_timer = 0.0
        self._pulse_time = 0.0

        # Camera shake state
        self.shake_intensity = 0.0
        self.shake_timer = 0.0

        self._setup_camera()
        self._setup_flashlight()

    def _setup_camera(self):
        self.base.disableMouse()
        self.base.camera.setPos(self.pos)
        self.base.camLens.setFov(75)

        props = WindowProperties()
        props.setCursorHidden(True)
        props.setMouseMode(WindowProperties.M_relative)
        self.base.win.requestProperties(props)

    def _setup_flashlight(self):
        self.slight = Spotlight("flashlight")
        self.slight.setColor(self._base_color)
        self.slight.setAttenuation((1.0, 0.035, 0.006))

        lens = PerspectiveLens()
        lens.setFov(50)
        lens.setNearFar(0.2, 38.0)
        self.slight.setLens(lens)

        self.slnp = self.base.camera.attachNewNode(self.slight)
        self.base.render.setLight(self.slnp)

    def toggle_flashlight(self):
        if self.battery <= 0:
            self.flashlight_on = False
            self.base.render.clearLight(self.slnp)
            return

        self.flashlight_on = not self.flashlight_on
        if self.flashlight_on:
            self.base.render.setLight(self.slnp)
            self.slight.setColor(self._base_color)
        else:
            self.base.render.clearLight(self.slnp)

    def trigger_shake(self, intensity, duration=0.25):
        self.shake_intensity = max(self.shake_intensity, intensity)
        self.shake_timer = max(self.shake_timer, duration)

    def reset(self, pos=Vec3(0, -10, 1.7)):
        self.pos = Vec3(pos.x, pos.y, pos.z)
        self.heading = 0.0
        self.pitch = 0.0
        self.battery = 100.0
        self._flicker_timer = 0.0
        self._pulse_time = 0.0
        self.shake_intensity = 0.0
        self.shake_timer = 0.0

        self.flashlight_on = True
        self.slight.setColor(self._base_color)
        self.base.render.setLight(self.slnp)

        self.base.camera.setPos(self.pos)
        self.base.camera.setHpr(self.heading, self.pitch, 0)

    def _update_flashlight_atmosphere(self, dt):
        if not self.flashlight_on:
            return

        # Battery drain
        self.battery = max(0.0, self.battery - self.drain_rate * dt)
        if self.battery == 0.0:
            self.flashlight_on = False
            self.base.render.clearLight(self.slnp)
            return

        # Subtle breathing glow + occasional horror flicker
        self._pulse_time += dt * 3.2
        pulse = 0.95 + 0.05 * math.sin(self._pulse_time)

        low_batt = self.battery <= 25.0
        flicker_chance = 0.045 if low_batt else 0.008

        if self._flicker_timer > 0.0:
            self._flicker_timer = max(0.0, self._flicker_timer - dt)
            dip = 0.25 if low_batt else 0.52
            self.slight.setColor(self._base_color * dip)
        else:
            if random.random() < flicker_chance:
                self._flicker_timer = random.uniform(0.04, 0.11 if low_batt else 0.07)
            self.slight.setColor(self._base_color * pulse)

    def update(self, dt, keys, world=None):
        # Mouse look
        if self.base.mouseWatcherNode.hasMouse():
            md = self.base.win.getPointer(0)
            cx = self.base.win.getXSize() // 2
            cy = self.base.win.getYSize() // 2
            dx = md.getX() - cx
            dy = md.getY() - cy
            self.base.win.movePointer(0, cx, cy)

            self.heading -= dx * 0.12
            self.pitch = max(-75, min(75, self.pitch - dy * 0.12))
            self.base.camera.setHpr(self.heading, self.pitch, 0)

        # Movement (WASD)
        rad = math.radians(self.heading)
        forward = Vec3(-math.sin(rad), math.cos(rad), 0)
        right = Vec3(math.cos(rad), math.sin(rad), 0)

        move = Vec3(0, 0, 0)
        if keys["w"]:
            move += forward
        if keys["s"]:
            move -= forward
        if keys["d"]:
            move += right
        if keys["a"]:
            move -= right

        if move.length() > 0:
            move.normalize()
            speed = self.sprint_speed if keys["shift"] else self.walk_speed
            self.pos += move * speed * dt

            min_x, max_x, min_y, max_y = self.bounds
            self.pos.x = max(min_x, min(max_x, self.pos.x))
            self.pos.y = max(min_y, min(max_y, self.pos.y))

            if world is not None:
                world.resolve_circle_collision(self.pos, radius=0.45)

        # Apply subtle camera shake without shifting actual player position
        shake_offset = Vec3(0, 0, 0)
        if self.shake_timer > 0.0 and self.shake_intensity > 0.0:
            self.shake_timer = max(0.0, self.shake_timer - dt)
            shake_offset = Vec3(
                random.uniform(-1.0, 1.0) * self.shake_intensity,
                random.uniform(-1.0, 1.0) * self.shake_intensity,
                random.uniform(-1.0, 1.0) * self.shake_intensity * 0.7,
            )
            if self.shake_timer == 0.0:
                self.shake_intensity = 0.0

        self.base.camera.setPos(self.pos + shake_offset)
        self._update_flashlight_atmosphere(dt)