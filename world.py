"""Generation, block interactions, and saves for Amberwild."""

from collections import Counter, defaultdict, deque
import json
from shutil import copyfile
from math import cos, floor, inf, sin
from pathlib import Path
from random import Random


EDGE = 56
FLOOR = -13
CEILING = 64
CHUNK = 16
SEA = 0
SEED = 791843
WATER_MAX = 8
DIRECTIONS = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
BLOCKS = {
    "meadow": ("Meadow Turf", "meadow", "meadow_side", "loam"),
    "moor": ("Coppergrass", "moor", "moor_side", "loam"),
    "loam": ("Loam", "loam", "loam", "loam"),
    "sand": ("Shore Sand", "sand", "sand", "sand"),
    "slate": ("Slate", "slate", "slate", "slate"),
    "seam": ("Amber Seam", "amber_seam", "amber_seam", "amber_seam"),
    "fir": ("Silverfir Log", "fir_end", "fir", "fir_end"),
    "needles": ("Silverfir Needles", "needles", "needles", "needles"),
    "boards": ("Silverfir Boards", "boards", "boards", "boards"),
    "pavers": ("Slate Pavers", "pavers", "pavers", "pavers"),
    "glass": ("Amberglass", "amber_glass", "amber_glass", "amber_glass"),
    "beacon": ("Amber Beacon", "beacon", "beacon", "beacon"),
    "water": ("Water", "water", "water", "water"),
    "bedrock": ("Bedrock", "bedrock", "bedrock", "bedrock"),
    "tilled": ("Tilled Loam", "tilled", "loam", "loam"),
    "shoots": ("Grain Shoots", "shoots", "shoots", "shoots"),
    "grain": ("Ripe Grain", "grain", "grain", "grain"),
    "berries": ("Bramble", "bramble", "bramble", "bramble"),
}
NAMES = {key: row[0] for key, row in BLOCKS.items()}
NAMES.update(peg="Carved Peg", amber="Raw Amber", seeds="Grain Seeds", berry="Wild Berries",
             loaf="Trail Bread", meat="Game Meat", spring="Spring Jar",
             sword1="Timber Blade", sword2="Slate Blade", hoe="Garden Hoe")
ICONS = {key: row[1] for key, row in BLOCKS.items()}
ICONS.update(peg="peg", amber="amber", seeds="seeds", berry="berry", loaf="loaf",
             meat="meat", spring="spring", sword1="sword1", sword2="sword2", hoe="hoe")
PICKS = ("Hand", "Board Pick", "Slate Pick", "Amber Pick")
RECIPES = (
    ("boards", 4, {"fir": 1}),
    ("peg", 4, {"boards": 2}),
    ("pick1", 1, {"boards": 3, "peg": 2}),
    ("pick2", 1, {"slate": 3, "peg": 2}),
    ("pick3", 1, {"amber": 3, "peg": 2}),
    ("pavers", 4, {"slate": 4}),
    ("glass", 4, {"sand": 3, "amber": 1}),
    ("beacon", 2, {"amber": 1, "boards": 1}),
    ("sword1", 1, {"boards": 2, "peg": 1}),
    ("sword2", 1, {"slate": 2, "peg": 1}),
    ("hoe", 1, {"boards": 2, "peg": 2}),
    ("loaf", 1, {"grain": 2}),
    ("spring", 1, {"sand": 3, "slate": 1}),
)
NAMES.update({f"pick{i}": name for i, name in enumerate(PICKS)})
ICONS.update(pick1="board_pick", pick2="slate_pick", pick3="amber_pick")
PALETTE = ("loam", "boards", "pavers", "glass", "beacon", "fir", "needles",
           "sand", "slate", "meadow", "moor")
QUICK_ITEMS = PALETTE + ("sword1", "sword2", "hoe", "seeds", "berry", "loaf", "meat", "spring")
CREATIVE_ITEMS = PALETTE + ("sword1", "sword2", "hoe", "seeds", "berry", "loaf", "spring")
FOOD = {"berry": 2, "loaf": 6, "meat": 4}
TRADES = (
    ("seeds", 4, {"fir": 2}),
    ("berry", 3, {"slate": 4}),
    ("loaf", 2, {"grain": 4}),
    ("beacon", 2, {"amber": 1}),
)
CROP_TIME = 44
SPAWN = (0.5, -15.5, 0)


def height(x, y):
    lake = 11 * max(0, 1 - (((x + 22) / 21) ** 2 + ((y - 10) / 28) ** 2))
    ridge = 16 * max(0, 1 - (((x - 30) / 29) ** 2 + ((y - 24) / 43) ** 2))
    blend = min(1, max(0, (max(abs(x), abs(y)) - EDGE) / 45))
    hills = blend * (6 * sin(x * 0.043 + y * 0.017) + 4.1 * cos(y * 0.055)
                     + 3.1 * sin(x * 0.086 - y * 0.093))
    return floor(4.4 + hills + 2.3 * sin(x * 0.102) + 1.5 * cos(y * 0.13)
                 + 1.35 * sin((x + y) * 0.14) + 0.7 * cos(x * 0.36 - y * 0.16)
                 + ridge - lake)


def in_legacy(x, y):
    return -EDGE <= x < EDGE and -EDGE <= y < EDGE


def chunk_at(x, y):
    return floor(x) // CHUNK, floor(y) // CHUNK


def offset(pos, delta):
    return tuple(a + b for a, b in zip(pos, delta))


class World:
    def __init__(self, creative=False):
        self.creative = creative
        self.blocks = {}
        self.edits = {}
        self.chunk_edits = defaultdict(dict)
        self.loaded = set()
        self.settlers = {}
        self.beacons = set()
        self.water_queue = deque()
        self.water_pending = set()
        self.flow = {}
        self.chunk_flow = defaultdict(set)
        self.crops = {}
        self.age = 0.0
        self.legacy_save = False
        self.pack = Counter()
        self.hotbar = list(PALETTE[:8]) if creative else [None] * 8
        self.pick = 3 if creative else 0
        self.health = 10
        self.clock = 0.32
        self.generate()
        self.spawn = (SPAWN[0], SPAWN[1], height(floor(SPAWN[0]), floor(SPAWN[1])) + 1.02)
        self.position = self.spawn
        self.yaw = -6
        self.pitch = -3
        self.settlement((0, -1))
        for x, y in ((-5, -13), (-6, -13), (4, -19), (4, -20), (-3, -7)):
            self.blocks[x, y, height(x, y) + 1] = "berries"

    def load_chunk(self, key):
        if key in self.loaded:
            return
        self.loaded.add(key)
        cx, cy = key
        random = Random((cx * 7305621) ^ (cy * 9123841) ^ SEED)
        trees = []
        for x in range(cx * CHUNK, (cx + 1) * CHUNK):
            for y in range(cy * CHUNK, (cy + 1) * CHUNK):
                if not in_legacy(x, y):
                    top = height(x, y)
                    turf = "meadow" if sin(x * 0.021 + y * 0.037) > -0.2 else "moor"
                    for z in range(FLOOR, max(SEA, top) + 1):
                        if z == FLOOR:
                            block = "bedrock"
                        elif z > top:
                            block = "water"
                        elif z == top:
                            block = "sand" if top <= 1 else turf
                        elif z >= top - 2:
                            block = "sand" if top <= 1 else "loam"
                        elif self.cave_at(x, y, z, top):
                            continue
                        else:
                            block = "seam" if random.random() < 0.04 else "slate"
                        self.blocks[x, y, z] = block
                    if top > 2 and 3 <= x % CHUNK <= 12 and 3 <= y % CHUNK <= 12:
                        chance = random.random()
                        if chance < 0.019:
                            trees.append((x, y, top, random.randint(4, 7)))
                        elif chance < 0.054:
                            self.blocks[x, y, top + 1] = "berries"
        for tree in trees:
            self.tree(*tree)
        self.settlement(key)
        if key not in self.settlers and not in_legacy(cx * CHUNK + 8, cy * CHUNK + 8):
            self.ruin(key, random)
        for pos, block in self.chunk_edits.get(key, {}).items():
            self.apply_block(pos, block)
        for x in range(cx * CHUNK, (cx + 1) * CHUNK):
            for y in range(cy * CHUNK, (cy + 1) * CHUNK):
                top = height(x, y)
                for z in range(top + 1, SEA + 1):
                    pos = (x, y, z)
                    if self.blocks.get(pos) == "water":
                        self.wake_source(pos)
        for pos, block in self.chunk_edits.get(key, {}).items():
            if block in {None, "water"}:
                self.wake_water(pos)
        for index in range(CHUNK):
            for x, y in ((cx * CHUNK, cy * CHUNK + index),
                         ((cx + 1) * CHUNK - 1, cy * CHUNK + index),
                         (cx * CHUNK + index, cy * CHUNK),
                         (cx * CHUNK + index, (cy + 1) * CHUNK - 1)):
                for z in range(FLOOR + 1, SEA + 3):
                    pos = (x, y, z)
                    if any(self.water_level(offset(pos, d)) for d in DIRECTIONS[:4]):
                        self.wake_water(pos)
        for dx, dy, _ in DIRECTIONS[:4]:
            other = cx + dx, cy + dy
            sources = (pos for pos, block in self.chunk_edits.get(other, {}).items() if block == "water")
            for positions in (self.chunk_flow.get(other, ()), sources):
                for x, y, z in positions:
                    neighbor = x - dx, y - dy, z
                    if chunk_at(*neighbor[:2]) == key:
                        self.queue_water(neighbor)

    @staticmethod
    def cave_at(x, y, z, top):
        wave = sin(x * 0.14 + z * 0.29) + cos(y * 0.15 - z * 0.24)
        ridge = sin((x + y) * 0.085 + z * 0.63)
        return z > FLOOR + 1 and (wave + ridge > 2.13 or (top > 5 and wave + ridge < -2.18))

    def unload_chunk(self, key):
        self.loaded.discard(key)
        self.settlers.pop(key, None)
        for pos in self.chunk_flow.pop(key, set()):
            self.flow.pop(pos, None)
            for direction in DIRECTIONS[:4]:
                adjacent = offset(pos, direction)
                if chunk_at(*adjacent[:2]) != key:
                    self.queue_water(adjacent)
        cx, cy = key
        if any(in_legacy(x, y) for x in (cx * CHUNK, (cx + 1) * CHUNK - 1)
               for y in (cy * CHUNK, (cy + 1) * CHUNK - 1)):
            # Keep the original valley available while streaming neighboring regions.
            return
        for x in range(cx * CHUNK, (cx + 1) * CHUNK):
            for y in range(cy * CHUNK, (cy + 1) * CHUNK):
                for z in range(FLOOR, CEILING):
                    self.blocks.pop((x, y, z), None)
        self.beacons.difference_update(pos for pos in self.chunk_edits.get(key, {}))

    def settlement(self, key):
        cx, cy = key
        first = key == (0, -1)
        zone = (cx // 6, cy // 6)
        random = Random((zone[0] * 413911) ^ (zone[1] * 786127) ^ SEED)
        chosen = (zone[0] * 6 + random.randrange(6), zone[1] * 6 + random.randrange(6))
        if not first and (key != chosen or in_legacy(cx * CHUNK + 8, cy * CHUNK + 8)):
            return
        x, y = (9, -10) if first else (cx * CHUNK + 8, cy * CHUNK + 8)
        h = max(2, height(x, y))
        for a in range(x - 3, x + 4):
            for b in range(y - 3, y + 4):
                for z in range(h - 3, h + 8):
                    if z < h:
                        self.blocks[a, b, z] = "pavers"
                    else:
                        self.blocks.pop((a, b, z), None)
                self.blocks[a, b, h] = "boards"
                wall = a in {x - 3, x + 3} or b in {y - 3, y + 3}
                if wall and (a, b) != (x, y - 3):
                    for z in range(h + 1, h + 4):
                        part = "fir" if a in {x - 3, x + 3} and b in {y - 3, y + 3} else "boards"
                        if z == h + 2 and (a == x or b == y):
                            part = "glass"
                        self.blocks[a, b, z] = part
                roof = h + 4 + (3 - abs(a - x)) // 2
                self.blocks[a, b, roof] = "pavers"
        for b in range(y - 6, y - 3):
            for a in range(x - 1, x + 2):
                self.blocks[a, b, h] = "pavers"
                for z in range(h + 1, h + 4):
                    self.blocks.pop((a, b, z), None)
        self.blocks[x + 2, y + 2, h + 1] = "beacon"
        self.beacons.add((x + 2, y + 2, h + 1))
        self.settlers[key] = (x + 0.5, y + 0.5, h + 1)

    def ruin(self, key, random):
        cx, cy = key
        x, y = cx * CHUNK + 8, cy * CHUNK + 8
        z = height(x, y)
        if z < 3 or random.random() > 0.047:
            return
        for a in range(x - 2, x + 3):
            for b in range(y - 2, y + 3):
                ground = height(a, b)
                for c in range(min(z, ground), z + 1):
                    self.blocks[a, b, c] = "pavers"
                for c in range(z + 1, max(z + 4, ground + 9)):
                    self.blocks.pop((a, b, c), None)
        for a, b in ((x - 2, y - 2), (x - 2, y + 2), (x + 2, y - 2), (x + 2, y + 2)):
            for c in range(z + 1, z + random.randint(3, 6)):
                self.blocks[a, b, c] = "pavers"
        self.blocks[x, y, z] = "seam"

    def queue_water(self, pos):
        x, y, z = pos
        if FLOOR < z < CEILING and chunk_at(x, y) in self.loaded and pos not in self.water_pending:
            self.water_pending.add(pos)
            self.water_queue.append(pos)

    def wake_water(self, pos):
        self.queue_water(pos)
        for direction in DIRECTIONS:
            self.queue_water(offset(pos, direction))

    def wake_source(self, pos):
        for direction in DIRECTIONS[:4] + DIRECTIONS[-1:]:
            neighbor = offset(pos, direction)
            if self.blocks.get(neighbor) is None:
                self.queue_water(neighbor)

    def water_level(self, pos):
        return WATER_MAX if self.blocks.get(pos) == "water" else self.flow.get(pos, 0)

    def water_tick(self, budget=450):
        changed = set()
        for _ in range(min(budget, len(self.water_queue))):
            pos = self.water_queue.popleft()
            self.water_pending.discard(pos)
            key = chunk_at(*pos[:2])
            if key not in self.loaded:
                continue
            old = self.flow.get(pos, 0)
            level = 0
            if self.blocks.get(pos) is None:
                level = self.water_level(offset(pos, (0, 0, 1)))
                for direction in DIRECTIONS[:4]:
                    neighbor = offset(pos, direction)
                    feed = self.water_level(neighbor)
                    below = offset(neighbor, (0, 0, -1))
                    if feed and (self.blocks.get(neighbor) == "water" or self.solid(below)):
                        level = max(level, feed - 1)
            if level == old:
                continue
            if level:
                self.flow[pos] = level
                self.chunk_flow[key].add(pos)
            else:
                self.flow.pop(pos, None)
                self.chunk_flow[key].discard(pos)
            changed.add(pos)
            self.wake_water(pos)
        return changed

    def visible_block(self, pos):
        return self.blocks.get(pos) or ("water" if pos in self.flow else None)

    def generate(self):
        random = Random(SEED)
        for x in range(-EDGE, EDGE):
            for y in range(-EDGE, EDGE):
                top = height(x, y)
                turf = "moor" if x > 14 + 8 * sin(y * 0.14) else "meadow"
                for z in range(FLOOR, max(SEA, top) + 1):
                    if z == FLOOR:
                        block = "bedrock"
                    elif z > top:
                        block = "water"
                    elif z == top:
                        block = "sand" if top <= SEA + 1 else turf
                    elif z >= top - 2:
                        block = "sand" if top <= SEA + 1 else "loam"
                    else:
                        block = "seam" if random.random() < (0.055 if z < 3 else 0.014) else "slate"
                    self.blocks[x, y, z] = block

        # The main tunnel opens into the valley and descends under the ridge.
        for step in range(82):
            y = 5 + step * 0.51
            x = 6 + 9 * sin(step * 0.050) + step * 0.27
            z = 7 - step * 0.20 + 1.7 * sin(step * 0.13)
            self.carve(x, y, z, 2.4 + 0.8 * sin(step * 0.27))
            if step > 29:
                self.carve(x - (step - 29) * 0.49, y - (step - 29) * 0.38,
                           z - 1.3, 2.25)

        for x in range(-EDGE + 3, EDGE - 3):
            for y in range(-EDGE + 3, EDGE - 3):
                top = height(x, y)
                if (random.random() < 0.011 and (x * x + (y + 16) ** 2) > 100
                        and self.blocks.get((x, y, top)) in {"meadow", "moor"}):
                    self.tree(x, y, top, random.randint(4, 7))
        self.tree(-4, -10, height(-4, -10), 6)
        self.tree(8, -4, height(8, -4), 7)
        self.tree(-10, -2, height(-10, -2), 5)

    def carve(self, x, y, z, radius):
        for a in range(floor(x - radius), floor(x + radius) + 1):
            for b in range(floor(y - radius), floor(y + radius) + 1):
                for c in range(max(FLOOR + 1, floor(z - radius)), floor(z + radius) + 1):
                    if (a - x) ** 2 + (b - y) ** 2 + ((c - z) * 1.18) ** 2 <= radius ** 2:
                        if self.blocks.get((a, b, c)) != "water":
                            self.blocks.pop((a, b, c), None)

    def tree(self, x, y, ground, length):
        for offset in range(1, length + 1):
            self.blocks[x, y, ground + offset] = "fir"
        for offset in range(3, length + 3):
            spread = min(3, length + 2 - offset)
            for dx in range(-spread, spread + 1):
                for dy in range(-spread, spread + 1):
                    if abs(dx) + abs(dy) <= spread:
                        self.blocks.setdefault((x + dx, y + dy, ground + offset), "needles")

    def apply_block(self, pos, block):
        if block is None:
            self.blocks.pop(pos, None)
        else:
            self.blocks[pos] = block
        if block == "beacon":
            self.beacons.add(pos)
        else:
            self.beacons.discard(pos)

    def set_block(self, pos, block):
        x, y, z = pos
        if not FLOOR < z < CEILING:
            return False
        key = chunk_at(x, y)
        if key in self.loaded or in_legacy(x, y):
            self.apply_block(pos, block)
        self.edits[pos] = block
        self.chunk_edits[key][pos] = block
        if block != "shoots":
            self.crops.pop(pos, None)
        self.wake_water(pos)
        self.wake_water((x, y, z + 1))
        return True

    def solid(self, pos):
        x, y, z = pos
        if z <= FLOOR or (not in_legacy(x, y) and chunk_at(x, y) not in self.loaded):
            return True
        return self.blocks.get(pos) not in {None, "water", "shoots", "grain", "berries"}

    def ray(self, origin, direction, reach=6.0, include_water=False):
        cell = [floor(value) for value in origin]
        sign = [1 if value > 0 else -1 for value in direction]
        delta = [abs(1 / value) if value else inf for value in direction]
        crossings = [
            abs(cell[i] + (sign[i] > 0) - origin[i]) * delta[i]
            if direction[i] else inf for i in range(3)
        ]
        previous = None
        while True:
            pos = tuple(cell)
            block = self.blocks.get(pos)
            if block is not None and (block != "water" or include_water):
                return pos, previous
            axis = min(range(3), key=crossings.__getitem__)
            if crossings[axis] > reach:
                return None, None
            previous = pos
            cell[axis] += sign[axis]
            crossings[axis] += delta[axis]

    def mine_time(self, block):
        if block == "bedrock":
            return inf
        if self.creative:
            return 0.10
        if block == "seam":
            return (inf, inf, 1.00, 0.32)[self.pick]
        if block in {"slate", "pavers", "glass"}:
            return (inf, 0.92, 0.47, 0.20)[self.pick]
        return {"fir": 0.61, "boards": 0.44, "needles": 0.19}.get(block, 0.29)

    def collect(self, item, count=1):
        self.pack[item] += count
        if item in QUICK_ITEMS and item not in self.hotbar and None in self.hotbar:
            self.hotbar[self.hotbar.index(None)] = item

    def mine(self, pos):
        block = self.blocks.get(pos)
        if block in {None, "water"} or self.mine_time(block) == inf:
            return False
        if not self.set_block(pos, None):
            return False
        if not self.creative:
            drops = {
                "seam": (("amber", 2),), "meadow": (("loam", 1),), "moor": (("loam", 1),),
                "berries": (("berry", 2), ("seeds", 1)), "shoots": (("seeds", 1),),
                "grain": (("seeds", 2), ("grain", 2)), "tilled": (("loam", 1),),
            }
            for item, quantity in drops.get(block, ((block, 1),)):
                self.collect(item, quantity)
        x, y, z = pos
        above = (x, y, z + 1)
        if self.blocks.get(above) in {"shoots", "grain"}:
            self.mine(above)
        return True

    def place(self, pos, block):
        if block not in (*PALETTE, "spring") or not (self.creative or self.pack[block] > 0):
            return False
        if not in_legacy(*pos[:2]) and chunk_at(*pos[:2]) not in self.loaded:
            return False
        placed = "water" if block == "spring" else block
        if self.blocks.get(pos) not in {None, "water"} or not self.set_block(pos, placed):
            return False
        if not self.creative:
            self.pack[block] -= 1
        return True

    def craft(self, index):
        item, count, inputs = RECIPES[index]
        level = int(item[-1]) if item.startswith("pick") else 0
        if (self.creative or (level and self.pick >= level)
                or any(self.pack[key] < quantity for key, quantity in inputs.items())):
            return False
        self.pack.subtract(inputs)
        if level:
            self.pick = level
        else:
            self.collect(item, count)
        return True

    def trade(self, index):
        item, count, inputs = TRADES[index]
        if any(self.pack[key] < quantity for key, quantity in inputs.items()):
            return False
        self.pack.subtract(inputs)
        self.collect(item, count)
        return True

    def till(self, pos):
        x, y, z = pos
        if (self.blocks.get(pos) not in {"meadow", "moor", "loam"}
                or self.visible_block((x, y, z + 1)) is not None):
            return False
        return self.set_block(pos, "tilled")

    def plant(self, pos):
        x, y, z = pos
        above = (x, y, z + 1)
        if (self.blocks.get(pos) != "tilled" or self.visible_block(above) is not None
                or not (self.creative or self.pack["seeds"] > 0)):
            return None
        self.set_block(above, "shoots")
        self.crops[above] = self.age + CROP_TIME
        if not self.creative:
            self.pack["seeds"] -= 1
        return above

    def grow(self):
        ripe = [pos for pos, harvest in self.crops.items() if harvest <= self.age]
        for pos in ripe:
            self.set_block(pos, "grain")
        return ripe

    def eat(self, item):
        if not self.pack[item] or self.health >= 10 or item not in FOOD:
            return False
        self.pack[item] -= 1
        self.health = min(10, self.health + FOOD[item])
        return True

    def save(self, location: Path):
        location.parent.mkdir(parents=True, exist_ok=True)
        temporary = location.with_suffix(".tmp")
        state = {
            "version": 2, "edits": [[*pos, block] for pos, block in self.edits.items()],
            "pack": dict(+self.pack), "hotbar": self.hotbar, "pick": self.pick,
            "position": self.position, "yaw": self.yaw, "pitch": self.pitch,
            "health": self.health, "clock": self.clock,
            "age": self.age, "crops": [[*pos, time] for pos, time in self.crops.items()],
        }
        temporary.write_text(json.dumps(state, separators=(",", ":")), encoding="utf-8")
        if self.legacy_save:
            backup = location.with_suffix(".v1.json")
            if not backup.exists():
                copyfile(location, backup)
        temporary.replace(location)
        self.legacy_save = False

    def load(self, location: Path):
        if not location.is_file():
            return
        state = json.loads(location.read_text(encoding="utf-8"))
        if state.get("version") not in {1, 2}:
            raise ValueError("This world uses an unsupported save version.")
        self.legacy_save = state["version"] == 1
        for x, y, z, block in state["edits"]:
            if block is None or block in BLOCKS:
                self.set_block((x, y, z), block)
        self.pack.update(state["pack"])
        self.hotbar = state["hotbar"]
        self.pick = state["pick"]
        self.position = tuple(state["position"])
        self.yaw = state["yaw"]
        self.pitch = state["pitch"]
        self.health = state["health"]
        self.clock = state["clock"]
        self.age = state.get("age", 0.0)
        self.crops.update({(x, y, z): time for x, y, z, time in state.get("crops", [])})
