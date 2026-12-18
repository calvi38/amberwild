import json
from math import inf
from pathlib import Path
from tempfile import TemporaryDirectory

from world import BLOCKS, CROP_TIME, RECIPES, WATER_MAX, World, chunk_at, height


def verify():
    world = World()
    assert len(world.blocks) > 200_000
    assert all(not world.solid((0, -16, level)) for level in (3, 4))
    assert any(block == "seam" for block in world.blocks.values())
    assert any(world.blocks.get((x, y, z)) is None
               for x in range(10, 38) for y in range(18, 48)
               for z in range(-10, height(x, y) - 3))
    assert world.mine_time("slate") == inf and world.mine_time("seam") == inf
    for index, (item, quantity, inputs) in enumerate(RECIPES):
        world.pack.clear()
        assert not world.craft(index)
        for resource, count in inputs.items():
            world.collect(resource, count)
        before = world.pack[item]
        assert world.craft(index)
        if item.startswith("pick"):
            assert world.pick == int(item[-1])
            assert not world.craft(index)
        else:
            assert world.pack[item] == before + quantity
    assert world.mine_time("seam") < 1
    point = (0, -16, 6)
    world.collect("beacon")
    assert world.place(point, "beacon") and point in world.beacons
    assert not world.place(point, "beacon")
    assert not world.place((900, 900, 6), "beacon")
    assert world.ray((0.5, -15.5, 10), (0, 0, -1)) == (point, (0, -16, 7))
    assert world.mine(point) and point not in world.beacons
    assert world.place(point, "beacon")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "world.json"
        world.save(path)
        other = World()
        other.load(path)
        assert other.blocks == world.blocks and other.beacons == world.beacons
        assert other.pack == world.pack and other.pick == world.pick
        assert other.hotbar == world.hotbar and other.position == world.position
        saved = json.loads(path.read_text(encoding="utf-8"))
        saved["version"] = 1
        saved.pop("age")
        saved.pop("crops")
        path.write_text(json.dumps(saved), encoding="utf-8")
        older = World()
        older.load(path)
        assert older.blocks == world.blocks
        older.save(path)
        assert json.loads(path.with_suffix(".v1.json").read_text(encoding="utf-8")) == saved
    creative = World(creative=True)
    assert creative.place(point, "glass") and creative.mine(point)
    assert all(block in BLOCKS for block in creative.blocks.values())
    verify_expansion(world)
    print("PASS: crafting, trading, crops and food, spreading and draining water, distant chunk regeneration, and legacy saves")


def verify_expansion(world):
    x, y = 4007, -3993
    key = chunk_at(x, y)
    world.load_chunk(key)
    assert height(x, y) < 28
    generated = {pos: block for pos, block in world.blocks.items() if chunk_at(*pos[:2]) == key}
    assert generated and world.solid((x, y, height(x, y) - 1))
    world.unload_chunk(key)
    assert not any(pos in world.blocks for pos in generated)
    world.load_chunk(key)
    assert all(world.blocks[pos] == block for pos, block in generated.items())
    for a in range(x - 5, x + 6):
        for b in range(y - 5, y + 6):
            assert world.set_block((a, b, 28), "slate")
    source = (x, y, 32)
    world.collect("spring")
    assert world.place(source, "spring")
    for _ in range(100):
        world.water_tick()
    assert world.water_level((x, y, 29)) == WATER_MAX
    assert 0 < world.water_level((x + 3, y, 29)) < WATER_MAX
    assert world.set_block(source, None)
    for _ in range(120):
        world.water_tick()
    assert not world.water_level((x + 3, y, 29))
    assert not world.water_level((x, y, 29))

    assert not world.trade(0)
    world.collect("fir", 2)
    assert world.trade(0) and world.pack["seeds"] == 4 and not world.pack["fir"]
    soil = (x + 3, y, 29)
    assert world.set_block(soil, "loam") and world.till(soil)
    crop = world.plant(soil)
    assert crop and world.pack["seeds"] == 3 and not world.grow()
    with TemporaryDirectory() as directory:
        path = Path(directory) / "world.json"
        world.unload_chunk(key)
        world.save(path)
        world = World()
        world.load(path)
        world.load_chunk(key)
        assert world.blocks[crop] == "shoots" and crop in world.crops
        world.age += CROP_TIME
        assert world.grow() == [crop] and world.mine(crop)
        assert world.pack["seeds"] == 5 and world.craft(11)
        world.health = 4
        assert world.eat("loaf") and world.health == 10


if __name__ == "__main__":
    verify()
