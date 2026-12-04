# Body types A and B for the alien (art #196)

Date: 2026-10-29. Status: accepted as a trial (the engineer's yes, below). Supersedes, for the alien, the contract's
"one neutral body in v1" and the female variants f1 and f2 (one skeleton, moved vertices).

## Context
The female alien was the shared body with a few cm moved at the chest, hips and seat (f1, f2;
`tools/blender/alien_female_geom.py`), on body A's skeleton. In the dungarees she read too close to him
(`<raw>/2026-10-28-alien-clothes-m1/c1/look/r28/axolotl_vs_sketch.png`): same shoulders, same height, same
limbs. Her 2D target, `2026-10-29-alien-female-body-2d-r2/d` with f's front numbers (batch
`batches/2026-10-29-alien-female-body-2d-r2.toml`), asks B over A for shoulders about 0.82, waist 0.78, hips 1.10 to
1.13, forearms, wrists and calves 0.85 and a body 5 to 8 cm shorter. Shoulders, height and limb length move joints, so
they cannot be vertex moves on A's skeleton.

The research (R1, `<raw>/manager/clothes/research-body-types.md`) compared one mesh with shape keys, one
mesh per body with every garment made per body, and the hybrid most games use now: a few base bodies, each garment
authored once and refit per base by a script, builds within a type as shape keys.

The engineer, 2026-10-29 about 14:20 UTC, in chat, after reading the research page: "мені підходить два тіла зараз,
просто щоб вони були обидва гарно зроблені … І вже одяг робити. Ну, твій змішаний, наче непогано звучить. Треба
спробувати." (Two bodies suit me for now, as long as both are well made ... and then make the clothes. Your mixed one
sounds fine. We have to try it.) Changing the character contract to body types was approved as a trial.

## Decision
- **Two body types, A (male) and B (female).** Both well made; no builds (shape keys within a type) yet.
- **One topology.** B is A's mesh, the same vertices in the same order, the same faces, weights and UVs, with its own
  vertex positions: a real body, not a few moved cm (`tools/blender/alien_body_b_geom.py`, the target
  `tools/blender/alien_body_types/b3.toml`, `alien_body_b.py` in Blender). Anything that works per vertex on A (the
  weld, the colour maps, the cloth fit's per-vertex difference) works on B.
- **Own rest skeletons, the same names, parents and rest orientations.** B's bones sit at B's joints (the shoulders
  in, the hip joints out a little, everything below the neck ring 0.953 times A's height); each bone keeps A's rest
  direction and roll, so a bone-local rotation means the same on both. `rest_turn_max_deg` is measured on every build
  of B (0.0 on b3) and held by the contract's `[body_types.B]` (0.5 degrees). Amended 2026-10-30 (art #196, D3i):
  B's rest now comes from D3's fit to her mm table (`tools/blender/body_fit_run.py`; b3 is superseded): her shoulder
  chains move rigidly with her arms, her hands and feet scale along their own bones, and the fit and `apply` both
  fail a B over the limit (D3's B: 0.38 degrees, the Neck).
- **Shared clips.** Every clip is made once on A's rig and carried to B with its Root and Hips location keys scaled by
  the leg length (the `slice --own-proportions` rule: `alien_char_build.py --leg-fit`, `alien_leg_fit.py`) and the
  feet's lowest point matched per frame; the loco set (`alien_loco.py`) then edits each clip on B's own skeleton.
- **Garments fitted once per body type.** `clothes_fit.py` runs on each body type's own posed body; a garment is not
  carried from A to B by a key (the bones move, and stiff pieces such as shoes and buckles must not bend).
- **Heads later get a standard neck ring.** For now each head is welded on the body's ring (`alien_char_build.py`); B
  keeps A's ring (its x and y; only its height drops), so every head fits both bodies unchanged. A separate head mesh
  with a standard ring is a later step.
- **The contract** (`contract/contract.toml`, `docs/contract.md`, "Body types"): `[body_types.A]` and `[body_types.B]`,
  each with `height_min_m` and `rest_turn_max_deg`; `godot-check --profile alien --body-type B` holds a character to
  B's minimum height (1.62 m; the axolotl on B stands 1.694 m, under A's 1.70 m). Nothing else in the contract changes:
  the bone set, the weights, the budgets, the head top and the spring bones are the same for both.

## Consequences
- Every garment costs one fit per body type (two runs of the same script), not one sculpt per type.
- B's eyes sit lower: the axolotl on B has them at 1.478 m against the camera's 1.6 m (`contract_eye_height` warns,
  as `[kinds.alien] eyes = "warn"` allows). Whether the game's first-person camera follows the body type is a
  game-design question for the engineer and the game repo; nothing here changes it.
- Feet can slide a little more on B where a clip's foot placement depends on more than the leg length (B's hip joints
  are 8 mm further out); the loco set's own stride edits measure it per clip.
- The f1 and f2 targets stay for the record; new female work builds on B.

## Amendment 2026-12-03: body B's axolotl shares her own body's topology (art body-b-m8)

A technical deviation, accepted by the art manager: M8's body B (the axolotl) is D3's fit run on her own recovered
body, so B shares her body's vertex order, not the chameleon's (body A's). Why:
- the recovered axolotl's body is `alien_body.py`'s `axolotl_h5` refit, not the chameleon's `chameleon_a` (11,537 and
  14,526 positions, none in common), and her head's build inputs were lost with D:, so welding her head onto A's
  mesh would mean rebuilding the head;
- garments are fitted per body type anyway (this ADR), so nothing downstream needs A's vertex order;
- her colour masks (`axolotl_mask/_accent/_gill.png`) were made for her UVs, which stay hers.

What holds as decided: every bone's rest direction and roll is the chameleon's, so a bone-local key means the same on
both bodies and the clips carry over (with the leg fit for her leg length).

### Step 4 (2026-12-03): the ankle, the knees, the throat
- **Ankle fins**: a leg station under the ankle + 80 mm cuts the instep as well as the shin, and the station fit's leg
  y map dragged the instep's part-shin vertices up to 29 mm off their neighbours (the fins at the ankle's front and
  back; the 40 mm `--ankle-blend-mm` did not touch them). `fit.toml`'s `ankle_keep` (A and B) keeps the body's own
  shape 40 mm over the ankle joint and eases the fit in over the next 40 mm (`body_fit_geom.ankle_keep`).
- **Knee lines**: the leg passes sharpened the knees' folds (edges over 20 degrees inside the inner legs: 16 on her
  dump, 76 after the fit). With `body_fit_run.py --faces` B's `leg_crease` relaxes the edges over 20 degrees and one
  ring round them along the normal (`body_fit_geom.crease_relax`): 98 -> 29 such edges in its zone, at most 5.2 mm;
  legs.front's worst goes 3.7 -> 4.8 mm at the knee (target 3), legs.w 3.1 -> 2.9.
- **Throat**: the recovered axolotl's body albedo carries a pale ventral throat to the upper chest; on B it read as a
  patch under the neck ring. `body_b_throat.py` fades it to the chest's own colour from 15 to 70 mm under the ring
  (lighter pixels only), after the build and before the posture.
- The 31 mm toe "slip" in Jog_Fwd, Jog_Fwd_Left and Strafe_Left is the measure's, not the leg fit's: her left toe is
  within 12 mm of its floor already at the loop's touch-down frame (22 -> 0 -> 1), his is not, so her run includes
  his clip's uneven first step (his 222 vs 187 mm a frame, x 0.83 = 29 mm); the leg fit's ankle miss is 0 there.


### Round 3 (2026-12-03): her chest to the concept, the throat
The director rejected round 2 for one difference from the approved concept C3S: its build kept her own body's pec
and rib relief through the station fit, so her chest read flat and muscular, a thin boy at game distance, where C3S
shows two clearly rounded forms. B.toml's chest rounds (+17 mm at 1130) undershoot what the concept shows; **the
concept, not that one number, is the chest's target** (the director, 2026-12-03). `body_b_chest.py` shapes it on
the build's rest mesh before the throat, from `body_dims/chest_b.toml`: the relief smoothed (a local quadratic, then
Taubin rounds), the hollows over and under the old pec mass filled to a cubic bridge (only filled: taking the mass
away folded its flanks by the armpits), the collarbone's end smoothed (a knob in the side view), then two rounds
along the level normal (a round underside that meets the body with no slope: a parabola's edge left a crease and a
dark crescent under each round; a ramp into the upper chest), their skin weights leaning toward
UpperChest. Three variants for the engineer's pick (a 16, b 26, c 36 mm at the rounds' centres); the art manager
recommends b. A garment for body B is fitted on the picked chest.

### Round 3's profile fix (2026-12-04): b's rounds as ellipsoids
The engineer kept b (26 mm) and asked for its profile fixed before the r12 dungarees: close up b read as a pointed
cone with a hard dark undercut, where C3S shows a soft, round shape with a gentle lower fold. Changing b's numbers
(round 3's v3: wider radii, more smoothing) changed nearly nothing, because the cause was not in them:
- the bell (1 - r^2)^1.5 is most curved at its centre, and it was **added** to a body that under it is a cone of its
  own (round 2's pec mass, which `[smooth]` keeps: at the rounds' column it rises 34 mm from 1055 to 1140 and falls
  23 mm by 1175);
- in Idle her UpperChest leans 13.4 degrees further forward than at rest (Walk 7.4, Sprint 28.6), so the undersides
  turn to the floor: in Godot's geometry-only close-ups they are soft at rest and dark wedges in Idle, and in Blender
  the wedges go when the spine's keys are zeroed and stay when the arms' are.

b is now `profile = "hull"`: each round an ellipsoid the body is **brought forward to** by a smooth maximum (a round
cap, a full lower half that fills the old mass's underside), its fill eased out over the outer half of its footprint
(under the round her ribs turn away to the flank, where an ellipsoid would stand up to 80 mm in front of them). That
easing, not the smooth maximum's fillet, makes the soft lower fold: the ellipsoid stands in front of the body over
nearly all its footprint (b's fillet 14 or 18 mm builds the same mesh), along one mirrored direction per side tipped up by Idle's 13.4 degrees, its lateral share faded at the
middle (two diverging moves left a ridge down the cleavage), the skin's lean toward UpperChest over a wider ellipse.
Its swept volume is within about 10 % of round 3's b, its centre still 26 mm out. Tried and dropped, each judged in
Godot: an added dome with an even cap (no visible change), the body flattened under it by a straight fit or by
diffusion (a seam, then a 46-58 mm cut), an ellipsoid with no window (60-80 mm of flank fill, twice the volume), a
rounded cone with a long lower pole (+50-85 % volume: a softer underside at b's projection needs a taller, fuller
lower pole), a fill to a smoothed front, and the region turned up by 13 degrees (no gain in front). The side view is
the clear gain (a round apex where the cone was); from the front the undersides stay shaded in Idle under the review
key light, about as much as round 3's (a 26 mm round lit from 42 degrees above), but without the cone's crease.

The throat: `body_b_neck.py`, after `body_b_throat.py`, softens the cream-to-teal edge down the side of the neck and
onto the chest (the paleness averaged over 18 mm of surface, the painted detail kept) and fixes the dark speck under
the chin, which was no paint: two triangles of the neck ring's weld had their UVs collapsed onto one teal texel; they
take their neighbour's UV.
