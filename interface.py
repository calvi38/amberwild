"""The title screen, backpack, and in-game controls."""

from direct.gui.DirectGui import DirectButton, DirectFrame
from direct.gui.OnscreenImage import OnscreenImage
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import Filename, TextNode, TransparencyAttrib

from world import CREATIVE_ITEMS, ICONS, NAMES, PICKS, QUICK_ITEMS, RECIPES, TRADES


INK = (0.045, 0.078, 0.079, 0.96)
PANEL = (0.092, 0.149, 0.145, 1)
PAPER = (0.98, 0.94, 0.83, 1)
MUTED = (0.64, 0.75, 0.68, 1)
GOLD = (1, 0.72, 0.37, 1)


def text(parent, value, x, y, size=0.046, color=PAPER, align=TextNode.A_left):
    return OnscreenText(parent=parent, text=value, pos=(x, y), scale=size, fg=color,
                       align=align, mayChange=True, shadow=(0.02, 0.04, 0.04, 0.65))


def box(parent, x, y, width, h, color):
    return DirectFrame(parent=parent, pos=(x, 0, y), frameSize=(0, width, -h, 0),
                       frameColor=color)


def button(parent, title, x, y, width, command, color=PANEL, args=()):
    return DirectButton(parent=parent, text=title, text_fg=PAPER, text_scale=0.041,
                        text_align=TextNode.A_left, text_pos=(0.085, -0.015),
                        frameSize=(0, width, -0.043, 0.043), frameColor=color,
                        relief=1, pressEffect=False, pos=(x, 0, y), command=command,
                        extraArgs=list(args))


class Interface:
    def __init__(self, game, assets):
        self.game = game
        self.assets = assets
        self.screen = None
        self.status = None
        self.bar_icons = []
        self.recipe_page = 0
        self.pack_page = 0
        self.held_item = None
        self.held_icon = None
        self.hud = game.aspect2d.attach_new_node("Field HUD")
        self.cross = text(self.hud, "+", 0, -0.012, 0.049, PAPER, TextNode.A_center)
        self.target = text(self.hud, "", 0, -0.086, 0.035, PAPER, TextNode.A_center)
        self.progress_bg = box(self.hud, -0.095, -0.103, 0.19, 0.013, INK)
        self.progress = box(self.progress_bg, 0, 0, 0.19, 0.013, GOLD)
        self.progress_bg.hide()
        self.notice = text(self.hud, "", 0, 0.31, 0.044, GOLD, TextNode.A_center)
        self.top_left = game.a2dTopLeft.attach_new_node("Mode and time")
        self.top_right = game.a2dTopRight.attach_new_node("Control shortcuts")
        self.mode = text(self.top_left, "", 0.055, -0.093, 0.044)
        self.time = text(self.top_left, "Morning", 0.055, -0.148, 0.034, MUTED)
        self.landmark = text(self.top_left, "", 0.055, -0.201, 0.034, GOLD)
        text(self.top_right, "E  Pack      ESC  Pause", -0.055, -0.093, 0.040,
             PAPER, TextNode.A_right)
        self.bottom = game.a2dBottomCenter.attach_new_node("Hotbar")
        self.hand = game.a2dBottomRight.attach_new_node("Equipped gear")
        self.selected_label = text(self.bottom, "", 0, 0.248, 0.041, PAPER, TextNode.A_center)
        self.health = text(self.bottom, "", -0.748, 0.193, 0.032, GOLD)
        self.tool = text(self.bottom, "", 0.748, 0.193, 0.032, MUTED, TextNode.A_right)
        self.slots = []
        for i in range(8):
            x = -0.75 + i * 0.189
            frame = box(self.bottom, x, 0.152, 0.177, 0.113, INK)
            count = text(frame, "", 0.163, -0.097, 0.030, PAPER, TextNode.A_right)
            index = text(frame, str(i + 1), 0.011, -0.031, 0.028, MUTED)
            self.slots.append((x, frame, count, index))
        self.show_hud(False)

    def icon(self, parent, name, x, y, size):
        texture = Filename.from_os_specific(str(self.assets / f"{name}.png"))
        result = OnscreenImage(parent=parent, pos=(x, 0, y), scale=size,
                               image=texture.get_fullpath())
        result.set_transparency(TransparencyAttrib.M_alpha)
        return result

    def show_hud(self, visible):
        for node in (self.hud, self.bottom, self.top_left, self.top_right, self.hand):
            if visible:
                node.show()
            else:
                node.hide()

    def update_bar(self):
        world = self.game.world
        for image in self.bar_icons:
            image.destroy()
        self.bar_icons.clear()
        for i, (_, frame, count, index) in enumerate(self.slots):
            selected = i == self.game.slot
            frame["frameColor"] = (0.38, 0.26, 0.14, 0.97) if selected else INK
            index.setFg(GOLD if selected else MUTED)
            item = world.hotbar[i]
            quantity = world.pack[item]
            count.setText("INF" if world.creative and item else str(quantity) if quantity else "")
            if item:
                image = self.icon(frame, ICONS[item], 0.091, -0.058, 0.039)
                image.setColorScale(1, 1, 1, 1 if quantity or world.creative else 0.35)
                self.bar_icons.append(image)
        active = world.hotbar[self.game.slot]
        gear = active if active in {"sword1", "sword2", "hoe"} else None
        if gear != self.held_item:
            if self.held_icon:
                self.held_icon.destroy()
            self.held_icon = self.icon(self.hand, ICONS[gear], -0.38, 0.30, 0.22) if gear else None
            self.held_item = gear
        self.selected_label.setText(NAMES.get(active, "Empty slot"))
        self.tool.setText(PICKS[world.pick])
        self.mode.setText("CREATIVE" if world.creative else "ADVENTURE")
        self.health.setText(f"HEALTH  {world.health}/10"
                            if not world.creative else "UNLIMITED BLOCKS")

    def update_target(self, block=None, progress=0, label=None):
        self.target.setText(label if label is not None else NAMES.get(block, ""))
        if progress > 0:
            self.progress.set_sx(progress)
            self.progress_bg.show()
        else:
            self.progress_bg.hide()

    def close_screen(self):
        if self.screen is not None:
            self.screen.destroy()
            self.screen = None
            self.status = None

    def title(self):
        self.close_screen()
        self.show_hud(False)
        self.screen = box(self.game.aspect2d, -1.30, 0.74, 1.39, 1.48, INK)
        self.icon(self.screen, "mark", 0.16, -0.17, 0.081)
        text(self.screen, "AMBERWILD", 0.29, -0.195, 0.096, GOLD)
        box(self.screen, 0.083, -0.30, 1.22, 0.009, GOLD)
        text(self.screen, "An open world to make your own.", 0.088, -0.423, 0.047)
        for mode, y, copy in (
            ("Adventure", -0.62, "Explore, trade, build, and grow food."),
            ("Creative", -0.89, "Fly and build with unlimited blocks."),
        ):
            button(self.screen, mode, 0.085, y, 1.21, self.game.start_world, args=(mode,))
            text(self.screen, copy, 0.085, y - 0.106, 0.036, MUTED)
        button(self.screen, "Quit", 0.085, -1.17, 0.44, self.game.exit_game)
        self.status = text(self.screen, "", 0.083, -1.344, 0.033, GOLD)

    def pause(self):
        self.close_screen()
        self.show_hud(False)
        self.screen = box(self.game.aspect2d, -0.63, 0.63, 1.26, 1.26, INK)
        text(self.screen, "World paused", 0.10, -0.18, 0.084, GOLD)
        text(self.screen, "WASD move  /  Space jump  /  Shift sprint", 0.10, -0.305, 0.038, MUTED)
        text(self.screen, "Left click mine or attack  /  Right click use or trade", 0.10, -0.379, 0.038, MUTED)
        text(self.screen, "E pack  /  1-8 hotbar  /  F fly  /  R scoop water", 0.10, -0.453, 0.035, MUTED)
        for name, y, action in (
            ("Resume", -0.58, self.game.resume),
            ("Save and return to title", -0.72, self.game.return_to_title),
            ("Save and quit", -0.86, self.game.exit_game),
        ):
            button(self.screen, name, 0.10, y, 1.06, action)
        self.status = text(self.screen, "", 0.10, -1.07, 0.034, GOLD)

    def backpack(self):
        self.close_screen()
        self.show_hud(False)
        world = self.game.world
        self.screen = box(self.game.aspect2d, -1.31, 0.86, 2.62, 1.72, INK)
        text(self.screen, "BACKPACK", 0.105, -0.163, 0.076, GOLD)
        text(self.screen, "CRAFTING", 1.31, -0.163, 0.076, GOLD)
        text(self.screen, f"Select an item for slot {self.game.slot + 1}. Press 1-8 to change slots.",
             0.105, -0.259, 0.032, MUTED)
        text(self.screen, "Equipped: " + PICKS[world.pick], 1.31, -0.259, 0.032, MUTED)
        items = list(CREATIVE_ITEMS if world.creative else (item for item in QUICK_ITEMS if world.pack[item]))
        if not world.creative:
            for resource in ("peg", "amber", "grain"):
                if world.pack[resource]:
                    items.append(resource)
        if not items:
            text(self.screen, "Mine a Silverfir Log to get started.", 0.105, -0.417, 0.036)
        pack_pages = max(1, (len(items) + 13) // 14)
        self.pack_page = min(self.pack_page, pack_pages - 1)
        for index, item in enumerate(items[self.pack_page * 14:(self.pack_page + 1) * 14]):
            column, row = divmod(index, 7)
            x, y = 0.105 + column * 0.575, -0.384 - row * 0.138
            qty = "INF" if world.creative else str(world.pack[item])
            if item in QUICK_ITEMS:
                element = button(self.screen, "", x, y, 0.54, self.assign, args=(item,))
            else:
                element = box(self.screen, x, y + 0.044, 0.54, 0.088, PANEL)
            self.icon(self.screen, ICONS[item], x + 0.045, y, 0.033)
            text(self.screen, NAMES[item], x + 0.094, y + 0.006, 0.031)
            text(self.screen, qty, x + 0.094, y - 0.029, 0.027, MUTED)
        if world.creative:
            text(self.screen, "All building blocks are in your backpack.", 1.31, -0.415, 0.036, MUTED)
            text(self.screen, "Right-click a trader to browse the local market.", 1.31, -0.53, 0.032, MUTED)
        else:
            for index, (item, count, inputs) in enumerate(RECIPES[self.recipe_page * 8:], self.recipe_page * 8):
                row = index % 8
                if index >= (self.recipe_page + 1) * 8:
                    break
                y = -0.365 - row * 0.122
                enough = (not item.startswith("pick") or int(item[-1]) > world.pick) and all(
                    world.pack[key] >= needed for key, needed in inputs.items())
                color = (0.23, 0.31, 0.17, 1) if enough else PANEL
                name = (f"{count} x " if count > 1 else "") + NAMES[item]
                button(self.screen, name, 1.31, y, 1.20, self.craft, color, args=(index,))
                self.icon(self.screen, ICONS[item], 1.352, y, 0.029)
                parts = ", ".join(f"{needed} {NAMES[key]}" for key, needed in inputs.items())
                text(self.screen, parts, 1.40, y - 0.066, 0.026, MUTED)
            button(self.screen, "Tools, food, water >" if self.recipe_page == 0 else "< Basic recipes",
                   1.31, -1.412, 0.84, self.page, args=("recipe",))
            if self.recipe_page:
                text(self.screen, "Use a hoe on loam, then plant Grain Seeds.", 1.31, -1.066, 0.032, MUTED)
                text(self.screen, "Use a Spring Jar to place a water source.", 1.31, -1.14, 0.032, MUTED)
                text(self.screen, "Right-click with food selected to heal.", 1.31, -1.214, 0.032, MUTED)
        if pack_pages > 1:
            button(self.screen, "More items >" if self.pack_page == 0 else "< First items",
                   0.105, -1.412, 0.71, self.page, args=("pack",))
        button(self.screen, "Back to world   E", 0.105, -1.547, 0.98, self.game.resume)
        self.status = text(self.screen, "", 1.14, -1.56, 0.033, GOLD)

    def assign(self, item):
        self.game.world.hotbar[self.game.slot] = item
        self.update_bar()
        self.status.setText(f"{NAMES[item]} assigned to slot {self.game.slot + 1}.")

    def craft(self, index):
        if self.game.world.craft(index):
            self.game.sound("craft")
            self.update_bar()
            self.backpack()
            self.status.setText("Crafted " + NAMES[RECIPES[index][0]] + ".")
        else:
            self.status.setText("Recipe needs materials or tool is already equipped.")

    def page(self, panel):
        if panel == "recipe":
            self.recipe_page = 1 - self.recipe_page
        else:
            self.pack_page = 1 - self.pack_page
        self.backpack()

    def market(self):
        self.close_screen()
        self.show_hud(False)
        self.screen = box(self.game.aspect2d, -0.88, 0.78, 1.76, 1.57, INK)
        text(self.screen, "MIRA'S TRAIL MARKET", 0.10, -0.17, 0.070, GOLD)
        text(self.screen, "Choose an offer to exchange goods from your pack.", 0.10, -0.28, 0.037, MUTED)
        for index, (reward, quantity, price) in enumerate(TRADES):
            y = -0.42 - index * 0.202
            enough = all(self.game.world.pack[item] >= cost for item, cost in price.items())
            button(self.screen, f"Receive {quantity} x {NAMES[reward]}", 0.10, y, 1.55,
                   self.trade, (0.22, 0.32, 0.22, 1) if enough else PANEL, args=(index,))
            self.icon(self.screen, ICONS[reward], 0.142, y, 0.033)
            cost_line = ", ".join(f"{cost} {NAMES[item]} ({self.game.world.pack[item]} in pack)"
                                  for item, cost in price.items())
            text(self.screen, "Offer: " + cost_line, 0.19, y - 0.088, 0.033, MUTED)
        button(self.screen, "Leave market", 0.10, -1.405, 0.67, self.game.resume)
        self.status = text(self.screen, "", 0.81, -1.416, 0.029, GOLD)

    def trade(self, index):
        if self.game.world.trade(index):
            self.game.sound("craft")
            self.market()
            self.status.setText("Trade complete.")
        else:
            self.status.setText("You need more goods for this offer.")
