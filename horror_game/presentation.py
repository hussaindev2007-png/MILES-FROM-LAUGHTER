"""
presentation.py - the look and sound of Miles From Laughter (no image or sound files needed).

  * fonts:   a serif title font and a clean UI font, taken from Windows (Georgia, Bahnschrift /
             Segoe UI). Put your own .ttf files in assets/fonts/ (title.ttf, ui.ttf) to override.
  * Film:    animated film grain, a dark vignette and a fear pulse (darker edges + heartbeat
             throb) that grows when the monster is close or chasing you.
  * Hud:     a minimal HUD - torch on/off (or a thin battery bar), the item in your hand (+ the rest you carry), the room name when you
             enter a room, small prompts and subtitle-style messages. No boxes, no debug text.
  * Sounds:  made in code the first time the game starts and saved to assets/sfx/:
             jumpscare sting, heartbeat, low boom, crank rattle.
             LEFT / RIGHT: every sound has a place - your own sounds in the middle, a sound in the
             house where it happens (a door, the monster), a whisper right in one ear. OpenAL puts it
             in the left or right ear from where the camera looks (best with headphones).
"""
import math
import os
import random
import struct
import wave

from direct.gui.OnscreenText import OnscreenText
from panda3d.core import (
    AudioSound,
    CardMaker,
    Filename,
    PNMImage,
    SamplerState,
    TextNode,
    Texture,
    TextureStage,
    TransparencyAttrib,
    Vec3,
)

HERE = os.path.dirname(os.path.abspath(__file__))

HELP_LINES = (
    ("W A S D", "move"),
    ("SHIFT", "run"),
    ("F", "torch"),
    ("E", "use / pick up / hide"),
    ("G", "throw"),
    ("Q / 1-6", "switch item"),
    ("V", "view"),
    ("H", "help"),
)

TITLE_FONTS = (
    "assets/fonts/title.ttf",
    "C:/Windows/Fonts/georgia.ttf",
    "C:/Windows/Fonts/times.ttf",
    "/usr/share/fonts/truetype/crosextra/Caladea-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
)
UI_FONTS = (
    "assets/fonts/ui.ttf",
    "C:/Windows/Fonts/bahnschrift.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)

TEXT_WHITE = (0.86, 0.84, 0.80, 1)
TEXT_DIM = (0.62, 0.60, 0.57, 1)
BLOOD_TEXT = (0.62, 0.05, 0.04, 1)


def _smooth01(t):
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return t * t * (3.0 - 2.0 * t)


def spaced(text):
    """'DAY 2' -> 'D A Y   2' (letter-spaced titles look more cinematic)."""
    return "  ".join(" ".join(word) for word in text.split(" "))


def load_font(base, candidates, pixels=72):
    for path in candidates:
        full = path if os.path.isabs(path) else os.path.join(HERE, path)
        if not os.path.exists(full):
            continue
        try:
            font = base.loader.loadFont(Filename.fromOsSpecific(full).getFullpath())
            if font is not None and font.isValid():
                font.setPixelsPerUnit(pixels)
                return font
        except Exception:
            pass
    return None  # Panda's default font


# =================================================================================================
# film grain, vignette, fear pulse
# =================================================================================================
def _make_grain_textures(count=4, size=128, seed=7):
    rng = random.Random(seed)
    texs = []
    for i in range(count):
        img = PNMImage(size, size, 2)  # grey + alpha
        for y in range(size):
            for x in range(size):
                v = rng.random()
                # mostly transparent: only the dark and the bright specks show
                a = abs(v - 0.5) * 2.0
                img.setGray(x, y, v)
                img.setAlpha(x, y, a * a)
        tex = Texture(f"film_grain_{i}")
        tex.load(img)
        tex.setMagfilter(SamplerState.FT_nearest)
        tex.setMinfilter(SamplerState.FT_nearest)
        texs.append(tex)
    return texs


def _make_dark_vignette(w=256, h=128):
    img = PNMImage(w, h, 2)
    for y in range(h):
        v = y / (h - 1) * 2.0 - 1.0
        for x in range(w):
            u = x / (w - 1) * 2.0 - 1.0
            r = math.sqrt(u * u * 0.85 + v * v)
            img.setGray(x, y, 0.0)
            img.setAlpha(x, y, _smooth01((r - 0.45) / 0.85) ** 1.4)
    tex = Texture("dark_vignette")
    tex.load(img)
    tex.setWrapU(Texture.WMClamp)
    tex.setWrapV(Texture.WMClamp)
    return tex


class FilmFX:
    """Grain + dark vignette + fear pulse, drawn over the 3D view but under the HUD."""

    def __init__(self, base):
        self.base = base
        cm = CardMaker("film_card")
        cm.setFrame(-1, 1, -1, 1)
        self.vignette = base.render2d.attachNewNode(cm.generate())
        self.vignette.setTexture(_make_dark_vignette())
        self.vignette.setTransparency(TransparencyAttrib.MAlpha)
        self.vignette.setBin("background", 3)
        self.grain_texs = _make_grain_textures()
        self.grain = base.render2d.attachNewNode(cm.generate())
        self.grain.setTransparency(TransparencyAttrib.MAlpha)
        self.grain.setBin("background", 4)
        self.grain.setTexture(self.grain_texs[0])
        # finer grain on bigger screens, so on 1080p / 4K it stays film grain, not blobs
        k = 1.0
        try:
            k = max(1.0, base.win.getYSize() / 720.0)
        except Exception:
            pass
        self.grain_k = k
        self.grain_on = True    # main.py's FILM_GRAIN
        self.grain.setTexScale(TextureStage.getDefault(), 7.0 * k, 4.0 * k)
        self.flash = base.render2d.attachNewNode(cm.generate())  # static / white flicker (jumpscare)
        self.flash.setTransparency(TransparencyAttrib.MAlpha)
        self.flash.setBin("background", 5)
        self.flash.hide()
        self.t = 0.0
        self._next = 0.0
        self.fear = 0.0          # 0 calm .. 1 the monster is on you
        self.beat = 0.0          # heartbeat throb 0..1 (set by Sounds)
        self.grain_extra = 0.0   # extra grain (jumpscare static)
        self.set_visible(False)

    def set_visible(self, on):
        for n in (self.vignette, self.grain):
            if on:
                n.show()
            else:
                n.hide()

    def update(self, dt):
        self.t += dt
        if self.t >= self._next:  # new grain frame ~24 times a second, like film
            self._next = self.t + 1.0 / 24.0
            self.grain.setTexture(random.choice(self.grain_texs), 1)
            self.grain.setTexOffset(TextureStage.getDefault(), random.random(), random.random())
        g = (0.055 if self.grain_k < 1.4 else 0.04) + 0.06 * self.fear + self.grain_extra  # subtle: like film
        if not self.grain_on:   # clean HD picture: grain only as a short burst (the jumpscare)
            g = self.grain_extra
        if g <= 0.001:
            self.grain.hide()
        else:
            self.grain.show()
        self.grain.setColorScale(1, 1, 1, min(1.0, g))
        v = 0.62 + 0.30 * self.fear + 0.18 * self.fear * self.beat
        self.vignette.setColorScale(1, 1, 1, min(1.0, v))

    def static_flash(self, white, alpha):
        """Jumpscare frames: bright static (white) or black flicker."""
        if alpha <= 0.0:
            self.flash.hide()
            return
        self.flash.show()
        self.flash.setTexture(random.choice(self.grain_texs), 1)
        self.flash.setTexOffset(TextureStage.getDefault(), random.random(), random.random())
        self.flash.setTexScale(TextureStage.getDefault(), 5.0, 3.0)
        c = 1.0 if white else 0.0
        self.flash.setColor(c, c, c, 1)
        self.flash.setColorScale(1, 1, 1, alpha)


# =================================================================================================
# minimal HUD
# =================================================================================================
class MinimalHUD:
    """Small, quiet HUD. Everything hangs under `root` (main hides it on black screens)."""

    def __init__(self, base, root, ui_font, title_font):
        self.base = base
        self.root = root
        self.ui_font = ui_font
        self.title_font = title_font
        def text(pos, scale, fg, align=TextNode.ACenter, font=None, shadow=(0, 0, 0, 0.9)):
            return OnscreenText(parent=root, text="", pos=pos, scale=scale, fg=fg, align=align,
                                font=font or ui_font, shadow=shadow, mayChange=True)

        # battery: thin bar bottom-left
        cm = CardMaker("bar")
        cm.setFrame(0.0, 1.0, -0.5, 0.5)
        self.bar_back = root.attachNewNode(cm.generate())
        self.bar_back.setColor(0.0, 0.0, 0.0, 0.45)
        self.bar_back.setTransparency(TransparencyAttrib.MAlpha)
        self.bar_fill = root.attachNewNode(cm.generate())
        self.bar_fill.setTransparency(TransparencyAttrib.MAlpha)
        self._bar_x, self._bar_y, self._bar_w = -1.48, -0.88, 0.34
        self.bar_back.setPos(self._bar_x, 0, self._bar_y)
        self.bar_back.setScale(self._bar_w, 1, 0.012)
        self.bar_fill.setPos(self._bar_x, 0, self._bar_y)
        self.bar_label = text((self._bar_x, self._bar_y + 0.03), 0.034, TEXT_DIM, TextNode.ALeft)
        # MIND (sanity, paranormal.py): a thin bar under the torch text
        self.mind_label = text((self._bar_x, -0.915), 0.024, TEXT_DIM, TextNode.ALeft)
        self.mind_label.setText("MIND")
        self.mind_back = root.attachNewNode(cm.generate())
        self.mind_back.setColor(0.0, 0.0, 0.0, 0.45)
        self.mind_back.setTransparency(TransparencyAttrib.MAlpha)
        self.mind_back.setPos(self._bar_x + 0.085, 0, -0.907)
        self.mind_back.setScale(0.24, 1, 0.009)
        self.mind_fill = root.attachNewNode(cm.generate())
        self.mind_fill.setTransparency(TransparencyAttrib.MAlpha)
        self.mind_fill.setPos(self._bar_x + 0.085, 0, -0.907)
        for n in (self.mind_label, self.mind_back, self.mind_fill):
            n.hide()
        # item in hand: bottom-right
        self.hand = text((1.48, -0.885), 0.042, TEXT_WHITE, TextNode.ARight)
        self.hand_label = text((1.48, -0.835), 0.028, TEXT_DIM, TextNode.ARight)
        # the other things you carry: a small list just above, with the key that takes each one out
        self.bag = text((1.48, -0.79), 0.029, TEXT_DIM, TextNode.ARight)
        self._bag_key = None
        # day: small, top-right
        self.day = text((1.48, 0.90), 0.032, (0.70, 0.36, 0.32, 0.85), TextNode.ARight)
        # what to do now (the Server Room, the lockdown): small, top-left
        self.objective = text((-1.48, 0.90), 0.034, (0.86, 0.52, 0.44, 0.95), TextNode.ALeft)
        self._objective = ""
        # room name: top centre, only when you walk into a room
        self.room = text((0, 0.80), 0.05, TEXT_WHITE, font=title_font)
        # interaction prompt: just under the centre of the screen
        self.prompt = text((0, -0.16), 0.045, (0.95, 0.90, 0.80, 1))
        # messages: subtitle style at the bottom
        self.message = text((0, -0.66), 0.044, TEXT_WHITE)
        # controls help (hold H), shown for a while on Day 1: a small key / action list bottom-left
        keys, acts = zip(*HELP_LINES)
        self.help = root.attachNewNode("help")
        help_keys = text((-1.24, -0.36), 0.030, TEXT_WHITE, TextNode.ARight)
        help_acts = text((-1.20, -0.36), 0.030, TEXT_DIM, TextNode.ALeft)
        help_keys.setText("\n".join(keys))
        help_acts.setText("\n".join(acts))
        help_keys.reparentTo(self.help)
        help_acts.reparentTo(self.help)
        self._help_t = 0.0
        self._help_hold = False
        self._room_name = None
        self._room_t = 0.0
        self._msg_t = 0.0
        self._msg_len = 1.0
        self.help.setAlphaScale(0.0)
        self.room.setAlphaScale(0.0)
        # The corners were laid out for a wide screen. On a narrower one (4:3, 5:4) they would lie
        # outside the picture ("TORCH ON" / the item's name cut off): _fit_screen moves them inwards.
        self._left = root.attachNewNode("hud_left")
        self._right = root.attachNewNode("hud_right")
        for n in (self.bar_back, self.bar_fill, self.bar_label, self.mind_label, self.mind_back,
                  self.mind_fill, self.objective, self.help):
            n.reparentTo(self._left)
        for n in (self.hand, self.hand_label, self.bag, self.day):
            n.reparentTo(self._right)
        self._aspect = None
        self._fit_screen()

    EDGE = 1.48     # how far from the middle the corner texts were laid out
    MARGIN = 0.07   # ...and how much room they keep to the edge of the screen

    def _fit_screen(self):
        aspect = self.base.getAspectRatio()
        if aspect == self._aspect:
            return
        self._aspect = aspect
        shift = max(0.0, self.EDGE - (aspect - self.MARGIN))
        self._left.setX(shift)
        self._right.setX(-shift)

    # ---- pieces main.py sets
    def set_battery(self, pct, torch_on):
        k = max(0.0, min(1.0, pct / 100.0))
        self.bar_fill.setScale(max(0.001, self._bar_w * k), 1, 0.012)
        if k < 0.25:
            col = (0.85, 0.22, 0.18, 0.95)
        else:
            col = (0.88, 0.82, 0.62, 0.9 if torch_on else 0.45)
        self.bar_fill.setColor(*col)
        self.bar_label.setText(f"TORCH  {int(pct)}%" if torch_on else f"TORCH  OFF  {int(pct)}%")

    def set_mind(self, sanity):
        """MIND bar (0..100), None hides it. Pale when calm, red and shaking when it is low."""
        nodes = (self.mind_label, self.mind_back, self.mind_fill)
        if sanity is None:
            for n in nodes:
                n.hide()
            return
        for n in nodes:
            n.show()
        k = max(0.0, min(1.0, sanity / 100.0))
        shake = (random.uniform(-0.003, 0.003) if k < 0.3 else 0.0)
        self.mind_fill.setScale(max(0.001, 0.24 * k), 1, 0.009)
        self.mind_fill.setPos(self._bar_x + 0.085 + shake, 0, -0.907 + shake)
        self.mind_fill.setColor(0.85 - 0.1 * (1 - k), 0.80 * k + 0.08, 0.72 * k + 0.06, 0.85)
        self.mind_label.setFg((0.85, 0.35 + 0.45 * k, 0.32 + 0.4 * k, 0.75 + 0.2 * (1 - k)))

    def set_torch(self, torch_on):
        """No batteries: just say whether the torch is on (the bar stays hidden)."""
        self.bar_back.hide()
        self.bar_fill.hide()
        self.bar_label.setText("TORCH  ON" if torch_on else "TORCH  OFF")
        self.bar_label.setFg((0.88, 0.82, 0.62, 0.9) if torch_on else (0.55, 0.53, 0.50, 0.7))

    def set_hand(self, label):
        if label:
            self.hand.setText(label.upper())
            self.hand_label.setText("IN HAND")
        else:
            self.hand.setText("")
            self.hand_label.setText("")

    def set_inventory(self, labels, sel):
        """Everything you carry: the one in your hand big (as before), the rest small above it."""
        key = (tuple(labels), sel)
        if key == self._bag_key:
            return
        self._bag_key = key
        if not labels:
            self.set_hand(None)
            self.bag.setText("")
            return
        sel = min(sel, len(labels) - 1)
        self.set_hand(labels[sel])
        if len(labels) > 1:
            self.hand_label.setText(f"IN HAND   [{sel + 1}]      Q  switch")
        rest = [f"{lab.upper()}   [{i + 1}]" for i, lab in enumerate(labels) if i != sel]
        self.bag.setText("\n".join(rest))
        line = self.bag.textNode.getLineHeight() * 0.029
        self.bag.setPos(1.48, -0.79 + (len(rest) - 1) * line)

    def set_day(self, day, max_days):
        self.day.setText(f"DAY {day} / {max_days}")

    def set_objective(self, text):
        if text != self._objective:
            self._objective = text
            self.objective.setText(text)

    def set_room(self, name):
        if name != self._room_name:
            if self._room_name is not None:  # not on the very first frame
                self.room.setText(spaced(name.upper()))
                self._room_t = 3.0
            self._room_name = name

    def set_prompt(self, text):
        self.prompt.setText(text)

    def show_message(self, text, seconds, color):
        self.message.setFg(color)
        self.message.setText(text)
        self._msg_t = seconds
        self._msg_len = max(0.5, seconds)
        self.message.setAlphaScale(1.0 if text else 0.0)

    def show_help(self, seconds=None, hold=None):
        if hold is not None:
            self._help_hold = hold
        if seconds is not None:
            self._help_t = seconds

    def reset_room(self):
        self._room_name = None
        self._room_t = 0.0
        self.room.setAlphaScale(0.0)

    def update(self, dt):
        self._fit_screen()
        if self._room_t > 0.0:
            self._room_t -= dt
            t = 3.0 - self._room_t
            self.room.setAlphaScale(_smooth01(t / 0.6) * _smooth01(self._room_t / 0.8))
        if self._msg_t > 0.0:
            self._msg_t -= dt
            self.message.setAlphaScale(_smooth01(self._msg_t / 0.6))
            if self._msg_t <= 0.0:
                self.message.setText("")
        if self._help_t > 0.0:
            self._help_t -= dt
        a = 1.0 if self._help_hold else _smooth01(self._help_t / 1.0)
        self.help.setAlphaScale(a)


# =================================================================================================
# sounds made in code
# =================================================================================================
RATE = 22050


def _write_wav(path, samples):
    peak = max(1e-6, max(abs(s) for s in samples))
    k = 0.9 / peak
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1.0, min(1.0, s * k)) * 32767)) for s in samples))


def _gen_sting(rng):
    """Jumpscare: a scream of detuned high strings + noise burst + deep boom (1.7 s)."""
    n = int(RATE * 1.7)
    out = []
    freqs = (587.0, 622.0, 659.0, 1175.0, 1245.0, 93.0)
    phase = [rng.random() for _ in freqs]
    lp = 0.0
    for i in range(n):
        t = i / RATE
        env = min(1.0, t / 0.012) * math.exp(-t * 2.2)
        s = 0.0
        for j, f in enumerate(freqs):
            vib = 1.0 + 0.012 * math.sin(2 * math.pi * (6.5 + j) * t)
            p = (phase[j] + f * vib * t) % 1.0
            s += (2.0 * p - 1.0) * (0.55 if f > 300 else 0.9)  # saw waves
        s *= 0.25 * (0.75 + 0.25 * math.sin(2 * math.pi * 17.0 * t))  # tremolo
        noise = rng.uniform(-1, 1)
        lp += (noise - lp) * 0.35
        s += lp * 1.4 * math.exp(-t * 7.0)
        boom = math.sin(2 * math.pi * (55.0 - 25.0 * min(1.0, t)) * t) * math.exp(-t * 2.5) * 1.6
        out.append(s * env + boom * min(1.0, t / 0.005))
    return out


def _gen_heartbeat():
    """One 'lub-dub' (0.55 s)."""
    n = int(RATE * 0.55)
    out = []
    for i in range(n):
        t = i / RATE
        s = 0.0
        for start, amp in ((0.0, 1.0), (0.22, 0.75)):
            u = t - start
            if u >= 0.0:
                f = 62.0 - 28.0 * min(1.0, u / 0.12)
                s += amp * math.sin(2 * math.pi * f * u) * math.exp(-u * 18.0) * min(1.0, u / 0.004)
        out.append(s)
    return out


def _gen_boom(rng):
    """Hard cut to black: deep impact + rumble (2.2 s)."""
    n = int(RATE * 2.2)
    out = []
    lp = 0.0
    for i in range(n):
        t = i / RATE
        lp += (rng.uniform(-1, 1) - lp) * 0.02
        s = math.sin(2 * math.pi * (42.0 - 12.0 * min(1.0, t)) * t) * math.exp(-t * 1.6)
        s += lp * 5.0 * math.exp(-t * 1.2)
        out.append(s * min(1.0, t / 0.004))
    return out


def _gen_crank(rng):
    """Wind-up torch crank: a fast metal ratchet (0.9 s)."""
    n = int(RATE * 0.9)
    out = [0.0] * n
    t_click = 0.0
    while t_click < 0.85:
        start = int(t_click * RATE)
        f = rng.uniform(2600, 3400)
        for k in range(int(RATE * 0.025)):
            if start + k >= n:
                break
            u = k / RATE
            out[start + k] += (math.sin(2 * math.pi * f * u) * 0.6 + rng.uniform(-0.5, 0.5)) * math.exp(-u * 260.0)
        t_click += rng.uniform(0.045, 0.06)
    return out


def _gen_rotor(rng):
    """Helicopter rotor, 1 s that loops: five heavy 'whop's a second over a low engine hum."""
    n = RATE
    out = [0.0] * n
    lp = 0.0
    for i in range(n):
        u = i / RATE
        ph = (u * 5.0) % 1.0                        # 5 blade passes per second (loops cleanly)
        env = math.exp(-ph * 9.0)
        lp += (rng.uniform(-1.0, 1.0) - lp) * 0.08  # low-passed noise: the 'whop'
        hum = math.sin(2 * math.pi * 55.0 * u) * 0.25 + math.sin(2 * math.pi * 110.0 * u) * 0.1
        out[i] = lp * 3.2 * env + hum * 0.5 + math.sin(2 * math.pi * 40.0 * u) * env * 0.6
    return out


def _gen_pour(rng):
    """Petrol glugging into a tank (1.6 s)."""
    n = int(RATE * 1.6)
    out = [0.0] * n
    lp = 0.0
    glug_t, glug_f = 0.0, 140.0
    for i in range(n):
        u = i / RATE
        if u >= glug_t:
            glug_t = u + rng.uniform(0.09, 0.16)
            glug_f = rng.uniform(110.0, 190.0)
        g = math.exp(-(glug_t - u) * 0.0) * math.sin(2 * math.pi * glug_f * u) * math.exp(-((u % 0.12) * 30.0))
        lp += (rng.uniform(-1.0, 1.0) - lp) * 0.25
        fade = min(1.0, u * 6.0) * min(1.0, (1.6 - u) * 4.0)
        out[i] = (lp * 0.35 + g * 0.7) * fade
    return out


def _gen_hum(rng):
    """Old electric machine: a 50 Hz hum with a slow throb and a little rattle (2 s, loops)."""
    n = RATE * 2
    out = [0.0] * n
    lp = 0.0
    for i in range(n):
        u = i / RATE
        throb = 0.75 + 0.25 * math.sin(2 * math.pi * 2.0 * u)
        lp += (rng.uniform(-1.0, 1.0) - lp) * 0.05
        rattle = lp * (0.6 + 0.4 * math.sin(2 * math.pi * 25.0 * u)) * 0.5
        out[i] = (math.sin(2 * math.pi * 50.0 * u) * 0.6 + math.sin(2 * math.pi * 100.0 * u) * 0.3
                  + math.sin(2 * math.pi * 150.0 * u) * 0.12) * throb + rattle
    return out


def _gen_wind(rng):
    """Cold mountain wind: low rushing noise in slow gusts (6 s, loops without a click)."""
    n, fade = RATE * 6, RATE // 2
    raw = [0.0] * (n + fade)
    lp = lp2 = 0.0
    for i in range(n + fade):
        u = i / RATE
        gust = 0.55 + 0.3 * math.sin(2 * math.pi * u / 6.0) + 0.15 * math.sin(2 * math.pi * u / 2.0 + 1.0)
        lp += (rng.uniform(-1.0, 1.0) - lp) * (0.02 + 0.03 * gust)
        lp2 += (lp - lp2) * 0.1
        raw[i] = lp2 * gust * 6.0
    out = raw[:n]
    for i in range(fade):  # blend the tail into the head so the loop has no seam
        k = i / fade
        out[i] = raw[n + i] * (1.0 - k) + raw[i] * k
    return out


def _gen_lullaby(rng):
    """A broken music box: a slow, sad little tune that runs down at the end (about 8 s)."""
    notes = [(1318.5, 1), (1046.5, 1), (880.0, 1), (1046.5, 1), (1318.5, 1), (1174.7, 1), (1046.5, 1), (987.8, 1),
             (880.0, 1), (987.8, 1), (1046.5, 1), (659.3, 1), (880.0, 3)]
    beat, t, out = 0.42, 0.0, []
    starts = []
    for i, (f, length) in enumerate(notes):
        slow = 1.0 + 0.09 * max(0, i - 8) ** 1.4         # the spring runs down
        starts.append((t, f * (1.0 - 0.004 * max(0, i - 8)), length * beat * slow))
        t += length * beat * slow
    n = int((t + 1.2) * RATE)
    out = [0.0] * n
    for t0, f, dur in starts:
        i0 = int(t0 * RATE)
        for j in range(int((dur + 1.0) * RATE)):
            if i0 + j >= n:
                break
            u = j / RATE
            env = math.exp(-u / 0.55) * min(1.0, u / 0.004)
            wow = 1.0 + 0.003 * math.sin(2 * math.pi * 0.7 * (t0 + u))
            out[i0 + j] += env * (math.sin(2 * math.pi * f * wow * u) + 0.35 * math.sin(2 * math.pi * 2.003 * f * u)
                                  + 0.12 * math.sin(2 * math.pi * 3.98 * f * u))
    return out


def _gen_alarm(rng):
    """The lockdown alarm: an old, tired siren that rises and falls (2.4 s, loops without a click)."""
    n = int(RATE * 2.4)
    out, ph = [], 0.0
    turns = sum((330.0 + 150.0 * math.sin(math.pi * i / n) ** 2) / RATE for i in range(n))
    fit = round(turns) / turns            # whole waves only, so the loop has no seam
    for i in range(n):
        ph += (330.0 + 150.0 * math.sin(math.pi * i / n) ** 2) / RATE * fit
        s = math.sin(2 * math.pi * ph) + 0.5 * math.sin(4 * math.pi * ph) + 0.33 * math.sin(6 * math.pi * ph)
        out.append(math.tanh(1.6 * s) * (0.75 + 0.25 * math.sin(math.pi * i / n)))
    return out


class Sounds:
    """Plays the game's sound files (.wav / .ogg). Looked for in assets/sfx, assets/sounds,
    haveli_sounds and assets/haveli_sounds. sting / heartbeat / boom / crank are made in code
    if there is no file. Silent if audio is off or a file is missing."""

    MADE_IN_CODE = {"sting": _gen_sting, "heartbeat": _gen_heartbeat, "boom": _gen_boom, "crank": _gen_crank,
                    "rotor": _gen_rotor, "pour": _gen_pour, "hum": _gen_hum, "wind": _gen_wind,
                    "lullaby": _gen_lullaby, "alarm": _gen_alarm}
    NAMES = ("sting", "heartbeat", "boom", "crank", "footstep_walk", "footstep_run", "door_creak",
             "gate_creak", "hammer_hit", "fuse_zap", "key_click", "item_drop", "gasp", "whisper", "rotor", "pour",
             "hum", "wind", "lullaby", "heavy_fall", "gunshot", "shotgun_pump", "hammer_swing", "hammer_smash",
             "monster_step", "monster_run", "knock", "drag", "breath", "alarm", "scream", "scream_machine",
             "impact", "suck", "blink", "servo", "lock", "shock", "glitch", "reboot", "curse", "static", "drone",
             "horror_scream1", "horror_scream2", "horror_scream3", "horror_inhale", "horror_ring")   # scare_pack.py
    # sfx_pack first: the game's own sounds from sound_pack.py (always there, see _unpack_sound_pack);
    # then your folders; the last ones catch a zip that was extracted into its own folder, or loose files
    FOLDERS = ("assets/sfx_pack", "assets/sfx", "assets/sounds", "haveli_sounds", "assets/haveli_sounds",
               "new_sounds/assets/sfx", "new_sounds", "sounds", ".")
    HEAR_DIST = 26.0  # a sound this far from the player is silent
    EAR_GAP = 0.45    # a sound "in your ear" sits this far to that side of your head (metres)

    def __init__(self, base):
        self.base = base
        self.sfx = {}
        self.paths = {}      # name -> file (for play_voice's own copies)
        self._voices = {}
        # left / right: every sound is given to OpenAL where it is SEEN FROM YOUR HEAD (x = to the
        # right, y = ahead, z = up), worked out here every frame; OpenAL's own listener stays at 0,0,0
        # looking ahead (Panda's OpenAL places the sounds relative to it). How loud a sound is stays
        # ours (HEAR_DIST): OpenAL's own fading with distance is off (drop-off factor 0).
        self.spatial = False
        self._mgr = None
        try:
            mgr = base.sfxManagerList[0]
            mgr.audio3dSetDropOffFactor(0.0)
            mgr.audio3dSetDopplerFactor(0.0)
            mgr.audio3dSetListenerAttributes(0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1)
            self._mgr = mgr
            self.spatial = True
        except Exception:
            pass
        self._ear = Vec3(0, 0, 0)          # the listener (the camera), updated every frame
        self._fwd = Vec3(0, 1, 0)
        self._up = Vec3(0, 0, 1)
        self._right = Vec3(1, 0, 0)
        self._where = {}                   # sound -> ("center",) / ("world", pos) / ("ear", side)
        packed = self._unpack_sound_pack()
        folders = [os.path.join(HERE, f) for f in self.FOLDERS]
        rng = random.Random(99)
        missing = []
        for name in self.NAMES:
            path = packed.get(name)
            for folder in ([] if path else folders):
                for ext in (".wav", ".ogg"):
                    cand = os.path.join(folder, name + ext)
                    if os.path.exists(cand):
                        path = cand
                        break
                if path:
                    break
            if path is None and name in self.MADE_IN_CODE:
                gen_folder = os.path.join(HERE, "assets", "sfx")
                path = os.path.join(gen_folder, f"{name}.wav")
                try:
                    os.makedirs(gen_folder, exist_ok=True)
                    gen = self.MADE_IN_CODE[name]
                    _write_wav(path, gen() if name == "heartbeat" else gen(rng))
                except Exception as e:
                    print(f"[sound] could not make {name}: {e}")
                    path = None
            snd = None
            if path is not None:
                self.paths[name] = path
                try:
                    snd = base.loader.loadSfx(Filename.fromOsSpecific(path).getFullpath())
                except Exception as e:
                    print(f"[sound] {name} not available: {e}")
            else:
                missing.append(name)
            self.sfx[name] = snd
        if missing:
            print(f"[sound] no file for: {', '.join(missing)} (put them in assets/sfx)")
        if packed:
            print("[sound] your sounds (sound_pack.py): " + ", ".join(
                f"{n}{'' if self.sfx.get(n) is not None else ' (FAILED to load)'}" for n in packed))
        self._beat_t = 0.0
        self.beat = 0.0

    def _unpack_sound_pack(self):
        """sound_pack.py holds the game's own sounds (the user's recordings, cut and evened out).
        Write them to assets/sfx_pack/ (or a temp folder if the game folder can't be written) and
        return {name: file}. They win over any other file of the same name."""
        made = {}
        try:
            import sound_pack
        except Exception:
            sound_pack = None
        import base64
        import tempfile
        out = {}
        try:                       # the sounds made for the scares, Vecna's powers and Ultron's floor
            import fx_pack
            for folder in (os.path.join(HERE, "assets", "sfx_pack"), os.path.join(tempfile.gettempdir(), "miles_from_laughter_sounds")):
                try:
                    os.makedirs(folder, exist_ok=True)
                    for name, b64 in fx_pack.SOUNDS.items():
                        data, path = base64.b64decode(b64), os.path.join(folder, name + ".ogg")
                        if not os.path.exists(path) or os.path.getsize(path) != len(data):
                            with open(path, "wb") as f:
                                f.write(data)
                        made[name] = path
                    break
                except Exception as e:
                    print(f"[sound] could not unpack fx_pack.py into {folder}: {e}")
        except ImportError:
            print("[sound] fx_pack.py is missing: no sounds for the scares and the powers")
        try:                       # the screams of the jump scares: ready before the first one
            import scare_pack
            for folder in (os.path.join(HERE, "assets", "sfx_pack"), os.path.join(tempfile.gettempdir(), "miles_from_laughter_sounds")):
                try:
                    os.makedirs(folder, exist_ok=True)
                    for name, b64 in scare_pack.SOUNDS.items():
                        data, path = base64.b64decode(b64), os.path.join(folder, name + ".ogg")
                        if not os.path.exists(path) or os.path.getsize(path) != len(data):
                            with open(path, "wb") as f:
                                f.write(data)
                        made[name] = path
                    break
                except Exception as e:
                    print(f"[sound] could not unpack scare_pack.py into {folder}: {e}")
        except ImportError:
            print("[sound] scare_pack.py is missing: no screams for the jump scares")
        if sound_pack is None:
            return dict(made)
        for folder in (os.path.join(HERE, "assets", "sfx_pack"), os.path.join(tempfile.gettempdir(), "miles_from_laughter_sounds")):
            try:
                os.makedirs(folder, exist_ok=True)
                for name, b64 in sound_pack.SOUNDS.items():
                    data = base64.b64decode(b64)
                    path = os.path.join(folder, name + ".wav")
                    if not os.path.exists(path) or os.path.getsize(path) != len(data):
                        with open(path, "wb") as f:
                            f.write(data)
                    out[name] = path
                return {**made, **out}
            except Exception as e:
                print(f"[sound] could not unpack sound_pack.py into {folder}: {e}")
                out = {}
        return dict(made)

    # ---- where a sound is (left / right)
    def _sound(self, name, voice=None):
        """The sound to play. voice: its own copy (two monsters' steps must not cut each other off)."""
        if voice is None:
            return self.sfx.get(name)
        key = (name, voice)
        snd = self._voices.get(key)
        if snd is None and name in self.paths:
            try:
                snd = self.base.loader.loadSfx(Filename.fromOsSpecific(self.paths[name]).getFullpath())
            except Exception:
                snd = None
            self._voices[key] = snd
        return snd

    def _spot(self, where):
        """Where the sound is, seen from your head: (to the right, ahead, up) in metres."""
        if where[0] == "world":
            d = where[1] - self._ear
            return Vec3(d.dot(self._right), d.dot(self._fwd), d.dot(self._up))
        if where[0] == "ear":           # right beside your head, on that side (-1 left, +1 right)
            return Vec3(self.EAR_GAP * where[1], 0.05, 0.0)
        return Vec3(0.0, 0.0, 0.0)       # your own sounds: in the middle

    def _place(self, snd, where):
        if not self.spatial or snd is None:
            return
        self._where[snd] = where
        p = self._spot(where)
        try:
            snd.set3dAttributes(p.x, p.y, p.z, 0.0, 0.0, 0.0)
        except Exception:
            pass

    def update_listener(self, camera, render):
        """Every frame: the ears are where the camera is and look where it looks. A sound in the house
        stays where it happened (turn round and it goes to the other ear); your own sounds and the
        ones in one ear stay with your head."""
        if not self.spatial:
            return
        try:
            self._ear = Vec3(camera.getPos(render))
            q = camera.getQuat(render)
            self._fwd, self._up, self._right = q.getForward(), q.getUp(), q.getRight()
        except Exception:
            return
        done = []
        for snd, where in self._where.items():   # you moved or turned: every sound moves round your head
            try:
                if snd.status() != AudioSound.PLAYING:
                    done.append(snd)
                else:
                    p = self._spot(where)
                    snd.set3dAttributes(p.x, p.y, p.z, 0.0, 0.0, 0.0)
            except Exception:
                done.append(snd)
        for snd in done:
            del self._where[snd]

    # ---- playing
    def _start(self, snd, volume, rate, where, loop=False):
        if snd is None or (volume <= 0.0 and not loop):
            return
        try:
            snd.stop()
            if loop:
                snd.setLoop(True)
            snd.setVolume(max(0.0, min(1.0, volume)))
            snd.setPlayRate(rate)
            self._place(snd, where)
            snd.play()
            self._place(snd, where)
        except Exception:
            pass

    def play(self, name, volume=1.0, rate=1.0):
        """Your own sounds (steps, breath, heartbeat, the blow that hits you): in the middle."""
        self._start(self.sfx.get(name), volume, rate, ("center",))

    def play_ear(self, name, side, volume=1.0, rate=1.0, voice="ear"):
        """Right beside your head on one side: side -1 = only the left ear, +1 = only the right."""
        self._start(self._sound(name, voice), volume, rate, ("ear", -1.0 if side < 0 else 1.0))

    def loop(self, name, volume=1.0, rate=1.0, pos=None, voice=None):
        """Start a sound that repeats until stop(name) (the helicopter rotor). pos: where it is."""
        where = ("center",) if pos is None else ("world", Vec3(pos))
        self._start(self._sound(name, voice), volume, rate, where, loop=True)

    def set_loop(self, name, volume, rate=1.0, pos=None, voice=None):
        snd = self._sound(name, voice)
        if snd is not None:
            try:
                snd.setVolume(max(0.0, min(1.0, volume)))
                snd.setPlayRate(rate)
                if pos is not None:
                    self._place(snd, ("world", Vec3(pos)))
            except Exception:
                pass

    def looping(self, name, voice=None):
        snd = self.sfx.get(name) if voice is None else self._voices.get((name, voice))
        try:
            return snd is not None and snd.status() == AudioSound.PLAYING
        except Exception:
            return False

    def stop(self, name, voice=None):
        snd = self.sfx.get(name) if voice is None else self._voices.get((name, voice))
        if snd is not None:
            try:
                snd.stop()
                snd.setLoop(False)
            except Exception:
                pass

    def stop_all_voices(self):
        """A new day: no monster breath / drag left running."""
        for snd in self._voices.values():
            if snd is not None:
                try:
                    snd.stop()
                    snd.setLoop(False)
                except Exception:
                    pass

    def hush(self, keep=("hum", "wind", "rotor")):
        """Dead silence before a jump scare: every sound that is playing stops (not the loops in keep,
        main.py looks after those)."""
        self.stop_all_voices()
        for name in self.sfx:
            if name not in keep:
                self.stop(name)

    def play_voice(self, name, volume=1.0, rate=1.0):
        """Like play(), but on its own copy of the sound, so it never cuts off (or is cut off by)
        the normal one - for the paranormal things (fake footsteps while you walk, knocks...)."""
        self._start(self._sound(name, "voice"), volume, rate, ("center",))

    def play_at(self, name, pos, listener, volume=1.0, rate=1.0, voice=None):
        """Quieter the farther it is from the player (silent past HEAR_DIST), and heard from where it
        is: a door on your left is in your left ear."""
        d = (pos - listener).length()
        k = max(0.0, 1.0 - d / self.HEAR_DIST)
        self._start(self._sound(name, voice), volume * k * k, rate, ("world", Vec3(pos)))

    def update_heartbeat(self, dt, fear):
        """Heartbeat gets faster and louder as fear rises. Returns the throb (0..1) for the vignette."""
        self.beat = max(0.0, self.beat - dt * 4.0)
        if fear < 0.08:
            self._beat_t = 0.0
            return self.beat
        bpm = 70.0 + 85.0 * fear
        self._beat_t -= dt
        if self._beat_t <= 0.0:
            self._beat_t = 60.0 / bpm
            self.play("heartbeat", 0.25 + 0.75 * fear)
            self.beat = 1.0
        return self.beat
