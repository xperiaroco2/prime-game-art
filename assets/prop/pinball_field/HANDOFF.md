# The lobby pinball's playfield: handoff

The art for prime-game's new pinball table (art #412; the layout is prime-game#1741's blueprint, built in
`levels/pinball/pinball_table.tscn`, #1753 and #1760). It dresses that scene inside the approved cabinet, which stays
as it is (`assets/prop/pinball/export/pinball.glb`). The game import is prime-game#1762.

## Files

| File | What |
|---|---|
| `export/pinball_table.glb` | The whole table in the scene's frame: one mesh per body (68) and per insert (20), named as in the scene, plus the drawn-only `Playfield`, and the empties `BallStart` and `Drain`. It replaces `assets/environment/pinball/pinball_table.glb` in the game |
| `source/pinball_field.blend` | The Blender build with its textures |
| `report.json` | Triangles per node, the package check in the game's own `PinballTableView`, glTF-Validator |

Two materials with textures: `field` (every part: base colour, occlusion-roughness-metallic, emission, 2048 x 2048) and
`board` (the floor, 2048 x 3696).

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
- **No shadows from the field:** set `cast_shadow` off on all 89 meshes. Their contact shade is baked, and at the seat the lights'
  shadows changed no pixel of the art hall's frame, nor of the game's (8504d601e; only the dock's blinking lights differed). It takes 90
  shadow draw calls off a frame. One line in `PinballTableView._dress()` does it, or the GLB's import settings, a
  `"PATH:<node>": {"mesh_instance/cast_shadow": 0}` per mesh under `_subresources`' `nodes`; the second was tried in a copy of
  the game and held through `_dress()`. Leave the ball's own shadow on.
- **No glass:** the old table drew a `Glass` pane. It cost a third of the field's GPU time and could not be told from none at the
  seat (3.6 % of the pixels, by at most 11 of 255), so this one has none. The view does not need it.
- **The ball** is the game's own (`BALL_COLOUR`, matt near-white) and stands out well over this floor; the package has none. Do
  not turn it into a mirror: it then shows the dark hall and gets lost over the city lights.

## What the seat sees

The cabinet's top rails overhang the field by 6 cm on both sides and hide its outer strips from the player's seat. Counted
in pixels through the game's own seated camera (game 8504d601e, this field): a ball at `BallStart` shows 2 % of itself,
between `ShooterWall` and the cabinet's right rail; a ball in the left orbit (x -32.5 cm) 30 %. It is the cabinet's shape and
the camera, not the field's art. The way out is still to be picked (art #412); this package assumes today's cabinet and camera.

The floor's city lights and clouds are held a step below the concept sheet's, so that the ball leads.

## Cost

What a part adds to the frame from the seat in the art repo's lobby hall, 1920 x 1080, MSAA 4x, Radeon 860M
(`pinball_field_run.py cost`; the fastest tenth of 200 frames, the states in turns):

| | GPU ms | CPU ms | draw calls | shadow draw calls |
|---|---|---|---|---|
| the field with its glass and shadows (before) | 2.6 | 0.49 | 112 | 91 |
| the field as delivered, casting no shadow | 1.6 | 0.35 | 110 | 0 |
| the cabinet | 1.1 | 0.07 to 0.13 | 10 | 7 |

- Another program was using the card, so read these against each other, not as the game's frame time. "Before" was
  measured twice (2.5 and 2.6), "after" once in a run whose control agreed to 0.03 ms; two later runs were too noisy to count.
- The 110 calls are the contract's: one mesh per body and insert (88), the floor and its fixed parts (2), and the glow the
  shots lay over all 20 inserts, which the game lays only over the lit ones. Drawn as one mesh the field would take 2 calls and
  0.35 to 0.5 ms less CPU, the GPU the same. That needs the view to accept walls without a mesh of their own.
- The field is about 40,100 triangles.

## Provenance

`manifest.toml`: built from code in headless Blender (`tools/blender/pinball_field_run.py`) from its numbers
(`tools/blender/pinball_field_dims.toml`). The concepts are our own OpenAI generations, used only as references; no part
of the model or its textures was generated. The floor's Earth is cut from NASA's Black Marble and cloud maps (credit
"Earth imagery: NASA", `sources/nasa_earth_lobby.toml`). Own work; public repo ok.
