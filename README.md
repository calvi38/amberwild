# Amberwild 2

Amberwild is a first-person, single-player voxel sandbox for Windows 64-bit. Run `python amberwild.py` after installing the dependencies below, then choose Adventure or Creative. The game generates new terrain as you travel and saves your edits in both modes.

- **Adventure** starts with an empty backpack. Mine two Silverfir Logs and press **E**. Craft boards twice, then pegs, then a Board Pick. Use the pick to mine slate and upgrade to a Slate Pick for amber seams. Craft Timber and Slate Blades on the second recipe page. Copperbacks drop meat, and hostile Dusk Prowlers appear after dark and underground.
- **Trading and farming.** Follow the market marker near the trailhead and right-click Mira. Trade logs for seeds or pick nearby brambles. Craft a Garden Hoe and right-click soil to till it. Select Grain Seeds and right-click tilled soil to plant. Grain ripens in about 44 seconds of unpaused play. Mine ripe grain to harvest it and craft Trail Bread. Select food and right-click to heal.
- **Flowing water.** Look at a water source and press **R** to scoop it into a Spring Jar. You can also craft Spring Jars. Right-click with one selected to release a source. Water descends into open space, spreads across solid surfaces, and drains after its source is removed.
- **Creative** gives you unlimited building blocks, tools, and seeds. Press **E** to assign an item to the current hotbar slot. Press **F** to toggle flight.
- **Exploration** generates more caves, lakes, trader outposts, and ruins as you travel. Return to old locations to find the same terrain and your saved changes.

| Control | Action |
|---|---|
| WASD and mouse | Move and look |
| Space / Shift | Jump / sprint |
| Hold left click | Mine or gather |
| Left click while aiming at a creature | Strike at close range |
| Right click | Place, use the selected item, or speak to a trader |
| R while aiming at a source | Scoop water |
| 1–8 or mouse wheel | Select a hotbar slot |
| E or I | Open or close the backpack |
| Space in water | Swim upward |
| F | Toggle creative flight |
| Space / Ctrl in flight | Rise / descend |
| Esc | Pause or resume |

Save files and the diagnostic log are under `%LOCALAPPDATA%\Amberwild Desktop`. The first time Amberwild 2 saves an original world, it retains that mode's original file as `adventure.v1.json` or `creative.v1.json`.

## Editable source

Install Python 3.11 and run `python -m pip install -r requirements.txt` in this folder. Run `python amberwild.py` to play from source or `python check_world.py` to check the world model. The texture atlas, sound effects, and individual block textures are in `assets/`.

To build a standalone Windows executable, install PyInstaller and run `python -m PyInstaller Amberwild.spec`. The executable will appear under `dist/`.
