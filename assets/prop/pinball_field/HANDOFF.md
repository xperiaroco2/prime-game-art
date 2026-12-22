# The lobby pinball's playfield: handoff

The art for prime-game's new pinball table (art #412; the layout is prime-game#1741's blueprint, built in
`levels/pinball/pinball_table.tscn`, #1753 and #1760). It dresses that scene inside the approved cabinet, which stays
as it is (`assets/prop/pinball/export/pinball.glb`). The game import is prime-game#1762.

## Files

| File | What |
|---|---|
| `export/pinball_table.glb` | The whole table in the scene's frame: one mesh per body (68) and per insert (20), named as in the scene, plus the drawn-only `Playfield` and `Glass`, and the empties `BallStart` and `Drain`. It replaces `assets/environment/pinball/pinball_table.glb` in the game |
| `source/pinball_field.blend` | The Blender build with its textures |
| `report.json` | Triangles per node, the package check in the game's own `PinballTableView`, glTF-Validator |

Two materials with textures: `field` (every part: base colour, occlusion-roughness-metallic, emission, 2048 x 2048) and
`board` (the floor, 2048 x 3696), and the clear `field_glass`.

## In the game

- **Swap:** put the GLB at `PinballTableView.ART`. The view takes it as it is: no code change is needed. The old
  `pinball_table.glb` and its three textures can go; the cabinet's own files stay.
- **Names:** the view keeps its greybox if the art has any mesh that is no body or insert of the scene. A layout change
  therefore needs a rebuild here first: `pinball_field_run.py` compares its numbers with the scene and stops on a
  difference.
- **Flippers:** each mesh's origin is the scene's pivot, drawn at rest. The view turns it 55 degrees.
- **Drops:** the view hides a fallen target's mesh; `Playfield` holds the slot that shows then.
- **Inserts:** each lens is its own mesh, a dark glass with a faint heart when off. Its steel bezel belongs to
  `Playfield`, so only the lens glows. The lenses are a little larger than the greybox's discs.
- **The held flipper's glow:** the view adds `FLIPPER_COLOUR` (red, 0.95, 0.25, 0.3) over a held flipper. That is the
  greybox's look; over this art a teal or a dim white fits better. It is the game's choice (#1762).
- **A lit insert's glow:** the added colours stay under the lobby's glow threshold (1.2) by themselves. The lens's
  heart tips the middle over it.
- **Import:** mipmaps on, VRAM compression for all six textures.

## What the seat sees

The cabinet's top rails cover the field's outer 3.5 cm on both sides from the player's seat. Seen through the game's own
seated camera (game 8504d601e, its greybox field), a ball waiting at `BallStart` shows about a sixth of itself, between
`ShooterWall` and the cabinet's right rail; a ball in the left orbit shows less than half. It is the cabinet's shape and
the camera, not the field's art.

## Cost

The frame from the seat in the lobby hall, 1920 x 1080, MSAA 4x, on a Radeon 860M (`field_shots.gd`, median of 120
frames): with the field 1.6 to 1.9 ms more than without it; the cabinet 0.7 to 0.8 ms. The field is about 40,100 triangles in
90 meshes: one per body and insert, since the game moves, hides and lights them apart. That makes it 112 of the frame's 153 draw calls.

## Provenance

`manifest.toml`: built from code in headless Blender (`tools/blender/pinball_field_run.py`) from its numbers
(`tools/blender/pinball_field_dims.toml`). The concepts are our own OpenAI generations, used only as references; no part
of the model or its textures was generated. The floor's Earth is cut from NASA's Black Marble and cloud maps (credit
"Earth imagery: NASA", `sources/nasa_earth_lobby.toml`). Own work; public repo ok.
