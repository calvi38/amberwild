"""Amberwild's desktop entry point."""

import argparse
from math import floor, hypot, inf, pi, sin
import os
from pathlib import Path
import sys
import traceback

from direct.showbase.ShowBase import ShowBase
from panda3d.core import ClockObject, Filename, Vec3, WindowProperties, loadPrcFileData

from inhabitants import Inhabitants
from interface import Interface
from view import Landscape
from world import CROP_TIME, FOOD, NAMES, World, chunk_at, height


ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ASSETS = ROOT / "assets"
DATA = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Amberwild Desktop"
EYE = 1.63
RADIUS = 0.28
BODY = 1.77
KEYS = ("w", "a", "s", "d", "space", "shift", "control", "mouse1")
ICON = Filename.from_os_specific(str(ASSETS / "amberwild.ico")).get_fullpath()
if getattr(sys, "frozen", False):
    plugin_path = Filename.from_os_specific(str(ROOT / "panda3d")).get_fullpath()
    loadPrcFileData("Bundled graphics and audio", f"plugin-path {plugin_path}")

loadPrcFileData("Amberwild", f"""
window-title Amberwild
win-size 1280 800
win-origin -2 -2
sync-video true
show-frame-rate-meter false
textures-power-2 none
load-display pandagl
aux-display p3tinydisplay
audio-library-name p3openal_audio
icon-filename {ICON}
""")


class Game(ShowBase):
    def __init__(self, save_dir, smoke_dir=None):
        super().__init__()
        self.disable_mouse()
        self.save_dir = save_dir
        self.world = World()
        self.active_mode = None
        self.screen = "title"
        self.capture = False
        self.flying = False
        self.slot = 0
        self.vz = 0.0
        self.grounded = False
        self.mine_at = None
        self.mine_elapsed = 0
        self.focus = (None, None)
        self.keys = dict.fromkeys(KEYS, False)
        self.notice_time = 0
        self.autosave = 0
        self.render_timer = 0
        self.world_timer = 0
        self.attack_cooldown = 0
        self.hurt_cooldown = 0
        self.camLens.set_fov(81)
        self.camLens.set_near_far(0.055, 92)
        self.land = Landscape(self, ASSETS)
        self.land.build(self.world)
        self.people = Inhabitants(self.land.root, self.world)
        self.sounds = {name: self.loader.load_sfx(Filename.from_os_specific(str(ASSETS / f"{name}.wav")))
                       for name in ("mine", "craft", "place")}
        self.ui = Interface(self, ASSETS)
        self.enter_title()
        self.win.set_close_request_event("amberwild-exit")
        self.accept("amberwild-exit", self.exit_game)
        self.accept("escape", self.escape)
        self.accept("e", self.pack)
        self.accept("i", self.pack)
        self.accept("f", self.fly)
        self.accept("r", self.scoop)
        self.accept("mouse3", self.place)
        self.accept("wheel_up", self.shift_slot, [-1])
        self.accept("wheel_down", self.shift_slot, [1])
        self.accept("window-event", self.focus_changed)
        for key in KEYS:
            self.accept(key, self.key, [key, True])
            self.accept(key + "-up", self.key, [key, False])
        for index in range(8):
            self.accept(str(index + 1), self.select_slot, [index])
        self.taskMgr.add(self.tick, "Amberwild simulation")
        if smoke_dir:
            self.taskMgr.do_method_later(0.45, self.smoke, "Packaged game integration check",
                                         extraArgs=[smoke_dir])

    def sound(self, name):
        sound = self.sounds[name]
        if sound:
            sound.set_volume(0.25)
            sound.play()

    def key(self, key, pressed):
        self.keys[key] = pressed and self.screen == "game"

    def set_capture(self, capture):
        self.capture = capture
        props = WindowProperties()
        props.set_cursor_hidden(capture)
        props.set_mouse_mode(WindowProperties.M_confined if capture else WindowProperties.M_absolute)
        self.win.request_properties(props)
        self.keys = dict.fromkeys(KEYS, False)
        self.mine_at = None
        self.mine_elapsed = 0
        if capture:
            self.win.move_pointer(0, self.win.get_x_size() // 2, self.win.get_y_size() // 2)

    def enter_title(self):
        self.screen = "title"
        self.set_capture(False)
        self.land.select(None)
        if chunk_at(-17, -33) not in self.land.chunks:
            self.land.stream(chunk_at(0, -16), eager=True)
        self.camera.set_pos(-17, -33, 17)
        self.camera.look_at(10, 21, 8)
        self.land.daylight(0.34)
        self.ui.title()

    def start_world(self, mode):
        world = World(creative=mode == "Creative")
        try:
            world.load(self.save_dir / (mode.lower() + ".json"))
        except (ValueError, OSError, KeyError, TypeError) as error:
            self.ui.status.setText("Could not load this saved world. Details are in game.log.")
            print(f"Could not load {mode}: {error}", file=sys.stderr)
            return
        self.people.close()
        self.land.build(world)
        self.people = Inhabitants(self.land.root, world)
        self.world = world
        self.active_mode = mode
        self.slot = 0
        self.flying = False
        self.vz = 0.0
        self.grounded = False
        self.autosave = 0.0
        self.world_timer = self.attack_cooldown = self.hurt_cooldown = 0
        self.resume()
        self.message("Press E for your building palette." if world.creative else
                     "Mine logs to craft or follow the marker to Mira's market.")

    def save(self):
        if self.active_mode:
            try:
                self.world.save(self.save_dir / (self.active_mode.lower() + ".json"))
            except OSError as error:
                print(f"Could not save {self.active_mode}: {error}", file=sys.stderr)
                if self.ui.status:
                    self.ui.status.setText("Save failed. Check available storage and try again.")
                elif self.screen == "game":
                    self.message("Autosave failed. Check available storage.")
                return False
        return True

    def return_to_title(self):
        if self.save():
            self.active_mode = None
            self.enter_title()

    def exit_game(self):
        if self.save():
            self.set_capture(False)
            self.userExit()

    def resume(self):
        self.screen = "game"
        self.ui.close_screen()
        self.ui.show_hud(True)
        self.ui.update_bar()
        self.camera_at_player()
        self.land.daylight(self.world.clock)
        self.set_capture(True)

    def pause(self):
        self.screen = "pause"
        self.set_capture(False)
        self.land.select(None)
        self.ui.pause()

    def escape(self):
        if self.screen == "game":
            self.pause()
        elif self.screen in {"pause", "pack", "trade"}:
            self.resume()

    def focus_changed(self, window):
        if window == self.win and self.screen == "game" and not window.get_properties().get_foreground():
            self.pause()

    def pack(self):
        if self.screen == "game":
            self.screen = "pack"
            self.set_capture(False)
            self.land.select(None)
            self.ui.backpack()
        elif self.screen in {"pack", "trade"}:
            self.resume()

    def select_slot(self, index):
        if self.screen in {"game", "pack"}:
            self.slot = index
            self.ui.update_bar()
            if self.screen == "pack":
                self.ui.backpack()

    def shift_slot(self, direction):
        if self.screen == "game":
            self.select_slot((self.slot + direction) % 8)

    def message(self, line):
        self.ui.notice.setText(line)
        self.notice_time = 4.5

    def fly(self):
        if self.screen == "game" and self.world.creative:
            self.flying = not self.flying
            self.vz = 0
            self.message("Flight on  /  Space rise  /  Ctrl descend" if self.flying else "Flight off")

    def camera_at_player(self):
        x, y, z = self.world.position
        self.camera.set_pos(x, y, z + EYE)
        self.camera.set_hpr(self.world.yaw, self.world.pitch, 0)

    def look(self):
        if not self.capture:
            return
        mx = self.win.get_x_size() // 2
        my = self.win.get_y_size() // 2
        pointer = self.win.get_pointer(0)
        dx, dy = pointer.get_x() - mx, pointer.get_y() - my
        if (dx or dy) and self.win.move_pointer(0, mx, my):
            self.world.yaw = (self.world.yaw - max(-175, min(dx, 175)) * 0.16) % 360
            self.world.pitch = max(-87, min(87, self.world.pitch - max(-175, min(dy, 175)) * 0.16))

    @staticmethod
    def occupied(position):
        x, y, z = position
        for a in range(floor(x - RADIUS), floor(x + RADIUS) + 1):
            for b in range(floor(y - RADIUS), floor(y + RADIUS) + 1):
                for c in range(floor(z + 0.0001), floor(z + BODY) + 1):
                    yield a, b, c

    def collides(self, position):
        return any(self.world.solid(pos) for pos in self.occupied(position))

    def walk(self, dt):
        world = self.world
        right = int(self.keys["d"]) - int(self.keys["a"])
        forward = int(self.keys["w"]) - int(self.keys["s"])
        speed = (10 if self.flying else 6.5) if self.keys["shift"] else (6.8 if self.flying else 4.6)
        coords = list(world.position)
        if right or forward:
            heading = self.camera.get_quat().get_right()
            move = Vec3(heading.x * right - heading.y * forward,
                        heading.y * right + heading.x * forward, 0)
            move *= dt * speed / hypot(right, forward)
            for index, delta in enumerate((move.x, move.y)):
                step = coords.copy()
                step[index] += delta
                if not self.collides(step):
                    coords = step
        x, y, z = coords
        in_water = self.world.visible_block((floor(x), floor(y), floor(z + 0.45))) == "water"
        if in_water and not self.flying:
            x, y, z = (world.position[i] + (value - world.position[i]) * 0.76
                       for i, value in enumerate((x, y, z)))
        if self.flying:
            self.vz = (int(self.keys["space"]) - int(self.keys["control"])) * speed
        elif in_water:
            self.vz = 3.5 if self.keys["space"] else -0.9
        elif self.grounded and self.keys["space"]:
            self.vz = 7.5
        else:
            self.vz = max(-28, self.vz - dt * 22)
        vertical = self.vz * dt
        sign = 1 if vertical > 0 else -1
        tiny_steps = max(1, int(abs(vertical) / 0.17) + 1)
        step = vertical / tiny_steps
        self.grounded = False
        for _ in range(tiny_steps):
            if not self.collides((x, y, z + step)):
                z += step
            else:
                hit_vz = self.vz
                self.grounded = sign < 0
                z = (floor(z + step) + 1.0002 if self.grounded
                     else floor(z + BODY + step) - BODY - 0.0002)
                self.vz = 0
                if self.grounded and hit_vz < -13.0 and not in_water and not world.creative:
                    if self.hurt(max(1, int((-hit_vz - 12.5) / 2))):
                        return
                break
        world.position = (x, y, min(60, z))

    def respawn(self):
        self.world.position = self.world.spawn
        self.world.health = 10
        self.vz = 0
        if chunk_at(*self.world.spawn[:2]) not in self.land.chunks:
            self.land.stream(chunk_at(*self.world.spawn[:2]), eager=True)
        self.hurt_cooldown = 1.5
        self.ui.update_bar()
        self.message("Back at the trailhead. Your backpack is intact.")

    def hurt(self, damage):
        self.world.health = max(0, self.world.health - damage)
        if not self.world.health:
            self.respawn()
            return True
        self.ui.update_bar()
        return False

    def ray(self, include_water=False):
        return self.world.ray(tuple(self.camera.get_pos()), tuple(self.camera.get_quat().get_forward()),
                              include_water=include_water)

    def creature_in_sight(self, ray, reach=5.0):
        origin = tuple(self.camera.get_pos())
        direction = tuple(self.camera.get_quat().get_forward())
        hit, prior = ray
        if hit:
            if not prior:
                return None
            axis = next(i for i in range(3) if hit[i] != prior[i])
            edge = hit[axis] + (direction[axis] < 0)
            reach = min(reach, (edge - origin[axis]) / direction[axis])
        return self.people.aim(origin, direction, reach)

    def block_actions(self, dt):
        self.focus = self.ray()
        creature = self.creature_in_sight(self.focus)
        if creature:
            self.land.select(None)
            self.mine_at, self.mine_elapsed = None, 0
            hint = "  /  Right-click to trade" if creature.kind == "trader" else f"  /  HP {creature.health}"
            self.ui.update_target(label=creature.name + hint)
            if (self.keys["mouse1"] and self.attack_cooldown <= 0
                    and self.creature_in_sight(self.focus, 3.35) is creature
                    and self.people.strike(creature, self.world.hotbar[self.slot])):
                self.attack_cooldown = 0.46
                self.sound("mine")
                self.ui.update_bar()
            return
        hit, _ = self.focus
        self.land.select(hit)
        block = self.world.blocks.get(hit)
        if hit != self.mine_at or not self.keys["mouse1"]:
            self.mine_at = hit
            self.mine_elapsed = 0
        if self.keys["mouse1"] and hit:
            duration = self.world.mine_time(block)
            if duration == inf:
                if block == "seam":
                    self.message("Amber seams need a Slate Pick or better.")
                elif block != "bedrock":
                    self.message("Craft a Board Pick to mine stone.")
            else:
                self.mine_elapsed += dt
                if self.mine_elapsed >= duration and self.world.mine(hit):
                    self.land.update_at(hit, block == "beacon")
                    self.sound("mine")
                    self.ui.update_bar()
                    self.mine_elapsed = 0
                    self.focus = (None, None)
                    self.land.select(None)
                    hit, block = None, None
        progress = self.mine_elapsed / self.world.mine_time(block) if self.mine_elapsed and hit else 0
        self.ui.update_target(block, progress)

    def place(self):
        if self.screen != "game":
            return
        ray = self.ray()
        hit, place_at = ray
        creature = self.creature_in_sight(ray)
        if creature and creature.kind == "trader":
            self.screen = "trade"
            self.set_capture(False)
            self.land.select(None)
            self.ui.market()
            return
        item = self.world.hotbar[self.slot]
        if item in FOOD:
            if self.world.eat(item):
                self.sound("craft")
                self.ui.update_bar()
                self.message(f"Ate {NAMES[item]}.")
            elif self.world.pack[item]:
                self.message("Health is full.")
            return
        changed = None
        if item == "hoe" and hit:
            if self.world.till(hit):
                changed = hit
        elif item == "seeds" and hit:
            changed = self.world.plant(hit)
        elif place_at and place_at not in self.occupied(self.world.position):
            if self.world.place(place_at, item):
                changed = place_at
        if changed:
            self.land.update_at(changed, item == "beacon")
            self.sound("place")
            self.ui.update_bar()

    def scoop(self):
        if self.screen != "game":
            return
        hit, _ = self.ray(include_water=True)
        if self.world.blocks.get(hit) == "water" and self.world.set_block(hit, None):
            if not self.world.creative:
                self.world.collect("spring")
            self.land.update_at(hit)
            self.ui.update_bar()
            self.message("Collected a Spring Jar.")

    def show_landmark(self):
        x, y, _ = self.world.position
        if self.world.settlers:
            sx, sy, _ = min(self.world.settlers.values(), key=lambda p: hypot(p[0] - x, p[1] - y))
            dx, dy = sx - x, sy - y
            distance = hypot(dx, dy)
            if distance < 75:
                direction = ("east" if dx > 0 else "west") if abs(dx) > abs(dy) else ("north" if dy > 0 else "south")
                self.ui.landmark.setText(f"Mira's market   {int(distance)} m {direction}")
                return
        self.ui.landmark.setText("")

    def tick(self, task):
        if self.screen != "game":
            return task.cont
        dt = min(0.050, ClockObject.get_global_clock().get_dt())
        if dt <= 0:
            return task.cont
        self.look()
        self.camera_at_player()
        self.walk(dt)
        self.camera_at_player()
        self.attack_cooldown = max(0, self.attack_cooldown - dt)
        self.hurt_cooldown = max(0, self.hurt_cooldown - dt)
        self.block_actions(dt)
        if self.ui.held_icon:
            self.ui.held_icon.set_r(12 + 47 * sin(pi * self.attack_cooldown / 0.46))
        self.world.clock = (self.world.clock + dt / 760) % 1
        self.world.age += dt
        damage = self.people.update(dt, self.world.position)
        if damage and self.hurt_cooldown == 0:
            self.hurt_cooldown = 0.65
            self.hurt(damage)
        self.world_timer += dt
        if self.world_timer >= 0.095:
            self.world_timer = 0
            for pos in (*self.world.water_tick(), *self.world.grow()):
                self.land.update_at(pos, immediate=False)
            self.land.stream(chunk_at(*self.world.position[:2]))
        self.autosave += dt
        if self.autosave >= 20:
            self.save()
            self.autosave = 0
        self.render_timer += dt
        if self.render_timer >= 0.15:
            period = ("Night", "Dawn", "Morning", "Day", "Evening", "Dusk", "Night")
            self.ui.time.setText(period[min(6, floor(7 * self.world.clock))])
            self.land.daylight(self.world.clock)
            self.show_landmark()
            self.render_timer = 0
        if self.notice_time > 0:
            self.notice_time -= dt
            if self.notice_time <= 0:
                self.ui.notice.setText("")
        return task.cont

    def screenshot(self, location):
        self.graphics_engine.render_frame()
        self.graphics_engine.render_frame()
        if not self.win.save_screenshot(Filename.from_os_specific(str(location))):
            raise RuntimeError(f"Screenshot failed: {location}")

    def smoke(self, directory):
        directory.mkdir(parents=True, exist_ok=True)
        try:
            self.screenshot(directory / "title.png")
            self.start_world("Adventure")
            assert self.screen == "game" and self.win.is_valid()
            self.screenshot(directory / "world.png")
            world = self.world
            # Aim the real camera at the ground and exercise hold-to-mine and placement.
            world.pitch = -63
            self.camera_at_player()
            hit, place = self.ray()
            assert hit and place and world.blocks[hit] == "meadow"
            self.keys["mouse1"] = True
            for _ in range(9):
                self.block_actions(0.045)
            self.keys["mouse1"] = False
            assert world.pack["loam"] == 1 and hit not in world.blocks
            self.place()
            assert world.blocks[hit] == "loam" and world.pack["loam"] == 0
            world.collect("fir", 2)
            self.pack()
            self.ui.craft(0)
            self.ui.craft(0)
            self.ui.craft(1)
            self.ui.craft(2)
            assert world.pick == 1 and world.pack["boards"] == 3
            self.screenshot(directory / "pack.png")
            self.ui.page("recipe")
            self.ui.craft(8)
            assert world.pack["sword1"] == 1
            world.collect("boards", 3)
            self.ui.craft(1)
            self.ui.craft(10)
            assert world.pack["hoe"] == 1
            self.resume()
            world.pitch = -63
            self.camera_at_player()
            world.hotbar[self.slot] = "hoe"
            self.place()
            assert world.blocks[hit] == "tilled"

            trader = self.people.traders[(0, -1)]
            tx, ty, tz = trader.pos
            world.position = (tx, ty - 1.6, tz)
            self.camera_at_player()
            self.camera.look_at(tx, ty, tz + 1.3)
            world.collect("fir", 2)
            self.place()
            assert self.screen == "trade"
            self.ui.trade(0)
            assert world.pack["seeds"] == 4
            self.screenshot(directory / "market.png")
            world.position = world.spawn
            self.resume()
            world.hotbar[self.slot] = "seeds"
            self.place()
            crop = (*hit[:2], hit[2] + 1)
            assert world.blocks[crop] == "shoots"
            world.age += CROP_TIME
            assert world.grow() == [crop] and world.mine(crop)
            assert world.craft(11)
            self.hurt(6)
            world.hotbar[self.slot] = "loaf"
            self.place()
            assert world.health == 10 and not world.pack["loaf"]

            world.position = (25.5, -24.5, 26)
            for x in range(20, 34):
                for y in range(-29, -17):
                    world.set_block((x, y, 25), "pavers")
            self.camera_at_player()
            self.camera.look_at(25.5, -20.5, 25.5)
            source = self.ray()[1]
            world.collect("spring")
            world.hotbar[self.slot] = "spring"
            self.place()
            assert world.blocks[source] == "water"
            updated = set()
            for _ in range(70):
                updated.update(world.water_tick())
            assert world.water_level((source[0] + 2, *source[1:])) == 6
            for pos in updated:
                self.land.update_at(pos, immediate=False)
            for _ in range(6):
                self.land.stream(chunk_at(*world.position[:2]))
            self.screenshot(directory / "water.png")
            self.scoop()
            assert source not in world.blocks and world.pack["spring"] == 1
            self.camera.look_at(28.5, -24.5, 26.55)
            mob = self.people.spawn("grazer", (28.3, -24.5, 26))
            world.hotbar[self.slot] = "sword1"
            self.keys["mouse1"] = True
            for _ in range(3):
                self.attack_cooldown = 0
                self.block_actions(0.05)
            self.keys["mouse1"] = False
            assert mob not in self.people.creatures and world.pack["meat"] == 2

            far_x, far_y = 876.5, -735.5
            world.position = (far_x, far_y, height(floor(far_x), floor(far_y)) + 1.02)
            center = chunk_at(far_x, far_y)
            assert center not in self.land.chunks
            for _ in range(64):
                self.land.stream(center)
            assert len(self.land.chunks) == 49 and len(world.loaded) == 81
            self.camera_at_player()
            self.screenshot(directory / "frontier.png")
            assert self.save()
            restored = World()
            restored.load(self.save_dir / "adventure.json")
            assert restored.pick == 1 and restored.blocks[hit] == "tilled"
            assert restored.position == world.position and restored.pack["meat"] == 2
            self.return_to_title()
            self.start_world("Creative")
            assert self.world.creative and self.world.pick == 3
            self.fly()
            assert self.flying
            assert self.save()
            assert (self.save_dir / "creative.json").is_file()
            (directory / "result.txt").write_text(
                "PASS: Windows rendering, mine and place, weapon combat, click-to-trade, farming, eating, "
                "spreading and scooping water, distant terrain streaming, save reload, and creative flight.",
                encoding="utf-8")
        except Exception:
            (directory / "result.txt").write_text(traceback.format_exc(), encoding="utf-8")
            raise
        finally:
            self.exit_game()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Amberwild")
    parser.add_argument("--smoke", type=Path)
    args = parser.parse_args()
    if args.smoke:
        args.smoke = args.smoke.resolve()
    folder = args.smoke if args.smoke else DATA
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "game.log").open("w", encoding="utf-8", buffering=1) as log:
        if sys.stderr is None:
            sys.stderr = log
        if sys.stdout is None:
            sys.stdout = log
        try:
            Game(folder / "worlds", args.smoke).run()
        except Exception:
            traceback.print_exc(file=log)
            raise
