"""Chunk meshing and environmental lighting."""

from math import cos, pi
import json

from panda3d.core import (
    Filename, Fog, Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat,
    GeomVertexWriter, LineSegs, SamplerState, TransparencyAttrib,
)

from world import BLOCKS, CEILING, CHUNK, FLOOR, WATER_MAX, chunk_at, height


FACES = [
    ((1, 0, 0), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)), 2, 0.77),
    ((-1, 0, 0), ((0, 1, 0), (0, 0, 0), (0, 0, 1), (0, 1, 1)), 2, 0.88),
    ((0, 1, 0), ((1, 1, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)), 2, 0.81),
    ((0, -1, 0), ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)), 2, 0.92),
    ((0, 0, 1), ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)), 1, 1.0),
    ((0, 0, -1), ((0, 1, 0), (1, 1, 0), (1, 0, 0), (0, 0, 0)), 3, 0.63),
]
TRANSPARENT = {None, "glass", "water", "berries", "shoots", "grain"}


class Mesh:
    def __init__(self, name):
        self.data = GeomVertexData(name, GeomVertexFormat.get_v3c4t2(), Geom.UH_static)
        self.vertex = GeomVertexWriter(self.data, "vertex")
        self.color = GeomVertexWriter(self.data, "color")
        self.uv = GeomVertexWriter(self.data, "texcoord")
        self.indices = GeomTriangles(Geom.UH_static)
        self.count = 0

    def quad(self, pos, corners, texture, tint, top=1.0, bottom=0.0):
        x, y, z = pos
        u0, v0, u1, v1 = texture
        for (a, b, c), uv in zip(corners, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
            self.vertex.add_data3(x + a, y + b, z + bottom + c * (top - bottom))
            self.color.add_data4(*tint, 1)
            self.uv.add_data2(*uv)
        i = self.count
        self.indices.add_vertices(i, i + 1, i + 2)
        self.indices.add_vertices(i, i + 2, i + 3)
        self.count += 4

    def attach(self, parent):
        if not self.count:
            return None
        geom = Geom(self.data)
        geom.add_primitive(self.indices)
        node = GeomNode(self.data.get_name())
        node.add_geom(geom)
        return parent.attach_new_node(node)


class Landscape:
    def __init__(self, app, assets):
        self.app = app
        self.world = None
        self.root = app.render.attach_new_node("Amberwild")
        self.terrain = self.root.attach_new_node("Terrain")
        self.glass = self.root.attach_new_node("Amberglass")
        self.glass.set_transparency(TransparencyAttrib.M_alpha)
        self.glass.set_depth_write(False)
        self.water = self.root.attach_new_node("Moving water")
        self.water.set_transparency(TransparencyAttrib.M_alpha)
        self.water.set_depth_write(False)
        self.water.set_alpha_scale(0.82)
        self.plants = self.root.attach_new_node("Plants")
        self.plants.set_transparency(TransparencyAttrib.M_binary)
        self.plants.set_two_sided(True)
        self.texture = app.loader.load_texture(Filename.from_os_specific(str(assets / "atlas.png")))
        self.texture.set_magfilter(SamplerState.FT_nearest)
        self.texture.set_minfilter(SamplerState.FT_nearest)
        for layer in (self.terrain, self.glass, self.water, self.plants):
            layer.set_texture(self.texture)
        self.uv = json.loads((assets / "atlas.json").read_text(encoding="utf-8"))
        self.chunks = {}
        self.dirty = set()
        self.fog = Fog("distance haze")
        self.fog.set_linear_range(29, 77)
        self.root.set_fog(self.fog)
        self.cursor = self.outline()

    def outline(self):
        lines = LineSegs("target")
        lines.set_color(1.0, 0.86, 0.56, 1)
        lines.set_thickness(1.7)
        for _, corners, _, _ in FACES:
            points = [tuple(1.007 if bit else -0.007 for bit in corner) for corner in corners]
            lines.move_to(*points[0])
            for point in points[1:] + points[:1]:
                lines.draw_to(*point)
        target = self.root.attach_new_node(lines.create())
        target.hide()
        return target

    def select(self, pos):
        if pos is None:
            self.cursor.hide()
        else:
            self.cursor.set_pos(*pos)
            self.cursor.show()

    def build(self, world, center=None):
        for paths in self.chunks.values():
            for path in paths:
                path.remove_node()
        self.chunks.clear()
        self.dirty.clear()
        self.world = world
        self.stream(center or chunk_at(*world.position[:2]), eager=True)

    def stream(self, center, eager=False):
        cx, cy = center
        # Keep one data-only ring around the visible chunks to mesh across seams.
        ordered = sorted(((cx + x, cy + y) for x in range(-4, 5) for y in range(-4, 5)),
                         key=lambda k: (max(abs(k[0] - cx), abs(k[1] - cy)),
                                        abs(k[0] - cx) + abs(k[1] - cy)))
        needed = [key for key in ordered if key not in self.world.loaded]
        for key in needed if eager else needed[:2]:
            self.world.load_chunk(key)

        visible = [key for key in ordered if max(abs(key[0] - cx), abs(key[1] - cy)) <= 3]
        ready = [key for key in visible if key not in self.chunks and all(
            (key[0] + x, key[1] + y) in self.world.loaded
            for x, y in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))]
        for key in ready if eager else ready[:1]:
            self.chunk(*key)
            self.dirty.discard(key)
        for key in self.chunks.keys() - set(visible):
            for node in self.chunks.pop(key):
                node.remove_node()
        extra = self.world.loaded - set(ordered)
        for key in sorted(extra) if eager else sorted(extra)[:2]:
            self.world.unload_chunk(key)
        self.dirty.intersection_update(self.chunks)
        if self.dirty and not eager:
            key = min(self.dirty, key=lambda k: abs(k[0] - cx) + abs(k[1] - cy))
            self.dirty.discard(key)
            self.chunk(*key)

    def chunk(self, cx, cy):
        key = (cx, cy)
        for path in self.chunks.pop(key, ()):
            path.remove_node()
        terrain, glass = Mesh(f"terrain {key}"), Mesh(f"glass {key}")
        plants, water = Mesh(f"plants {key}"), Mesh(f"water {key}")
        world = self.world
        base, flow = world.blocks, world.flow

        def water_height(pos):
            x, y, z = pos
            if world.water_level((x, y, z + 1)):
                return 1
            return 0.09 + 0.80 * world.water_level(pos) / WATER_MAX

        for x in range(cx * CHUNK, (cx + 1) * CHUNK):
            for y in range(cy * CHUNK, (cy + 1) * CHUNK):
                top = height(x, y)
                for z in range(FLOOR, CEILING):
                    pos = (x, y, z)
                    block = base.get(pos) or ("water" if pos in flow else None)
                    if block is None:
                        continue
                    if block in {"berries", "shoots", "grain"}:
                        uv = self.uv[BLOCKS[block][1]]
                        for a, b in (((0.08, 0.08), (0.92, 0.92)), ((0.08, 0.92), (0.92, 0.08))):
                            plants.quad(pos, ((*a, 0), (*b, 0), (*b, 1), (*a, 1)), uv,
                                        (1, 1, 1), top=0.60 if block == "shoots" else 0.94)
                        continue
                    exposed = []
                    top_surface = water_height(pos) if block == "water" else 1
                    for (dx, dy, dz), corners, index, shade in FACES:
                        adjacent = x + dx, y + dy, z + dz
                        neighbor = base.get(adjacent)
                        if neighbor not in TRANSPARENT:
                            continue
                        if neighbor is None and adjacent in flow:
                            neighbor = "water"
                        if neighbor != block:
                            exposed.append((corners, index, shade, 0))
                        elif block == "water" and dz == 0:
                            lower = water_height(adjacent)
                            if lower < top_surface:
                                exposed.append((corners, index, shade, lower))
                    if not exposed:
                        continue
                    ambient = max(0.38, 1.0 - max(0, top - z - 2) * 0.079)
                    light = max((max(0.0, 1.0 - (abs(x - a) + abs(y - b) + abs(z - c)) / 8)
                                 for a, b, c in self.world.beacons), default=0.0)
                    ambient = max(ambient, light)
                    if block == "beacon":
                        ambient = 1.0
                    mesh = glass if block == "glass" else water if block == "water" else terrain
                    for corners, index, shade, lower in exposed:
                        if z == FLOOR and index == 3:
                            continue
                        value = ambient * shade
                        tint = (min(1, value + light * 0.24), value, value * (1 - light * 0.25))
                        mesh.quad(pos, corners, self.uv[BLOCKS[block][index]], tint, top=top_surface, bottom=lower)
        paths = (terrain.attach(self.terrain), glass.attach(self.glass),
                 water.attach(self.water), plants.attach(self.plants))
        self.chunks[key] = [path for path in paths if path is not None]

    def update_at(self, pos, light_changed=False, immediate=True):
        x, y, _ = pos
        radius = 8 if light_changed else 1
        for cx in range((x - radius) // CHUNK, (x + radius) // CHUNK + 1):
            for cy in range((y - radius) // CHUNK, (y + radius) // CHUNK + 1):
                if (cx, cy) in self.chunks:
                    if immediate:
                        self.chunk(cx, cy)
                    else:
                        self.dirty.add((cx, cy))

    def daylight(self, clock):
        light = max(0.0, min(1.0, 0.60 - 0.70 * cos(clock * 2 * pi)))
        sky = (0.045 + 0.59 * light, 0.08 + 0.67 * light, 0.16 + 0.65 * light)
        self.app.set_background_color(*sky)
        self.fog.set_color(*sky)
        self.root.set_color_scale(0.46 + 0.54 * light, 0.49 + 0.51 * light,
                                  0.61 + 0.39 * light, 1)
