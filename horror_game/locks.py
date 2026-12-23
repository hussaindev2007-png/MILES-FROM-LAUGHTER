from panda3d.core import CardMaker, Vec3


class LockSystem:
    def __init__(self, base, safe_code):
        self.base = base
        self.safe_code = safe_code

        self.planks_broken = False
        self.power_restored = False
        self.safe_unlocked = False
        self.has_master_key = False
        self.escaped = False

        # World positions for the 3 lock stages
        self.planks_pos = Vec3(0, -1.2, 1.0)      # Living room entrance barricade
        self.fuse_box_pos = Vec3(-13.5, 6.5, 1.2)  # Kitchen power panel
        self.exit_gate_pos = Vec3(0, 31.8, 1.5)    # Basement final escape gate

        self.planks_node = None
        self.fuse_box_node = None
        self.gate_node = None
        self._build_lock_props()

    def _make_marker(self, name, pos, scale, color):
        cm = CardMaker(name)
        cm.setFrame(-0.5, 0.5, -0.5, 0.5)
        node = self.base.render.attachNewNode(cm.generate())
        node.setBillboardPointEye()
        node.setPos(pos)
        node.setScale(scale)
        node.setColor(color)
        return node

    def _build_lock_props(self):
        self.planks_node = self._make_marker(
            "planks", self.planks_pos, 1.1, (0.55, 0.30, 0.12, 1)
        )
        self.fuse_box_node = self._make_marker(
            "fuse_box", self.fuse_box_pos, 0.75, (0.2, 0.65, 1.0, 1)
        )
        self.gate_node = self._make_marker(
            "exit_gate", self.exit_gate_pos, 1.5, (0.85, 0.2, 0.2, 1)
        )

    def reset(self, safe_code):
        self.safe_code = safe_code
        self.planks_broken = False
        self.power_restored = False
        self.safe_unlocked = False
        self.has_master_key = False
        self.escaped = False

        for attr in ("planks_node", "fuse_box_node", "gate_node"):
            node = getattr(self, attr, None)
            if node:
                node.removeNode()
                setattr(self, attr, None)

        self._build_lock_props()

    def get_prompt(self, player_pos, inventory):
        if self.escaped:
            return "YOU ESCAPED! [SPACE/ENTER] Play Again  |  [ESC] Quit"

        if not self.planks_broken and (player_pos - self.planks_pos).length() < 3.2:
            if "hammer" in inventory:
                return "Press [E] to smash Planks with Heavy Hammer"
            return "Blocked by Planks! Find the Heavy Hammer."

        if not self.power_restored and (player_pos - self.fuse_box_pos).length() < 3.2:
            if "fuse" in inventory:
                return "Press [E] to install Power Fuse"
            return "Power Box dead! Find a Power Fuse."

        if (player_pos - self.exit_gate_pos).length() < 3.5:
            if self.has_master_key:
                return "Press [E] to unlock Final Escape Gate!"
            return f"Gate Locked (3 Stages). Safe Code Clue: {self.safe_code}"

        return ""

    def try_interact(self, player_pos, inventory):
        if self.escaped:
            return "You already escaped!"

        # Stage 1: Smash planks with hammer
        if not self.planks_broken and (player_pos - self.planks_pos).length() < 3.2:
            if "hammer" in inventory:
                self.planks_broken = True
                if self.planks_node:
                    self.planks_node.removeNode()
                    self.planks_node = None
                return "Stage 1 Cleared: Planks smashed!"
            return "Need Heavy Hammer to break the planks."

        # Stage 2: Install fuse & unlock safe key
        if not self.power_restored and (player_pos - self.fuse_box_pos).length() < 3.2:
            if "fuse" in inventory:
                self.power_restored = True
                self.safe_unlocked = True
                self.has_master_key = True
                inventory.add("master_key")
                return f"Stage 2 Cleared! Power ON — Code {self.safe_code} & Master Key acquired!"
            return "Need Power Fuse to restore power."

        # Stage 3: Open final gate
        if (player_pos - self.exit_gate_pos).length() < 3.5:
            if self.planks_broken and self.power_restored and self.has_master_key:
                self.escaped = True
                if hasattr(self.base, "world"):
                    self.base.world.open_exit_gate()
                if self.gate_node:
                    self.gate_node.setColor((0.2, 0.9, 0.3, 1))
                return "STAGE 3 COMPLETE — ESCAPE GATE OPENED! YOU SURVIVED!"
            return "Complete Planks + Power Fuse + Master Key first!"

        return ""