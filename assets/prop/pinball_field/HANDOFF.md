# The lobby pinball's playfield: handoff

The art for prime-game's new pinball table (art #412; the layout is prime-game#1741's blueprint, built in
`levels/pinball/pinball_table.tscn`, #1753 and #1760). It dresses that scene inside the approved cabinet, which stays
as it is (`assets/prop/pinball/export/pinball.glb`). The game import is prime-game#1762.

## Files

| File | What |
|---|---|
| `export/pinball_table.glb` | The whole table in the scene's frame: one mesh per body (68) and per insert (20), named as in the scene, plus the drawn-only `Playfield`, and the empties `BallStart` and `Drain`. It replaces `assets/environment/pinball/pinball_table.glb` in the game |
| `source/pinball_field.blend` | The Blender build: the meshes, their materials and UVs. Its six textures are not inside: they are embedded in the GLB, and the `.blend` looks for them beside itself (`field_*.jpg`, `board_*.jpg`, kept in `<raw>/412-pinball-field/<tag>/`) |
| `report.json` | Triangles per node, the package check in the game's own `PinballTableView`, glTF-Validator |

Two materials with textures: `field` (every part: emission 3072 x 3072, base colour and occlusion-roughness-metallic
1536 x 1536) and `board` (the floor, 2048 x 3696). The parts carry most of their look in the emission, so it is the sharp one.

## In the game

- **Swap:** put the GLB at `PinballTableView.ART`. The view takes it as it is: no code change is needed. The old
  `pinball_table.glb` and its three textures can go; the cabinet's own files stay.
- **Names:** the view keeps its greybox if the art has any mesh that is no body or insert of the scene. A layout change
  therefore needs a rebuild here first: `pinball_field_run.py` compares its numbers with the scene of the game's `origin/main`, as
  last fetched in `C:\prime-game`, and stops on a difference.
- **Flippers:** each mesh's origin is the scene's pivot, drawn at rest. The view turns it 55 degrees.
- **Drops:** the view hides a fallen target's mesh; `Playfield` holds the slot that shows then.
- **Inserts:** each insert's mesh is the heart of its lens only, dark when off. The deep-coloured glass rim round it and the
  steel bezel belong to `Playfield`, so a lit insert is a bright heart in a coloured rim. The bezel is a little larger than the
  greybox's disc; the heart that lights has about half the disc's radius, so its glow covers a fifth to a third of the area.
- **The held flipper's glow:** the view adds `FLIPPER_COLOUR` (red, 0.95, 0.25, 0.3) over a held flipper. That is the
  greybox's look; over this art a teal or a dim white fits better. It is the game's choice (#1762).
- **A lit insert's colour:** the view adds one even colour over the heart, and the lobby's tone turns it pale and flat. A
  deeper one (for the teal about linear 0, 0.34, 0.51) should leave the heart's own shading visible. That is untested and the
  game's choice (#1760, #1762).
- **Import:** mipmaps on, VRAM compression for all six textures.
- **No shadows from the field:** set `cast_shadow` off on all 89 meshes. Their contact shade is baked, and at the seat the lights'
  shadows changed no pixel of the art hall's frame, nor of the game's (8504d601e; only the dock's blinking lights differed). It takes 90
  shadow draw calls off a frame. One line in `PinballTableView._dress()` does it, or the GLB's import settings, a
  `"PATH:<node>": {"mesh_instance/cast_shadow": 0}` per mesh under `_subresources`' `nodes`; the second was tried in a copy of
  the game and held through `_dress()`. Leave the ball's own shadow on.
- **The launch lane's wall is drawn low:** `ShooterWall`'s mesh is 1.9 cm high (its end posts 2.1) over a body of 4 cm, so the ball
  behind it shows from the seat. The lower wall is the engineer's choice (V1, 2026-12-23,
  art #412, issuecomment-7988527001). Its bars are also slimmer than the other rails', 1.16 cm across against 1.9. That is our
  technical choice, not the engineer's: at that height the bars stand beside the ball, where a drawing may reach at most 0.2 cm
  out of its collision. The body, the contract and the ball's motion are unchanged: a ball that
  seems to clear the wall still bounces off it.
- **No glass:** the old table drew a `Glass` pane. It cost a third of the field's GPU time and could not be told from none at the
  seat (3.6 % of the pixels, by at most 11 of 255), so this one has none. The view does not need it.
- **The ball** is the game's own (`BALL_COLOUR`, matt near-white) and stands out well over this floor; the package has none. Do
  not turn it into a mirror: it then shows the dark hall and gets lost over the city lights.

## What the seat sees

The cabinet's top rails overhang the field by 6 cm on both sides and hide its outer strips from the player's seat. The engineer's
answer (V1, 2026-12-23, art #412) has two halves: the launch lane's wall drawn 3 cm lower, which is in this package, and the
cabinet's rails 3.5 cm narrower on the inside, which is art #454. Counted in pixels through the game's own seated camera (game
8504d601e, this field), a place counts as seen when at least half of the ball shows:

| | a ball at `BallStart` | a ball in the left orbit (x -32.5, z -5 cm) | places seen, of 121 |
|---|---|---|---|
| this field in today's cabinet | 10 % of it | 30 % of it | 84 |
| this field and the narrower rails of art #454 (a trial in the frame, not built) | 100 % | 100 % | 118 |

The three places left are the ball right under the spinner's plate and twice in the drain, half under an apron. **Until art #454
is in, the ball at its start and along the launch lane still shows only a tenth of itself.**

The floor's lights are about as bright as the concept sheet's, and the ball still leads. In the game's lobby light (the seat's
camera) the ball's median brightness is 167 of 255. Round it, over Italy, 98 % of the floor lies below 158 and 1.0 % of it is
brighter than the ball; over the sea 0.4 %.

## Known differences from the approved sheet

The engineer saw the build before this one (`g6`) beside the sheet and accepts it if its official likeness score is 7 of 10
(art #412, 2026-12-23, issuecomment-7988273983). This build changes the lane wall, what joins it (below) and the thin light
at the arcs' feet, which no longer breaks into dots. What still differs from the sheet:

- **The launch lane's wall is lower** than the sheet's, the engineer's choice, **and its bars are slimmer**, our technical choice
  ("In the game"). Because it is lower, the shooter gate's inner post now stands on the wall's end by itself, and the right inlane
  rail ends in a closed cut over the wall.
- **The metal is more matte.** The rails, aprons and caps have a softer, more even sheen than the sheet's polished steel.
- **The cyan lights are paler**, on the inserts and in the thin strips. The deeper lens colour above is the untested way to
  bring the inserts nearer in the game (#1762).
- **The target bank from above** is a plain steel block with a lit slot; the sheet has a black step round the slot. The sheet's two
  views disagree there, and the build follows the seat's.
- **The plunger's block is narrower**, 3.5 cm against about 4.2 cm, so that the lane's rail does not hide its bevel; the black
  button on its front is faint.
- **The floor's picture** follows the sheet's straight-down view. The sheet's seat view draws Britain and the river of stars a
  little differently.

## Cost

What a part adds to the frame from the seat in the art repo's lobby hall, 1920 x 1080, MSAA 4x, Radeon 860M
(`pinball_field_run.py cost`; the fastest tenth of 200 frames, the states in turns):

| | GPU ms | CPU ms | draw calls | shadow draw calls |
|---|---|---|---|---|
| the field, casting no shadow | 1.2 | 0.2 | 110 | 0 |
| the cabinet | 0.9 | 0.1 | 10 | 7 |

- Measured on this build; the same state timed again differed by 0.1 ms GPU. Other programs used the card in earlier runs, which
  gave 1 to 2.7 ms, so measure it again in the game.
- The 110 calls are the contract's: one mesh per body and insert (88), the floor and its fixed parts (2), and the glow the
  shots lay over all 20 inserts, which the game lays only over the lit ones. Drawn as one mesh the field would take 2 calls and
  about 0.25 ms less CPU. That needs the view to accept walls without a mesh of their own.
- The field is 41,795 triangles.

## Provenance

`manifest.toml`: the shape and the parts' textures are our own work, built from code in headless Blender
(`tools/blender/pinball_field_run.py`) from its numbers (`tools/blender/pinball_field_dims.toml`).

**The floor's picture is AI-generated:** the Earth, clouds, city lights and stars are one OpenAI image
(`gpt-image-2.5-sunburst`, `batches/2026-12-23-pinball-floor-plate.toml`), the approved concept sheet's own floor with the table's
parts taken away, as the engineer chose on 2026-12-23 (art #412). So the asset is `ai_generated = true`,
`owned-paid-output` under OpenAI's Services Agreement (section 4.1); no attribution is required; public repo ok. Its coasts are
close to the real ones but not a map.

No NASA data is left in this package, so it needs no NASA credit. The cabinet's own art (`assets/prop/pinball/`) still has it: keep
that credit in the game.
