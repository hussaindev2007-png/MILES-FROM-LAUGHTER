"""On-screen keypad for the safe in the haveli (Panda3D DirectGUI).

The player clicks the buttons with the mouse or types with the number keys.
    Enter = OK, Backspace = delete one digit, Escape = close.

How to use it in your main file:

    from safe_keypad import SafeKeypad

    # once, after the world is created:
    self.keypad = SafeKeypad(self, check_code=self.world.try_safe_code)

    # when the player presses E:
    res = self.world.interact(player_pos, self.inventory)
    if res and res["event"] == "open_keypad":
        self.keypad.open()

    # at the top of your per-frame update: freeze walking + mouse-look while it is open
    if self.keypad.is_open:
        return task.cont

If your game uses Escape for something else (pause menu / quit), pass close_key="tab"
(or any other key) when you create the keypad.
"""
from direct.gui.DirectGui import DGG, DirectButton, DirectFrame, DirectLabel
from direct.showbase.DirectObject import DirectObject
from panda3d.core import WindowProperties


class SafeKeypad(DirectObject):
    def __init__(self, base, check_code, code_length=3, on_open=None, on_close=None,
                 on_result=None, close_key="escape"):
        """check_code(code_string) -> True/False (use world.try_safe_code).
        on_result(ok) is called after every OK press (e.g. to play a beep or an error buzz)."""
        DirectObject.__init__(self)
        self.base = base
        self.check_code = check_code
        self.code_length = code_length
        self.on_open = on_open
        self.on_close = on_close
        self.on_result = on_result
        self.close_key = close_key
        self.entered = ""
        self.is_open = False
        self._busy = False
        self._saved_cursor = None

        # metal panel
        self.frame = DirectFrame(parent=base.aspect2d, frameColor=(0.03, 0.03, 0.035, 0.96),
                                 frameSize=(-0.47, 0.47, -0.78, 0.70))
        DirectFrame(parent=self.frame, frameColor=(0.20, 0.21, 0.22, 1),
                    frameSize=(-0.44, 0.44, -0.75, 0.67))
        DirectFrame(parent=self.frame, frameColor=(0.13, 0.14, 0.15, 1),
                    frameSize=(-0.42, 0.42, -0.73, 0.65))
        DirectLabel(parent=self.frame, text="SAFE", text_scale=0.065, text_fg=(0.72, 0.66, 0.50, 1),
                    frameColor=(0, 0, 0, 0), pos=(0, 0, 0.56))
        self.display = DirectLabel(parent=self.frame, text="", text_scale=0.11,
                                   text_fg=(0.35, 1.0, 0.45, 1), frameColor=(0.01, 0.05, 0.02, 1),
                                   frameSize=(-0.36, 0.36, -0.085, 0.11), text_pos=(0, -0.025),
                                   pos=(0, 0, 0.38))

        keys = (("1", "2", "3"), ("4", "5", "6"), ("7", "8", "9"), ("C", "0", "OK"))
        for r, row in enumerate(keys):
            for c, k in enumerate(row):
                if k == "OK":
                    colors = ((0.10, 0.32, 0.14, 1), (0.06, 0.22, 0.09, 1), (0.14, 0.42, 0.18, 1), (0.1, 0.1, 0.1, 1))
                elif k == "C":
                    colors = ((0.34, 0.12, 0.10, 1), (0.24, 0.08, 0.07, 1), (0.44, 0.16, 0.13, 1), (0.1, 0.1, 0.1, 1))
                else:
                    colors = ((0.24, 0.25, 0.26, 1), (0.16, 0.17, 0.18, 1), (0.32, 0.33, 0.35, 1), (0.1, 0.1, 0.1, 1))
                DirectButton(parent=self.frame, text=k, text_scale=0.075 if k != "OK" else 0.06,
                             text_fg=(0.92, 0.92, 0.88, 1), text_pos=(0, -0.025),
                             frameColor=colors, frameSize=(-0.1, 0.1, -0.075, 0.075),
                             relief=DGG.FLAT, pressEffect=1, pos=((c - 1) * 0.245, 0, 0.13 - r * 0.19),
                             command=self._on_key, extraArgs=[k])
        DirectButton(parent=self.frame, text="X", text_scale=0.05, text_fg=(0.9, 0.85, 0.8, 1),
                     text_pos=(0, -0.017), frameColor=((0.30, 0.10, 0.09, 1), (0.2, 0.06, 0.05, 1),
                                                       (0.42, 0.14, 0.12, 1), (0.1, 0.1, 0.1, 1)),
                     frameSize=(-0.045, 0.045, -0.04, 0.045), relief=DGG.FLAT,
                     pos=(0.36, 0, 0.58), command=self.close)
        DirectLabel(parent=self.frame,
                    text=f"[0-9] type  [Enter] OK  [Backspace] delete\n[{close_key.capitalize()}] close",
                    text_scale=0.034, text_fg=(0.7, 0.7, 0.68, 1), frameColor=(0, 0, 0, 0), pos=(0, 0, -0.685))
        self.frame.hide()

    # ------------------------------------------------------------------ open / close
    def open(self):
        if self.is_open:
            return
        self.is_open = True
        self._busy = False
        self.entered = ""
        self._show_entered()
        self.frame.show()
        win = self.base.win
        if win is not None and hasattr(win, "getProperties"):
            props = win.getProperties()
            self._saved_cursor = (props.getCursorHidden(), props.getMouseMode())
            wp = WindowProperties()
            wp.setCursorHidden(False)
            wp.setMouseMode(WindowProperties.M_absolute)
            win.requestProperties(wp)
        for d in "0123456789":
            self.accept(d, self._on_key, [d])
        self.accept("backspace", self._backspace)
        self.accept("enter", self._on_key, ["OK"])
        self.accept(self.close_key, self.close)
        if self.on_open:
            self.on_open()

    def close(self):
        if not self.is_open:
            return
        self.is_open = False
        self.ignoreAll()
        self.base.taskMgr.remove("safe_keypad_timer")
        self.frame.hide()
        win = self.base.win
        if win is not None and hasattr(win, "requestProperties") and self._saved_cursor is not None:
            wp = WindowProperties()
            wp.setCursorHidden(self._saved_cursor[0])
            wp.setMouseMode(self._saved_cursor[1])
            win.requestProperties(wp)
        if self.on_close:
            self.on_close()

    # ------------------------------------------------------------------ keys
    def _show_entered(self, text=None, color=(0.35, 1.0, 0.45, 1)):
        if text is None:
            slots = [self.entered[i] if i < len(self.entered) else "_" for i in range(self.code_length)]
            text = " ".join(slots)
        self.display["text"] = text
        self.display["text_fg"] = color

    def _on_key(self, k):
        if self._busy:
            return
        if k == "C":
            self.entered = ""
        elif k == "OK":
            self._submit()
            return
        elif len(self.entered) < self.code_length:
            self.entered += k
        self._show_entered()

    def _backspace(self):
        if not self._busy:
            self.entered = self.entered[:-1]
            self._show_entered()

    def _submit(self):
        if len(self.entered) < self.code_length:
            self._flash("ENTER CODE", (1.0, 0.75, 0.2, 1), clear=False)
            return
        ok = bool(self.check_code(self.entered))
        if self.on_result:
            self.on_result(ok)
        if ok:
            self._busy = True
            self._show_entered("OPEN", (0.35, 1.0, 0.45, 1))
            self.base.taskMgr.doMethodLater(1.0, lambda task: self.close(), "safe_keypad_timer")
        else:
            self._flash("ERROR", (1.0, 0.2, 0.15, 1), clear=True)

    def _flash(self, text, color, clear):
        self._busy = True
        self._show_entered(text, color)

        def done(task):
            self._busy = False
            if clear:
                self.entered = ""
            self._show_entered()
            return task.done

        self.base.taskMgr.doMethodLater(0.9, done, "safe_keypad_timer")