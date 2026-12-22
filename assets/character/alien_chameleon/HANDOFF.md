# alien_chameleon: handoff to the game (art #393)

The base alien for M8 (prime-game#1095, the engineer's pick of 2026-11-23: the recovered chameleon, body A): the
chameleon man of art #196 rebuilt from the review page "Alien Bodies A: Step 1" (2026-10-28, recovered after the D:
loss, `docs/research/2026-11-18-d-loss.md`), one skinned mesh on the art contract's humanoid skeleton (59 bones: the
contract's 56 and three crest springs under `Head`) with its locomotion clips, the approved static look (art #196) as
a shader, the ragdoll data and the game's sockets. It replaces slice_m1 as the game's character.

## Version 9: the skin as dark as the concept, the eyes clear and brown (art #450)

Only `export/look/` changed; the GLB, the ragdoll, the clips, the bones and the sockets are version 8's.

**The cause of the pale eyes.** The look's mask was the GLB's metallicRoughness image, and Blender's glTF export had
written 255 into its R (skin or eye) and B (subsurface) channels. The shader read the eyes as skin: subsurface 0.85
blurred the lids' light over them (the milky film), with no wet coat, and a player's colour tinted them. The mask's R
and B are restored from the GLB's clear coat map, which kept the eyes (`tools/blender/alien_look_run.py` `head_mask`).

**The eyes, drawn.** Without the film the GLB's own faults showed close up: the painted border of the eye is ragged, the
mesh's normals in the fold round it point inward, its normal map has notches at the lids and its albedo a few stray
black texels. The GLB stays as it is, so the look draws over them. `eye_layers` measures the eyeball, the opening's
smooth edge and the iris on the mesh and writes them into the mask; the shader (`eye_paint`) draws the white, a brown
iris under the lid, the pupil and one soft glint from them, and a dark contact line along the edge. What the look
cannot fix is the mesh: from the side, very close, the contact line's outer border is still slightly wavy, because the
paint and the socket's faces it follows are. A GLB with a clean socket (its normals outward, the eye's paint ending on
the ball) would remove that and let the fold be lit instead of shaded flat.

The mask's channels now: R skin (255) or eye (0), its edge smoothed; G roughness; B on the skin a shade (lowered on the
lids and on the neck under the jaw), on the eyes the iris's field (0 to 0.8 from its edge to its centre, over 0.8 the
glint); A the nostrils (0) and the eyes' contact line.

**The skin.** The look wears its own `skin` #3e6f6d with `light_gain` 2.6 while no colour is picked, so the bands and the
light face stay; `base_skin` is still what every recolour starts from. `sss` 0.85 -> 0.2 (it milked the nostrils and the
folds), `sheen` 0.3 -> 0 (a light line round the neck). In the game's lobby (mean sRGB, the same spots in both):

| | Forehead, left | Forehead, middle | Muzzle |
|---|---|---|---|
| Before | 130, 174, 182 | 145, 187, 186 | 193, 198, 197 |
| After | 90, 134, 136 | 102, 146, 139 | 158, 172, 162 |
| The concept (its own light) | 92, 145, 143 | 92, 145, 143 | 182, 201, 190 |

**Its cost.** The lobby at 1920x1080, eight aliens at 4 m, GPU time of the frame, the two looks taking turns: 22.5 and
22.4 ms with the old look, 22.3 and 22.6 ms with the new one (two runs of 80 frames each; 15.9 and 16.6 ms with no alien). The
difference is inside the noise. The PC was shared with other sessions.

**What the game takes** (one prime-game change):
1. `look/alien_chameleon_look.json`, `look/alien_chameleon_mask.png`, `look/alien_static.gdshader` as they are.
2. The client's port, `client/player/character/alien_look/`, which does not read the new keys yet:
   - `alien_static.gd`: `set_own_skin()` and `set_colours()`'s `own_skin` / `own_gain` branch;
   - `alien_dress.gd`: the last lines of `dress()` (`if look.has("skin")`).

   Without step 2 the eyes are right and the skin stays pale.
   The look file's new `params` need no code: `dress()` sets every key it finds.
3. Check: `character_rig.gd` needs no change. A white tint calls `set_colours(_skins, {})`, which now gives the look's
   own skin; a player's colour gives exactly that colour, as before.

**A player's colour** (the ten of `BodyColours`, at 4 m in the lobby): each reads as before; the eyes are now white
and brown on every one, where they took the skin's film.

**It reaches the suit.** The look dresses every head whose material is `chameleon_static_skin`, so the suit of art #439
gets this head with no change to its GLB. Its likeness renders (`dress = "auto"`) from this merge on show the darker
head. The bare first-person hands have their own material and stay as they are.

## Version 8: the four-digit hand (art #431)

The engineer on 2026-12-04: the hand looked odd; he wants it very high quality, ideally with four digits. Made by
`tools/run.py alien-hand4` on version 7's GLB (`docs/animations.md`, "The four-digit hand on the packages"): both hands
rebuilt past a cut 70 mm up the forearm as the approved first-person hand's design, a thumb and three fingers, in the
centred layout the engineer drew on 2026-12-05 (the middle finger on the forearm's axis, the index and ring fanned out
either side, fuller fingers, the palm flaring from the wrist, the thumb low, straight and angled out: `thumb_br`), at the
body's scale (1.269: 264 mm from the wrist to the middle finger's tip), grafted onto the body with a clean seam; the
Index, Middle, Ring and Thumb joints moved onto the new fingers, the three fingers' rest frames turned along their
bones with every key carried over (each bone moves in the world as it did); the Little chain stays in the skeleton,
unweighted (the contract's `fingers_unweighted`). Every clip's fingers take a four-digit grip
(`tools/blender/anim_sets/alien_hand4_hands.toml`): the runs, sprint and strafes a fist with the thumb folded down
across the index's middle phalanx, the crouches the same fist, Idle, Walk and Talk a relaxed hand, the jumps relaxed opening flat. Part-check
(every fingertip against its neighbours and against the rest of its hand): 0 mm in every clip (version 7: up to 13.6 mm in the runs and 13.2 in the crouches).

**What the game takes:** `export/alien_chameleon.glb` (the body mesh's hands, the finger joints' rest, the finger keys),
`export/alien_chameleon.ragdoll.json` (the hands' and forearms' bodies re-measured) and the `Hand` socket, moved with the
middle finger's curl centre to `Vector3(-0.0213, 0.1443, 0.0022)` (2.3 cm from where it was) (the table below). `Talk_Upper`'s upper arms turn up to 3.0 degrees further out
(at 34 of its keys) so the larger hands stay 5 cm apart. The head, materials, images, every other bone's keys, the
clip names, lengths, loops and speeds are unchanged (every channel but the fingers' and Talk's upper arms byte for
byte). The crouch clips' finger bones change too; the rest of the
crouch is byte for byte.

## Version 7: the backpedal's feet (art #422)

The M8 visual review saw `Jog_Bwd` shuffle: the swinging sole stayed 0.6-3.7 cm over the floor, so the left foot read
as touching down three times a cycle, and the planted soles sank up to 1.2 cm under the floor; its diagonals the
same. Made by `tools/run.py alien-feet` on version 6's GLB (its capped run, `<raw>/grips-422r2/`; into
`<raw>/feet-422r2/`; `tools/blender/anim_sets/alien_feet.toml`): in `Jog_Bwd`, `Jog_Bwd_Left` and `Jog_Bwd_Right`
each foot's planted keys sit on the floor (0 to 0.31 cm) and its swing lifts by a sine arc of 5 cm at its middle (the
ankle straight up, two-bone IK, the foot's turn kept), so each foot touches down once a cycle and clears the floor by
2.0-8.2 cm in the swing (a scratch render in Godot of the first version 7 run, `<raw>/feet-422/`, whose backpedal keys
this one keeps byte for byte; art #422's handoff: at least 1.9).

**What the game takes:** only `export/alien_chameleon.glb` changed, and in it only the three backpedal clips' thigh,
shin and foot rotations; the Hips, trunk, arms, every other clip, clip names, lengths, loops and speeds unchanged.
**Body B** takes the same run on its own GLB (`alien-feet`, after measuring its backpedal with `--measure`) once its
branch carries this tool.

## Version 6: the jumps' hands (art #422)

The M8 visual review found the left index and middle fingers sunk into the left thigh at `Jump_Start` keys 4-5 (the
crouch's hands on the thighs; 2.85 cm measured on the skinned mesh). Made by `tools/run.py alien-grips` on version 4's
GLB with the three jump clips listed (`thighs_clear`): their finger bones take their Hands H1 plans in place of the A3
cap (`Jump_Start` relaxed, opening flat from 60% of the clip; `Jump_Air` flat; `Jump_Land` flat, closing to relaxed
by its middle), and `Jump_Start`'s left upper arm turns up to 3.5 degrees at keys 0-11 (1.4 at the first key) so no
finger comes within 4.5 mm of its thigh in any jump (the tool's nearest-vertex measure; 2.2 mm by the
thigh's radius; Godot's capsules find none in a leg). The chameleon's fingers sit closer than H1's: its `flat`
(18 degrees of spread, the thumb swung -30) laid the right ring finger 12.4 mm into the little one and the left thumb
into the index's root (`part-check`, every jump), so the jumps' grips are capped at 8 degrees of spread and 20 of thumb
swing (`spread_max_deg`, `thumb_swing_max_deg`; the deepest tip in a neighbour now 0.12 mm, 0.02% of tips; made in
`<raw>/grips-422r2/`, the uncapped first run in `<raw>/grips-422/`). `Talk_Upper` is version 5's.

**What the game takes:** only `export/alien_chameleon.glb` changed, and in it only the three jump clips (the game does
not play them yet: prime-game#1772); clip names, lengths and loops unchanged. **Body B** takes the same run on its own
GLB (`alien-grips` with its jumps listed) once its branch carries this tool; the jumps' caps sit in the shared
`alien_grips.toml`, so her run inherits them, and `part-check` on her result decides whether she keeps them.

## Version 5: the talking hands (art #419)

The M8 visual review found `Talk_Upper`'s fingers crooked, hooked and partly fused, the hands touching (their finger
chains 0.2 cm apart at key 36) and the upper body turned 13-18 degrees right. The recovered GLB predates Hands H1
(art #196): its clips carry the A3 finger cap, so in Talk every finger joint sat at 34 degrees (the tip as bent as the
root), the left index stayed straight all clip long and the proximal joints kept 10-12 degrees of side turn. Made by
`tools/run.py alien-grips` (`tools/blender/anim_sets/alien_grips.toml`) on version 4's GLB: Talk's finger bones take
H1's `relaxed` grip from `tools/blender/anim_sets/alien_hands.toml` (the curl growing from the index to the outer
finger, the tips nearly straight); its Hips turned back 13.3 degrees and its Spine 4.8 so the shoulders face forward,
the legs solved again (the feet within 0.02 mm, the knees bending as before within 2 degrees); its upper arms turned
outward about the vertical, up to 7.5 degrees, so the hands' finger chains stay at least 5 cm apart (about 2 cm of
skin).

**What the game takes:** only `export/alien_chameleon.glb` changed, and in it only `Talk_Upper` (the game does not play
it yet: prime-game#1772); clip names, lengths and loops unchanged. **Body B** (alien_axolotl) had the same defect:
it takes this version's `Talk_Upper` where its clips come from this package, or the same `alien-grips` run on its own
GLB (its finger bones must bend about their X, as `test_alien_grips` checks here).

## Version 4: the sprint's locked knee (art #418)

The M8 visual review found a hitch once a cycle in `Sprint_Fwd`: the left knee locked straight (176 degrees) off the
floor at keys 3-4 (the push-off) and 14-15 (the reach before landing), where the right knee bends to 145.6 at most,
then folded 75 degrees in one 24 fps key (4 -> 5) and 56 across the seam. Made by the same `tools/run.py alien-swing`
with `Sprint_Fwd` listed (`knee_max_deg = "other"`): those four keys' left knee bent to 145.6 by pulling the ankle
3.4-3.5 cm toward the hip (the foot's world rotation kept), then the swing ease (keys 3-4 and 13-14). The left knee's
largest step per key is now 31 degrees and 25 across the seam.

**What the game takes:** only `export/alien_chameleon.glb` changed, and in it only `Sprint_Fwd`'s left leg rotations
(no key with the toes down; key 15, the ankle's lowest just before the toes land, is 3.1 cm higher, as the right
leg's landing; no Hips, trunk or arm, no other clip); clip names, lengths, loops and ground speeds unchanged.

## Version 3: the swing keys (art #417)

The M8 visual review found the running strafe's leg twitch in time: just after the toe left the floor, the swing
knee, ankle or toe reversed 130-142 degrees within one 24 fps key at speed (keys 5 and 16 of `Jog_Fwd`, its diagonals
and the strafes). Made by `tools/run.py alien-swing` (`tools/blender/anim_sets/alien_swing.toml`) on version 2's GLB:
in those five clips each swing key where a knee, ankle or toe turns over 90 degrees at speed moved toward its
neighbours' halfway pose, with one neighbouring key where that keeps every velocity change near it within the clip's
own (the leg's four rotations, the least shares that lower the turns themselves to 85 degrees). At the flick key the
turn is now 85 degrees or less at any speed, and the key after toe-off took part of the move so the foot does not
brake there harder than anywhere else in the clip. Just before the foot lands (keys 8-9 and 19-20, which turned
91-107) its path moved 1.8-3.7 cm. Measured in Godot 4.7.2 at 120 Hz: no knee, ankle or toe of these clips turns over
90 degrees at a key at more than 1 m/s (before: up to 142).

**What the game takes:** only `export/alien_chameleon.glb` changed. Only those five clips' leg rotations on the eased
keys differ from version 2: no key where a foot is down (contacts, planted feet and their speeds as before, within
float rounding), no Hips, trunk or arm, no other clip; clip names, lengths, loops and ground speeds unchanged.
Version 2's line below that the motion clips' legs moved 0.0 mm holds for version 2 against version 1.

## Version 2: the posture edit (prime-game#1729)

The engineer's yes (2026-12-03, through the director):
https://github.com/xperiaroco2/prime-game/issues/1729#issuecomment-7372917969 (review page
https://claude.ai/artifact/NkzRFnHKBwzMyZQT2GkYUS v3): the round-3 strafes, the new Idle, Walk, Jog and Sprint, and
the **old** crouch clips. Made by `tools/run.py alien-posture` (`tools/blender/anim_sets/alien_posture.toml`) on
version 1's GLB; a rerun at this commit gives this GLB byte for byte. Since art #423 the edited channels are LINEAR
(the first version 2 wrote them STEP: in the game the chest, neck and head held each 24 fps key and jumped to the
next); the keys and every other byte are the same.

**What the game takes:** only `export/alien_chameleon.glb` changed. The look files and the ragdoll JSON are version
1's byte for byte; in the GLB the meshes, skin, materials, images and nodes are too. **The clip names, lengths, loops
and ground speeds are unchanged**, so the game code needs no rename and `AvatarClips` keeps its numbers. The legs of
every motion clip moved 0.0 mm (stride, foot contacts and planted-foot speeds as before); only the Idle's legs changed.

| Godot name | Version 2 (old -> new; trunk = Hips to Neck from vertical, face aim 0 = level) |
|---|---|
| `Idle` | symmetric: feet under the hips 26 cm apart (was 45, the right foot 31 deg out), 7 deg out each, no slide, a 2.5 cm weight sway; hands level; trunk 5.7 -> 4.6 deg |
| `Walk` | trunk 9.0 -> 2.9 deg, head over the chest 17.0 -> 7.3 cm, face -14.7 -> -6 deg |
| `Jog_Fwd` | trunk 24.1 -> 13.3 deg, head over the chest 28.8 -> 10.0 cm, face -18.5 -> -6 deg |
| `Jog_Fwd_Left`, `Jog_Fwd_Right` | as `Jog_Fwd` (trunk 23.5 -> 12.9 / 23.4 -> 12.7 deg) |
| `Sprint_Fwd` | trunk 40.2 -> 25.8 deg, head over the chest 37.9 -> 14.0 cm, face -25.4 -> -6 deg |
| `Strafe_Left`, `Strafe_Right` | trunk 22.7 -> 12.3 / 22.5 -> 12.1 deg along the clip's own lean; the head upright and looking ahead (its roll and yaw as before), face -18.5 -> -6 deg |
| `Jog_Bwd`, `Jog_Bwd_Left`, `Jog_Bwd_Right` | trunk 15.5 -> 10.7 deg (the diagonals 15.0 -> 10.2 / 10.3), face -10 -> -6 deg |
| `Jump_Start`, `Jump_Air`, `Jump_Land` | the face lifted (-30 / -37 / -41 -> -8 / -8 / -15 deg), the trunk a little upright |
| `Talk_Upper` | trunk and neck as the new Idle's (5.2 -> 4.0, 14.0 -> 8.0 deg), so the layer sits on it |
| `Crouch_Idle`, `Crouch_Fwd`, `Crouch_Run` | **version 1's clips, byte for byte** (the engineer: the old crouch was better) |

**Sockets:** the points in their bones' frames are version 1's but for `Hand`, 0.3 mm off (it is measured on the
Idle's first frame; the table below). Where they stand at the Idle changed with the new stance (`alien-package
--check`, in the model's space): Carry 9.7 cm (centred: the hips no longer stand off to one side), Hand 11.1 cm (10.8
cm of it in depth: the symmetric arms hang differently), Belt 4.4 cm. The game fits them as before.

**Transitions.** The game's 0.15 s crossfade (`CharacterRig.XFADE_S`) covers the switches between the new upright
clips and the old crouch: measured per bone over every frame pair, the fade is continuous, never overshoots, and the
head's world turn at a switch is smaller than in today's pairing. One pair is faster than today's: Walk ->
Crouch_Fwd moves the head forward at up to 3.8 m/s against 3.2 today (the new walk holds the head over the chest, the
old crouch 29 cm ahead of it). If it reads as a dive in the game, the smallest fix is game-side: a 0.2 s fade into
and out of the crouch slots (about 2.8 m/s); the clips stay.

`package.json` carries `version` 5, `version_notes` and `clip_notes`; a rebuild with `alien-package` rewrites this file
and `package.json` without them (the section and the keys are written by hand).

Rest height 1.938 m to the crest, feet at 0.000 m, eyes at 1.702 m, the `Head`
joint at 1.508 m, `Hips` at 0.870 m. Not scaled: art #196 sized body A to its 1.95 m cap.
slice_m1 was scaled so its eyes are at 1.60 m (the game's camera); here the eyes are 10 cm higher and the crest
passes the game's 1.8 m capsule by 14 cm. The game decides: its camera and capsule follow these numbers, or
it scales the model by 0.940 at import (eyes at 1.60 m, the crest at 1.82 m; the sockets and the
ragdoll are in the bones' frames and scale with it).

## Known deviations

- An older build than art #196's last polish (the walk hop, the crouch plant and the hands of art PRs #369, #371,
  #373): those builds were lost with D: and come back after M8.
- The look lacks what was lost with D: the stripes and colour accents (only the base teal is left), the thin parts'
  translucency (crest, gills, lips), the iris ring and the eye controller (the eyes do not look around or blink).
- No `Carry_Upper`, `Pickup_One`, `Putdown_One`, `Pickup_Package` or `Putdown_Package` (the engineer, 2026-11-23:
  skipped in M8). The game plays the base clip instead: the character holds an item with no arm pose of its own.
- The locomotion clips cover their own speeds at rate 1.0 (the table below), not the game's assumed ones.

## What to copy where

| From (this folder) | To (prime-game) | Bytes |
|---|---|---|
| `export/alien_chameleon.glb` | `assets/characters/alien_chameleon/alien_chameleon.glb` | 9,919,072 |
| `export/alien_chameleon.ragdoll.json` | `assets/characters/alien_chameleon/alien_chameleon.ragdoll.json` | 10,541 |
| `export/look/alien_chameleon_look.json` | `assets/characters/alien_chameleon/look/alien_chameleon_look.json` | 818 |
| `export/look/alien_chameleon_mask.png` | `assets/characters/alien_chameleon/look/alien_chameleon_mask.png` | 554,990 |
| `export/look/alien_chameleon_mask.png.import` | `assets/characters/alien_chameleon/look/alien_chameleon_mask.png.import` | 254 |
| `export/look/alien_dress.gd` | `assets/characters/alien_chameleon/look/alien_dress.gd` | 4,438 |
| `export/look/alien_static.gd` | `assets/characters/alien_chameleon/look/alien_static.gd` | 16,552 |
| `export/look/alien_static.gdshader` | `assets/characters/alien_chameleon/look/alien_static.gdshader` | 30,867 |
| `export/look/alien_static_288.gdshader` | `assets/characters/alien_chameleon/look/alien_static_288.gdshader` | 2,540 |

The GLB through LFS with its `.import` committed (prime-game `docs/ARCHITECTURE.md` 11.1 and 11.2); the mask keeps
the shipped `.import` (lossless, mipmaps, never VRAM-compressed: it is data, not colour, docs/godot.md "The colour
slots' masks"); the scripts and shaders as they are (their preloads are relative to `look/`). `package.json` lists
every file with its SHA-256; the credit draft is manifest.toml's `credit` (`public_repo_ok = true`,
`ai_generated = true`).

## Import settings (Godot 4.7.2)

- `animation/fps = 24` (the clips' key rate);
- the AnimationPlayer node's `optimizer/enabled = false`;
- clips named `*_Loop` import looping (LINEAR) without the suffix: the game sees the Godot names below.

## The look

The GLB's own materials are a fallback. The approved look is `look/alien_static.gdshader` on both surfaces:

```gdscript
const AlienDress = preload("res://assets/characters/alien_chameleon/look/alien_dress.gd")
var mats := AlienDress.dress_from(model, "res://assets/characters/alien_chameleon/look/alien_chameleon_look.json")
AlienDress.AlienStatic.set_skin(mats, Color("e98a8c"))  # optional: a player's skin colour (sRGB)
```

`dress_from` swaps the materials of `*_static_skin` (the head) and `*_body_skin` (the body) for ShaderMaterials with
the look file's inputs (the base skin, the mask, the constant detail maps and the shader's levers, exactly as the
review page's shots). Without a pick the skin is the build's own teal.

## Sizes

- GLB 9.52 MB: one mesh of 2 surfaces on one skeleton of 59 bones, 6 embedded images (2048 px at most);
- in place: no root motion; the game moves the body (play a move clip at speed / its `speed_m_s`).

## The game's bones on this skeleton

The game is wired to slice_m1's Ultimate Modular names (prime-game `character_set.gd` `NEEDED_BONES`,
`character_rig.gd` `CARRY_ROOT`); this skeleton has the contract's names, matched by the humanoid profile (the
ragdoll's table: the rig's `Torso` is the `Chest` profile, its `Chest` the `UpperChest`):

| slice_m1 | alien_chameleon |
|---|---|
| `Hips` | `Hips` |
| `Torso` | `Chest` |
| `Chest` | `UpperChest` |
| `Wrist.R` | `RightHand` |

So `NEEDED_BONES` becomes `Hips, Chest, UpperChest, RightHand` and `CARRY_ROOT` `Chest`.

## Sockets

The game's three sockets (`character_rig.gd` `SOCKETS`), each a point in its bone's frame
(`tools/runner/commands/_alien_package.py` `sockets`): Belt and Carry are slice_m1's points (measured in #1050) carried
onto this body by its proportions; Hand is this body's own, in its relaxed idle hand (it has no grip pose: the item
stands in the curled fingers, not in a closed fist):

| Socket | Bone | Point | Fitted carrying | How |
|---|---|---|---|---|
| `Hand` | `RightHand` | `Vector3(-0.0177, 0.1659, -0.0173)` | false | the middle finger's curl centre at the Idle's first frame (the alien has no grip pose) |
| `Belt` | `Hips` | `Vector3(0.1810, 0.0455, -0.0533)` | false | +5.3 cm off the trunk's left side, -5.8 cm against its middle in depth |
| `Carry` | `UpperChest` | `Vector3(0.0147, -0.3519, 0.4038)` | true | +40.8 cm in front of the trunk's front |

There is no `Carry_Upper`, so the Carry socket cannot be fitted on the carry pose: fit it on the Idle (the art's
proof does) or skip the carry layer.

## Clips

The clips the game plays (8 of its 8 base clips are here):

| Godot name | Set name | Loop | s | m/s at rate 1 | Serves |
|---|---|---|---|---|---|
| `Crouch_Fwd` | `Crouch_Fwd_Loop` | LINEAR | 0.875 | 2.07 | crouch, moving (the game assumes 0.75 m/s) |
| `Crouch_Idle` | `Crouch_Idle_Loop` | LINEAR | 2.917 | - | crouch, standing |
| `Idle` | `Idle_Loop` | LINEAR | 7.500 | - | standing; the base under the talk layer |
| `Jog_Bwd` | `Jog_Bwd_Loop` | LINEAR | 0.583 | 2.00 | move backward (the game assumes 4.5 m/s) |
| `Jog_Fwd` | `Jog_Fwd_Loop` | LINEAR | 0.917 | 4.74 | move forward (the game assumes 4.5 m/s at rate 1.0) |
| `Sprint_Fwd` | `Sprint_Fwd_Loop` | LINEAR | 0.667 | 7.00 | sprint forward (the game assumes 7.0 m/s) |
| `Strafe_Left` | `Strafe_Left_Loop` | LINEAR | 0.917 | 3.17 | move left (the game assumes 4.5 m/s) |
| `Strafe_Right` | `Strafe_Right_Loop` | LINEAR | 0.917 | 3.26 | move right (the game assumes 4.5 m/s) |

Beside them (not played by the game yet):

| Godot name | Set name | Loop | s | m/s at rate 1 | Serves |
|---|---|---|---|---|---|
| `Crouch_Run` | `Crouch_Run_Loop` | LINEAR | 0.667 | 2.89 | not played by the game yet |
| `Jog_Bwd_Left` | `Jog_Bwd_Left_Loop` | LINEAR | 0.583 | 2.00 | not played by the game yet |
| `Jog_Bwd_Right` | `Jog_Bwd_Right_Loop` | LINEAR | 0.583 | 2.00 | not played by the game yet |
| `Jog_Fwd_Left` | `Jog_Fwd_Left_Loop` | LINEAR | 0.917 | 3.80 | not played by the game yet |
| `Jog_Fwd_Right` | `Jog_Fwd_Right_Loop` | LINEAR | 0.917 | 3.88 | not played by the game yet |
| `Jump_Air` | `Jump_Air_Loop` | LINEAR | 2.500 | - | not played by the game yet |
| `Jump_Land` | `Jump_Land` | none | 1.250 | - | not played by the game yet |
| `Jump_Start` | `Jump_Start` | none | 1.333 | 1.53 | not played by the game yet |
| `Talk_Upper` | `Talk_Upper_Loop` | LINEAR | 2.917 | - | not played by the game yet |
| `Walk` | `Walk_Loop` | LINEAR | 1.333 | 0.90 | not played by the game yet |

The speeds are measured on the GLB (the median speed of a foot's ball while it stands). The game's `AvatarClips`
assumes 4.5 m/s for the jog, back and strafes, 7.0 for the sprint and 0.75 for the crouch: with these clips the
strafes and the back jog would slide unless the game divides by their own speeds.

Dropped from the source GLB: no review variants (it held none).

## Ragdoll (art #115)

The knockdown is a ragdoll (prime-game PR #754, KE7); the knockdown, downed and get-up clips are gone. `export/alien_chameleon.ragdoll.json`
holds the ragdoll data: 16 bodies, each on one bone of this GLB's skeleton, with its shape and offset in the
bone's rest frame, its mass (70 kg in all) and its joint to its physical parent (type, limits,
anchor). The game builds the bones from it at spawn with art's reference builder, `godot/ragdoll/builder.gd` (copy it
as it is): `build(skeleton, data)` adds a `PhysicalBoneSimulator3D` with one `PhysicalBone3D` per body;
`start(sim, data, velocity)` at the knockdown starts the simulation from the current (standing) pose with the avatar's
velocity and links the bodies with `Joint3D` nodes; `stop(sim)` at a revive. The parts are on layer 3
(`downed`) with mask 1 (`world`): never players,
another ragdoll or itself. Bones without a body follow their parent (fingers the hand, toes the foot, the shoulders
and upper chest the chest); the sockets' `BoneAttachment3D`s follow the simulated bones with no change. On the contract's skeleton each foot
is its lower leg's child, and every joint links a body to its physical parent.
Proven on Jolt Physics, the game's engine: `tools/run.py ragdoll <glb> --fall`.

| Bone | Profile | Physical parent | Shape | kg | Joint |
|---|---|---|---|---|---|
| `Hips` | Hips | - | box | 9.94 | root |
| `Spine` | Spine | Hips | box | 8.16 | cone |
| `Chest` | Chest | Spine | box | 13.55 | cone |
| `Neck` | Neck | Chest | capsule | 5.67 | cone |
| `LeftUpperArm` | LeftUpperArm | Chest | capsule | 1.96 | cone |
| `LeftLowerArm` | LeftLowerArm | LeftUpperArm | capsule | 1.12 | hinge |
| `LeftHand` | LeftHand | LeftLowerArm | box | 1.00 | cone |
| `LeftUpperLeg` | LeftUpperLeg | Hips | capsule | 7.00 | cone |
| `LeftLowerLeg` | LeftLowerLeg | LeftUpperLeg | capsule | 3.25 | hinge |
| `LeftFoot` | LeftFoot | LeftLowerLeg | box | 2.00 | cone |
| `RightUpperArm` | RightUpperArm | Chest | capsule | 1.96 | cone |
| `RightLowerArm` | RightLowerArm | RightUpperArm | capsule | 1.12 | hinge |
| `RightHand` | RightHand | RightLowerArm | box | 1.00 | cone |
| `RightUpperLeg` | RightUpperLeg | Hips | capsule | 7.00 | cone |
| `RightLowerLeg` | RightLowerLeg | RightUpperLeg | capsule | 3.25 | hinge |
| `RightFoot` | RightFoot | RightLowerLeg | box | 2.00 | cone |
