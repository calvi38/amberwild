from pathlib import Path
from random import Random
import json
import math
import struct
import wave

from PIL import Image, ImageDraw

source = Path("outputs/Amberwild/games/amberwild")
dest = Path(__file__).resolve().parent / "assets"
dest.mkdir(exist_ok=True)
tiles = {}
for image in sorted((source / "mods/wild/textures").glob("wild_*.png")):
    tiles[image.stem.removeprefix("wild_")] = Image.open(image).convert("RGBA")
tiles["water"].putalpha(255)
bedrock = tiles["slate"].copy()
bedrock.putdata([(r // 2, g // 2, b // 2, a) for r, g, b, a in bedrock.get_flattened_data()])
tiles["bedrock"] = bedrock
tilled = tiles["loam"].copy()
draw = ImageDraw.Draw(tilled)
for x in (4, 12, 20, 28):
    draw.line((x, 0, x, 31), fill="#503a30", width=2)
    draw.line((x + 2, 0, x + 2, 31), fill="#98754e")
tiles["tilled"] = tilled

for name in ("shoots", "grain", "bramble", "seeds", "berry", "loaf", "meat",
             "spring", "sword1", "sword2", "hoe"):
    tile = Image.new("RGBA", (32, 32))
    ink = ImageDraw.Draw(tile)
    if name in {"shoots", "grain", "bramble"}:
        for x, top in [(6, 15), (11, 8), (16, 4), (21, 8), (26, 15)]:
            stem = "#ae874c" if name == "grain" else "#426947"
            ink.line((16, 31, x, top), fill=stem, width=2)
            if name == "grain":
                ink.ellipse((x - 2, top - 2, x + 2, top + 6), fill="#eabd6b", outline="#af8546")
            else:
                ink.polygon(((x - 4, top), (x + 1, top + 1), (x + 4, top + 7), (x - 1, top + 6)),
                            fill="#729959" if name == "shoots" else "#537551")
                if name == "bramble":
                    ink.ellipse((x - 2, top + 3, x + 2, top + 7), fill="#cb656d")
    elif name in {"sword1", "sword2", "hoe"}:
        ink.line((6, 27, 22, 11), fill="#4a3931", width=6)
        ink.line((6, 25, 21, 10), fill="#c08e56", width=3)
        if name == "hoe":
            ink.polygon(((15, 5), (28, 5), (28, 18), (22, 19), (22, 11), (16, 11)),
                        fill="#a4ae81", outline="#4e6558")
        else:
            pale = "#d5a763" if name == "sword1" else "#b3cdcd"
            ink.polygon(((9, 20), (24, 4), (29, 3), (28, 9), (15, 25)),
                        fill=pale, outline="#615b47")
            ink.line((8, 17, 18, 27), fill="#8e573e", width=4)
    elif name == "loaf":
        ink.rounded_rectangle((4, 8, 28, 25), radius=6, fill="#b77836", outline="#6b432a", width=2)
        for x in (11, 17, 23):
            ink.line((x, 11, x - 3, 16), fill="#f6d682", width=2)
    elif name == "meat":
        ink.line((18, 17, 27, 25), fill="#f9dfbb", width=5)
        ink.ellipse((4, 5, 23, 23), fill="#b85e4f", outline="#6e392d", width=2)
        ink.line((7, 12, 10, 9, 14, 9), fill="#e58d74", width=2)
    elif name == "spring":
        ink.rounded_rectangle((6, 8, 26, 28), radius=5, fill="#5ba5b5", outline="#36586c", width=2)
        ink.rectangle((9, 5, 23, 9), fill="#a47749")
        ink.line((10, 15, 21, 15), fill="#a8e2e3", width=2)
    else:
        color, shine = ("#a84460", "#e99595") if name == "berry" else ("#bda261", "#f1db8b")
        for x, y in ((10, 11), (20, 14), (12, 20), (21, 23)):
            ink.ellipse((x - 4, y - 4, x + 4, y + 4), fill=color)
            ink.point((x - 1, y - 1), fill=shine)
    tiles[name] = tile
atlas = Image.new("RGBA", (256, 256))
coords = {}
for i, (name, tile) in enumerate(tiles.items()):
    x, y = (i % 8) * 32, (i // 8) * 32
    atlas.paste(tile, (x, y))
    coords[name] = ((x + 0.5) / atlas.width, 1 - (y + 31.5) / atlas.height,
                    (x + 31.5) / atlas.width, 1 - (y + 0.5) / atlas.height)
    tile.save(dest / f"{name}.png")
atlas.save(dest / "atlas.png")
(dest / "atlas.json").write_text(json.dumps(coords), encoding="utf-8")
icon = Image.open(source / "menu/icon.png")
icon.save(dest / "mark.png")
icon.save(dest / "amberwild.ico")

for name, duration, frequency in [("mine", 0.18, 125), ("place", 0.11, 190), ("craft", 0.27, 440)]:
    rng = Random(name)
    rate = 22050
    frames = bytearray()
    for i in range(int(rate * duration)):
        t = i / rate
        envelope = min(1, t * 300) * (1 - t / duration) ** 2
        tone = math.sin(math.tau * frequency * (t + t * t))
        noise = rng.uniform(-1, 1)
        mixed = tone * 0.50 + (noise * 0.28 if name != "craft" else
                               math.sin(math.tau * frequency * 1.5 * t) * 0.16)
        frames.extend(struct.pack("<h", int(12000 * envelope * mixed)))
    with wave.open(str(dest / f"{name}.wav"), "wb") as file:
        file.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        file.writeframes(frames)
