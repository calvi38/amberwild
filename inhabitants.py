"""Voxel creatures, settlers, and close-range targeting."""

from dataclasses import dataclass
from math import atan2, degrees, floor, hypot, sin
from random import Random

from view import FACES, Mesh
from world import chunk_at, height


@dataclass(eq=False)
class Creature:
    kind: str
    pos: list
    model: object
    legs: list
    health: int
    heading: float = 0
    attack_timer: float = 0
    flash: float = 0
    stride: float = 0
    wander: float = 0

    @property
    def name(self):
        return {"trader": "Mira, Trail Trader", "grazer": "Copperback", "prowler": "Dusk Prowler"}[self.kind]

    @property
    def dimensions(self):
        return {"trader": (0.36, 1.69), "grazer": (0.58, 0.96), "prowler": (0.52, 1.12)}[self.kind]


def cuboid(parent, name, origin, size, color):
    mesh = Mesh(name)
    for _, corners, _, shade in FACES:
        scaled = [tuple(value * extent for value, extent in zip(point, size)) for point in corners]
        mesh.quad(origin, scaled, (0, 0, 1, 1), tuple(shade * c for c in color))
    return mesh.attach(parent)


class Inhabitants:
    def __init__(self, parent, world):
        self.root = parent.attach_new_node("Creatures and traders")
        self.world = world
        self.creatures = []
        self.traders = {}
        self.random = Random(18428)
        self.spawn_timer = 1
        self.settle()
        for x, y in ((-8.5, -10.5), (-2.5, -22.5)):
            self.spawn("grazer", (x, y, height(floor(x), floor(y)) + 1))

    def close(self):
        self.root.remove_node()

    def spawn(self, kind, pos):
        root = self.root.attach_new_node(kind)
        legs = []
        if kind == "trader":
            cuboid(root, "coat", (-0.24, -0.15, 0.64), (0.48, 0.30, 0.63), (0.22, 0.45, 0.40))
            cuboid(root, "face", (-0.19, -0.17, 1.27), (0.38, 0.34, 0.34), (0.83, 0.60, 0.39))
            cuboid(root, "hat", (-0.30, -0.21, 1.59), (0.60, 0.45, 0.09), (0.57, 0.33, 0.23))
            cuboid(root, "satchel", (-0.27, -0.25, 0.74), (0.30, 0.13, 0.30), (0.68, 0.40, 0.20))
            for x in (-0.16, 0.10):
                cuboid(root, "eye", (x, 0.167, 1.45), (0.060, 0.020, 0.045), (0.15, 0.16, 0.14))
            for side in (-1, 1):
                cuboid(root, "sleeve", (side * 0.28 - 0.071, -0.12, 0.76),
                       (0.142, 0.24, 0.48), (0.16, 0.33, 0.30))
                cuboid(root, "boot", (side * 0.122 - 0.10, -0.11, 0), (0.20, 0.27, 0.64), (0.26, 0.20, 0.15))
            health = 100
        else:
            grazer = kind == "grazer"
            coat = (0.64, 0.33, 0.20) if grazer else (0.28, 0.28, 0.43)
            trim = (0.94, 0.67, 0.39) if grazer else (0.60, 0.39, 0.65)
            cuboid(root, "body", (-0.29, -0.51, 0.30), (0.58, 0.87, 0.46), coat)
            cuboid(root, "back", (-0.30, -0.50, 0.68), (0.60, 0.79, 0.13), trim)
            cuboid(root, "head", (-0.24, 0.23, 0.43), (0.48, 0.42, 0.43), coat)
            cuboid(root, "muzzle", (-0.16, 0.60, 0.45), (0.32, 0.14, 0.20), trim)
            for side in (-1, 1):
                x = side * 0.16
                cuboid(root, "ear", (x - 0.055, 0.29, 0.79), (0.11, 0.13, 0.16 if grazer else 0.25), trim)
                cuboid(root, "eye", (x - 0.046, 0.646, 0.70), (0.092, 0.020, 0.058),
                       (0.14, 0.11, 0.09) if grazer else (1.0, 0.43, 0.29))
                for y in (-0.34, 0.22):
                    leg = root.attach_new_node("Leg pivot")
                    leg.set_pos(side * 0.19, y, 0.40)
                    cuboid(leg, "leg", (-0.073, -0.075, -0.40), (0.146, 0.15, 0.40),
                           tuple(c * 0.64 for c in coat))
                    legs.append(leg)
            health = 6 if grazer else 10
        model = Creature(kind, list(pos), root, legs, health)
        root.set_pos(*pos)
        self.creatures.append(model)
        return model

    def settle(self):
        for key, pos in self.world.settlers.items():
            if key in self.world.loaded and key not in self.traders:
                self.traders[key] = self.spawn("trader", pos)
        for key in self.traders.keys() - self.world.loaded:
            trader = self.traders.pop(key)
            self.remove(trader)

    def remove(self, creature):
        creature.model.remove_node()
        self.creatures.remove(creature)

    def choose_spawn(self, player, hostile):
        for _ in range(12):
            dx, dy = self.random.randint(-30, 30), self.random.randint(-30, 30)
            if not 13 < hypot(dx, dy) < 31:
                continue
            x, y = floor(player[0] + dx), floor(player[1] + dy)
            if chunk_at(x, y) not in self.world.loaded:
                continue
            ground = height(x, y)
            if hostile and player[2] < height(floor(player[0]), floor(player[1])) - 4:
                ground = floor(player[2]) + self.random.randrange(-2, 2)
            for z in range(ground + 2, ground - 3, -1):
                if (self.world.solid((x, y, z - 1)) and self.world.visible_block((x, y, z)) is None
                        and self.world.visible_block((x, y, z + 1)) is None):
                    return x + 0.5, y + 0.5, z
        return None

    def aim(self, origin, direction, distance):
        best = None
        for creature in self.creatures:
            width, height_ = creature.dimensions
            x, y, z = creature.pos
            lows = (x - width, y - width, z)
            highs = (x + width, y + width, z + height_)
            enter, exit_ = 0, distance
            for i, step in enumerate(direction):
                if abs(step) < 1e-7:
                    if not lows[i] <= origin[i] <= highs[i]:
                        enter = distance + 1
                        break
                    continue
                a, b = (lows[i] - origin[i]) / step, (highs[i] - origin[i]) / step
                enter, exit_ = max(enter, min(a, b)), min(exit_, max(a, b))
            if enter <= exit_:
                best, distance = creature, enter
        return best

    def strike(self, creature, weapon):
        if creature.kind == "trader":
            return False
        creature.health -= {"sword1": 3, "sword2": 5}.get(weapon, 1)
        creature.flash = 0.18
        if creature.health <= 0:
            if not self.world.creative:
                reward = ("meat", 2) if creature.kind == "grazer" else ("amber", 1)
                self.world.collect(*reward)
            self.remove(creature)
        return True

    def steer(self, creature, dt, vx, vy, speed):
        angle = degrees(atan2(-vx, vy))
        x, y, z = creature.pos
        nx, ny = x + vx * dt * speed, y + vy * dt * speed
        a, b = floor(nx), floor(ny)
        if chunk_at(a, b) not in self.world.loaded:
            return
        for level in (floor(z), floor(z) + 1, floor(z) - 1, floor(z) - 2):
            if (not self.world.solid((a, b, level)) and self.world.solid((a, b, level - 1))
                    and self.world.visible_block((a, b, level)) != "water"
                    and not self.world.solid((a, b, level + 1))):
                creature.pos[:] = nx, ny, level
                creature.heading = angle
                creature.stride += dt * speed * 7.5
                return
        creature.wander += 2.1 * dt

    def update(self, dt, player):
        damage = 0
        self.spawn_timer -= dt
        if self.spawn_timer <= 0:
            self.settle()
            self.spawn_timer = 3.5
            cave = player[2] < height(floor(player[0]), floor(player[1])) - 4
            dark = self.world.clock < 0.13 or self.world.clock > 0.82
            for kind, cap in (("grazer", 5), ("prowler", 4 if dark or cave else 0)):
                if sum(mob.kind == kind for mob in self.creatures) < cap:
                    pos = self.choose_spawn(player, kind == "prowler")
                    if pos:
                        self.spawn(kind, pos)

        for mob in list(self.creatures):
            dx, dy, dz = (player[i] - mob.pos[i] for i in range(3))
            distance = hypot(dx, dy)
            if mob.kind != "trader" and (distance > 64 or chunk_at(*mob.pos[:2]) not in self.world.loaded):
                self.remove(mob)
                continue
            mob.attack_timer = max(0, mob.attack_timer - dt)
            mob.flash = max(0, mob.flash - dt)
            pursuing = (mob.kind == "prowler" and not self.world.creative and 0.05 < distance < 15
                        and abs(dz) < 3.5)
            if mob.kind == "trader":
                if distance < 10:
                    mob.heading = degrees(atan2(-dx, dy))
            elif pursuing and distance < 1.35 and abs(dz) < 1.55:
                length = hypot(dx, dy, dz)
                hit, _ = self.world.ray((mob.pos[0], mob.pos[1], mob.pos[2] + 0.65),
                                        (dx / length, dy / length, dz / length), length)
                if mob.attack_timer == 0 and hit is None:
                    damage += 2
                    mob.attack_timer = 1.35
            elif pursuing:
                self.steer(mob, dt, dx / distance, dy / distance, 3.1)
            else:
                mob.wander += dt * 0.39
                if mob.kind == "grazer" and mob.flash and distance > 0.05:
                    self.steer(mob, dt, -dx / distance, -dy / distance, 4.2)
                elif sin(mob.wander * 1.9) > -0.21:
                    self.steer(mob, dt, sin(mob.wander + 1.7), sin(mob.wander), 1.06)
            mob.model.set_pos(*mob.pos)
            mob.model.set_h(mob.heading)
            mob.model.set_color_scale(1, 0.53 if mob.flash else 1, 0.53 if mob.flash else 1, 1)
            for index, leg in enumerate(mob.legs):
                leg.set_p(24 * sin(mob.stride + (index % 3 > 0) * 3.14159))
        return damage
