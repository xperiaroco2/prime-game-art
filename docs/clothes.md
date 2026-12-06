# Clothes from Meshy (art #196)

The engineer's route (art #196 comment 6469797321): the aliens are always clothed; our own shared body stays the
base; Meshy makes only the clothes. Each outfit is one set (garment and shoes) worn by both characters. Builder B made
the raw cloth (steps 1 to 5); C1 fitted the dungarees onto both bodies and built the two dressed characters (steps 6
to 9). One piece at a time: C2 runs the tracksuit through the same steps.

## The route
1. **Views.** The outfit's concept is a 1536x1024 front / left / back turnaround drawn on the chameleon base body
   (OpenAI, batch `2026-10-28-alien-clothes-s1b`). `tools/blender/clothes_views.py` cuts it into one square PNG per
   view: the figures found as runs of columns that differ from the sheet's grey, every view in one square of the same
   side, each figure centred across with its bottom on one ground line, padded with the sheet's grey.
2. **Meshy.** Batch `batches/2026-10-28-alien-clothes-m1.toml`: `multi_image_to_3d` on `meshy-7.1`, the front view
   first, 2k geometry, textured (4k, PBR, lighting removed), Meshy's remesh to 30,000 triangles with the dense
   original kept: 35 credits an outfit. The model is the whole figure, head and hands included, one fused skin.
3. **Cloth and shoes only.** `tools/blender/clothes_clean.py MODEL.glb OUT_DIR --height 1.80`:
   - scales the figure to the base character's height (the S4b character is 1.795 m to the top of the head,
     1.828 m to the crest), feet on z = 0, footprint centred, facing -Y as imported;
   - welds the UV seams first (glTF splits the vertices at every seam, so without it every UV island is its own
     piece and the speck rules eat the garment);
   - per triangle, four texel samples of the base colour; skin when most are teal or mint
     (`clothes_geom.is_skin`: hue 115-196, saturation at least 0.10, value at least 0.30; the dark denim reaches hue
     200 at value 0.12-0.23, so the value floor is what keeps it);
   - skin specks under 0.4 % of the faces become cloth; cloth specks under 2 % become skin (the eye whites and pupils,
     about 1 % each); the skin is deleted with the loose vertices; nothing is filled, so the collar, cuffs and hems
     stay open;
   - the pieces: the shoes are the parts below 12 % of the height when a skin band at the ankles separates them;
     when the hems sit on the shoes (the tracksuit), the shoes are the pale faces below 11 % of the height (the hems
     are saturated denim or burgundy), the pieces of them of at least 2 % of the faces; `--split-z` cuts the garment
     into a top and a bottom;
   - the openings' spikes go (a boundary tip sharper than `--spike-deg`, 40 degrees, with at most two faces: a few
     rounds) and small holes are filled (`--hole-sides`, 10 edges; UVs from the faces beside);
   - per piece over its target (`--garment-tris`, `--shoe-tris`): Blender's collapse decimation of a copy, fresh UVs
     (Smart UV Project) and the full piece's base colour, roughness and normal baked onto it in Cycles (`--bake`
     px, selected to active). The bake's reach is `--ray` (0.03 m, half outside and half inside; B's 4 cm inward
     reached the denim beside the arm and smeared the inner right sleeve, 1 cm left black holes); the baked roughness is floored at `--rough-floor` (0.85) and the
     specular lowered to 0.3, so denim reads as matte fabric, not leather; Decimating Meshy's UVs in place garbled the shirt's stripes and the shoes' laces
     (texels pulled across islands; seen on the first try), so the low mesh never keeps them;
   - writes `cloth.blend` (images packed), `cloth.glb` and `cloth.json` (per piece its triangles and box, what was
     dropped).
4. **Defect hunt.** `tools/run.sh render <cloth.glb>` for the 8-view sheet;
   `tools/blender/clothes_closeups.py CLOTH.blend OUT.png` for the close-ups (collar, chest, both cuffs, crotch,
   back, shoes front and side; flat textured Workbench light so specks and smears show).
5. **Against the body.** `tools/blender/clothes_measure.py CLOTH.blend BODY.blend OUT_DIR`: the body's lines from
   its armature (neck, shoulders, hips, wrists, ankles), both meshes' widths at those heights, every opening of the
   cloth (boundary loops: centre and size), `fit.json`, and a see-through front and side overlay `overlay.png`.

Each script runs in headless Blender (`blender -b --factory-startup --python <script> -- <args>`); the pure maths is
`tools/blender/clothes_geom.py`, tested by `tools/tests/test_clothes_geom.py`. Raw output goes under
`<raw>/2026-10-28-alien-clothes-m1/` (`views/`, the Meshy items, `cloth/<item>/`).

## The fit and the dressed characters (C1)
6. **The female body.** `tools/blender/alien_body_female.py --target tools/blender/alien_female_targets/f2.toml`:
   f2 is the shape that reads in clothes (chest 3.0 cm forward at the centres of the two rounds, hips 2.6 cm a side,
   seat 2.2 cm; f1 was 2.0 / 2.2 / 1.8), the same topology, proven as for f1 (`female.json`, `all_same`).
7. **The fit, once, on the base body.** `tools/blender/clothes_fit.py -- --cloth CLOTH.blend --body BASE.blend
   --female F2.blend --out DIR` (the maths in `clothes_fit_geom.py`, tested by `test_clothes_fit_geom.py`):
   - the pose: the body rests in a T-pose, the cloth is drawn arms down; the armature swings each upper arm until
     the wrist points at its sleeve's cuff (the cloth's lowest side boundary loop), each upper leg until the ankle
     points at its hem, the feet kept flat; the garment moves front to back onto the body's torso centre; the
     cloth's front comes from its shoes (the ankle opening sits toward the heel);
   - first the garment's edges longer than `--max-edge` (0.04 m) are split at their middles (`long_edges`, a few
     rounds, then triangulated; flat faces split flat, so the surface and the baked texture's UVs stay): a coarse
     sleeve's flat faces cut chords through the arm, and the arm showed through between their vertices however far
     they were pushed out (C1b's r6: the left elbow 47 mm through at rest); with 4 cm edges the chord's sag on the
     arm stays under 4 mm, inside the sleeve's clearance;
   - the fit on the posed body: per garment vertex its signed distance s from the body becomes `fit_distance(s)`:
     offset + keep x (s - offset) beyond the offset (`--offset` 0.010 m, `--keep` 0.30), s itself between the floor
     and the offset, the floor (`--floor` 0.005 m) when closer or inside; where the cloth bridges (s past `--bridge`
     0.045..0.09 m: the crotch, under the arms) more of the looseness is kept, up to all of it; the moves are
     smoothed over the cloth's edges, then every vertex is put outside the floor. Every push out of the body
     (here, the shoes, the clearance and the female fit) takes a cloth point that is inside the body out along the
     cloth's own outward normal, to where that ray leaves the body (`first_exit`), when the way is short
     (`deep_exit`: at most twice the plain push's depth plus 3 cm, never over 5 cm) and the point is over 5 cm from
     an opening (`boundary_verts`; the collar folds there); else along the nearest body face's normal. A point deeper
     than half the arm has its nearest face on the arm's far side, and the plain push carried the sleeve's front
     through the elbow (C1b's r7: 37 mm through at rest; r8 without the bounds left shards at the collar and hems). Each shoe moves onto its posed
     foot and is only pushed out where the foot pokes through;
   - the weights: per cloth vertex the body's weights at its nearest posed body point that faces the same way as
     the cloth (`pick_facing`: the inner sleeve takes the arm, not the torso beside it; an inner trouser leg its own
     thigh), barycentric over that face, lightly smoothed everywhere and strongly only where the cloth bridges (past
     `--bridge`), four bones at most; a loose sleeve smoothed across the shoulder and elbow let the arm poke through
     (C1's r3). The shoes are stiff: Foot and Toes only (`rigid`), never the shin;
   - the rest pose: each vertex's linear blend skinning is undone (`unskin`), so the cloth's bind pose is the body's
     rest pose; the armature modifier re-poses it and the error goes into `fit.json` (`reskin_error_mm`);
   - the clearance in both poses (`--clear-iters` 3 rounds): the rested cloth pushed out of the rest body, then
     re-posed and pushed out of the fitted body (the push unskinned back); the floor is `--floor-arm` (0.008 m) on
     the sleeves, `--floor` elsewhere;
   - the female fit: each cloth vertex follows the body's per-vertex difference (base to f2) at its nearest rest
     body point, smoothed, then is pushed out of f2 where needed: the same cloth, wider at the hips and over the
     chest, no hand edit. Then the bib and the top hug her chest: where the body's difference at the nearest f2
     point goes forward (`hug_weight`: 3 mm none, 10 mm full) the cloth comes in to `--hug` (0.006 m) from f2,
     lightly smoothed (4 passes; 8 passes and 10 mm left the pull at 7.6 mm), so the chest reads through the bib (a flat bib hid it in C1's r3). Out: `fit_base.blend`, `fit_body_f2.blend`, `fit.json`.
8. **The dressed game builds.** `tools/blender/clothes_dress.py -- --char <char>_char.blend --fit fit_*.blend
   --name <char> --out DIR [--body-from F1.blend --body-to F2.blend]`: on a game build's character (the loco set's
   31 clips) the cloth goes on as separate skinned meshes on its armature (the fit's rest must equal the
   character's); a character built on f1 moves to f2 vertex by vertex (each character vertex on an f1 vertex takes
   that vertex's difference; the head and the neck weld stay); the body faces the cloth fully covers are removed in
   this build only (five rays from each vertex hit the cloth within 0.12 m; a vertex up to `--outside` 0.03 m
   outside the cloth, the cloth behind it no nearer than `--opening` 0.04 m to an opening, is tested from just inside
   the cloth; the foot inside a shoe always goes: a mostly Foot and Toes vertex below its own shoe's top opening less
   `--shoe-margin` (`shoe_top`, per side), or with that shoe straight above it (the toes under the toe box; the ankle
   seen through the opening has none), or mostly on Toes (a closed shoe's toe box hides the toes, also
   where they bulge through its coarse faces; `in_shoe`), or below the opening's rim where it stands (`local_rim`:
   the rim points within `--rim-reach` 0.03 m across the floor, less `--rim-margin` 0.004 m; the rim dips on the
   sides and rises at the heel and the tongue), or through the shoe's wall (`through_shoe`: 1 to 30 mm outside it,
   its nearest shoe point over 1 cm from the rim), and a face of such a vertex goes when all its vertices are on the
   foot below the rim's high point (`shoe_face`; r12 to r15 showed a teal triangle on each shoe's outer side); a
   body vertex inside the cloth at rest, over `--away` 0.08 m from every real opening (C1h, `clothes_open.py`: the
   top's collar and cuffs, the trousers' hems, the shoes' tops; no strap, panel or cut edge) and on no neck, head or hand bone,
   always goes too (`under_cloth`: the rays miss some on the upper back and the crotch, and a crouch or a strafe
   moved them out through the cloth); one ring of erosion keeps the rays' cut under the cloth, the certain cuts
   (the shoes, `under_cloth`) skip it); on the Shoulder bones the limit is `--away-shoulder` 0.04 m (the skin under
   the straps' base, near the collar). The cloth's maps (`clothes_texture.py`): the cleaner's bake leaves about 60 % of the garment's
   2048 px maps black between its small UV islands, and a game camera's mipmaps bled it into thin pieces (the
   straps); `fill` grows each map's islands into the empty texels (push-pull, `--no-fill` keeps them black). The
   bake's denim was near-black (the legs' stored sRGB median 23, 31, 45; Godot's frame 28, 36, 50 against the
   sketch's 44, 55, 73), and with a little specular it read as wet leather: `--denim-gain R,G,B` scales the denim's
   linear colour (`shift`, weighted by `denim_weight`: blue over red and green; the stripes and the orange stitching
   keep theirs). C1d's 2.15, 2.15, 2.1 (Godot's frame over the sketch's, per channel) brought Godot's legs to 42, 54,
   72. Blender's `Image.pixels` of an 8-bit map are its stored sRGB values, not linear. The top is left out of this
   fill: `clothes_top.py` fills its own maps and then wraps its back seam, which a second fill would undo (C1h). The
   dropped route (C1e; its code went in C1h): `--straps` (
   `clothes_strap.py`): the Meshy straps break into folded flaps over the shoulders (3 to 8 layers within 4 cm), so
   each strap's path is found from its own UV column (u 0.476 to 0.511) binned by angle around the shoulder axis
   (`--strap-axis` y 0.04, z 1.18; `--strap-arc` -70 to 100 degrees), followed down the back along the nearest denim
   run until it reaches the back bib (`--strap-run`), and the garment's faces in a corridor along it go: those under
   the strip, and the outer layers and far flaps within 2.5 cm of its edges (unless the body under them would then
   show); a clean strip `--strap-width` 0.035 m wide, `--strap-off` 6 mm off the body with 3 mm lips toward it, lies
   there, mapped onto a plain denim rectangle of the map (`--strap-uv`, mirrored along the strap) and weighted from
   the nearest body point. `--sleeve-smooth N`: N smoothing steps on the arm-weighted vertices along each vertex's
   normal only (an umbrella step along the surface zig-zagged the stripes, C1d r19), each move at most
   `--sleeve-max` 0.01 m and never nearer the body than min(its old distance, `--sleeve-floor` 4 mm); see below for
   why the hybrid route replaced both. The GLB with `export_glb.py`'s
   fixed textured options. Then glTF-Validator and
   `tools/run.sh godot-check <glb> --profile alien --strict-contract --textured`.
9. **The proof.** `tools/blender/clothes_proof.py -- --blend <char>_char.blend --name <char> --out DIR`: per clip
   (Idle, Walk, Jog_Fwd, Sprint_Fwd, Strafe_Left, Crouch_Fwd, Jump_Start, Jump_Air, Talk_Upper) the poke-through
   (the body vertices the cloth hides at rest, within 0.06 m of it and over `--opening` 4 cm from a real opening:
   `clothes_open.opening_points`, per piece the long boundary loop at its joints, the top's collar and cuffs at the
   Neck and the Hands, the trousers' hems and the shoes' tops at the Feet, `clothes_shell.pick_openings`; until C1h
   every boundary counted, the straps', panels' and cut edges and the hidden-face holes too, which left about 96 % of
   the near-cloth body out; inside it or already
   outside it, `outside_cloth_at_rest`; followed through every frame: those outside the cloth by more than 1 mm,
   the frame maximum, `poke.json`; a vertex over `--exposed` 0.02 m outside whose nearest cloth face lies above the
   chest, the UpperChest bone's head, and is turned up is the neck over the collar's roll, exposed skin, counted
   apart as `exposed_skin_max`: `exposed_skin`); with a top, the top's vertices under the garment at rest (their
   normal meets it within `--panel-reach` 4 cm) followed against the garment alone, `top_under_panels` per clip
   (its nearest face can switch in motion, to a strap's folded lip or the bib's edge rim, and read a poke where the
   top stays under its panel; so each is also followed against its own panel point, where its normal met the
   garment at rest, the same barycentric point of that face in every frame, `top_under_panels_tracked`, with the
   room at rest; C1i; a garment face thinner than `--track-min-alt` 1.5 mm, a sliver, or folded back against its
   neighbours carries no tracked point and the ray goes on past it, `clothes_shell.track_face_ok`, C1j);
   the gaps (C1k): the body vertices step 8 removed under the cloth (kept in the blend as `body_removed`, on the
   body's weights, not parented to the armature, so the GLB leaves it out) followed through every frame, a frame
   counting those whose normal meets no cloth within `--gap-reach` 8 cm, nor behind them within `--gap-back` 3 cm (a gap between pieces, the hem and the
   trousers or a band's end and a panel, shows the hollow inside), those uncovered at rest or by an opening counted
   apart (`poke.json` `gaps`, per clip `gaps` with `where`);
   and a contact sheet (front, side, back at two moments); the close-ups at
   0.8 m (collar and neck, cuffs and hands, crotch, hems and shoes); then `tools/run.sh render <glb> --pose
   "CharacterArmature|Idle_Loop" --no-outline`, a Godot frame sheet (`tools/run.sh frames <glb> --clips Idle
   --compare ""`: the denim's matte look is judged there, Workbench ignores roughness) and a defect hunt. For the
   engineer: the sketch beside Godot's front, side and back (`frames --clips Idle --compare "" --yaw 0`, `-90`,
   `180`; each sheet's first cell), one row about 1280 px wide, `look/<rN>/<char>_vs_sketch.png`.

## The hybrid route: our own top, Meshy's trousers (C1f)
Four builders (C1b to C1e) patched the Meshy garment's upper body and it kept getting worse: the shoulders and the
straps' bases were 3 to 8 folded layers, removing them bared holes, the sleeves were crumpled and bulky, and Crouch's
poke-through doubled (r20). A fitted top is better made from the body itself. The loose lower parts (trousers,
pockets, hems; the shoes until S1) stay Meshy's, because they read right and match the sketch.
`clothes_dress.py --shell`
(`clothes_top.py` inside Blender, the maths in `clothes_shell.py`; it replaced `--straps` and `--sleeve-smooth`):

10. **The garment cut** (`cut_garment`). The Meshy garment keeps:
    - everything below `--waist` 1.0 m;
    - the bib at the front (|x| under 0.105 m, below 1.166 m: `--bib`);
    - the back panel inside its V (`--back`: from 0.12 m half width at the waist to 0.03 m at the 1.12 m apex).

    Their edges are cut by planes (`bmesh.ops.bisect_plane`), so they are straight lines, not a row of whole faces.
    The waist is cut first, all round; the bib's and the V's planes then cut only the faces above it. No cut clears
    anything (C1k): `bisect_plane`'s clear kills vertices, and a killed vertex takes every face round it, so the
    bib's and the V's clears took the waist line's vertices beside the panels and with them the trousers' faces under
    them (a sawtooth up to 4 cm low, hidden by the band's removal down to about 0.96 m). The only deletion is
    `keep_face` by face centres (`_bisect` with a clearing side deletes the cut faces by their centres too,
    `clothes_shell.cleared`; the top's hem, cuffs and neck). With `--waistband 0,0` the trousers' top edge beside the
    panels reads 0.999 to 1.000 m on the chameleon (`garment cut`'s `waist_edge_z_min_max`).

    Beside the bib and the back panel the Meshy waistband went too (C1i): its layered side opening tore into dark
    shards and spikes over the tucked stripes whatever the cut. The faces from `--waistband`'s height less its lap
    (3.8 - 0.6 = 3.2 cm) below the waist line up to it, outside the bib (|x| 0.105 m) and the back panel (0.12 m at
    the waist), go (`in_waist_band`), cut straight up and down at those two edges first; and from the band up to
    `--band-flaps` 10 cm above the waist, the faces within 2.5 cm of the bib's side edge or the back panel's whose
    normal points toward the body go too (`inward_flap`: Meshy's layered edge flaps, seen as dark shards). Step 13b
    builds the band in their place.

10b. **The edge peel** (`peel_edges`, C1j). Along the bib's and the back panel's side edges, within `--edge-zone`
    2 cm either side of the cut, from the band's foot up to `--band-flaps` above the waist (r27 peeled up to the
    bib's top and opened the bib over the chest), Meshy's layered side opening leaves wedges, flaps and slivers:
    - the faces mostly of the shirt Meshy baked into the denim (`shirt_texel`: light and grey) go, but only those
      reached from an open edge through such faces (`flood`, C1k): the bib's own light stitching inside the cloth
      stays, no hole opens;
    - then `--edge-peel` 3 passes peel the faces on an open edge that face the body (their normal's way out under
      `--edge-inward` -0.1), slivers (under 1 mm), crumbs (under 2 mm2) or faces folded back (`edge_defect`);
    - then loose bits of `--edge-island` 12 faces or fewer, all in the zone.
11. **The striped top** (`shell`). A copy of the character's body after the f2 move, its faces on the torso and arm
    bones only.
    - The clearance: each vertex moves out along its normal by `--shell-off` 6 mm. Where a kept panel lies nearer
      along the normal, it moves less (`clearance`: 3 mm inside the panel, at least 2 mm). It tapers to 2 mm at the
      `--shell-hem` 0.95 m, which stays tucked under the trousers (`taper`).
    - The cuts: planes at the hem, the cuffs (|x| = `--cuff-x` 0.625 m in the T-pose rest) and a round crew neck
      (`--neck`: the plane through its front and back points, cutting only within `--neck-r` of the neck).
    - The edges: the collar and cuffs fold in toward the body by `--shell-lip` 4.5 mm, a rolled edge rather than a
      paper one.
    - The hidden part: the faces under the bib and the back panel go (step 14: per face its normal and four tilted
      rays within `--shell-hide` 6 cm, `--shell-hide-rings` 1 ring in from the panels' edges).
    - Under the panels (C1i): above the waist each vertex whose five rays meet the garment within `--shell-hide` is
      pulled in toward `--shell-under` 1.5 mm off the body by their share (`ray_share`, `under_offset`): 1 deep
      under the bib, partial at its edge, so the visible top beside the edge keeps its 6 mm and the bib gets room.
    - The weights are the body's own (same vertices). The body under the top is then cut as under any cloth, so no
      clip can push it through. Under the garment (the bib, the back panel, the trousers' waist) each vertex's weights
      blend toward the garment's at its nearest point by the share of five rays that meet it within `--shell-follow`
      4 cm (`follow_panels`, `follow_row`; C1h): with the body's weights alone the top poked through the bib's sides
      by up to 10 mm in the clips (the proof's `top_under_panels`).
12. **The top's UVs and maps.**
    - The UVs: the torso is a cylinder round the vertical axis (v by height, the seam at the back centre), each arm a
      cylinder round its T-pose axis (v along the arm, the seam underneath), all at `--shell-per-m` 1.29 UV units
      per metre in v. A set-in sleeve's seam at |x| = `--seam-x` 0.165 m above `--arm-z` 1.18 m divides them; the
      top is cut along it (and at `--arm-z` beyond it) before the UVs, so the faces' centres put each wholly on one
      side and the seam runs straight (C1k; it zig-zagged along whole faces before).
    - The stripes: one stripe is one image row (`stripe_cover`, box-filtered). They are navy and white of one width
      from the collar down and from each cuff up: `--stripe` 3.2 cm period on the chameleon, 2.6 cm on the axolotl,
      as their sketches draw them. The colours are the Meshy sleeves' own medians (sRGB 29, 38, 53 and 250, 251, 248).
    - The shading: a Cycles AO bake at rest (`--shell-ao` 0.45 strength, 6 cm, 24 samples) darkens the armpits and
      the panels' edges. The 2048x1024 normal map carries fine knit ribs and the AO as a soft height.
    - The material: roughness 0.9.
13. **The straps** (`straps`). Two strips `--strap-width` 3.5 cm wide with 3 mm lips, from the bib's top corners
    over the shoulders down into the back's V.
    - The path: each strap's |x| is piecewise linear in the angle round `--strap-axis` (`--shell-strap-t` -118, 20,
      134 degrees; `--shell-strap-x` 0.078, 0.10, 0.015 m), a station every `--shell-strap-step` 6 degrees,
      `--shell-strap-lats` 5 vertices across (C1g). The front ends reach down over the Meshy buckle hardware, the back
      ends 1 cm into the back panel, so no shirt shows at the V's tip.
    - The height: at least `--shell-strap-off` 10 mm off the body, and 2 mm over the outermost kept surface within
      `--shell-strap-reach` 4 cm (the Meshy hardware lies in layers). The left strap sits 1.5 mm higher, so the two
      do not flicker where they meet.
    - The texture (C1g): a free patch of the garment's texture (no island within 6 texels) takes a copy of the plain
      denim rectangle `--strap-uv` (albedo, normal, roughness), and two dashed stitch lines along it, `--stitch` 3 mm in
      from each edge (3 mm dashes, 2 mm gaps) in `--stitch-colour`, the sketch's orange. The Meshy bib's own
      stitching is light grey, not orange: the two differ.
    - The weights come from the nearest body point.
    - Under the first `--strap-front` 9 cm of each strap the Meshy bib goes where the strap covers it (2 mm inside its
      edges): the broken buckle hardware lay there. Beside it the hardware's warm or near-black faces take the patch's
      plain denim.
    - **The buckles** (C1g): at each front end a bronze rectangular ring over the strap (`--buckle` 3.6 cm from the
      end; `--buckle-size`: 4 mm past the strap, 2.2 cm long, 4 mm bars, 3.5 mm high, chamfered corners) and a domed
      button at the tab's end (1 cm; `--button-size` radius 6.5 mm), 188 triangles for both. Real geometry on their
      own material `buckle_bronze` (`--bronze`: sRGB 0.60, 0.42, 0.20, metallic 0.85, roughness 0.38, no texture;
      the sixth surface), every vertex of a piece weighted like the body under its strap station, so it rides rigid
      with the strap.
13b. **The waistband** (`waistband`, C1i). Per side a denim strip `--waistband` 3.8 cm tall, from 3 cm under the
    bib's side edge round the hip to 3 cm under the back panel's (`--band-over` 0.03; C1j, 1.2 cm before: the band
    started at the bib's cut edge with no overlap and the top showed through), a station every `--band-step`
    3 degrees round the waist's centre (y `--band-axis-y` 0.015 m); 27 stations, 14.3 cm, per side on the
    chameleon (the bib covers almost the whole front).
    - Each column lies on the body (a ray from the centre at each lat's height) offset out
      (`band_lats`, `band_offset`): at the lower edge the trousers' own clearance 8 mm under it plus 1.5 mm (14 to
      19 mm), the edge lapping 6 mm over the trousers' cut edge with a `--band-lip` 3 mm lip folded onto them; at
      the upper edge cinched to `--band-cinch` 6 mm out of the tucked top, then rolled in to 1 mm out of it (the
      ledge), so neither edge shows a gap. At the ends the strip stays 2 mm inside the Meshy panel it runs under,
      never under 0.5 mm off the body (`band_end`, C1k; before, a floor 1 mm outside the top put an end on or
      outside the panel wherever the panel lay nearer); `waistband`'s report counts the end points pulled inside the
      top's offset and those the floor leaves on the panel.
    - The UVs are the straps' stitched patch across its height (the two orange top-stitch lines run along it), the
      weights the trousers' four nearest vertices under the band by inverse distance (`blend_rows`), and a bronze
      button (the buckles' `--button-size` and material) sits on it `--band-button` 1.2 cm beyond each bib edge.
14. **The budget** (C1g). The axolotl's body alone is 41k triangles (head and gills), so the top pays:
    - its faces under the bib and the back panel go when their normal and four rays tilted round it
      (`--shell-hide-tilt` 0.6) all meet the panel within `--shell-hide` 6 cm, one ring in from the panel's edges.
      Cutting more does not pay: the body under a hole is no longer covered, so it stays;
    - the rest is decimated (Blender's collapse, mirrored in x) to `--shell-decimate` 0.32 of the arms' and 0.22 of
      the torso's faces, away from the openings (`--shell-protect`: 3.5 cm from the cuffs, 3 cm from the neck cut,
      2 cm above the hem) and from the UV seams (the torso's back centre and the sleeves' undersides, 6 % of the
      island; the set-in sleeve seam, 2.5 cm), where a big face would take the next island's stripes. Each
      decimated vertex then takes the body's weights under it.
    - The AO bake is black outside the islands: it is filled from them, and across the torso's back seam each
      margin column takes the other side's texels, so the mips and the normal map show no hairline there.
15. **The proof's close-ups in Godot.** `frames --closeups 'label@x,y,z[~Bone]/size/yaw[/pitch];...'` (Godot's
    frame: y up, the character facing +z) adds `sheets/closeups.png`, two shots per row; with `~Bone` the rest point
    moves with that bone into the pose shot (`--closeup-clip`, `--closeup-time`: a clip's worst frame, C1j). Each shot is orthographic, the view's
    height is the size, and the studio light turns with each shot's yaw. The proof's `poke.json` now names up to six
    poking vertices per clip (`where`: rest place, bone, depth).

## Our own sneakers (S1)
The Meshy shoes were about 1,600 lumpy, crooked triangles for the pair, weighted to Foot and Toes all over: in
Crouch_Fwd the Toes bone bent the toe box into folds whose light changed (it read as the texture changing).
`clothes_dress.py --sneakers` (`auto`, the default: on with `--shell`, the dungarees; `on`, `off`) builds a clean
low-top canvas pair from code in their place (`sneaker_build.py` inside Blender, the maths in `sneaker_geom.py`,
tested by `test_sneaker_geom.py`), named `shoes`, so the foot cut (step 8), the openings and the proof treat it as
before.

16. **Parametric to the foot.** Every size comes from the build's own body after the f2 move: each foot's vertices
    mostly on Foot and Toes (weights 0.5 and over) and the two bones' heads at rest. The foot's frame: u along the
    foot from its hindmost point (the Foot head toward the Toes head, flat), v out from the body's middle, z up;
    the right shoe is the left one in its mirrored frame, both built from both feet's points (`merge`), so the pair
    is symmetric. A body with other feet (a body B, a heavier build) gets its own pair from the same code. Both
    current bodies have the same feet: 25.4 cm long, 15.3 cm wide, the ball (Toes head) 22.3 cm from the heel, the
    ankle (Foot head) at 11.5 cm.
17. **The shape** (`build`, `Params`).
    - The outline: the foot's plan hull offset by `clear` 4 mm, the toes given `toe_room` 12 mm, smoothed, 30
      columns, denser at the ball.
    - The rim: the slot between the eyelet stays (`gap` 2.6 cm) from in front of the leg (`slot_rear`: the front of
      the foot's points at the stays' cap height, `stay_cap` 0.92 x the ankle's, plus `collar_clear`) to `throat`
      3.5 cm before the ball, its height the instep's top plus `instep_clear` 7 mm; round the heel the collar on
      the foot's own section at its height (the hull of the points from 8 mm under to 2 cm over it, hit from the
      section's middle toward the column, plus `collar_clear` 7 mm and `heel_clear` 4 mm more at the back), from
      `heel_collar` 0.62 x the ankle's height at the back dipping to `side_collar` 0.53 at the sides and rising to
      the stays. Each outline column meets the rim: behind the slot its section point, the others the slot's curve
      by arc length.
    - One ring grid per column: the rubber sole (a rounded bottom edge, the foxing band raised 0.8 mm at 8.5 to
      10.5 mm with its dark stripe, the top at `sole_top` 1.7 cm rising to `cap_top` 3.8 cm at the toe, the toe
      cap), a 2 mm step in to the canvas upper, 6 rows up to the rim on a quarter ellipse (`fullness` 0.8), the
      padded collar's swell, the roll over the rim and a 12 mm lining; the bottom zipped heel to toe. The tongue
      under the stays rises 1.4 cm past the top eyelets; 5 eyelets a side (6-sided rings), 9 criss-cross flat laces
      and a bow. 1,460 triangles a shoe, 2,920 the pair.
    - The texture: one surface `sneaker_canvas`, a 2048x1024 atlas painted by UV rows (the shell's v by arc length
      from the sole's join, square texels): the canvas (sRGB 226, 221, 204) with a 1.6 mm plain weave, the whiter
      rubber, the foxing stripe, two dashed cream stitch rows over the sole and one under the collar, the tread on
      the bottom, white laces, silver eyelets; a normal map from the same heights; roughness 0.85.
18. **The bend.** Behind the ball the shoe is rigid on Foot, past it on Toes, a smoothstep across `blend` 2.5 cm at
    the ball (`toes_weight`), so the toe box never folds: the sole creases at the ball. The clips' Toes bend is
    capped: `anim_sets/alien_loco.toml`'s `[toes_cap]` (bones, `max_deg` 32, `knee_deg` 6); `clothes_dress.py
    --toes-cap alien_loco` (with the sneakers) turns every Toes key about its own axis to `soft_cap_deg` (bends
    under 26 degrees stay, larger ones ease into 32). Measured on the loco build: 57.5 degrees at most
    (Jog_Bwd__s4b), Crouch_Idle 56.4, Crouch_Fwd 40.5, Jog_Fwd and the strafes 39.7; after the cap 32.0. The arms
    and every other bone are untouched; `dress.json`'s `toes_cap` lists each clip's largest bend before and after.
    The body's toes inside the shoe stay cut (step 8).
    The soles count on the floor (B1, B1b, art #196): after the cap, `--sole-floor alien` (the default; `''`: none)
    puts every ground clip on the floor with the body and the shoes measured (`alien_clip_edit.sole_floor`): the
    clips `anim_sets/alien.toml` floor-lifts and every clip it does not list (the loco set's derived actions:
    Jog_Fwd_Left, Jog_Bwd*, the strafes, the `__` variants; `ground_clips`), not Jump_Air (`false`) nor Jump_Start
    (`"ground"`). It works at the foot, not the Hips: per frame each foot's lowest sole point (the skin within
    25 cm of the floor, nearer its Foot-Toes segment and, B1i, within 15 cm of it, so a hand or a knee near the
    floor counts for no foot), a foot under the floor raised by its own need with its world
    rotation kept, the leg solved again (`raise_knee`: the thigh and shin lengths and the knee's plane kept), twice
    at most; what a straight leg cannot reach goes to the Hips at reach 0 (`hips_fallback_cm`); a re-solved Foot
    over 0.5 cm from its place (`ANKLE_MISS_FAIL_CM`; two_bone stops at 0.9995 of the leg) fails the clip, as does a
    clip still under -0.5 cm (B1i). B1 lifted the Hips by
    the sole's need instead: the heel dips up to 19 mm at heel strike, so the Hips jerked up to 18.6 mm in a frame.
    `dress.json`'s `sole_floor` holds each clip's report (`max_raise_cm` per foot, `ankle_miss_max_cm`,
    `under_2mm_frames`, `floated_frames`, `lowest_before_mm`, `lowest_after_mm`; in a no-flight clip `max_lower_cm`,
    `floated_after`, and B1k's `plant_hold_mm` (the largest hold), `plant_frames` (per foot the frames it lowers),
    `plant_unheld_runs` (the runs past the 15 cm hold cap), B1l's `plant_ease_step_mm` (the largest step a frame,
    B1m: in x, y and z, the hold's and height's ease adds to a swing frame, within 10 mm where the swing has the
    room), `plant_slide_mm` and `plant_moving_frames` (how far a
    lowered foot standing on the floor slides a frame off the ground's travel after the pass, measured on its contact
    patch's own points, and its frames over 2 mm) and
    `floor_slide_mm` (the same over every foot on the floor, the clip's own; `docs/animations.md`, the floor row)).
    The crossing shoes (B1f, B1g, art #196): after each clip's floor pass, `alien_clip_edit.feet_cross` measures the
    shoes against each other per frame: each shoe's points (the shoes mesh's vertices by their Left*/Right* weights,
    `_shoe_sides`; the nearer Foot-Toes segment gave 29 of the right heel's points to the left foot in a crouch) and
    their convex hulls (`_hull_planes`, each plane through the points' support). Along the body's side axis (the
    right hip to the left), the hulls overlap now when the left shoe would still meet the right one moved by some t in
    [-inn, out] including 0 (`cross_depth`: out and inn are the largest planted-far-side less swinging-near-side over
    the shared forward-up projection, searched on a 4 mm grid refined to 0.125 mm; `hull_slab`, `hull_gaps`, with a
    numpy twin checked against them once a clip). A frame whose overlap is over 0.01 mm (`CROSS_TOUCH_M`) and whose
    short way out is apart asks for exactly the overlap plus the clearance (`cross_need`); every other frame for 0,
    so a clip without an overlap is not touched at all (asserted; B1f's 1 cm cells counted shoes within the clearance
    and pushed the crouches 1 to 1.7 cm with no overlap). The need goes to the higher foot, or half to each when both
    stand within 5 mm (`cross_pushes`), is spread by a raised cosine over two frames each side (`cross_bump`, around
    a loop's seam), and a foot within 5 mm of the floor never slides: over each stance run its push is held at the
    run's largest and eased in the swing around it (`cross_slide_mm`: the push's range over a stance). B1i: the slide
    is measured for each pass's push over that pass's own stance runs and for the summed push over the final ones
    (`slide_max_mm`), and over 1 mm (`CROSS_SLIDE_FAIL_MM`) it fails the clip; a Foot missing its place over 0.5 cm
    fails it too. The foot moves with its world rotation kept and the leg solved again (`_raise_ankles` with a world
    offset; the knee in its own plane), the Hips untouched, three times at most; only the first pass adds the
    clearance, a later one asks for the overlap still left (B1i: B1g asked for the clearance again on every pass);
    being across, the push leaves the soles where the floor pass put them. A crossed-over step (the short way out is across, the shoes' centres on the wrong sides, or a push
    over 4 cm, `CROSS_MAX_M`) is not pushed apart: its higher foot, when in the air, is lifted by the vertical overlap
    plus the clearance (`cross_lifts`), up to 4 cm; Strafe_Left__s4b's hop has the feet in an X at one height on one
    frame (11 to 14 cm either way), the clip's own crossing, left as it is. Measured on B1e: Walk, Jog_Fwd, Sprint and
    the crouches never overlap; his Jog_Bwd clips do, 8 to 14 mm on one frame each. The clearance is `cross_out_cm` in
    `anim_sets/alien.toml` (0.5 cm in `[defaults]`, which also covers the clips it does not list; no key: no pass).
    The report's `cross` per clip: `overlap_before_mm` / `overlap_after_mm` per frame, their maxima and frame
    counts, `push_cm` per foot and frame, `push_max_cm`, `lift_max_cm`, `slide_mm` (the final stance runs per foot),
    `slide_max_mm`, `zero_push`, `crossed_frames`,
    `passes` (each pass's overlapping frames and largest need), `ankle_miss_max_cm`.
19. **The report.** `dress.json`'s `sneakers`: the triangles, the foot's measures, the rim's heights, the slot and the
    foot's clearance (each foot vertex's signed distance to the shoe along its normal: those over the rim, the
    ankle, count as outside).

S1's raw output is under `<raw>/2026-10-28-alien-clothes-m1/s1/` (`r<n>/dress`, `proof`, `godot`,
`render`).

### The sneaker as on the concept (E1j)
S1's pair read as flat slippers or clogs with a tiny bow (the fresh critic and the engineer). The cause was the shape,
not the parts: the stays' rim followed the mitten foot's own instep (flat and tall), the slot was clamped to 4 cm
behind the throat, so the five eyelets sat in 1.8 cm under the bow, and the toe box was a flat roof at the instep's
height. The concept (`2026-10-28-alien-clothes-s1/ax_overall`, `s1b/ch_overall`) is a classic low-top canvas
sneaker. What changed (`Params`; the S1 values above are superseded where they differ):
- **The lace line.** The stays' rim no longer follows the foot (`stay_z`): it is a straight `lace_line` from
  `throat_rise` 3.2 cm over the toe cap's top at the throat to the collar's front corners (`stay_cap` 1.04 x the
  ankle's height plus 7 mm). The foot's skin under the collar's plane is removed by the dress anyway, and the toes
  that poke through a lower vamp are cut by the dress's through-the-wall rule (step 8), so the shoe's shape no longer
  has to wrap the foot's tall mitten toes.
- **The slot** starts `throat` 6 mm before the ball (the lacing reaches the toe cap's back) and is at least
  `slot_min` 5.5 cm long; `gap` 3 cm; 5 eyelets a side from 7 mm behind its front to 10 mm before its rear, each
  lace leaving its eyelet on the hole's slot side so the dark ring shows; laces 5.2 x 2.6 mm; a larger bow with
  four-point tails.
- **The collar** higher, the hem's turn-up sitting on it: `heel_collar` 0.95, `side_collar` 0.82; padding `pad`
  6 mm.
- **The sole** thicker: `sole_top` 2.8 cm, the foxing band at 13.5 to 18.5 mm with a 2.4 mm navy stripe (sRGB 33,
  43, 84), a grey outsole edge under it and a fine grey line along the rubber's top edge; `toe_spring` 7 mm (the sole's
  front lifted off the floor, `toe_spring`).
- **The rubber toe cap** is painted over the upper's front (`toe_cap_arc`, `Params.toe_cap`): its edge 4 cm up the
  upper at the tip, a U from above reaching 7.5 cm back along the sides, the rubber white with a grey edge line and
  a lip in the normal map; the sole's own rise at the tip `cap_top` 4 cm.
- **The last:** the toe narrower than the ball (`taper` 0.3: v x (1 - 0.3 s^1.5) ahead of the ball, s 0 at the ball,
  1 at the tip); `fullness` 0.75.
- **Colours:** canvas cream sRGB 227, 219, 196, rubber 251, 251, 249, dark eyelets 51, 54, 61 (they read as dots, as
  on the concept), laces 244, 241, 235; the eyelet stays' stitched edge 13 mm under the slot's rim.

The topology is S1's (1,476 triangles a shoe, 2,952 the pair). The shoe sheet (`tools/out/dress/e1j/shoe_sheet.py`, a
Blender script: per character the concept's shoes over six Cycles views of the left shoe alone, built on the loco
build's feet) is the quick loop: about a minute for both characters.

### Crisper and fitted clean (E1j2)
E1j's sneaker still read as a soft, inflated blob beside the concept, and skin showed at the throat and through the
vamp. The shoe no longer grows round the mitten foot: the dress makes room inside instead.
- **Room inside (the dress, `clothes_dress.py`).** After the collar's plane cut (E1e), the foot's skin ahead of the
  tongue's back (the instep under the laces, the ball under the vamp) is flattened onto that vertical plane, under
  the tongue's top, easing out over `--collar-band` above it (`collar.flattened_front` in `dress.json`). The plane
  comes from the shoe: `sneaker_geom.tongue_back_u` less `FRONT_CLEAR` 3 mm, stored per side on the `shoes` object
  (`front_Left`, `fwd_Left`, `front_top_z`). The leg's skin left is then shrunk inside the walls as before, the
  shrink easing out over `--collar-band` 3 cm over the rim (1.5 cm left the leg wider than the collar just over it:
  teal shards over the collar's top edge, d32).
- **A slimmer last.** `slim` 0.8: the plan's width about its middle line per u (`slim`), from x 1 at the ankle
  (the heel cup keeps the leg's room) to x 0.8 at the ball and on, the length kept; `taper` 0.34, `toe_room` 8 mm. The collar's rim is kept `rim_in` 5 mm inside the outline (`inside_by`), so the
  walls never flare out over the leg; the leg is shrunk inside instead.
- **Crisper upper.** `fullness` 1 (no inflated toe box); the collar's padding only round the collar, easing off over
  2.5 cm before the slot's rear end, so the stays stay flat and the edge at the laces is crisp.
- **Tall foxing, two navy lines.** `sole_top` 3.6 cm, `cap_top` 4.6 cm; the lower navy line on the band at 9.5 to
  14.5 mm, the upper one 6 mm under the rubber's top (`STRIPE_HI_MM`).
- **A defined toe cap.** The upper's first row lies on the cap's edge wherever the cap reaches past a tenth of a row
  (`row_ks`), so the edge is a mesh edge (no zigzag of a painted curve across big quads), stands `cap_lip` 1.2 mm
  proud and is painted a darker grey line.
- **Panels.** The vamp's seam with the quarters (`seam_cols`, `seam_back` 4 mm behind the slot's front): a shadow
  line and a stitch row, foot line to rim.
- **The tongue and laces.** `gap` 3.4 cm; the tongue just under the stays' rim (it shows between the laces), rising
  `tongue_rise` 1.6 cm over the top eyelets and leaning back `tongue_lean` 0.3 of that; the laces 3.6 x 3.2 mm cords
  arching `lace_arch` 4 mm over the tongue.
- **Heights.** `heel_collar` 1.12, `side_collar` 1.02, `stay_cap` 1.10 (x the ankle's height: the trouser hem's
  turn-up rests on the collar, as on the concept), `throat_rise` 3.6 cm.

Same topology, 2,952 triangles the pair. Raw output: `2026-10-30-alien-dress-e1/d32/` (`sheet/s7`, `s8`, `dress/`,
`proof/`, `look/`, `side/`) and `d33/` (the final: `sheet/s9`, the same folders); drivers `tools/out/dress/e1j2/` (`sheet.sh`, `dress.sh`, `closeout.sh`, `chain.sh`: sheet, dress and
close-out in one background run).

### The last polish (E1j3)
E1j2's sneaker read as the concept's up close, but a teal band showed between the chameleon's collar and turn-up
(jagged at the front corner), the heel was a square box from behind, the toe box flat on top, the sole's outline
faceted at the toe and heel, and at full-body distance the shoe was one pale blob.
- **The turn-up rests on the collar (the dress).** `--hem-rest` m (the drivers pass 4 mm): round each trouser leg,
  in 24 angle bins about the hem's middle, the hem's lowest point goes down to the shoe's highest point in that
  direction (the collar at the back and sides, the tongue in front) less `--hem-rest`; never up, at most 4 cm, a
  missing bin taking its neighbour's, smoothed round the circle (`clothes_fit_geom.hem_drops`). The hem was higher
  at the front and outside than at the back, so one drop by its lowest point (d34) closed nothing. Each garment
  vertex moves by its angle's drop: the whole turn-up up to 7 cm over the hem's lowest point, easing to no move over
  the next 15 cm up the shin (`hem_shift`). `dress.json`'s `hem_rest` holds each side's hem height and drops;
  `heel_rim_z` (the collar at the heel's back) is stored on the `shoes` object. The collar's side dip is shallower
  (`side_collar` 1.02 to 1.05).
- **A round heel cup.** The collar's rim round the heel is pulled in `heel_in` 1.2 cm (easing out toward the slot's
  rear end; the dress shrinks the ankle inside it, as for the slim last), the heel's walls lean in from low
  (`heel_wall` 0.5) and the plan narrows to `heel_slim` 0.82 at the heel's back (`slim`'s `heel`); the collar's
  dip now starts at the heel's back, not at the ankle. From behind the heel tapers up instead of a box.
- **Rounder walls, a domed toe box.** `wall` 1 to 0.85 (the walls lean in lower: no vertical sides under a flat top from
  the front; 0.72 let the chameleon's right foot through the side wall by 29 mm in Jump_Start, d34); the toe box's rows ahead of the ball are raised up to `dome` 1.2 cm at mid-height
  (`column_shape`, `_ring_point`'s `dome`: none at the join and the rim, so the toe cap and the laces stay).
- **No facets.** `around` 30 to 40 columns, spent where the outline turns: `resample`'s `bend` 1.5 weights the
  arc length by the curvature (`curvature`, x 3 cm, at most x 3), so the toe and the heel get the new columns. The
  outsole's bottom edge is rounded `sole_round` 5 mm.
- **Reading at full-body distance.** The canvas a touch greyer (sRGB 214, 207, 186), the rubber white as before;
  the navy lines darker and bolder (`STRIPE_MM` 3.4, the upper line 3.2 mm); the rubber's top edge line darker;
  the laces whiter and the eyelets darker.

3,532 triangles the pair (+580, all in the visible columns). Raw output: `2026-10-30-alien-dress-e1/d34/`
(`sheet/s10` to `s12`, a first dress) and `d35/` (the final: `dress/`, `proof/`, `look/`, `side/`); drivers `tools/out/dress/e1j3/` (`HR` sets
`--hem-rest`).

### The low collar (E1k)
A fresh critic on d35 found a dark wedge on the upper thigh in Walk, a shoe that read as a tall block against the
concept (its collar high at the heel and sides, into the turn-up), small eyelets and thin laces at game distance, a
throat tear in Crouch and teal skin at the ankle.
- **The thigh wedge is the arm's shadow, not the garment.** A ray probe on d35 in Walk (`tools/out/dress/e1k/
  wedge_probe.py`: from three cameras in front of the hips, the first hit per ray) finds almost no back faces
  (0 to 5 of about 3,800 trouser hits per view, none on the thigh), so no inside or crumpled face of the side opening
  shows. A shadow ray from each trouser hit toward the approved key light (`look_presets.json`, at (-2, 3.2, 3)) is
  blocked by the body (the swinging hand and forearm) for 300 to 480 hits in Walk f5 and f27 and none in the bind
  pose. A Cycles render with one sun at the key's direction (`sun_probe.py`, `d36/sun/`) draws the same wedge.
  With the key at 3.0 and the fill and ambient at 0.12, that shadow on dark denim is near black: a look question
  (the fill or the shadow's softness), not a fit fix.
- **The low collar.** `heel_collar` 1.12 to 0.96 (the heel tab), `side_collar` 1.05 to 0.84 (under the ankle bone),
  `stay_cap` 1.10 to 0.95 (the collar's front corners). The turn-up stays at the fit's own height (`--hem-rest` is
  off again), so a band of ankle shows between the collar and the turn-up all round, as on the concept. d36 tried
  0.90 / 0.76 / 0.92: the rim then sat where the ankle widens toward the heel, and the skin eased out over it in
  teal fins.
- **The ankle over the low collar.** `--collar-keep` 6 to 9 cm (the plane rule owns the skin up to this far over
  the rim's top, so it still reaches into the turn-up and its cut edge stays hidden there; at 6 cm over the lower
  rim the skin's top edge showed jagged inside the turn-up, d36) and `--collar-band` 3 to 4.5 cm (the shrink into
  the collar eases out over more).
- **Eyelets and laces read at game distance.** `eyelet_r` 3.3 / 1.7 / 0.9 mm to 4.6 / 2.4 / 1.2 mm (`eyelet_in`
  7.5 mm), `lace` 3.6 x 3.2 mm to 5.2 x 4.0 mm.
- **The axolotl's "R top" close-up** looked from between the legs (yaw 20, pitch 60); it now looks from the front
  outside (yaw -40, pitch 50; `tools/out/dress/e1k/frames.sh`).

Raw output: `2026-10-30-alien-dress-e1/d36/` (the probes, `sheet/s13`, the first low-collar dress) and `d37/` (the
final); drivers `tools/out/dress/e1k/`.

### The close-up leftovers (E1l)
- **Specks on the collar (partly fixed).** Skin with the shoe's wall beside it at its own height (a horizontal ray
  from the leg's axis meets the shoe) now counts as under the rim, wherever its nearest rim point in xy lies
  (`--collar-beside`, on by default). The collar's height changes fast between the heel and the side, and that skin
  was eased out through the padding. The speck probe (`tools/out/dress/e1l/speck_probe.py`) found 20 face points
  per leg on the chameleon, 13 on the axolotl, at z 0.10 to 0.11; the d39 close-ups show the outside clean and small
  remnants at the back.
- **The ankle's front edge (not fixed).** Two leads were tried and neither moved it:
  - the collar region also takes the ankle's skin within `--collar-ankle` (8 cm) of the leg's axis. The rim's xy
    reach (12 to 13 cm) already held all of it: 0 vertices added;
  - the instep's flattening onto the tongue's back now eases out over `--front-band` (1.5 cm, was the 4.5 cm
    `collar_band`) with a soft ramp across the plane (`clothes_fit_geom.soft_flat`, `--front-soft` 1 cm).

  The probes (`fold_probe.py`, `front_probe.py`) find no open edge and no inverted face on the ankle between the
  collar and the turn-up, and from the front they meet only the shoe up to z 0.12 and the skin from 0.12 to the
  turn-up. So the vertical edge in the L front close-up is probably the turn-up's inside beside the ankle, not a cut
  in the skin. That is not proven.
- **The toe crease ahead of the lacing (no visible change).** The shoe's Toes weight's blend now starts
  `crease_gap` (3 mm) ahead of the throat's front end (`sneaker_geom.crease_u`), never behind the ball, so the
  lacing stays on Foot. The Crouch tear beside the laces and the crumpled laces still show in d39.

Raw output: `2026-10-30-alien-dress-e1/d38/` (the specks and the region) and `d39/` (the final); drivers and probes
`tools/out/dress/e1l/`.

### Shorter, with near-black lines (art #199 r12 J)
The engineer read the M8's r11 pair as "long, flat and pale". `clothes_dress.py --sneaker key=value,...` sets any
`Params` field (a tuple's parts joined by `/`) and the paint's sRGB colours by name (`canvas`, `stripe`, `edge`, ...;
`sneaker_build.configure`), so a garment's recipe carries its shoe. `Params.toe_len` scales the forefoot ahead of
the ball (after `toe_room`): a long mitten foot's shoe then ends close to the toes, as the concept's does; the toes
past the tip are mostly Toes and the dress cuts them (`in_shoe`). The M8 dungarees' recipe: `toe_len` 0.7 (the
outline 33.0 -> about 31.5 cm; 0.58 put the toe cap's rise behind the throat and tore the lacing's front),
`cap_top` 5 cm, `cap_reach` 3.5 cm, the painted cap reaching 5 cm back, the canvas sRGB 235, 227, 214, the two
foxing lines and the outsole's edge near-black (26, 26, 31 and 77, 74, 74), as the concept's re-read in
`specs/dungarees_m8_dims.toml` (`[dims_shoes.rim_z]` `concept`).

### A round toe, steel grommets, flat laces (art #199 r12 K)
Beside the concept the J pair was a doorstop: a straight front in plan (the squashed hull), a tent-shaped vamp (the
toe box's columns fan to the throat, so the section between them is straight), hexagonal dark dots for eyelets and
the tongue's front corners poking through the vamp as white wedges. New `Params`:
- `toe_round` (m) and `toe_round_n`: the plan's front remade as a superellipse from both sides' widths, never
  starting behind the ball (`round_toe`; the ball's width, the shoe's widest, is kept);
- `toe_full`: the fullness ahead of the ball (`column_full`): under 1 the toe box's columns rise first and then run
  in, an arch in section;
- `eyelet_seg` (8): round grommets with a rolled top and a sunk dark hole; the paint shades the top from
  `EYELET_HI` (outer edge) to `EYELET` (cold steel) by the UV bands `sneaker_geom.EYELET_V`, the hole `EYELET_HOLE`;
- `tongue_front`: the tongue's front end behind the slot's front, narrowed to the slot there;
- `bow_seg`: the bow's loops round (5 points read as pentagons).

The M8 recipe adds `toe_round` 9 cm, `toe_full` 0.4, `dome` 2.4 cm, `taper` 0.24, `cap_top` 4.2 cm, the painted cap
4.5 cm up and 7 cm back with a 3 mm lip, `throat` 2 cm (a longer vamp), flat laces 7.2 x 2 mm, grommets 5.8 mm,
`heel_collar` 1.0, `side_collar` 0.88, `pad` 8 mm and a warmer canvas (sRGB 237, 227, 207). A shoe costs 2,130
triangles (J: 1,766; the grommets +300, the bow +64).

### The form from the concept's traced profile (art #199 r12 L)
K's settings still made a long, flat, tall-soled boat: settings tuned one at a time cannot hit a shape nobody
measured. The concept's near shoe's side silhouette is now traced by hand in the spec (`[shoe_profile]` in
`specs/dungarees_m8_dims.toml`: the `top` line from the toe over the toe cap, the vamp, the lacing, the collar's dip
and the heel tab; the `bottom`; the rubber's `sole` line; in the concept's pixels, with the camera's `elev_deg`).
`tools/blender/sneaker_profile.py` (no bpy, `test_sneaker_profile.py`) normalises it by the shoe's length and
does two things:
- **the drive**: `--sneaker profile=specs/dungarees_m8_dims.toml` sets `Params.profile`, and `sneaker_geom` takes the
  heights from the trace at the shoe's own length (`span`, `prof_z`): the rubber's line (`prof_sole` x the trace's,
  the toe spring added), the opening's rim (`rim_prof_z`: the top less `prof_lace` along the stays, where the laces,
  the bow and the tongue fill the line, less `prof_collar` round the collar), and the toe box (`dome_column`: each
  column ahead of the throat lifted onto a height field, the trace's top over the rubber shaped across by a
  superellipse quarter of run `dome_r` and exponent `dome_n` in from the outline: a round shoulder and a flat crown,
  no ridge where the columns meet; eased in over the 3 cm before the throat). `cap_top`, `throat_rise`,
  `heel_collar`, `side_collar` and `stay_cap` no longer set those heights when a profile is given;
- **the check**: `overlap` projects the build's near half and middle (v >= -2.5 cm: the concept's ankle hides the
  far collar) from its outside, looking down `elev_deg`, boxes it to the length and compares it with the traced
  polygon on a 0.5 % grid: the IoU, the cells extra and missed, the top's mean difference in five bands along the
  length (+: the build taller); `overlay_png` draws both masks (grey both, blue the build only, red the trace only).

Parts as geometry: `seam_ridge` pushes the vamp/quarter seam's column out (a ridge line from the sole to the first
eyelet), `front_lining` shortens the lining's roll round the slot's front (0: straight down, no flap over the
tongue); the grommets are bigger (`eyelet_r`, `eyelet_in`) with a brighter ring (`eyelet_hi`, `eyelet` paints).

### The last, the toe cap, the throat, the collar roll (art #199 r12 M)
- **Width and the lacing's line.** The plan was the foot's hull narrowed by `slim`, whose slice middle came from the
  hull points within 1 cm of each point: on a hull's sparse points mostly the point itself, so nothing narrowed. The
  M8's forefoot splays 16 cm out from the Foot-Toes axis (the frame's v = 0, where the slot runs) and 4 cm in: a
  20.3 cm wide plan with the lacing on its medial edge, a slipper in 3/4. `last_k` > 0 uses `last` instead: each
  slice (`slice_v`, the polygon's crossing) scaled about its own middle by `last_k` from the ankle to the ball, and
  `straight` pulls the forefoot's middles onto the axis. The recipe's 1.08 and 1 give 16.2 cm across, the concept's
  16-17, with the lacing down the vamp's middle. The foot under it is cut by the dress (`in_shoe`, `through_shoe`).
- **The toe's tip.** `nose` keeps the rubber's line under the trace's top at the tip (there the trace's sole line
  climbs to its top and the rows folded); in the recipe the toe cap's lip is 0 and its arc 2 cm, so the cap is a
  smooth white rubber nose over the front rather than a squeezed lip.
- **The throat's flap.** It was a hole: vertical rays over the slot's front (`tools/out/s12/m/ray.py`, the top face
  per plan point) hit the sole's `bottom` between the tongue's front end and the vamp's rim at the slot's round end:
  the inside seen. `tongue_front` -0.016 brings the tongue 1.6 cm ahead of the throat, under the vamp's rim. The
  medial upper's faces turned down at the throat (the outline's medial edge inside the slot's half-gap) went with
  the centred last.
- **The collar roll and the quarter's step.** `roll_r` adds a round tube (`roll_seg` sides) along the collar's rim
  from one slot corner round the heel to the other, its radius easing to nothing over `roll_ease` before the slot;
  `quarter_step` stands the quarters out over the vamp at the seam (a step, where `seam_ridge` is a ridge).

C1's raw output is under `<raw>/2026-10-28-alien-clothes-m1/c1/` (`cloth/`, `body_f2/`, `fit/`, `dress/`,
`proof/`).

## Bodies by drawing (D2, art #196)
Bodies A and B are drawn in mm from their approved concepts before any 3D (the crystal's route, `docs/props.md`):
`tools/blender/body_dims_probe.py` (headless Blender, read only) dumps body A's rest; `body_dims_measure.py` (plain
Python, `body_dims_geom.py`) measures each concept's front, side and back per pixel row into
`tools/blender/body_dims/<A|B>.toml` (the trunk every 10 mm of height, 5 mm across the neck, chest and crotch; the
arms and legs on their own axes; hands, feet, B's chest rounds; the neck ring); `body_drawing.py` draws the sheets.
The scale puts the concept's neck-ring line at the body's ring and the sole at 0; one height map pins the crotch to
the body's. The side view is aligned on its edges as drawn at the crotch + 60 mm onto body A's mid-depth there.
Where a hanging limb forms the side view's edge, the tables write "-", never an interpolated or a limb's value: the
hand at the front (`front_y` and `depth` over `body.side_hidden_z`) and, from under the armpits down to where the seat
comes out behind it, the arm at the back (`back_y` and `depth` over `body.side_back_hidden_z`; `back_hidden` finds it
by the crease the back shows behind the arm). A key depth there is drawn at the nearest measured height within
20 mm, labelled "AT", or written "-". The standard neck ring: `docs/decisions/2026-10-29-neck-ring.md`.

## Bodies built to the drawing (D3, art #196)
The smooth body (S4b) is deformed station by station to its table, keeping its surface, topology, weights and
four-digit hands: `body_fit_blend.py dump` (headless Blender) writes the body's vertices, weights, edges, bones and
open loops; `body_fit_run.py` (plain Python, `body_fit_geom.py`) fits body A to `A.toml` and writes B's rest skeleton
from `fit.toml`; `body_fit_blend.py apply` saves the fitted `.blend` (`--foot-table`: the new forefoot) and proves it
(`apply.json`, with every bone's rest turn against A's held to the contract's `rest_turn_max_deg`);
`body_fit_review.py` draws the whole-body gate's sheets (four sides with the concept's outline, and the close-ups).
The rules, in `body_fit_geom.py`'s docstring:
- the trunk's x scales about the midline to the front width, the front half of y to `front_y` and the back half to
  `back_y`; above the armpit x stays (the T arms) up to the neck, whose widths come back from 75 to 60 mm under the
  ring; the 30 mm under the ring blend back to the body and the ring's 24 vertices stay exact;
- the legs per height about each leg's own middle (our legs stay vertical; the concept's splay is not copied); the
  arms along |x| on the T rest, eased in past the arm's root (the 10 to 70 mm past our armpit, whose stations are not
  comparable with the concept's hanging arm); the hands and feet as they are;
- the targets and ratios are smoothed along the body (20 mm; 6 mm over the neck and under the armpit), because the
  tables step in whole pixels and per-station ratios ripple the surface in bands;
- `fit.toml`'s `keep_front` zones keep the body's own front where the concept's side view shows the hand, not the
  body (A: z 640 to 1000, easing over 60 mm at the ends).

The check is the overlay error per station, built minus table (`errors.md` beside each fit): within 5 mm on the
trunk and 3 mm on the limbs; stations left alone by rule are listed with their rule, not counted.

Body B (D3b) is A's fitted mesh on B's rest (B1's `deform` with `fit.toml`'s joints), then:
- the hands and feet: A's (our size, the engineer's answer) scaled per axis by the two tables' B/A ratios
  (`body_fit_run.limb_scales`: hand 0.960 long and 0.878 wide along and across the Hand bone, foot 0.850 long and
  0.911 wide about the ankle), never set by hand; the mesh per axis, the bones only along their own directions
  (`keep_directions`: the heads where the mesh's joints go, each bone keeping A's direction, so none turns);
- the fit to `B.toml` with her chest rounds (`chest_of`) and the neck base: her concept's shoulder line is 8 mm under
  the ring, so above the armpit her widths stay the body's up to the ring and the 60 mm under the standard ring widen
  into a smooth slope (`fit.toml`'s `neck_base`; right under the ring `neck_tangent` sets the outline since D3f, see
  below); the ring row down to the shoulder line is left out of the error table by rule;
- our armpit is the table's but at least 25 mm under the arm's lowest vertex (`ARMPIT_GAP`): B's concept armpit sits
  higher than our arm's root on her rest, and the widths between are marked "arm root", not counted.

A table's "-" (a hanging limb forms the side edge) is never a value: there the fit keeps the body's own shape, moved by
the error at the band's measured ends (`fill_gaps`).

D3c replaced the toes: projecting them onto their hull (D3b's `--round-toes`, removed) left slits, flaps and holes
twice, so `apply --foot-table
<body_dims/X.toml>` cuts each foot along one plane 30 mm behind its Toes head (moved back in 5 mm steps until the cut
is one loop) and grows a new closed mitten front from the cut's own vertex loop (`body_feet_geom.forefoot`): rings
scaled from the cut's section to the table's foot length (from the kept heel), width and toe height, rounded as a
superellipse in top and side view, the sole flat until the front turns it up, a fan to one tip vertex; the cut's
loop is shared (no seam), weights from the old toes' nearest vertex (Foot and Toes only). A Taubin smoothing evens the
front and 45 mm behind the cut, a plain one fills the ankle front's fold (S4b's own). The bone rest is applied first,
so B's cut sits at her Toes. The topology changes under 0.25 m only: `apply.json` proves every vertex above it is the
fit's (`off_feet_verts`, `fit_vs_built_off_toes_max_m`), the ring found again by position.

The neck base (D3c): the fit's front and back met the ring's only inside the 30 mm lock and drew a collar ridge with a
step at the ring. Over the 60 mm under the ring (`NECK_JOIN`) they now follow one cubic slope from the fit's value
and slope to the ring's own front and back (`neck_join`, clamped so it never overshoots); these stations are "neck
taper" in the error table. Since D3f the outline right under the ring is `neck_tangent`'s (below): body and head meet
at the heads' flare angles, not vertically (`docs/decisions/2026-10-29-neck-ring.md`, "Join"). Under the armpit the front and back are smoothed over 12 mm
(`SIGMA_FB_ARMPIT`), not 6 like the widths (the chest line at the armpit's height), and B's chest rounds' depth is
smoothed along z over 15 mm (`CHEST_SIGMA`; its kink at the crease drew a line under the rounds).

### D3d to D3g: B's shoulders, the neck join, the feet
`body_fit_run.run_fit` runs, after the two station passes, each step `fit.toml` names for a body:
- `arm_follow` (B, D3d): her concept sets the chest up to 50 mm ahead of A's on the same ring, so each pass moves the
  arms by the trunk's centre shift over the armpit (`body_fit_geom.arm_dy`); the shoulder chains (the Shoulder to
  the fingertips) then move rigidly in y by the arms' mesh move, every pass and refit together (`arm_shift_mm`,
  `arms_moved`), so her arm mesh sits on its bones as A's does (`arm_offsets`, within 1 mm in y);
- `girdle` (B, D3g): the trunk outside |x| 60 mm takes the arms' move too, easing to all of it at the shoulder joint
  and from 60 mm under the armpit up (`girdle_share`): the trunk no longer shears past the arm root (the diagonal
  crease from the neck base to each armpit);
- `shoulder_lift` (B, D3d and D3e): her shoulder tops raised half way to her concept's slope against a smoothed
  envelope, then Taubin rounds over the band;
- `relax` (both, D3f): the fit's moves diffused over the mesh (`relax_moves`; the ring, hands and feet keep theirs),
  where the station maps meet; then `refits` rounds of one pass and a shorter diffusion;
- `neck_tangent` (both, D3f and D3g): the body leaves the ring at the heads' flare angles (22 side, 17 front, 18.5
  back degrees) over 10 mm, then eases into the trapezius over 35 mm; the head side flares into the ring over 70 mm
  (`neck_flare_morph`), one continuous neck (the ring ADR's "Join");
- `shoulder_round` (B, D3g): 12 plain Laplacian rounds on her girdle's front corner (`shoulder_share`);
- `chest_trim` (B, D3e): the chest rounds' apex brought to the table.

The feet (D3g): `apply`'s new forefoot (`body_feet_geom`) also gets an instep, the mid-foot lifted 7 mm and 8 %
narrower halfway between the cut and the ankle (`body_feet_geom.midfoot`; `fit.toml` `[feet]` `instep_lift`,
`midfoot_narrow`); D3f raised the sole's outer edge by up to `sole_round` mm (`sole_edge_lift`). B's rest: each bone
keeps A's rest direction (`rest_turns`: B's largest turn is the Neck's, 0.38 degrees, from the ring's height);
`body_fit_run.py` exits 1 above the contract's `[body_types.B] rest_turn_max_deg` or an arm offset over 1 mm, `apply`
above it again from Blender's rest matrices.

### Body B for M8: the axolotl (after the D: loss)
No body-B GLB survived the D: loss. The recovered axolotl (`<raw>/recovered/artifact-Ff1dvJw6uG541Z6qvTnNcT/glb/
axolotl.glb`, 2026-10-28, "Alien Bodies A: Step 1") is her head welded on her own refit body (`alien_body.py`'s
`axolotl_h5` targets: the ring at the standard 1.390 m, 11,537 body positions), not on the M8 chameleon's body
(`chameleon_a`: the ring at 1.443 m, 14,526 positions): the two share no vertex position, and S4b's
`alien_body.blend` is lost, so B cannot be "A's mesh" of M8's A without a new head weld. The route (M8 step 1): D3's
fit run on her own body, her head kept on it:
`python tools/blender/body_b_run.py [--out <raw>/body-b-m8]` (`body_b_axolotl.py split`, `body_fit_blend.py dump`,
`body_fit_run.py`, `body_b_axolotl.py build`):
- her body is cut out by material and position (the bridge to the head left out, so its one open loop is the weld's
  body side, 95 vertices at 1.390 m), fitted to `A.toml`, then to B's rest and `B.toml` (worst stations 6-8 mm at the
  waist side and the seat crease);
- the head, the gills and the bridge's head side move rigidly by the ring's mean move (0, 0, -65.3 mm): never
  reshaped; the body's normals come from the fitted body, the head keeps its own, and over the 3 cm under the ring
  her own normals blend into the fitted body's (`RING_BLEND_M`; the fitted body's open edge leaned its normals out
  and lit a seam line round her neck, art#415);
- the hands (art#415: fins at her wrists, her fingers squeezed and crossed): the arm stations' section scale ends
  before the wrist (`fit.toml` `wrist_keep = { top = 10, span = 80 }`: full scale up to 90 mm above the wrist joint,
  none from 10 mm above it; it used to fade out over the 40 mm past the wrist, scaling the thumb's root and the
  palm's heel), and the relax keeps every vertex whose hand share is over `hand_min = 0.5` fixed; `build --fingers
  bake` bakes her fingers onto his finger bones' rest turns (each finger bone posed, parents first, to his rest turn
  at its posed head, the mesh and its normals baked, the bone's rest set to the posed one: a bone-local key then
  bends her finger about the axis it bends his; his turns on her own finger shape rotated her fingers about foreign
  axes and crossed them in his curls); `--ankles his` (the default) sets the Foot's share of each ankle-band vertex's Foot + LowerLeg
  weight to his at the same height over the joint scaled by her leg ratio (`HIS_ANKLE`: hers went 0.80 to 0.30 in 3 cm, his
  0.58 to 0.24 in 4 cm; her ankle's front folded into a crease in Jog); `part-check` (`docs/godot.md`) measures all three;
- B's rest: the fit's joints, the Head and its children moved with the head, and every bone the chameleon has takes
  the chameleon's rest direction and roll (the clips' rig), so a bone-local key means the same on both and
  `rest_turn_max_deg` against it is 0. `body_fit_run.py` itself exits 1 on her own rest (the Neck 9.1 degrees off her
  H5 rest, the arm offsets 1.4-1.8 mm against the 1 mm S4b's B held), which the build replaces;
- the clips: the chameleon package's 18 (with the posture fix) on her armature, the Crest channels dropped (her
  gills are her spring bones, never keyed), carried by the leg-fit rule (`alien_leg_fit.fit`, mode ik, the donor the
  chameleon's armature, `leg_fit_bob` from `alien.toml`): her legs 0.738 m against his 0.892 (0.828). The NLA
  tracks carry them to the GLB (an action only in `bpy.data`, its slot named for another armature, is not exported);
- after the build (art#415 round 3), each a Blender script on the previous step's `axolotl_b.blend`:
  `body_b_chest.py --settings body_dims/chest_b.toml --variant <a|b|c>` (her chest to the concept C3S: the relief
  smoothed, the hollows round the old pec mass filled, the collarbone's knob smoothed, two rounds added: a and c
  round 3's bells, b since the profile fix (2026-12-04) two ellipsoids the body is brought forward to, tipped up for
  Idle; reports the side profile, the rounds' swept volume and any folded triangle), `body_b_throat.py --ring-z 1.3247` (the pale throat faded under the ring),
  `body_b_neck.py` (the throat's side edge softened, the weld's collapsed-UV speck fixed), then `alien-posture` and
  `alien-package`. A garment for body B is fitted on the chest variant the engineer picks
  (`docs/decisions/2026-10-29-body-types.md`, round 3).

## Dressing D3's bodies (E1 to E1i2, art #196)
- **The heads** (E1): `alien_char_build.py --neck-band flare` (from `alien_char_run.py --neck-band flare`) flares the
  head's neck into D3's ring over 70 mm with `body_fit_geom.neck_flare_morph`, then the 8 mm bridge and the seam
  smoothing; the 30 mm smoothstep band stays the default for the old bodies.
- **Per-body fits** (E1): A11 and B13 differ in topology (the feet's cut), so each gets its own
  `clothes_fit.py --body` base fit (no `--female`; her fit has no chest hug). `pick_facing` skips zero normals.
- **The cut planes from the bones** (E1b): `clothes_dress.py --planes bones` sets the top's and the garment's planes
  from the character's own bones (`clothes_shell.body_planes`): heights (`--waist`, the bib's top, the back's apex,
  the crew neck, `--arm-z`) mapped linearly from the old body A's torso (Chest 1.028 m to Neck 1.339 m) to the
  body's, `--seam-x` moved with the upper arm's root, `--arm-axis` through the upper arm's head, and the cuffs
  `--cuff-back` (35 mm) in from the hand bone's head. The old fixed planes (`--planes fixed`, the default) put B13's
  cuff past her wrist (her sleeve covered the hand, the proof's 64 mm pokes) and A11's on the thumb's root.
- **A garment's own waist** (M2c): `--waist-z` puts the waist plane at that height instead of the bones' (the other
  planes stay from the bones). The m2 dungarees' band edge on B13 sits at 0.896 to 0.932 m, under her bones' 0.954 m:
  between the two the Meshy shirt texels stayed beside the bib (a grey crumpled shard by the hip button). With
  `--waist-z 0.93` the built band covers 0.898 to 0.93 m; the top's hem goes down with it (`--shell-hem 0.92`), or the
  body shows between the band and the hem. The m2 map's plain denim for the straps and the `--plain` boxes is
  `--strap-uv 0.5957,0.6172,0.5425,0.5879` (a 44 x 93 texel window inside a leg island, sRGB std 0.002; the default
  rectangle lies on an island's edge there: the straps' black hexagons). Its turn-ups' grey herringbone texels and
  the hips' side openings, front and back, get plain denim from `--plain` boxes (`0,0.3,-0.3,0.3,0,0.19`,
  `0.108,0.25,-0.25,0.05,0.82,0.95` and `0.12,0.25,0.05,0.25,0.82,0.95`); `--waistband 0.038,0.015` laps the band
  further over the trousers' ragged top. Its denim is already a dark indigo (legs sRGB 0.066, 0.125, 0.198): E1's
  `--denim-gain 2.15,2.15,2.1`, tuned for the old near-black bake, made it a light mid blue; `1.05,1.3,1.25` brings
  the High look's legs to the turnaround's (measured on the comparison sheets: render/turnaround in linear light).
- **The skin the garment hides follows it** (M2d): `--skin-follow lo,hi,clear,reach` (m; d47 on: `0.015,0.035,0.004,0.04`)
  takes every body vertex under the waist whose nearest cloth is the garment (within reach) and, by its distance
  from the nearest opening (none within lo, all from hi on, `clothes_fit_geom.follow_share`), first pulls it in
  along the nearest garment face's normal until it lies clear inside (`pull_in`; skin more than 15 mm outside is no
  poke and stays), before the cover test, then gives the kept ones the garment face's weights (`blend_rows`, the
  corners by nearness). Traced per vertex in M2d: her right ankle front inside the turn-up lay
  6 to 9 mm outside the cloth at rest, 44 mm from the hem, and no rule cut it (its tilted cover rays leave by the hem);
  the crotch's skin (Hips and both UpperLegs) lay 3 to 9 mm inside the seat, within under_cloth's 1 mm once the fit
  shifted a vertex, and its weights differ from the garment's (mostly one UpperLeg), so it left the cloth in motion.
- **The flat back panel** (M2d): `--flat-back blend,radius,band,clear` (d47 on: `0.06,0.05,0.012,0.008`) gives every
  back vertex over the waist the depth of `clothes_shell.panel_fit` (a quadratic across, from the vertices within
  radius in x and band in z, less all layers' mean within 1 cm) eased in over blend above the waist, never nearer the
  body's back than clear, and its weights along `--bib-chain`: Meshy's panel had a vertical fold at its apex.
- **The straps' back ends on the panel** (M2e): the panel's "crumpled top" in Jog was not the panel. The built straps
  reach `--strap-back-below` under its apex 12 to 15 mm off it, with the body's weights under them (UpperChest, the
  shoulders), while the panel has the spine chain's; in motion their square ends stood off it as loose flaps over
  its top. `--back-join blend,gap` (d50: `0.03,0.002`; `clothes_top.back_join`) lays each strap row with the panel
  under it (a ray in along the row's normal) gap outside it, its lips and the left strap's 1.5 mm over the right
  kept, gives it the panel face's weights and eases the rows in front out over blend along the strap
  (`clothes_shell.join_rows`). The panel's apex tip between the straps still shows as a small dark triangle.
- **The top's rows under the built band** (M2e): the top follows the garment's weights by its rays' share
  (`follow_panels`) before `straps()` builds the waistband, and `cut_garment` had cut Meshy's band at the hip
  sides, so the top's rows at z 0.90 to 0.92 there kept the body's Spine weights and came out through the band by
  10 to 23 mm in Jog and Crouch (`--shell-hem` moves only the hem, 3 cm under). `--band-follow H` runs the follow
  again after the band, for the top up to H over the waist (d50: 0.02): Jog's worst 15.1 to 7.8 mm (tracked 22.2 to
  14.9, one vertex at the right hip, z 0.904).
- **The built back bib** (M2f): Meshy's back panel ended at the shoulder blades' foot (z 1.067) and the straps met
  in a lump at the waistband, so from behind she read as jeans with suspenders. `--back-bib
  z_c,z_v,hw_b,hw_t,x_v,off,border` (d53: `1.15,1.10,0.08,0.103,0.062,0.010,0.012`, measured off the approved
  turnaround's back view scaled by the waist and floor; `clothes_top.back_bib`, the grid
  `clothes_shell.back_bib_grid`) deletes Meshy's panel over the waist and builds the turnaround's outline: sides
  from half width hw_b at the waist to hw_t at the top corners (z_c), a V top down to z_v; each row one quadratic
  across from rays at the body's back (the spine's groove bridged), at least off clear, the rows under the waist
  tucked 2 mm under Meshy's back band, the outline folded `--strap-lip` toward the body; weights by
  `clothes_shell.chain_row` along `--bib-chain`. It runs before the top, so `shell()` hides and follows the top
  under it. Its border (width border) gets the straps' stitched patch after `straps()` (`back_bib_uv`); its inner
  faces plain texels from a `--plain` box (`0,0.14,0.02,0.3,0.9305,1.2`). The straps' back ends are aimed at its top
  corners (`strap_back_z` = z_c less `--strap-back-below`; their back |x| in `--shell-strap-x` kept inside hw_t, or
  `--back-join` finds no panel under the outer lip and glues nothing, d52).
- **The turn-ups' light cuff** (M2f): a `--plain` box takes a 7th value, its mix toward `--light-denim` (sRGB,
  default `0.60,0.70,0.82`, the denim's reverse side): the box's faces go into their own window, its diffuse the
  plain denim blended toward that colour with its grain kept. d53: the ankle box split at z 0.163 (the turn-up's
  fold), `0,0.3,-0.3,0.3,0,0.163,0.75` under it.
- **The turn-ups' cut by texel row, the back bib's gain** (M2g): split by face centres, the cuff's light/dark line
  followed the faces (dark teeth over the light). A `--plain` box's 8th value is a height: the box's regions are laid
  on one height scale in their window and the tint applies to the texel rows under it (a 2 mm blend,
  `clothes_shell.cut_ramp`), so the line is straight on the cloth whatever the faces; d55:
  `0,0.3,-0.3,0.3,0,0.19,0.75,0.163` (one box, -1: no cut). Its 9th value multiplies the window's diffuse: the back
  bib's panel uses the straps' own texels (medians equal) but faces away from the light and read darker; d56: 1.35.
- **The striped walls beside the buckle** (M2g): the shard under the buckle was Meshy's bib side wall (|x| 0.100 to
  0.105, 3 to 5 cm behind the bib's face, z 1.03 to 1.11), its UVs on the shirt Meshy baked into the denim (stripes),
  over the edge peel's zone (`--band-flaps`: up to 1.035). `--shirt-top` (m over the waist) raises the baked-shirt
  test alone to the bib's top, and `--shirt-min` (share of up to 13 samples per face, `clothes_shell.face_samples`)
  catches a striped face that the old five samples (nearly all white) missed; d55: `--shirt-top 0.19 --shirt-min 0.2`
  peeled 38 faces (0 before), from the open edge inward only.
- **The crumbs beside the buckle, the turn-ups' relax** (M2h): `--island-top` (m over the waist) removes the
  garment's loose denim bits (`--edge-island` faces or fewer) up to that height, the bib side wall's crumbs; d58:
  `0.19`, 8 pieces, 15 faces. `--turnup-relax z_top,rounds,alpha[,outward]` levels each leg's hem and relaxes the
  turn-up's radius under z_top (`clothes_top.turnup_relax`); off by default. Tried in M2h (d59 to d61) and M2i (d64,
  d67): the cuff's teeth hardly change in the close-ups, and the proof reports 13 to 26 mm at the back of the calf
  (z 0.162) at rest and in motion. A probe of d67's blend found that skin 24 to 27 mm inside the cuff along its
  normal, the nearest face being the fold's inner layer: probably the proof's single-face sign at the double layer,
  not visible skin. Not used. `outward` (4th value 1) never moves a vertex in toward the leg's axis.
- **The cloth's side from every tied face** (M2i, `--tie-side`, default 1): the under-cloth test and the skin pull
  took the side of the cloth from the one face a BVH nearest query returned. At the seat's seam the nearest point lies
  on an edge whose two faces point different ways, so any garment change elsewhere (M2h's crumbs removed early, the
  cuff's relax early) moved the tree's face order, flipped the side and kept a 12-vertex crotch patch (9 to 14 mm
  pokes in motion). Now the side comes from the tied faces' pseudo-normal (`clothes_fit_geom.tie_side`, angle-weighted
  at a vertex) and the skin pull moves along it; `--cosmetic-early 1` runs the crumbs and the relax before the cover
  test. d65 (d58's args) and d66 (the crumbs early) give the same body (42,688 tris) and pokes, better than d58.
  `--collar-keep 0.09` (d68, with the relax) kept 212 more body tris and 11 points at rest: not used.
- **The proof's side from every tied face** (M2j): `clothes_proof.py` measures a body point's side with the dress's
  `clothes_side.ClothSide` (`--tie-side`, default 1). On d65 it moved Jog and Strafe to 0 and Sprint and Jump_Start
  to 19 and 12 mm (one or two right-calf points at z 0.162); d67's 24 to 27 mm calf points stayed, so they were the
  fold's inward faces, not a tie.
- **The built cuff ring** (M2j, `--cuff-ring z_top,height,thick,clear,stations[,lap[,most]]`, `clothes_top.cuff_ring`):
  each turn-up a closed rolled band (`clothes_shell.cuff_profile`, 10 points per station) in place of Meshy's folded
  band. The Meshy leg is bisected on one plane lap under z_top; its outer wall lies thick out of the leg's cloth just
  above (pushed out of the shoe by at most `most`), its opening narrows to `clear` off the ankle, its weights are the
  cut leg's nearest four vertices', and `plain_denim` tints it (the box's cut height at z_top). `--ankle-top z` cuts the
  kept ankle skin on one level plane inside it. d70 (`0.165,0.05,0.008,0.003,32,0.008`, `--ankle-top 0.128`): clean
  rings, 0 pokes in every clip, but 60,558 triangles; d71 at 24 stations is the cap's build. The teal ankle between the
  ring and the shoe still shows the collar's shards in Jog: the ring's bottom should reach the collar next.
- **The ring down to the collar** (M2k): d71's ring bottom (z 0.115) floated 1 to 1.5 cm over the sneaker's collar
  (rim top 0.099, heel rim 0.105). d73 lowers the whole ring, level: `--cuff-ring 0.158,0.062,...` (bottom 0.096),
  the plain box's cut at 0.159, `--ankle-top 0.120`; 59,847 triangles, 0 pokes in every clip. At Jog 0.3 s the
  planted foot's ring meets its collar with no teal; the lifted, pointed foot still shows a small teal sliver at
  the back of its collar. A per-angle bottom (following the collar) is the next step if that sliver matters.
- **The back bib's stand-off** (M2k probe, `back bib` report `off_body_worst_x_z_mm`): the 23.6 mm is the row under
  the band at the spine (z 0.922, hidden by the band); the next are the V's tip over the spine groove (21 to 22 mm at
  z 1.09 to 1.10, the row's quadratic bridging the groove between the shoulder blades) and a top corner (20 mm). The
  panel's edges fold `strap_lip` in, so the visible gap at the V is about 1 cm. Not changed.
- **The back straps' kink** (M2k): in Jog the straps bent in an S just over the back bib's top corners, where
  `back_join` hands them from the panel's spine-chain weights to the body's shoulder weights over only `blend` 3 cm.
  `--back-join 0.14,0.002` eases that over 14 cm (14 rows a side instead of 4): at Jog 0.3 s the left strap runs
  straight and the right one bends softly (d75); 0.08 (d74) is between. d76 = d73's ring with the 14 cm ease.
- **The back bib on the legs' own denim** (M2l): d76's back bib, on the straps' plain rectangle with a 1.35 gain,
  rendered lighter and bluer than the legs (High look, back view: bib sRGB about 53/80/107 against the legs'
  46/63/82) and smooth, a plastic patch at game distance. A `--plain` box's 10th value 1 now takes the diffuse and
  roughness from `--plain-src`, the garment's own texels; `auto[,w,h]` (default 96 x 160) picks the plainest
  rectangle wholly inside the UV islands (`clothes_texture.clean_rect`). A rectangle read off the GLB's map does not
  do: that map is filled between the islands, and d77's hand-picked leg rectangle lay partly outside them (black
  wedges on the bib). The normal map stays the plain rectangle's twill: the legs' normals carry their folds. With
  gain 1 the bib measures as the legs (d77: 45/61/80).
- **The cuff on its leg's own axis** (M2l): the cuff ring's plain texels were laid on a cylinder round the waist's
  axis, so each cuff's front and back shared texels and its sides stretched: a smooth sky-blue tube. A `--plain`
  box's 11th value 1 lays each region on its own vertical axis instead, the seam on the leg's inner side (a face
  across it unwrapped by `clothes_shell.seam_unwrap`). The ring is now thinner and higher, over a strip of ankle as on
  the concept: `--cuff-ring 0.172,0.046,0.004,0.003,24,0.008,0.004` (bottom 0.126, the collar's top 0.099 to
  0.105), `--ankle-top 0.140`, the box's cut 0.172, `--light-denim 0.58,0.64,0.72` (greyer) and
  `--cuff-fold 0.003,0.6` (the box's rows 3 mm under its cut darkened: the roll's fold line).
- **The off-body report after the lip** (M2l): `off_body_mm_min_max` and `off_body_worst_x_z_mm` now measure the
  panel as built, its edge folded `strap_lip` in (d78: 2.0 to 23.6 mm; the V's tip 18.9 mm).
- **The shoe collar** (E1, E1b): the sneaker's rim and collar come from every vertex with any Foot, Toes or LowerLeg
  weight under 0.2 m (`sneaker_geom` `SECT_Z`); the dress keeps the ankle's skin from the opening's nearest rim point
  up to `--ankle-keep` (40 mm) over it (`clothes_fit_geom.ankle_kept`): the cover rays' tilted rays met the trousers'
  hem above and the shoe below and cut ragged holes into the open ankle over the collar (the teal shards). The
  dress's `collar_probe` counts kept skin under the rim (within 20 mm) outside the shoe's surface, at rest only
  (it read 0 while the shards showed: they come in the clips' pose). The shards' cause: the shin's tilt in Idle and
  Crouch carries the ankle skin under the collar (weighted to LowerLeg) out through the rigid shoe; `--ankle-ride`
  hands that skin's LowerLeg weight to the Foot from 5 mm under the rim's nearest point down, easing out over 30 mm
  above (`clothes_fit_geom.ankle_ride`). That did not move the shards: they are static.
- **The collar's clean cut** (E1c): the shards' real cause was the rim itself. The shoe's boundary includes the
  eyelets' and laces' small islands (z 0.083 to 0.109 on the instep), so the "rim" the cut measured against sat on
  the instep, and the per-face cut left a staircase of skin over and outside the collar. Now the opening's rim is the
  boundary of each shoe's main island (100 vertices or more, over 0.05 m, the points 25 mm under the median dropped);
  `clothes_fit_geom.rim_plane` fits a plane through it (least squares, so it tilts with the collar) and lowers it
  `--collar-cut` (12 mm) under its lowest point; the ankle's faces between that plane and the rim's top come back
  (only where no shoe face lies over them, so not the instep under the vamp, and up to `--collar-over`, 15 mm, over the top: the notch the old rim cut), the skin
  under the plane near the shoe is bisected away, and each kept vertex under its nearest rim point whose ray outward
  across the floor meets no shoe face (`outside_shell`: outside the outer shell) is pulled back toward the rim's
  centre, `--collar-clear` (3 mm) inside the innermost wall on its way (`pull_in`). `dress.json` reports `collar`
  (the planes, faces back, pulled) and `collar_shell_probe` (that count after the pull: 0 on both). The old
  `collar_probe` (the nearest face's normal) still counts the lining's side and reads high; do not trust it.
- **The collar in motion** (E1d): E1c's main-island rim fed only the plane; every other rim rule (the shoe's top,
  `local_rim`, `through_shoe`, `ankle_kept`, `--ankle-ride`) still used the whole boundary with the laces' points over
  the instep, and cut holes into the ankle's front (the dark teal blocks: the leg's far side seen through them). Now
  all of them use the main island's rim. The faces that come back are the ankle's column: inside the opening's outline
  across the floor (`clothes_fit_geom.in_opening`, the rim's radius round its centre interpolated by angle, grown
  `--collar-grow`, 10 mm), up to `--collar-keep` (60 mm) over the rim's top, each face with a vertex over the plane (so
  the faces crossing it come back and the bisect cuts them: no holes at the ring); the rule "no shoe face over it" is
  gone. The foot's skin outside the outline, under its nearest rim point and with the shoe over it or within
  `--collar-vamp` (30 mm) under it, is the instep and toes under the vamp: it goes (`collar.vamp_faces_removed`; the
  teal patches through the vamp). `collar.faces_cut` reads 0 by construction (each crossing face splits in two and
  loses its lower half). Where the ankle is wider than the opening, the kept skin under each vertex's nearest rim
  point hung over the collar as teeth: every such vertex is tucked inside the outline, `--collar-clear` (3 mm) in,
  easing out over `--collar-band` (10 mm) above the rim (`clothes_fit_geom.collar_clamp`; `collar.tucked_in`: 83 and
  78 vertices, at most 12.7 and 28 mm on A and B).
- **The collar by one plane** (E1e, the route that worked; it replaces E1c's pull-in and E1d's column, vamp and
  tuck): the bind pose (no clip) showed E1d's teeth over the collar exactly as in Idle, so they were geometry, not
  skinning. Every rule that deletes faces one by one near a visible edge (the cover rays, in-shoe, through-wall,
  column, vamp) leaves a sawtooth there, and bringing faces back or tucking vertices afterwards never smooths it. Now
  the plane alone decides the leg's and foot's skin near each shoe (up to `--collar-keep`, 60 mm, over the rim's top,
  within the rim's reach): a face goes only when it lies wholly under the plane (`--collar-cut`, 12 mm under the rim's
  lowest point); every face with a vertex over it stays and the bisect cuts the crossing ones into one edge loop
  inside the shoe (`collar.faces_back`, `faces_under_plane_removed`). The kept skin is then **shrunk toward the leg's
  own axis** (the LowerLeg bone's line, extended down): a ray from the axis out toward each vertex at its own height
  finds the shoe's inner wall, and the vertex comes in to `--collar-clear` (3 mm) inside it, easing out over
  `--collar-band` (15 mm) over its nearest rim point (`clothes_fit_geom.collar_clamp`; over the rim the wall is
  measured just under the rim, so no step). Skin with the shoe over it, or within 12 mm under it (the instep under or
  2 mm through the vamp, where the nearest rim point is the throat's low slot), counts as under the rim: without that
  the instep showed as teal patches through the vamp. That skin, up to `--collar-weights` (30 mm) over the rim, takes
  its nearest shoe vertex's weights, blended back to its own over that band (`clothes_fit_geom.mix_rows`), so the
  ankle and the shoe move as one; E1b's `--ankle-ride` is off with the plane. `collar.shrunk` (d14: 253 and 159
  vertices, at most 113 and 29 mm, the most on A's instep) and `collar.shoe_weights` report it.
- **The bib's top by a lower plane** (E1f): the bind pose (`tools/out/dress/e1f/fit_bind.py`, textured and by
  object) showed the ragged top edge and the white and dark slits beside the bib as geometry: Meshy's layered top hem,
  about 30 mm deep, opened by the old plane at 1.195 m (A's reference) into crumpled folds with the shirt baked into
  their texels. The plane now sits under that hem, on the stitched band's top: `--bib 0.105,1.166` and
  `clothes_shell.body_planes`' reference bib top 1.166 (mapped per body with `--planes bones`); the straps' fronts and
  buckles follow it. One cut, no peel.
- **The seat re-laid on the body** (E1f): the dark shards at the back waist were bind-pose geometry too: B's female
  fit folds the cloth over her seat into flared flaps round the back pockets (open edges 70 to 140 mm under the
  waist, outer layers 6 mm and more off the cloth under them). `clothes_top.seat_wrap` (before the cut) puts each
  garment vertex behind the side seams (y over -0.02), from 10 mm under the waist down `--seat-wrap` (0.24 m), on its
  nearest body point plus a smoothed offset (its own, clamped to `--seat-clear` 4 to 30 mm, `--seat-smooth` rounds),
  and relaxes the cloth along the body only round its folds (faces turned off the body's normal by more than
  `--seat-fold`, two rings out; `--seat-relax` rounds): relaxing smooth cloth smeared its texture (d15).
  `clothes_fit_geom.seat_weight` eases it out over 30 mm at every border and where the cloth bridges (over 60 to
  90 mm off the body: the crotch). No face goes and no vertex is added, so the weights stay the fit's.
- **The seat's texture** (E1g): the E1f relax over every fold slid Meshy's relief along the body and smeared the
  stitches into wavy streaks. Now a seat vertex off the relax moves along the body's normal only, so its UVs keep their
  layout. The chameleon's back seat is no longer re-laid at all (its d14 look); `--seat-y0 -1 --seat-y1 -0.03
  --seat-relax 0` re-lays only its front, along the normal. The axolotl (`--seat-y0 -0.08 --seat-fold 0.0`) still
  needs the relax: her flared pocket flaps are closed folds, not open edges, so gating the relax to open edges'
  rings (`--seat-open-rings`, d17 and d18) brought the flaps back; with the relax (d20, `-0.3` in d20b alike) the
  flaps are gone but the pockets' stitched texels stay stretched over the seat. A clean seat needs new texels there
  (a re-projected bake), not another vertex rule.
- **Plain denim texels** (E1h): Meshy's layered side opening under the hips' side buttons is baked as a light,
  streaked, crumpled patch (a dark stain on the hip at game distance, a chrome-like hollow in Crouch), and the
  axolotl's re-laid seat and front pockets carry stretched stitch texels. These are texel faults, so
  `clothes_top.plain_denim` (after the straps) gives them new texels without moving a vertex: each `--plain` box
  (`x0,x1,y0,y1,z0,z1` for |x|, bind pose; `;` between boxes) on each side is a region of denim faces (the straps'
  and band's patch and the bronze left out), re-laid in UV on a vertical cylinder round the waist's axis
  (`--band-axis-y`; `clothes_shell.cyl_coords`) at the garment's median texel density (about 1,100 texels per metre;
  `--plain-density` scales it). The regions of one (tint, cut, gain, source) group share one free window of the maps
  filled with the straps' plain denim rectangle (`--strap-uv`) repeated mirrored (`clothes_shell.mirror_tile`; the normal map's x or y turned over in a
  mirrored copy), in the diffuse, roughness and normal maps alike; with no window free the density steps down by
  15% up to three times. The boxes: the chameleon `0.11,0.25,-0.07,0.09,0.74,0.99` (the hip sides); the axolotl
  the hip sides `0.11,0.25,-0.04,0.05,0.72,0.975`, the seat `0,0.25,0.05,0.25,0.72,0.975` and the front pockets
  `0.05,0.25,-0.25,-0.04,0.80,0.975`. Her back and front pockets' outlines go with it: they could not be kept clean.
  The Meshy side buttons become denim bumps; the side's crumpled geometry stays. The mirrored repeat of the small
  plain rectangle (44 x 93 texels) shows as a faint zigzag moire over her seat in Godot (Crouch, d23): a larger plain
  source would remove it.
- **The bib pocket's white holes in Jog** (E1h, not fixed): two white teardrops at the chameleon's bib pocket bottom
  in Godot's Jog at 0 s. `--shell-hide-above` (the top's faces under the panels may go from that height over the
  waist, not only above `--shell-full`) was tried in d23 and changed nothing there, while it raised the axolotl's
  body pokes in Jog, Sprint and Strafe (2 to 8 vertices, up to 6 mm); it stays off. The white is most likely the
  background through open holes in Meshy's layered pocket bottom, with the top and the body removed under the bib;
  `fill_holes` only works under the waist. Next: fill those loops above the waist, or keep the top under that spot.
- **Her bib flat, as on the concept** (E1i, the axolotl only; the chameleon's bib is not touched): her fit made the
  bib follow each breast, and its top (1.110 m) sat under her bust (apex about 1.15 m), so the denim cupped under the
  chest. The flat bib rule: the bib is a stiff panel that rests on the chest's most forward points and falls straight
  to the waistband; the shirt carries the chest's shape at its sides. `clothes_top.flat_bib` (after the cut, before
  the top and the straps; `--flat-bib blend,curve,radius,clear`, `--bib-raise dz,b0,b1`):
  - `--bib-raise` lifts everything over waist + b1 by dz and stretches the band waist + b0 to waist + b1; that band's
    texels are re-laid plain (a `--plain` box is added); the bib's top and the straps' fronts follow (`straps` turns
    its front angle until the front end is dz higher);
  - every bib vertex moves forward only, by the offset from the bib's smoothed surface (every layer's mean, so the
    pocket keeps its layer) to a cylinder `hull(z) + c x^2` (c fitted to the belly's rows with `curve < 0`); hull is
    the front hull (`clothes_shell.front_hull`) of the bib and of the body's front less `clear`: the taut line from
    the waistband over the bust; the move eases in over `blend` above the waist;
  - the moved vertices' weights blend toward their 3 cm row's mean of the body's weights under the panel.
  d27 (`--flat-bib 0.05,-1,0.02,0.014 --bib-raise 0.06,0.012,0.035`): bib top 1.170 m, c 4.7 1/m, hull from -0.129 m
  at the waist to -0.164 m at the bust. At rest and in the turnaround it reads as the concept's bib. Still wrong: in
  Jog its top folds down under the bust (the weights), the body pokes rose (Idle 4/3.1 mm, Jump_Start 5/8.1 mm against
  d23b's 0/0 and 1/3.6), and a teal patch shows at her left bib side at rest (the top's hidden faces, 51 against 38).
- **Her flat bib in motion** (E1i2): in Jog the bones pitch far (UpperChest about 38 degrees, Chest 27) and the body's
  front under the bib compresses (its front at 1.16 m drops 120 mm, at 0.96 m 28 mm). A panel weighted like that
  body, by the rows' means (d27) or bone by bone up to UpperChest (d28), squashes the same way and folds under the
  bust. The rule: a stiff panel rides one bone. `--bib-chain Hips,Spine,Chest` weights it by height alone
  (`clothes_shell.chain_row` over the bones' bind-pose mid heights, the same across its width, eased from the
  band's own weights over `blend`), so above Chest's mid (1.04 m) it is rigid with Chest. d29: flat in Jog, Crouch,
  Walk and Jump_Start. `--shell-hide 0.02` keeps the top under the stood-off bib (2 faces hidden, not 51): the teal
  patch and the chest pokes are gone (Idle 0/0). Her close-up cameras aim at the raised bib (`e1i2/frames.sh`).
- **Holes over the waist** (E1i2, off by default): `--fill-holes-above` lets `fill_holes` work up to that height
  over the waist and reports the loops it filled there. On the chameleon (d30) it filled two at the back and side,
  none at the bib pocket: the pocket's white holes are not small closed loops, so they stay open.
- **The hips' spikes** (E1g): `clothes_top.despike` moves a garment vertex under the waist that stands over
  `--despike` (15 mm) out of its neighbours' mean, along the body's normal, to that mean (`clothes_fit_geom.spike_out`;
  the axolotl's front-hip spike, d16).
- **Meshy's small holes** (E1g): `clothes_top.fill_holes` fills the garment's closed open-edge loops of at most
  `--fill-holes` (12) edges under the waist, each new corner with its vertex's UV from the cloth round it; loose bits
  of 4 faces or fewer there go first (the flood must cover a whole component: a partial one made pieces of large
  components look loose and opened 160 holes, d19).
- **The strap fronts' notch** (E1g): `clear_strap_fronts` first cuts along each strap front's side lines (half the
  strap less 2 mm) and its end, so the faces under the strap go to a straight edge.
- **The instep's clearance** (E1f): skin with the shoe over it is shrunk to `--collar-clear-under` (6 mm) inside the
  shoe's wall instead of `--collar-clear` (3 mm): the vamp's teal specks in motion.
- **The straps' back ends** (E1d): with `--planes bones` the straps sweep on past `--shell-strap-t`'s back angle until
  their back end lies `--strap-back-below` (32 mm) under the back panel's apex (`straps.back_angle_deg`); the shorter
  body B's straps met 50 mm over her apex (a flat bar of shirt and panel under their V). A's stay at 134 degrees.
- **The fit's strays** (E1b): garment vertices over `--stray` (80 mm) from the body go with their faces (two on A11
  made dark spikes out of the hips).
- **The proof's openings** (E1b): a body vertex "inside" by an opening's inward-folded lip whose nearest cloth point
  is that opening (the thumb's root 55 mm past the cuff) is left out like one by the opening.
- **The game's look** (E1b): `frames --look high` renders under `look_presets.json`'s High preset (AgX 0.9, the
  studio sky's ambient and reflections, SSAO, soft shadows, MSAA 4x, the approved lights); the default `studio` is
  the linear review light.

## The dungarees on the M8 avatar (art #199)
- **The character .blend** for `--char` is the M8 package's GLB imported as is (`chameleon_char` on
  `CharacterArmature`, the 18 game clips as `Walk_Loop` and so on, the packaged GLB's stray `Icosphere` dropped);
  the fit's body .blend is the same import with the actions cleared, so the rests match. `clothes_proof.py` finds
  the clips with or without the `CharacterArmature|` prefix. The clips stay the game's: `--toes-cap= --sole-floor=`.
- **The slots**: `--slots garment=trousers,top=top,shoes=shoes,hardware=hardware` renames each cloth piece's
  material to its slot (`clothes_shell.slot_names`) and merges every `buckle_*` metal into one untinted `hardware`
  material, so a tint of the trousers leaves the buttons alone; the body keeps `chameleon_body_skin` and
  `chameleon_static_skin` (the game's look swaps them by name). The hardware is cold steel, `--bronze
  0.66,0.68,0.72,0.9,0.32` (no copper or bronze in new work).
- **The bib's top**: `--bib-fix hw,top` keeps the bib's half width and top as given under `--planes bones` (the M8's
  Meshy bib reaches 1.24 m, its spec's 1.241; the mapped top was 1.19). `--waist-z 1.053` and `--waistband
  0.049,0.006` put the built band at the spec's 100.4 to 105.3 cm.
- **The straps' denim** (r2): `--strap-uv auto[,w,h]` (default 44 x 92 texels, `clothes_top.auto_strap_uv`) takes
  the plainest denim rectangle inside the garment's islands (`clothes_texture.clean_rect`) for the straps, the back
  bib and the `--plain` boxes; the default rectangle lies on near-black texels of the M8 map (r1's black straps).
- **The cross-back** (r2): `--back-bib` takes an 8th value, border_top: the panel's top is then a peak (a Λ from
  the top corners at z_c up to z_v, `clothes_shell.back_bib_grid`), its top border border_top wide across the slope
  and laid with the straps' stitched patch: the crossing straps' lower legs. The straps' back ends then reach
  `--strap-back-below` under z_v, and with a negative last `--shell-strap-x` (`=`-form, e.g.
  `--shell-strap-x=0.10,0.10,-0.014`) they cross over the peak, the left 1.5 mm over the right. r2:
  `--back-bib 1.136,1.258,0.115,0.1125,0.1125,0.005,0.012,0.04 --shell-strap-t=-94,20,60 --strap-back-below 0.022`.
  A back-bib ray that misses the body (the M8's waist is 18 cm under the 23 cm panel) takes its row's nearest hit
  (`clothes_shell.fill_row_misses`); the panel's deepest hit stood the waist rows 13 cm off.
- **The widths** (r2): `--bib-widen` and `--leg-widen`, `z:f` knots (`clothes_top.widen`, after the cut): the Meshy
  bib's x, and the legs' distance from their bones' axis, times the factor at the height. r2: `--bib-widen
  1.053:1.40,1.24:1.25 --leg-widen 0.20:1.22,0.53:1.14,0.70:1.04,0.78:1.0` gave bib 24.75 / 21.03, knee 12.45; the
  bib widen also stretched Meshy's side walls over the waist (shards at the hips, the measured band 32 cm wide).
- **The turn-ups** (r2): `--cuff-ring 0.233,0.065,0.005,0.003,24,0.008,0.004 --ankle-top 0.200` with a light
  `--plain` box cut at 0.233: hem 16.8, turn-up 6.45.
- **The thigh's dark blotch** is in the texture, not the faces: no flipped faces there (r1, a per-face normal test
  against the leg bones' axis); the close-ups show dark smudges baked into the Meshy map on the right thigh.
- **The crouch gaps** (r2, up to 278 vertices a frame) are the toes' skin at the shoe's toe box (RightToes,
  RightFoot at z 0.004 to 0.04): the uncapped Toes bone bends the foot inside the sneaker.
- **The built upper parts** (r3; the October lesson again: r2's patched Meshy bib broke into crumpled shards at the
  hips and beside the back panel). Meshy keeps only the trousers under the waistband; everything over it is code:
  - `--bib-fix 0.001,1.06 --back-fix 0.03,1.12,0.0005,0.0005`: the cut keeps no Meshy bib, back panel or band
    (`--back-fix` gives `--back`'s four values under `--planes bones`);
  - `--front-bib z_top,hw_b,hw_t,off,border` (`clothes_top.front_bib`): the bib built like the back one
    (`_bib_panel`, the shared builder: rows of one quadratic, off clear, a stitched border from the straps' patch);
    with it the top is built first and both bibs clear the top, not the body; `--front-pocket z0,z1,hw,lift,border`
    a pocket panel lift over the bib;
  - `--back-patch z_bot,z_side,hw,width`: the cross-back's diamond patch, a stitched V seam strip from its bottom
    point up to the straps' lower legs (`clothes_shell.v_seam_end`, `strip_grid`);
  - `--strap-over lift,inner,ramp`: the left back strap lifted that much more where the straps cross
    (`clothes_shell.cross_weight`), lips and all clear of the right one (r2's crumpled knot);
  - `--shell-hide 0`: no top face is hidden under the panels, so the top is one clean shell (r2's torn striped
    shards were the hidden faces' edges); `--strap-front 0` (no Meshy bib under the straps to clear);
  - the dress reports `shirt_left` (`clothes_top.shirt_left`): the garment faces still showing a Meshy shirt texel.
- **The turn-up's fold is the hem's opening** (r3): the built cuff ring is closed, so its lowest point per station
  goes on the garment as `hem_openings` and `clothes_open.opening_points` adds it; r2's 24.8 mm "poke" in every clip
  was the bare ankle under the turn-up, 9 cm from the only boundary (the leg's cut inside the ring).
- **One denim made in code** (r4, `tools/blender/clothes_denim.py` on the dressed .blend, numpy maths in
  `clothes_denim_tex.py`): a fresh UV at one texel scale, the texels' rest positions baked, and the colour computed
  per texel in 3D (twill, slubs, fibre, fade, the orange stitching along the built pieces' edges and the legs'
  outseams). The M8's colour is `--denim 0.118,0.153,0.220` (Godot's legs then read the concept's 45, 56, 74).
- **The denim pass's r5 fixes**:
  - the twill's moire: `--weft-share 0.07` (r4's 0.16 drew wavy bands in close-ups), `--pitch 0.003`, the roughness
    swing 0.02. The GLB's sampler is LINEAR_MIPMAP_LINEAR and the extracted textures get mipmaps, but Godot's glTF
    import gives every material `texture_filter` 3 (linear with mipmaps, not anisotropic; checked with a run-time
    `GLTFDocument` load), so the game should set the trousers' material to `LINEAR_WITH_MIPMAPS_ANISOTROPIC`;
  - `--panels`: the built bibs' side columns Taubin-smoothed (`smooth_points`; their rows followed the body's bumps,
    up to 37 mm of zigzag at the lower corner) and kept 2 mm off the top; it only pushes a panel *out* to the
    clearance, never in. On the M8 (art #199 r12a3) the dress stage builds the front bib to clear the dress stage's
    top, and `--top-body` then rebuilds the top as a tight offset of the body: the bib's lower half is left 2.3-3.1 cm
    off the new shirt at the centre in Idle's first frame (measured at |x| < 1 cm; `--panels 0,...` changes nothing
    there);
  - `--pull-in` (r12a4, after `--panels`, before `--patch-lift`): that missing step. The bib and the back panel are
    moved in along the skin's normal to the spec's standoff off the skin (`clothes_stiff_geom.PULL_IN`: the shirt's
    0.5 cm plus the bust standoff rising to the top's, the back's flat), as whole plates: the inward amounts are
    smoothed over the plate (`rounds`), then faded in over `z0..z1` above the band's hinge (after the smoothing: a
    pinned row inside it drained the whole plate's pull in the first try) and held `min` off the top; every other
    garment vertex near a plate (pocket, buttons, buckles, strap ends, patch) takes its nearest plate vertex's move,
    fading out from `reach0` to `reach1`. Positions only: the stiff weights come after. The gaps that remain come
    from the room off the top (the rebuilt top lies about 6 mm off the skin) and the pocket's own offset; the report
    `pull_in.<plate>.centre` lists the centre column's gap, target, move and room by height. `tools/out/s12/standoff.py`
    measures the result at rest and in Idle. Since r12a5 the move is along y only (`axis` 1; the plates are flat
    boards): along the skin's normal (`axis=0`) the flank vertices went sideways and the plates' bottoms narrowed
    (bib_bottom_w 24.26 -> 21.29, back_bottom_w 23.01 -> 19.68; along y 24.35 and 21.84);
  - The back patch's stitched V (`--back-patch`, `clothes_shell.strip_grid`): the M8's V has 6.8 mm arms under a
    10 mm strip, so the arms' inner side lines crossed past the centre and the tip's quads folded over (one face
    wound against the skin, its normals 97 degrees off: the dark notch under the V, r12a3-a4). Since r12a5 the strip
    is offset mitred and its points past a corner's bisector are spread between the mitre and the next row;
  - `--tuck`: the legs' top under the band pushed 2 mm inside it (they stood 1-3 mm outside its lower edge);
  - `--follow`: the top's vertices under the bibs and the band take the panel's skin weights, ramped in from the rim;
    `limit_influences`: every mesh cut to 4 bones a vertex before the export, so Blender's checks deform as Godot does;
  - the normal map: a built panel's texels flat, every other one's tilt at most `--max-tilt` 50 degrees (`tame_normals`;
    18,256 panel texels were steeper);
  - stitching: a crease counts within `--lip` of the rim (the back panel's fold lies up to 3 cm in), crease chains
    shorter than `--min-crease` 5 cm dropped; `--cuff-light 1.5` lights the turn-ups' outside;
  - `garment_drawing.measure_build`: the bib widths over the front's whole half (y < -0.5 cm: a built bib wraps the
    chest's flanks), the band's top from its own separate piece (`band_top`; r3 and r4 read the legs' top, 101.3),
    and `waistband_h` that same piece's height (`band_piece`; until r12a3 it took the piece of the side's highest
    vertex, the legs' top under a band cinched at its top, and read "absent").
- r6 (art #199): the stiff parts as plates. With the body's per-vertex weights the bib bent 45-57 mm and stretched
  20-35 % in Jog, Strafe, Crouch and Jump; a blend of two bones is no plate either (Chest + UpperChest at 0.5 each
  still bent 12 mm and stretched 7 % in Strafe). The denim pass's `--stiff` (`clothes_stiff_geom`) gives each plate
  one bone: the bib and the back panel UpperChest, the band and the legs' top tucked under it Hips; the bib's rows
  under the band's top take the band's bone, with a 1 cm hinge from 105.4 to 106.4 cm (Gate 2 measures neither part
  there). The straps' ends take their plate's bone; their crest over 1.40 m keeps the body's weights (a crest on
  UpperChest let the neck's base through by 15-20 mm), smoothed between (`strap_smooth`). `--follow`'s third number
  sinks the followed top inward (its long triangles under the bib reached from the band to the chest and crossed the
  bib in pose: the white shards); `--patch-lift` keeps the back's diamond patch over the panel.
- r7 (art #199): the plates fitted to the stand. A plate on UpperChest kept the T-pose's shape; in Idle the spine
  bends below UpperChest, so the bib stood off the belly like a board (lifted lower corners, the top showing behind
  its side). `--pose-rest Idle` re-solves every re-weighted vertex's rest (the garment's and the followed top's) so
  that in Idle's first frame it lands where the body's weights put it (`clothes_stiff_geom.rest_at_pose`): Idle
  looks as with the body's weights, and every frame is still one bone's rigid motion of the new rest (bib, back,
  band 0.0 mm / 0.0 %). The rest pose itself moves by up to 3 cm: measures taken at rest (the spec probe, the
  proof's rest) see that shape. The bib on Chest instead of UpperChest gives the same stand, but the straps' fronts
  slip 7.8 mm and stretch 31 %. The straps' crest on UpperChest (0.8, the clavicle 0.2) stretches them 5.8 % at
  most, but the neck's base pokes 19 mm through in Jog_Bwd and Jump_Land; the body's weights by the neck
  (`neck=x0,x1,z0`) stretch them 23-44 %; the crest on the body's weights (kept) about 20 %. The straps can only
  pass with a path further from the neck (the dress), not by weights.
- r8 (art #199): the strap path off the neck. The dress's `--shell-strap-t`/`--shell-strap-x` take any number of
  stations: over the shoulder's flatter top at |x| 11.6 cm (inner edge 9.6 cm, the neck's base at 7.75), then
  stations along the cosine of the angle so each back strap runs straight in z down to the crossing (at about 82
  degrees), past it to x 3.1 cm the other side, under the back panel's lowered peak (`--back-bib` peak 1.215, no
  `--back-patch`: its V seam was the stitched hook). Off the neck, the crest's weights work: UpperChest 0.9 with the
  shoulder 0.1 stretches the straps 2.6 % at most (0.8/0.2: 5.2 %, UpperChest 1: 0 % but one vertex 4.4 mm through
  under the right back strap); the body's weights there still 17.9 %. The top kept the body's split seams as
  separate vertices whose weights part in motion: `--weld-top 0.0005` welds the coincident pairs whose normals agree
  (119 on the M8), which also ended the left armpit's 5-6 mm rest poke. The thin cyan lines on the sleeves are the
  seams already open at rest (about 1300 open edges); `--weld-gap` closes them across (286 on the M8) but pulls the
  top 9-13 mm into the body in every clip: do not use it as is. `--top-clear radius,extra` pushes the top out over
  skin through it at rest (none left on the M8 after the weld).
- r9 (art #199): `--polish bridge,top_rounds,hip_rounds,hip_z0,hip_z1`, last before the export, at rest. The garment
  and the top carry custom normals (Meshy's, the shell's) that stayed with the old shape after the hips' smoothing:
  hip_R's dark and light shards were those normals, not folds. The polish flattens the legs' folded faces between
  hip_z0 and hip_z1 (`unfold`: a face against the skin's normal or at 90 degrees to a neighbour; 28 on the M8, 6
  left) and gives the hips and the top smooth normals merged over split seams (`smooth_normals`): hip_R reads clean.
  Two parts are off on the M8 (both 0): the top's unfold (`top_rounds`) warps the stripes into chevrons, since the
  UVs stay; `bridge` (`bridge_seams`: new faces across the top's open seams, paired in Idle's first frame, no vertex
  moved) made 271 faces but 130-180 skin vertices then poke 9-13 mm through them in every clip, and the cyan lines
  at the front armpits stayed: they are holes in the top's near side (dense rays: skin first, the top's far side
  25-30 cm behind), not the seams it found.
- r10 (art #199): `--hide-under reach,erode,min_hits,frames_per_clip` removes the body's faces under the top at
  `--hide-bones` (default shoulders, upper arms, chest; the M8 build adds `LowerArm`) after the polish: a vertex
  goes when its normal's ray and at least min_hits of the five cover rays meet the top or the garment within reach
  (at rest and in `--hide-clips`' frames), the mask's pinholes filled, eroded by `erode` rings; the faces join
  `body_removed`. Through the top's sub-mm holes one then sees the top's inside, not the cyan skin. Tried on the
  M8: the cover required in every frame of six clips (r10/a) or of all five rays (r10/d) kept the skin under the
  sleeves and the cyan lines with it; 3 of 5 rays without the normal's (r10/b) took skin seen through the cuffs
  (about 290 removed vertices open in every frame). `--top-flip z0,z1,xmax` turns over the top's faces wound against
  the skin under them (`flip_inverted`): it leaves the bib's dark side edges as they were (r10/b against r10/c) and
  on the left armpit lit the top's crumpled fold as a flat bright shard (r10/a), so the M8 build leaves it off. The
  proof's gap check leaves out removed vertices within `--opening` of an open edge, and the top's open seams count
  as such, so the new cut's motion check is the same rule without that exclusion (the step-3 handoff, r10).
- r11 (art #199): `--top-body <undressed character .blend>` rebuilds the striped top as a welded offset of the body's
  own faces (`body_top`, first in the denim pass; `--top-body-cfg key=value,...`, the keys in `BODY_TOP`). The
  source body's faces of the top's bones over the hem (the dress step's planes, read from `dress.json` beside
  `--blend`) are welded by position first: glTF splits the body's vertices at its UV seams, and r1-r10's top kept
  those splits as open seams (about 1300 open edges), through which the cyan skin showed along the sleeves and at the
  armpits. Then the hem, cuffs and crew neck are cut (`neck_r` 0.16 on the M8, so the cut runs straight across the
  shoulders' slope and not along the bones' jagged border), leaving one piece with exactly four openings; it is
  pushed out along smoothed normals (`clothes_shell.smooth_dirs`) by the dress step's clearance (6 mm, 2 mm at the
  hem, kept 3 mm under a panel or strap, at least 2 mm), relaxed lightly (`relax_points`), checked for flipped or
  crossing faces (none on the M8), and the collar's and cuffs' rims get a lip down to 1.2 mm over the skin. The
  weights are the dressed body's own at each source vertex; the dress step's follow runs under the trousers' waist.
  The UVs are the dress step's islands; the sleeves' v comes from the stand (`idle_stripes`: the arc along the arm's
  bones in Idle's first frame, blended over the elbow), because rings of the T-pose cut the body's big shoulder
  triangles and the skinning bent each stripe edge at every triangle edge. The torso keeps the rest's v: the stand's
  v there (`idle_v=2`) left the upper back's stripes ragged. The body's faces under the top, all but the skin within
  `keep` (2 cm) of an opening, join `body_removed`. The old top's material stays (`ao=0`; a rebake with `ao>0`
  makes the stripes and AO again on the new UVs).
- r12 (art #199, the engineer on r11: "the bib hangs far too low"): read a panel's heights off the concept against
  marks that hold in the game's stand, not only at rest. The M8 hunches in Idle: the stiff bib rides UpperChest, which
  Idle tips forward, so its top drops 4.4-5.0 cm from rest while the crew collar drops 3.4; a bib top matched to the
  concept's bust and collarbone rows at rest showed about 10 stripes over it in the frames, the concept 3.5.
  Measure the dressed build in Idle's first frame (the evaluated meshes: the collar's front, the bib top, the stripe
  periods between, the front-view armpit, the hardware), then set the rest number that lands there. The spec's bib rows now say
  what they were read against (`specs/dungarees_m8_dims.toml`). The denim pass tells the bib pocket by
  `clothes_stiff_geom.island_part`: a front island whose top is under 1.2 m or whose area is under 0.035 m2 (the
  re-read pocket's top is 1.219 m).
- Rounds r1 to r5's numbers, pictures and open defects: the step-3 handoff on art #199; raw output
  `<raw>/clothes-m8/dress/r1/`, `<raw>/clothes-m8/dress/r2/b/`, `<raw>/clothes-m8/dress/r3/`, `r4/e`, `r5/<x>`.

### The M8 dungarees' recipe (art #199 r12 I)
The build is one committed recipe, `recipes/dungarees_m8.toml`: the inputs under the raw root (the M8 body
`clothes-m8/body/m8_v7/chameleon_char.blend`, the package version 7's clips since r12 AB (version 2's since r12 Y);
the fit with the Meshy trousers
`clothes-m8/dress/r1/fit/fit_base.blend`) and each stage's flags, every flag once (the round scripts under the
ignored `tools/out/s12/` layered environment overrides and repeated flags; both parsers keep a repeated flag's last
value). One command rebuilds it from a clean checkout:

    tools/run.sh clothes-build recipes/dungarees_m8.toml --out C:/prime-art-raw/clothes-m8/dress/r12/<sub>

(about 3 minutes; `<sub>/dress/`, `<sub>/den/chameleon_char.{blend,glb}`, `<sub>/build.json`). The checks and
pictures after it are the usual commands on `<sub>/den/`: `godot-check`, `frames`, `garment_spec_probe.py` and
`garment_drawing.py`, `clothes_proof.py` over the 18 clips, `gate2` (Gate 2 above). A try appends flags
(`--denim-extra "--pull-in z0_bib=1.01"`) and may reuse a dress (`--from-dress <other sub>`).
- The pull-in's settings are `clothes_stiff_geom.PULL_IN`'s defaults but `min_back` (`--pull-in min_back=0.0005`):
  r12 H2's bust and back 2 mm under the spec's standoff, the bib 4 mm past the top's surface (`--follow`'s 4 mm
  sink covers it), the back panel 0.5 mm clear of it (r12 AB; the default 1.5 mm held 265 of its 272 vertices by
  their nearest distance to the top, so the flat panel stood 1.03 cm off the spine's groove at 112 cm, over
  `back_standoff`'s 1.0), 4 rounds. The back panel fades its pull in over 1.01 to 1.055 (`z0`, `z1`; r12 J: over 1.06 to
  1.11 its lower corners stayed where the dress put them while the panel over them came in, so at the band's top
  they stood 3.7 cm off the band's surface, a dark wedge in back-side views; now its side's y runs 4.0 cm at 102
  to 9.6 at 108 without a kink). The bib fades its pull in over its own ramp, 1.01 to 1.055 (`z0_bib`,
  `z1_bib`), under the band's top (r12 I): over 1.06 to 1.11 the bib's wrapped sides, which take the largest pull,
  sheared, and the lower outer corners stood 1-2 cm forward of the side above (the section at Idle: the side's y
  2.7 cm at 103 cm rising to 4.6 at 108, now 5.1 to 4.7), the "notch" just above the band with the shirt in it.
  `--back-patch` is gone (back since r12 AB, lifted over the panel by `--patch-lift`; its V seam strip lay under
  the tall back panel and showed through as dark marks, r12 H2).
- The proof (r12 I): the recipe's build against r12 H2's h6 (built by the round scripts): the same vertex and face
  counts in every mesh, positions equal in the body and shoes, at most 0.12 mm apart in the garment and 0.012 mm
  in the top; two builds of the recipe differ by up to 1.0 mm in the garment (the build is not bit-exact from run
  to run), so the recipe is h6 within the build's own noise.

### The garment's look against the concept (art #199 r12 N)
A fresh critic's list on r12 m1 (judged from pictures only), each item checked against the concept first:
- **Stripes.** The concept's stripes, read by colour runs on the 1536 px picture: 10-11 px a period only on the
  chest just under the collar (foreshortened), 14-17 px on the sleeves and 17 px on the back (navy about half);
  the spec's 2.2 cm (`[dims_top.stripe_period]`) holds the chest the engineer counted, the sleeves at 2.2 cm
  read as hatching. `--stripe period,share,arm_period` gives the sleeves their own period
  (`clothes_texture.stripe_image`'s `arm_period`; the denim stage's rebuilt top takes it from `dress.json`'s
  `arm_period_m`); the recipe's 3.2 cm.
- **Hardware.** `--hw-round SEG,RINGS,SEC,PER` (dress): buttons with 24 sides and a round cap of 3 rings
  (`clothes_shell.button`'s `rings`), the slider a smooth-shaded round steel wire (`buckle_wire`, a round
  rectangle swept by an elliptic section) in place of the flat chamfered ring. The steel stays cold steel, lighter
  (`--steel 0.72,0.74,0.78,0.75,0.40`).
- **The band's side buttons** existed (two 19.5 mm islands on Hips) but sat 0.5 mm over the band's built strip,
  which the later moves left outside them: only a white sliver showed (the critic's `band_L`). `--seat-buttons
  zmax,lift` (denim, last) turns each hardware island under zmax onto the normal of the outermost denim face a
  horizontal ray from outside meets and sets it lift over it.
- **The centre slit.** The trousers' centre seam was open at the band, front and back: a V up to 6 mm wide
  (mirrored open vertex pairs at |x| 2-3 mm, 1.01-1.03 m), the white slit in `back_low` and `band_front`.
  `--close-centre xmax,zlo,zhi` moves each mirrored open pair (`centre_pairs`: a boundary edge more vertical than
  across, so the band's top edge stays) to x = 0 and welds it.
- **The back panel** stands off the M8's hunched upper back and faces 40-60 degrees down (normals z -0.59 to
  -0.67 over 1.08-1.20 m at rest), so under the High look's key it read near-black. `--panel-normal
  zlo,zhi,ymin,k` turns its corner normals k toward the horizontal back direction (the shape stays).
- **Denim and turn-ups.** The denim's median `0.118,0.153,0.220` to `0.140,0.180,0.258` (the concept's bib reads
  about 54,68,87 under its soft light); the turn-up's outside in the denim's paler back (`--cuff-out-light`,
  `--light-denim 0.46,0.54,0.64`), as the concept's.
- **Stitching and pockets.** The thread stays the concept's orange, finer (`--stitch 0.0045,0.0012,0.0026,0.0012`:
  1.2 mm wide, 2.6 mm dashes). `--pocket hem,twin,shade`: the patch pockets (bib and seat) get a twin row, a hem row
  under their top edge and a darker rim; `--front-lines` draws the fly's J and the front pockets' mouths on the
  legs' front texels by their (x, z) (`clothes_denim_tex.polyline_dist`).

### The shoe's last poke, the side buttons, the back slit (art #199 r12 O)
- **The foot beside the shoe.** The M8's forefoot splays 4 to 5 cm past the slim last (r12 M); r12 m1 and n2 kept
  one foot vertex 45 mm outside the shoe's side, a poke in all 18 clips: `through_shoe` stops at 30 mm, and the
  collar's plane rule keeps every face with a vertex over its plane (the bisect left a 13 cm sliver face out to it).
  `--shoe-out tol` (dress, after the collar's cuts): every body face with a Foot/Toes vertex more than tol outside
  a shoe (the nearest shoe face's signed distance, no upper limit), that point over 1 cm from the opening's rim,
  and over 5 mm below the rim where it stands (`clothes_fit_geom.beside_shoe`), goes; the recipe's 2 mm cut 63
  vertices' 138 faces.
- **The side buttons** were crushed to 19 x 8 x 7 mm by the denim stage's moves (a white crescent at `band_L`, not
  a winding fault). `--seat-buttons zmax,lift,dia,height,dome` rebuilds each in place: a fresh `clothes_shell.button`
  of that size on the band's hit point and normal, its layout read back from its faces whatever their indices
  (`clothes_shell.button_rings`: the top, the rings from the base up, one turning order), its winding kept outward
  and its corners' custom normals the new shape's; the recipe's 18 mm steel domes.
- **The back slit.** The centre back seam stayed open in a V under the band (1.00 to 1.02 m), its sides not mirrored
  (x 6-9 mm and 0 to -3 mm), so `--close-centre`'s mirrored pairs missed it. `--zip-back xmax,zlo,zhi` (denim)
  finds its apex (the back's lowest open vertex in the box with both boundary edges rising), follows both sides up
  and moves them onto their middle line (`clothes_fit_geom.zip_targets`). The band's centre pleat and its ruffled
  lower edge stay (not fixed in r12 O).

### The back band's groove and the panel's corner (art #199 r12 P)
- **Hardware by its slot.** Gate 2 finds buckles and buttons by the spec's `[gate2.classify] hardware_material`
  (see "Gate 2"): the round buttons (121 vertices) and buckles (128) passed the old 60-vertex limit, and a raised one
  would take the pockets (110) too. On o3: buckle and buckle-button pieces panel -> hardware in the motion classes,
  the side buttons panel -> hardware, the pockets stay panels.
- **The band's centre pleat.** The dress stage built it: the band's two halves end on the ray through the centre back,
  where the spine's groove took their last columns 13 mm in (the pleat, a pinched lower edge). `--band-bridge reach`
  (dress) fits each back row of both halves together as r = c0 + c2 x^2 over reach..2 reach and lifts the points
  inside reach out to it, never in (`clothes_shell.band_bridge`, `clothes_top.band_bridge`), so both halves' centre
  columns land on one point and `--close-centre` welds them (o3 12 pairs, p3 13). The recipe's 0.014 lifts up to
  14 mm. Per half fits (a first try) left the halves 3+ mm apart in y: unwelded, a white slit. The bridged band's
  lower edge then met the legs' top at the centre back and `--close-centre` welded them into one piece (p4: Gate 2
  lost the separate band, its waistband rows read the side button, and the back panel's box took in the band: 48
  off); `centre_pairs` now pairs only within one part (`labels`, the denim stage's island kinds).
- **The panel's corner.** `--pull-in` moves the back panel in y only; at its lower corners on the flanks the y move
  closes no gap and slid them forward past the band's edge (o3's flap at corner_back_L; gone with the pull off).
  `side_k` (`clothes_stiff_geom.side_scale`) multiplies each vertex's pull by |ny|^k, ny its normal's y share: the
  default `side_k` 2 (the recipe runs `--pull-in on`) fades it on the flanks and keeps it facing the back.

### The pull-in's ramp, the band's lower edge, the collar rib (art #199 r12 Q)
- **The ramp.** The power |ny|^2 also took 10-25 % off the back panel's gently curved middle (|x| 3-5 cm, |ny|
  0.85-0.95), whose pull the top's room limits: p5's back_standoff 1.38 cm (0.5 +- 0.5) with back_bottom_w 22.57,
  `side_k` 0's 0.97 with 20.5, `side_k` 1's 1.19 with 22.41 (denim-only builds from p5's dress, measured by
  `garment_drawing.measure_build`). `PULL_IN` `side_lo`, `side_hi` (hi > lo replaces the power): 0 up to |ny| lo, 1
  from hi, smooth between. The defaults 0.3, 0.7 give 0.97 and 22.57, both within; 0.15, 0.55 narrowed the bottom
  to 21.64. A smoothed normal (the spine's groove) changed nothing: the curve, not the groove, was the cause.
- **The band's lower edge.** Its offsets per half came from the trousers' surface under each station with 3
  smoothing rounds whose ends stay: the edge followed the trousers' wrinkles (p5's wavy lower edge) and the halves'
  last station at the centre back kept its raw offset, sunk into the spine's groove (the notch under the centre
  crease). `--band-low-smooth rounds,reach` (dress; `clothes_shell.band_lows`) takes each offset as the most within
  `reach` stations first (an envelope: the smoothed edge stays out of the trousers, the end station takes its
  neighbours'), then the rounds; the default `3,0` is the old rule. Tried in q6 at `12,3`: the sides' lower edge
  came out smoother, but the centre's crease and notch stayed and a white sliver under it grew (the trousers' open
  centre under the lifted edge): not in the recipe. Next: probe the legs' top at x = 0 under the band (the notch is
  theirs, not the band's offsets).
- **The weld's wire.** `--close-centre` welded a pair across a thin triangle at the front centre (z 1.025); the
  collapsed triangle's other edge stayed as a faceless wire, two loose vertices that Gate 2's motion classes counted
  as 1-vertex hardware pieces. `drop_wire` deletes the wire edges within 1 cm of a welded point and the vertices
  they leave (`wire_dropped` 2).
- **The collar rib.** `--top-body-cfg rib_w,rib_h,rib_ramp` (off by default): the rebuilt top's vertices within
  rib_w of the collar's rim (inside the shoulder seams) stand rib_h further out along their offset, falling off over
  rib_ramp at the band's lower edge, meant to read as a raised white band over a shadow line. Tried in q6 at 12 mm,
  1.5 mm, 4 mm: no visible band (the neck's rows are about 1 cm apart, so the raise is one row's tilt) and the rim's
  small triangles grew jagged: not in the recipe. A rib needs its own rows (a cut ring under the rim).

### The sneaker's toe box, heel rim and eyelets; the denim's wash (art #199 r12 R)
- **The toe box was flat and low** because the laces' allowance (`prof_lace`, 14 mm under the traced top line) was
  applied over the whole toe box, ahead of the throat, where there are no laces: `dome_column` then met its
  `dome_min` floor and drew a flat plate. `toe_fade` (m) fades the allowance out over that run ahead of the throat
  (`sneaker_geom.lace_allow`); the recipe's 0.03 raises the toe box about 5 mm at 5 cm from the tip (trace 6.7 cm,
  build 5.9 -> 6.4) with `dome_n` 2.0 (a round section, not 2.6's box) and `dome_r` 0.036 (a longer shoulder).
- **The ragged heel edge** was the rim's heights: round the heel's back they come from the trace's top line where it
  turns steeply down, so neighbouring columns jumped +-5 mm. `rim_z_smooth` passes smooth them, the two corner ramp
  columns at each end kept.
- **Faceted sole**: 40 columns turned up to 12.8 degrees per column at the toe; 56 columns with `bend` 6 turn at
  most 9.2 (60: 8.6; the gain flattens, the triangles grow 32 per column): 2,822 triangles per shoe.
- **Eyelets as rings**: the painted rings were nearly the canvas's colour, so only the 6.4 mm dark hole read (dark
  dots). Steel grey 0.48/0.50/0.54 with a 0.90 highlight, a 14.4 mm ring round a 4.2 mm hole (`eyelet_r`).
- **Warm cream in Godot**: the High look takes most of the albedo's warmth: the old 0.93/0.89/0.81 rendered lit at
  about (221, 219, 215), the concept's canvas (229, 222, 214); the recipe's 0.97/0.90/0.76 renders about (222, 218, 211) and
  (213, 207, 196) in shadow, red over blue 11 to 17 against the concept's 15. Judge it in
  Godot (`frames --look high`), not in Blender, where it reads far yellower.
- `cap_edge` (a paint key) sets the toe cap's edge line apart from the outsole's near-black `edge`.
- **The denim's wash**: `--wash amount,knee_z,knee_w,thigh_z,thigh_w,thigh_k` mixes the legs' front toward
  `--light-denim` by up to `amount`, in two Gaussian bands (the knee, the thigh at `thigh_k` of it), fading round the
  sides as cos^1.5 of the angle from the front and broken by a 6 cm value noise (`clothes_denim_tex.wash_weight`); the
  back keeps the dark denim. `denim.json` `wash` holds each leg's mean and max share.
- **The side bulge** at the back of the hip (side Idle): the trousers follow the body's own seat. Measured on q7's
  rest pose (the side silhouette's back line, x > 0): the body's seat peaks at 15.3 cm behind the origin at z 0.94
  and falls to 7.9 by z 0.82, the garment 1.5 to 2 cm outside it all the way (17.2 -> 9.9), so the cloth tucks under
  the seat instead of hanging from it; and the back band and panel stand 3 cm out at z 1.04 to 1.08 (15.2 against the
  top's 12.0), a shelf over the seat. Not fixed in r12 R: a fix lets the legs' back hang straight from the seat's
  peak (a side-view hull of the back line) and lowers the band's shelf.

### The toe cap as a rounded rubber shell; the shoe camera; the wash (art #199 r12 S)
- **The squarish front** was the rubber's wall: under the toe cap it climbed with the trace's sole line to about 5 cm
  at the tip, vertical, and the canvas stepped in 2 mm (`cap_step`) where the painted cap began: a box nose with a
  crease. `cap_round` (0..1) keeps the wall under the cap that share nearer its height at the cap's back end (eased
  over the cap's whole reach, `sneaker_geom.cap_drop_weight`; never under the band's top + 4 mm), so the foxing's
  two navy lines run level round the toe; where the cap covers the join the step in and the upper's 2 mm inset fade
  out (`cap_weight`), and the toe box's dome rounds over from the low wall as one rubber shell. The sole's arcs are
  counted as if the wall kept its height, so the stripes painted by v stay on their rows. A first try lowered the
  wall by a length weighted by the cap's arc: the arc's 12 mm ease made a step in the navy lines where the cap ends.
- `cap_lip_n`: `cap_lip` along the surface's normal in the column's plane (`lip_normal`); along the outline's normal
  a lip on the toe's top moved sideways and did not read (r12 R's 2 mm showed nothing).
- The recipe: `cap_round=0.8`, `toe_cap=0.034/0.060/0.012` (the cap's arc longer: it covers the taller dome),
  `cap_lip=0.0015`, `cap_lip_n=1`: 2,822 triangles per shoe (no new rows), width 16.16 cm, profile overlap 0.90.
- **The shoe camera**: the Godot shoe tiles are centred on the shoe's middle (x 0.12, z -0.03), all at one scale
  (0.46 m tall), so the heel is no longer cut, and a concept|build page puts the concept's side, front and back
  crops beside them at that scale (the spec's `px_per_cm` 4.64).
- **The wash** `--wash` amount 0.18 -> 0.27 (judged in a leg close-up).
- **The side bulge, a try left out**: hanging the legs' back from the seat's peak by the side view's upper convex hull
  of the back line barely changed the silhouette (under the peak the line falls convex, the hull follows it) and the
  carried seat pockets stood out as a knob in the side Idle. The fix needs a hang with a slope limit and the pockets
  re-laid on the moved cloth, not carried.

### The stays' lean, the collar roll's line, the turn-ups' shade (art #199 r12 T)
- **Measure first.** Read on the concept|build page at one scale, the build's side silhouette is not lower than the
  concept's: over the floor at 10-70 % of the length from the toe the concept stands 6.8, 7.2, 8.8, 10.1, 11.8, 14.1,
  11.8 cm, the build within about 1 cm of it, and the Blender overlap against the trace has the build a little
  taller (bands +0.4 to +0.9 cm). The trace matches the concept's pixels within 0.5 cm. What reads low and flat is
  the near side: the columns' round shoulder (`_ring_point`: the rise `sin`, the run in `1 - cos`) turns level at
  the rim, so the stays lie as a flat deck, their eyelets face up and the side view shows a low wall under it.
  Lowering `prof_lace` (14 -> 8 mm) lifts the whole lacing over the trace (overlap 0.90 -> 0.88): not used.
- `stay_lean` (0..1): over the slot (the rim from its rear end to the throat, eased over `stay_ease`,
  `sneaker_geom.stay_weight`) the columns blend that share toward a straight line from the join to the rim: the
  stays lean like the concept's, the eyelets on a leaning face. The recipe 0.8: overlap 0.899 -> 0.896, the middle
  band's excess height +0.93 -> +0.62 cm; in Godot's side view the change is small (heights at the stations within
  0.5 cm of before), the eyelets still read weakly from the side.
- `roll_smooth`: the collar roll's centre line (in plan) and out directions smoothed along the heel, its ends kept,
  and `roll_seg` 6 -> 8; its heights stay (the rim's are smoothed already, `rim_z_smooth`). 2,898 triangles per
  shoe. In Godot the heel's top edge barely changed: the waves are not (only) the roll's line.
- **Not solved, a regression**: with these the shoe's highest point fell 13.53 -> 13.15 cm and Gate 2's
  `ankle_strip_h` reads 4.45 cm, over its 3.26 + 1.0 (likely the lean: the eyelets sit `eyelet_in` down a steeper
  face, so the tongue and bow, `tongue_rise` over the top eyelets, sit lower; not yet proved). Next: `tongue_rise`
  +4 mm, or the lean off.
  Proved and fixed in r12 U: the shoe alone at the recipe's spec, lean 0 vs 0.8, has its highest point at the same
  vertex (the tongue's top) 13.53 vs 13.15 cm; `tongue_rise` 0.016 -> 0.020 puts it at 13.55 (0.024: 13.95);
  Gate 2 of the recipe's build (r12 u1): `ankle_strip_h` 4.05 cm, within.
- **The turn-ups**: `--cuff-light` 1.0 -> 0.70 (the concept's side and back turn-up pixels are darker than the build's
  at the same hue: the paleness was its lightness against the darker legs); `--cuff-ring` 0.241/0.065 ->
  0.238/0.062 and the `--plain` cut with it: `turnup_h` 6.45 -> 6.15 cm (spec 6.5 +- 0.5; the concept's side reads
  about 5 cm), the hem and the ankle strip unchanged.

### The black leg smears in Godot (art #199 r12 U)
The front Idle's black smears on her right thigh (the left of the picture) and the back Idle's on her flank moved
from frame to frame. `frames --diag` (docs/godot.md) shot one Idle frame (1.875 s) with one switch at a time:
`noshadow` and `hide=chameleon_char` (the body, so the hands, hidden) took them away, `nossao`, `nonormal` and
`--lod off` left them as they were. They are the hanging hand's cast shadow from the High look's key light (the key
comes from her right front, the hand hangs about 8 cm beside the thigh; the light's angular size of 1.5 degrees
keeps it nearly hard), black because the dark denim in the key's shadow has only the weak sky ambient (0.12). Not a
fault of the garment: its normals, tangents, LOD, its normal map and the skin under it are clear. What would soften
it is the look's light (`shadow_opacity` 0.6: a grey patch; `light_size` 4: noisy), a look decision for the
engineer, or the hands held further from the legs (the body's clips). The faceted dark wedges on the inner knee also
go with `noshadow` only: the other leg's and the trousers' own shadow edges.

The stripes, measured (r12 U): the concept's sleeve period is 12-16 px (about 15) at its 4.64 px/cm, 3.2 cm, navy
about 45 %; its torso's 10-11 px, 2.2-2.4 cm. The recipe's `--stripe 0.022,0.455,0.032` is the same, so the stripes
are not finer than the concept's. At the frames sheets' scale (about 2 px/cm) a torso period is about 4.5 px;
`--diag aniso` changed the oblique sleeves' stripes only slightly.

### The sneaker built from its parts (art #199 r12 V)
Steps K-T tuned one surface of columns (`sneaker_geom.build`) to the traced profile: its outline matched (overlap
about 0.90), but it still read as a slipper, because a sneaker's parts did not exist as parts. `--sneaker ...,parts=1`
builds it like a canvas low-top instead (`tools/blender/sneaker_parts.py`; the old shell stays for the other bodies,
`parts=0`). Every part is its own geometry in the foot's frame, fitted to the same outline (`last_k`, `straight`,
`toe_round`) and the same trace:
- the sole: the outline `sole_out` out, from the outsole's bottom (rounded by `sole_round`, lifted `toe_spring` at the
  tip) to the foxing's top, level at the trace's rubber line's median x `fox_k`; a flange in under the upper and the
  bottom. Its UV v is the height over the bottom, so the two near-black lines (`sneaker_build.FOX_LINES_MM`: 7 mm over
  the bottom, 7.5 mm under the foxing's top) run level all round;
- the upper: the quarters are columns from the foot line behind the throat to the rim, each a cubic Bezier leaving the
  foxing straight up and arriving at the rim at `stay_deg` over the floor along the stays (they stand: 55 in the M8
  recipe) and `collar_deg` round the heel (78: the heel cup), handles `q_bez`; the vamp is `v_stations` cross arches
  from the throat to the toe under the trace's top (less the lacing's allowance fading over `toe_fade`), handles
  `v_bez` (fuller), the slot's gap and the stays' lean closing over `vamp_close`; its rear arch is the quarters' first
  and last column, and the seam between them is painted as a line with a stitch row;
- the opening: the collar is the leg's section at `collar_z` x the ankle's height behind its middle, `collar_clear`
  out, its radii smoothed (`collar_smooth`): a clean curve that hugs the ankle, no waves; its sides run on to the
  slot's rear corners (`corner_in`); the slot is `gap` wide at the throat and `gap_rear` at the top; the heights are
  the trace's (the lace line, the collar's dip under the ankle bone and its rise to the heel), smoothed (`rim_smooth`);
- the toe cap: a rubber shell `cap_t[2]` thick over the vamp's front, its edge a U from above (whole arches ahead of
  `cap_t[1]` behind the tip, easing down to nothing at `cap_t[0]`), its foot tucked behind the foxing's top edge;
- the collar roll and the stays' binding: one closed tube along the rim, `roll_r` round the heel, `bind_r` on the
  stays (eased over `roll_ease`); a lining inside the collar and an insole;
- the tongue: a curved plate under the slot (`tongue_wing` under each stay, following the stays' slope down), its
  top `tongue_rise` over the lace line's top;
- the eyelets: `eyelets` steel grommets per stay (`eyelet_r`, `eyelet_seg`) `eyelet_in` under the lace edge along
  `eyelet_span`, each set on the stay's surface normal, so they face out and read from the side;
- the laces: flat strips (`lace` width and thickness) crossing between the eyelets, a front bar, and a bow whose
  loops droop down the stays (`bow`, `bow_droop`).
Faces are wound by an outward hint, so every part's normals face out (tests: `test_sneaker_parts.py`). The parts
are many islands, so `sneaker_build.shoes` names the opening's rim on the object (`rim_world`, `heel_rim_z`) and the
dress takes it in place of the main island's boundary. The atlas is `sneaker_parts.ATLAS`: a metric canvas box (one
weave on every canvas part), the rubber box, the cap, the tread, the lining, the steel's bands, the laces
(`sneaker_build.paint_parts`). The shoe-only loop: `tools/out/s12/v/try.sh NAME "EXTRA"` (Blender, about 80 s:
textured and per-part coloured tiles, the profile overlap).

The M8 recipe's build (r12 V, `dress/r12/v2`): 3,256 triangles per shoe (sole 550, upper 926, cap 204, roll 396,
lining 112, tongue 128, eyelets 560, laces 380), length 32.3 cm, the sole 17.2 cm wide, the foxing's top 3.63 cm,
profile overlap 0.888 (the old shell's 0.90; the stays standing at 55 degrees cost a little), the opening's perimeter
27.3 cm round an ankle section whose hull is 30.4 cm (the hull takes in the instep's front), the eyelets' normals
about 45 degrees out of the stays. The concept's station heights (the shoe page's side row, 10-70 % from the toe)
6.8, 7.2, 8.8, 10.1, 11.8, 14.1, 11.8 cm against the build's 7.0, 7.9, 8.9, 9.7, 10.9, 12.5, 12.6: the lacing's top
at 50-60 % is 1-1.6 cm under the concept's (its laces stand higher there). Gate 2's `ankle_strip_h` 3.23 (3.26 +- 1);
0 pokes and no exposed skin in all 18 clips.

### The shoe's bow, grommets and foxing lines; the turn-ups' roll and colour (art #199 r12 W)
The sneaker (all in the recipe's `--sneaker` spec):
- the bow: `bow_yaw` turns its loops from straight out toward the toe, `bow_tilt` turns their flat side from up
  toward their own side so they read from the side, `bow_lift` raises the knot (`sneaker_parts.bow_dir`, `bow_up`).
  M8: `bow=0.034/0.017,bow_droop=18,bow_yaw=55,bow_tilt=35`. A loop standing up is not in the spec's traced
  profile (the trace has no bow), so the bow costs the shoe-only profile overlap about 0.01 (0.888 -> 0.878);
- the grommets: `eyelet=0.27/0.28/0.30`, `eyelet_hi=0.56/0.57/0.60` (darker steel) and a 3.6 mm hole
  (`eyelet_r=0.0080/0.0036/0.0018`); the laces 11 mm wide (`lace=0.0110/0.0018`); `heel_slim=0.72`;
- the foxing's lines: `sneaker_parts.FOX_LINES_MM` holds per line its middle, height and reach (the share of the
  sole's perimeter each way from the heel): the concept's one line round the toe just under the cap and the canvas
  (-4 mm under the foxing's top, all round) and a low second line (11.5 mm over the bottom) only from about 38 % of
  the length from the toe round the heel (reach 0.31); `fox_line_mask` paints them.

The turn-ups: `--cuff-ring`'s 8th and 9th values give the outer wall a soft roll (`clothes_shell.cuff_profile`'s
`folds`: a bulge out a third of the way down, a crease in two thirds down), weighted round the leg by `fold_wave`
(0.45-1, mirrored per leg) so it swells and eases rather than forming an even ring; M8 `0.0022,0.0010`. The denim
step colours the turn-ups' outside on its own: `--cuff-colour` (M8 0.42,0.46,0.52 sRGB, before `--cuff-light`; the
legs' wash keeps `--light-denim`), `--cuff-mottle amp,scale` (a value-noise fade, M8 0.30 at 6 mm) and `--cuff-seam
half` (the outseam's two stitch rows carried onto the turn-up, M8 +-4 mm). In Godot (the shoe page's side row, lit
side) the turn-up samples sRGB (128,137,149) against the concept's (125,135,147); r12 V's was (141,158,174).

### The crew neck's rib and the cuffs as bands of their own (art #199 r12 X)

On the concept the shirt's neck edge is a white rib band (about 1.2-1.6 cm) with the first navy stripe right under
it, and each sleeve ends in a navy band (about 2.2 cm at the concept's 4.64 px/cm). r12 Q's rib raised the top's
own rows near the rim; they are about 1 cm apart there, so no band showed. `--top-body-cfg` now builds the bands as
rows of their own (`clothes_denim.top_bands`, before the lip):

- per band, every vertex's distance from its rim's polyline (the collar: the boundary inside the shoulder seams; the
  cuffs: outside them); the mesh cut along the iso-lines at the band's width and at width + ramp (edges split where
  the distance crosses, the points joined across each face; a crossing within 5 % of a vertex moves that vertex
  instead, so no slivers; boundary edges are never split). The ops re-index the vertices into the deleted ones'
  slots, so the originals take their own index back afterwards (the lip reads `dirs`/`offs` by index);
- the band stands `collar_h` / `cuff_h` out along the smoothed normal, falling off over the ramp
  (`clothes_shell.band_weight`): a lit band over a soft shadow line;
- after the stripes' v (`idle_stripes`), every face whose vertices all lie in one band (within 0.3 ramp of the cut:
  a moved vertex sits a little off the level) takes its band's patch in the stripe image (`clothes_denim.band_uvs`):
  v by the distance from the rim (`band_v`), u kept; the collar's patch (`COLLAR_V`, under the torso's first stripe
  row) painted the shirt's white, the cuffs' (`CUFF_V`, over the sleeves' shoulder ends, v at most 0.6 there) its
  navy, both with a knit rib across u (`rib_px`, `rib_amp`, `rib_shade`);
- `collar_phase=1`: the torso's v shifted so a navy row starts at the front's band edge (`navy_start`; the stripes
  are horizontal and the neck tilts, so the back's edge lands where it lands).

Keys `collar_w`, `collar_h` (1.5 mm), `collar_ramp` (3 mm), `cuff_w`, `cuff_h` (1 mm), `cuff_ramp` (3 mm), `rib_px`
(4), `rib_amp` (0.08), `collar_phase`; all off by default. The M8 recipe: `collar_w=0.016,cuff_w=0.025,
collar_phase=1` (the report: `top_body.bands` per band its cuts' splits and joins, `top_body.band_uv` the faces per
band, the phase's shift and the highest v outside the bands).

### Version 2 of the body; the elbows, the strap tabs, the seat pockets (art #199 r12 Y)

The recipe's body is now the chameleon package version 2 (art PR #414: the round-3 strafes, the old crouches, the new
Idle/Walk/Jog/Sprint): `clothes-m8/body/m8_v2/chameleon_char.blend`, made from
`assets/character/alien_chameleon/export/alien_chameleon.glb` (sha256 `772b9bc1...`) as `m8_1729` was (the GLB
imported, the Icospheres dropped, the pose cleared, every action kept). Its rest skeleton, mesh and weights match
`m8_1729`'s to 0.0 mm (a dump of both: bones' heads and tails, every vertex, every vertex group), so the fit at rest
stays valid; only the clips differ (the strafes and crouches by up to 16-23 cm at a bone, Idle by 0).

- **The elbows** (`--top-body-cfg elbow_fill=k`, `clothes_denim.elbow_fill`): the top is an offset of the arm's skin,
  and the M8 arm is narrow at the elbow (at rest about 40 mm from the bone line there, 55-60 mm over the forearm's
  bulge and the biceps), so the sleeve kept the hollow and read pinched on the inside in a bend. Each sleeve vertex
  within `elbow_half` (6 cm) of the elbow, fading over `elbow_ramp` (4 cm), moves out radially by the share k of its
  hollow under the upper hull of the sleeve's (t, r) profile in its sector round the rest arm (`elbow_sectors` 12,
  the two nearest blended; `clothes_shell.upper_hull`, `hull_at`, `zone_weight`, `fill_step`), at most `elbow_cap`
  (8 mm). Outward only. The M8 recipe: `elbow_fill=0.6`. The cause measured first: in Walk the sleeve's gap to the
  skin on the bend's inside stays 5-7 mm (`tools/out/s12/y/elbow.py`), so the weights were not the cause; the
  hollow is the body's shape.
- **The strap tabs** (`--strap-tab-round rad,n`, `clothes_shell.tab_half`): the straps' front ends had square
  corners; the first station interval is split into n and the strip narrows toward its end as a rounded rectangle of
  corner radius rad. The M8 recipe: `0.012,4`.
- **The seat pockets** (`--pocket hem,twin,shade,seat_lift,rim_px`): in the back's shade the seat went near black
  and its pockets with it; the seat pockets' patch is now a lighter wash (times `seat_lift`) with the rim's shade
  over `rim_px` texels. The M8 recipe: `0.012,0.004,0.35,1.25,3`.

### The bow's soft loops, metal grommets, a round heel; the turn-ups' two rolls (art #199 r12 Z)

- **The bow** (`--sneaker bow_sag=m`, `sneaker_parts._laces`): each loop's points drop by `bow_sag` x (x / length)^2
  along it, so the far end hangs lowest and the loop reads as soft lace, not a stiff ring. The M8 recipe: loops 46 x
  16 mm, `bow_seg=16`, `bow_sag=0.009`, `bow_droop=26`, `bow_yaw=50`, `bow_tilt=20`: long loops lying low on the
  throat, toward the toe.
- **The grommets** (`steel_metal`, `steel_rough`, `sneaker_build.orm_pixels`): the shoe stays one material, now with
  a metallic-roughness map (G roughness, B metallic; the glTF exporter writes it as `metallicRoughnessTexture`): the
  canvas, rubber and laces at roughness 0.85 and metallic 0, the grommets' texels (the atlas's steel box) at
  `steel_rough` and `steel_metal`. Without the keys (0.85 and 0) no map is made. The M8 recipe: 0.35 and 0.9.
- **The heel** (`heel_bulge`, `heel_deg`, `heel_reach`, `sneaker_parts.heel_weight`, `col_curve(..., bulge)`): the
  quarters' columns at the heel's back, by a weight 1 at the heel's middle column easing to 0 over `back_n` x
  `heel_reach` columns, have their rim handle moved out by `heel_bulge` (the wall leaves the sole straight up, swells
  high and rounds into the rim) and/or arrive at the rim at `heel_deg` in place of `collar_deg`; the rim itself is
  unchanged. The M8 recipe: `heel_deg=45,heel_reach=1.3`, no bulge (the bulge with `heel_deg` showed a light patch
  low on the heel's back; either alone did not; the bulge alone rounded less).
- **The turn-ups** (`--cuff-ring` values 10 and 11: `bulge2`, the wave's floor; `clothes_shell.cuff_profile` with
  three folds, `fold_wave(a, sgn, lo)`): two rolls down the outer wall (a bulge a quarter down, the crease in the
  middle, a second bulge three quarters down), the second's wave turned against the first's round the leg, and the
  wave's floor lowered from 0.45 so the rolls deepen and ease as cloth does. The M8 recipe: bulge 3.0 mm, crease 2.5
  mm, bulge2 2.2 mm, floor 0.25.
- **The elbows**: `elbow_fill=0.9,elbow_cap=0.012` (r12 Y's fill, stronger).

### The tucked top's gap, the back slit's strip, a lower bow and a rounder sole (art #199 r12 AA)

- **The white slivers under the bib** were the tucked top showing through the trousers' front: a ray through the
  sliver (x -0.02, z 1.035 in Idle) met the trousers and then the top 0.2 mm behind them. The band and bib follow
  Hips and UpperChest stiffly while the top keeps the skin's weights, so the pose closes a gap the rest still had.
  `--top-under zmax,gap,skin,reach,per_clip,cap` (`clothes_denim.top_under`, after `--zip-back`): in `per_clip`
  frames of each `--top-under-clips` clip (Idle, Walk, Jog_Fwd, Crouch_Idle), every top vertex under `zmax`: its
  skin point and normal from the whole skin (`body` and `body_removed`; the dressed body alone has holes under the
  cloth and found nothing), the trousers' inside along that normal, the depth `clothes_fit_geom.tuck_depth` asks for
  (`gap` under the trousers, never nearer the skin than `skin`). The most any pose asks comes off the vertex at rest
  along its rest normal, at most `cap` (a crouch asked 14 mm of one vertex) and never nearer the rest skin. The
  recipe: `1.06,0.003,0.0015,0.03,4,0.006`.
- **The back's V slit** under the band: `--zip-back`'s two sides had four and two points, so its weld found no pair
  and a 2 mm wedge stayed open (the dark notch in `back_low`). The fourth value 1 closes the two chains with a strip
  of triangles (`clothes_fit_geom.zip_strip`, `fill_slit`; each new corner copies its vertex's UV and custom normal)
  before the weld.
- **The shoe**: `bow_lift=-0.010` (the knot 1 cm lower over the top pair), `sole_round=0.011` (the outsole's bottom
  edge rounded 11 mm, the corners from behind less square), `heel_slim=0.62` with `heel_reach=1.8` (a narrower,
  rounder heel), `eyelet_hi=0.50/0.51/0.54` (the grommets' rolled tops darker steel: the lit rings in Godot were
  this colour, 0.80, not a lost map).
- **The grommets' map in Godot**: the GLB's shoe material carries the metallic-roughness texture (`sneaker_orm`), and
  `godot/check/inspect.gd` now reports per material `metallic_mapped`, `roughness_mapped` and their texture
  channels, so a godot-check shows whether the import kept it.

### Version 7 of the body, the diamond patch's V, the back panel nearer; D1 and D2 in the stand (art #199 r12 AB)

- **The body**: the chameleon package version 7 (`clothes-m8/body/m8_v7/chameleon_char.blend`, imported from the
  package's GLB as is). Its rest skeleton, mesh, vertex groups and weights equal version 2's to 0.0 mm; only the
  clips changed (art #417-#422). The 18-clip proof on it: 0 pokes, 0 exposed skin, 0 pieces inside another. The
  shirt's cuffs and the wrists depend on the hands, which art #433 (the four-digit hand) reworks: they are refitted
  after it merges.
- **The diamond patch's V seam** (`--back-patch 1.167,1.2054,0.06,0.010`, `--patch-lift 0.003`, the back bib's
  `border_top` 0.012): at 1.2 mm over the panel the strip was covered in Godot and showed only dark dots (ab1); at
  3 mm under the 3 cm border its V was nearly flat (ab2). A 1.2 cm top border, a steeper V (its arms rise 3.8 cm
  from the tip) and a 1 cm strip read as a stitched V in the back close-up (ab3).
- **The back panel nearer the shirt**: `back_standoff` read 1.03 cm (tolerance 0.5 +- 0.5) at 112 cm, the spine's
  groove under the flat panel; it was 1.04 at x = 0 since ab0 (ab2's 0.97 came from the measure's window around the
  centre). The pull-in held 265 of the panel's 272 vertices at `min_back` (1.5 mm from the top by nearest distance,
  the groove's walls), so a deeper `back` target changed nothing (ab5). `min_back` 0.5 mm: 0.92 (ab6); the dress
  stage's clearance `off` 4 mm instead of 5 took 0.2 mm (ab4).
- **D1 and D2 in the stand** (the engineer's option (a),
  https://github.com/xperiaroco2/prime-game-art/issues/199#issuecomment-7436219020): `[gate2] stand` measures
  `bib_lean_deg` in `Idle_Loop`'s first frame, the stand's meshes moved onto the rest's hips (Gate 2 above). D1
  passes (-1.29 deg). The side view first read 0.33 in the stand; the director then had it measured in the concept's
  stride (below).
- **The rows Gate 2 left unmeasured** are measured since this round (Gate 2 above): the band's depth, the back
  panel's side tops and their width, the diamond patch's bottom and width, the seat's width and depth.
  `back_side_top_z` and `back_side_w` were re-read on the concept's white rows (119.5 and 14.4 cm; the old 113.6 and
  22.5 had been read on a navy stripe row, where the outline merges with the shirt).

### D2 in the concept's stride, the closed sides, the back's line (art #199 r12 AB, the director's round)

The director's decisions after ab8: measure D2 against a pose that matches the concept, keep D1 in the stand,
lower no threshold, and follow the concept on what remains.
- **The stride** (`[gate2] stride`, Gate 2 above): the side view is measured with the Idle's first frame turned
  per bone into the concept side view's stride, a measurement-only pose. The legs are fitted to the concept's legs.
  The near arm is fitted to the concept's traced arm by a coordinate search on the dump's arm, turned rigidly per bone
  (the arm silhouettes overlap 0.62 at best: her arm is thicker and her forearm longer than the concept's). The far
  arm takes the same angles (the Idle's far arm hangs 21 deg back). The concept mask gains `concept_add`
  polygons: the straps and three dark areas behind the arm, which the colour rule reads as background.
- **Why the side IoU stays near 0.55**: an earlier note blamed the legs, but the side view counts the trunk's rows
  only (crotch to shoulder_top + 8). With the arms masked out of both pictures it reads 0.62, and 0.65 under the
  shoulder line. What is left belongs to the body and its Idle, not the garment:
  - the straps over the shoulder stand 4-7 cm higher, because the Idle raises her shoulders 2 cm over the rest and
    the shirt there is 3.6 cm over `shoulder_top`;
  - the bib's front is 1-3.7 cm behind the concept at 100-116 cm, because of the Idle's hunch; this is also the
    failing side station "bib front at the bust" (17.2 mm against 15). At rest the bib's front is within 0.1 cm of
    the concept at 98-103 and 116 cm (-8.4 against -8.4 at the bust). In the stand her shirt at the bust moves back 1.6
    cm and the bib 1.1 cm (its stand-off from the shirt 2 mm at rest, 7 mm in the stand): the body moves, not the
    garment. Moving the
    bib forward would break D1 and the bib's standoffs.
- **The back's line** (`--back-fill`, clothes_stiff_geom.back_fill_dy): the concept's back runs straight from the
  shoulder blades to the seat (826-838 px). The built panel and seat lay on her back, 2-4.5 cm in front of that line.
  The denim stage now moves the garment back along +y before the pose rest. The amount is a piecewise-linear profile
  in z (0 at 83 and 116 cm, up to 4.6 cm at 95.5) times ((y - yc) / r)^1.5 round an axis at y 0.022, so the sides
  fade out and the front stays. In the stride the build's centre back is within 0.5 cm of the concept from 84 to
  116 cm.
- **The closed sides** (`--side-close z_hi,tuck,off,cols[,smooth]`, clothes_top.side_close): the concept's side
  view is denim from the band up under the arm. Per flank, a panel of rows about 6 mm apart runs from the front bib's
  side edge to the back panel's (`_bib_panel` records both edges per row) from under the band's top up to 1.17 m.
  Each row has its ends tucked 10 mm under the panels and its inner columns (12 across) on the arc between them
  round her axis (angle and distance from the axis interpolated, so the panel runs flush with both edges; the
  straight chord cut into her and lay in a trench under the back panel's edge), kept at least 3 mm clear of the
  top by a smooth max (k = 6 mm: a hard max creased the panel where the lift began). The inner points are then
  relaxed 6 rounds toward their four neighbours (heights kept) and lifted clear again. Its top row is a
  stitched border. The denim stage classes it `side` (by place: one flank, across y = 0, top under 1.22 m), weights
  it like the back panel and refuses a build with any number of `side` islands other than 0 or 2. A first try to
  1.07 m was covered by the band and the bibs' corners and did not read; 1.19 m left a 20 cm gap between the edges at
  its top, with holes.
- **The legs' volume** (`--leg-widen` knots): the front view's widths, read on the concept every 15 px, are within
  0.5 cm from the thigh to the hem. One row at 73.5 cm is 1.7 cm narrower, and the turn-up's top at 19 cm is 1.2 cm
  wider.
- **The spec re-read on the concept**: `band_d` 20.5 (was 17.0: the M8 plus ease, never read on the concept),
  `seat_d` 24.0 (was 21.4), `back_standoff` 2.2 +- 0.6 (was 0.5 +- 0.5: with the panel on the concept's straight
  line, the gap is what her lumbar hollow leaves under it). Each row's note gives the concept's pixels.
- **The critic's majors**:
  - The crease at the back waistband's centre: close_centre and zip_back move the slit's sides onto their middle line
    after the tuck, and the legs' top then stood 4-8 mm out behind the band. `--retuck 0.015` first relaxes the
    zipped slit's box (clothes_denim.smooth_box, the legs' vertices only: twice zip_back's x window, from 1 cm
    under it to its top, 10 rounds), then runs the tuck again with a 15 mm reach. The retuck's fade counts from the
    nearest band point's height (`tuck_legs(local=True)`): counted from the band's lowest point anywhere (1.006 m,
    at its sides) it pressed the legs 1-2 cm under the centre back's lower edge (1.019 m) 8 mm in, the shards under
    the band.
  - The seam through the band's centre back (ab10d-ab11b): the halves, welded on x = 0, kept a sliver slit from the
    band's lower edge 1.5 cm up, its sides 1-3 mm apart. `--band-smooth xmax,rounds` first welds it
    (clothes_denim.close_band_slit: the band's rising boundary edges within 12 mm of x = 0 welded within 5 mm, a
    hole of up to 4 sides left there filled), then relaxes the band within xmax of the centre back (smooth_box with
    `edges`, `keep_z` and `fade`: the boundary straightens along itself, the rows keep their heights and so the
    stitch lines, and the move fades to 0 at xmax).
  - The back panel's edges beside the side panels: `--edge-relax xmin,xmax,rounds` relaxes the back panel's
    vertices at |x| from xmin to xmax (both sides, 0.98-1.30 m, heights kept, faded to 0 at both ends) after the
    back fill, whose fade to the sides is steepest there.
  - The stair-steps on the right flank in the game's look were not a shadow: they stayed with `frames --diag
    noshadow` and with the top or the body hidden. `--panel-normal` (clothes_denim.panel_normals) turned the back's
    custom normals per face by its centre (y over 0.05), and where that line crossed the flank's grid the faces
    either side shaded apart along a zigzag of edges. The turn is now weighted by each corner's vertex position (a
    smoothstep 3 cm either side of ymin in y, and 3 cm inside the z range's ends), so a vertex's corners turn alike.
    `frames --diag` (noshadow, nossao, nonormal, hide=NAME) is the quick way to tell a shading artefact from a
    shadow.
  - The collar's rib: `collar_smooth=6` (the top's config, clothes_denim.smooth_band) relaxes the band and its ramp
    ring, then smooths the rim along itself (Taubin: k, then -1.06 k, so it straightens without shrinking): the grey
    fold, the diagonal step and the crumpled top edge.
  - The black strip on the right thigh is the hanging right hand's cast shadow (r12 U), so it waits for the hand
    with the cuffs' jagged edge (art #433).
- **The director's ab11i review (r12 AC-AD)**, each cause measured before its fix:
  - The back waistband's centre (a V in the lower stitch, an upright crease, a faceted wedge with a dark crack
    under it). (1) Two faces there had UVs spanning the atlas (95 and 7 times the median UV size per metre:
    close_band_slit's hole fill and zip_back's slit), each drawing a squeezed streak of the whole map. `--uv-repair
    factor` (clothes_denim.uv_repair, at the end) maps such faces again from a sane neighbour's plane-to-UV map.
    (2) The stitching is drawn when the texture is baked, and the band changes after it: its halves (islands of
    their own until then) are welded at the slit, whose rims' last 1-2 cm flared 6-10 mm out, and pose_rest,
    band_smooth and band_level move it, so rows a fixed distance from the baked rim ran into a V on the final band
    whatever was done at the bake (rims run on to the seam, ac6-ac7; rows taken across at one height, ac9).
    `--band-stitch-ends` draws the band's stitching again after its last move (clothes_denim.band_restitch): its
    faces are rasterised in UV over the band's texels for their final rest positions, the rows lie a fixed height
    over the final band's lowest edge and under its highest at each angle round the waist (2 degree bins), the
    bake's margin texels take their nearest drawn texel's coverage, and the unstitched colour and roughness kept
    from the bake go under the new coverage in the albedo and roughness images. Measured in 3D from the nearest edge
    the rows ran from the lower lip's inner rim on the flanks (2-3 mm higher, just under the outer cloth) and from
    the outer rim at the centre, where the lip was smoothed away: a step 2 cm either side of the seam (ad3-ad5).
    (3) `--band-level xin,xout` lays the band's centre back on a curve fitted on its flanks
    (clothes_stiff_geom.band_level_moves), and the moved band's corners get smooth custom normals again (their old
    ones drew upright light and dark strips). (4) `--centre-relax xw,z0`
    (clothes_denim.relax_centre, after the retuck): in the box |x| < xw from z0 to 12 mm over the band's lower edge,
    sideways faces (|normal.x| over 0.8) lose their shortest edge, the legs are relaxed in x and z and laid on a
    smooth surface fitted beside and under the box (no further out than the tuck's depth inside the band's lower
    edge from 2 mm under it up), and the box's corners get smooth normals. Without the box's top it ran up the back
    panel and drew light rectangles there (ac3).
  - The side panel's join to the bib (a thin dark crack with a white sliver): rays in round the flanks in the stand
    went between the bib's side rim (2.3 degrees round from +x) and the panel's foremost fold (2.7 degrees) to the
    top. `--side-join reach` gives the side panel's ends the plates' weights (they swept 1-2 cm apart in motion) and
    `--side-overlap reach,ext_bib,ext_side` runs the front bib's side rim on `ext_bib` along its surface over the
    panel's front (and the panel's front rim `ext_side` under the bib). The bib's lap widens the bib by about twice
    `ext_bib` (5 mm: bib_bottom_w 24.27 to 25.20 against 24.0 +- 0.8, ad8), so the recipe's is 2.5 mm (24.71,
    ad15); the panel's lap poked through the bib in the stand at 10 mm (ad14) and is off. Two 0.5 degree slits at
    z 1.06-1.065 on the left (gap.py's rays) do not show in the close-ups.
  - The shirt's stripes stair-stepped beside the bib: ours. The top is the body's offset in 1-1.5 cm triangles, so a
    stripe (a plane's cut of a faceted surface) kinks at every edge, and seen at a slant the kinks read as steps (a
    Blender render without the game's look showed the same; one subdivision removed them). `--top-subdiv` cuts the
    faces seen at a slant there once with smooth 1 (the top's 9439 triangles to 17817), and `--restripe` makes the
    sleeves' v again from the final stand. Not yet on the torso's sides at the back (the jB close-ups, ad15, as on
    ab11i): there the torso keeps the rest's v (the stand's v left the upper back ragged, r11/e), the rest's level
    planes bend with the skinning, and the cut's new vertices take the old faces' UVs, so the steps stay.
  - The denim's moire (curved ripple bands in close-ups): beats baked into the albedo where an island's texels are
    1-1.5 mm and the 3 mm twill gets 2-3 texels a period; not visible at game distance nor in the jog video.
    `--twill-limit full,none` (clothes_denim_tex.twill_reach) fades the twill's swing where a texel's phase step to
    its neighbours passes `full` periods (none of it from `none`). The recipe's 0.2,0.35 touches 4% of the texels; a
    harder 0.12,0.2 (45%) drew flat rectangles on the back panel.

### Version 8 of the body: the four-digit hand under the cuffs (art #199 r12 AF)

- **The body** (the director's option (a)): the chameleon package version 8 (art #431/#434: the four-digit hand
  grafted at the wrist, the fingers' joints, the grips), `clothes-m8/body/m8_v8/chameleon_char.blend`, imported from
  the package's GLB as is (the same import as version 7: the armature, the 18 clips, no pose). The shirt's sleeves and
  cuffs are now built on its forearm, so the cuff fits the new wrist; dressing version 7 and grafting the hand after
  (ad15g) swelled the wrist past a cuff sized for the old one.
- **The fit's rest** (`clothes-m8/dress/r1/fit_v8/fit_base.blend`): the dress stage refuses a fit whose cloth bones
  rest elsewhere than the body's, and the Meshy trousers' few wrist vertices (from the T-pose fit) carry weights under
  0.04 on `LeftHand`, `RightHand` and `LeftThumbMetacarpal`, whose tails and frames version 8 moved. fit_v8 is r1's
  fit with its armature's rest set to version 8's (26 bones of the hands), its meshes unchanged to 0.0 mm.
- **The undertuck** (`--undertuck reach`, tuck_legs `above_only`): on version 8 the dress stage's cut kept one face
  of the Meshy trousers' top at the centre back (a 30 mm2 five-sided face from the band's foot 2 cm up; version 7's
  cut removed it, the same code on version 7 too, af3). The back fill carried it 4-5 cm out behind the band, beyond the
  retuck's 15 mm reach, and seen from behind it drew a wedge through the band's centre (af2). After the retuck and
  the centre relax, the legs' vertices at or over their nearest band point's height, the top the band covers, go under
  the band from up to 6 cm (51 vertices, the most 42 mm, af5).
- **D2 on version 8**: the deviations are bound to the body's print, and version 8 changes it, so they no longer
  apply; the engineer decides them again (the bounds are not changed). The side view's IoU fell from 0.543 (ad15,
  version 7) to 0.531788 (af5) only where the hand hangs: the four-digit hand is shorter, so more of the concept's
  area under it is uncovered (the overlays' difference is all in the hand's rows and columns); the garment's outline
  is the same. The station "bib front at the bust" is 17.241379 mm, as approved.

### The shirt under the joins, the seams' stripes, the legs' twill (art #199 r12 AG)

- **The shirt's shards at the joins** (`--top-under-back zmin,zmax,gap,skin,reach,per_clip,cap`, top_under's
  `zmin`): the white shards at the right strap's join (jF_R, jB_R, jBw_R) were the top lying on the back bib's corner
  and the strap's root within 1.5 mm in Idle and coming 0.5-1.3 mm out over them in Jog. They were never under the
  denim at rest, so neither following the panels' weights (`--follow-kinds`, strap and side panels too) nor removing
  the top's faces covered at rest (tried, af9: it opened holes into the hollow at the bib's edges) touched them.
  `--top-under`'s tuck, run again from 1.05 to 1.32 m over every frame of six clips, takes each vertex under the
  denim by what any pose asks, up to 6 mm and never nearer the skin than 1.5 mm; with the side panels' follow
  (`--follow-kinds bib_front,bib_back,side:0.06`) the rays from the six join cameras that meet the shirt within 1 cm
  in front of the denim, summed over every Jog and Sprint frame, fell from 1422/1369/768/1043/237/314 (af5) to
  475/319/93/54/7/13 (`tools/out/s12/af/shards.py`). What is left is at the waist's sides, where the shirt already
  lies on the skin (a 10 mm cap moved nothing more).
- **The sleeve seam's steps** (`--top-smooth x0,x1,ymin,z0,z1,rounds`): the set-in sleeve's seam (|x| = seam_x at
  rest) lies on a cut of the mesh, but its vertices' skin weights alternate between the arm and the chest, so in the
  stand the seam ran in teeth and each stripe stepped at it. The top's weights behind the armpits, smoothed 8 rounds,
  straighten it. The torso's and the sleeves' stripes have different periods (the concept's), so they still meet
  offset at the seam, as on a sewn shirt. Smoothing the rest's shape instead (tried, af14) folded the pose harder.
- **The legs' twill** (`--twill-texels 7`, clothes_denim_tex.twill_grid): the twill was the space's planes, which cut
  a curved leg in rings (wood grain at close range), 4.5 texels a period, beating when magnified; the baked map
  held the rings. On the legs it now runs along the texture's diagonal, one line per 7 texels of i + j, straight down
  each leg and exactly periodic in the map. The legs' maps hold about 1612 texels a metre, so 7 is 3.1 mm (5 was
  2.2 mm); `--pitch 0.00307` gives the panels the same. A larger pitch alone (`--pitch 0.0045`, af17) kept the rings.
- **The panels' twill** (clothes_denim_tex.twill_wrap): the built panels' islands lie at many turns in the map, so the
  grid's diagonal patched the back panel (af18). Their twill is now the space's, but on the torso unrolled as a
  cylinder about y = 0.02 (s = r * atan2(x, |y - yc|), the phase (s + z) / (pitch * sqrt 2)): a diagonal that follows
  the curved back instead of a plane cutting it in rings (af20, `back_low_12`).
- **The maps' size**: every map the character ships is at most 2048 (the denim's three 2048 x 2048, the coat's, the
  sneakers' 2048 x 1024, the shirt's 2048 x 1024), the contract's `texture_character_px`. A 4096 map is the
  engineer's call.
- **The bib's strip under the band** (`--bib-seat rise,clear,band_gap,reach,wmax`, seat_bib, after the bake): the
  bib ran on 3 cm under the band, but its lower strip lay in the shirt (up to 2.6 mm behind it) and moved on the
  chest's weights while the band and the shirt under it moved on the hips'. In Jog the band's top opened from the bib
  and the shirt showed through the strip (white flecks and a dark hollow at jFw_L/jFw_R, Jog frames 5-11 and 15-21;
  `tools/out/s12/af/poke2.py`: up to 20 of the front waist's shirt vertices a frame). Each bib vertex by the band's
  upper rim now sits `clear` in front of the shirt (under the rim never nearer the band than band_gap) and takes the
  nearest band vertex's weights, fully at and under the rim and fading to none `rise` above it; the pocket follows.
  The side panels on the band's weights too (tried, af25) twisted their lower corners harder. `--underlap
  length,inset,near` runs the panels' lower edges on under the band (a strip on the band's weights).
- **The waist's slots closed from the denim's side** (`--top-wall off,zmin,zmax,maxgap`, top_wall, after the bake):
  the rest of the flecks were the shirt seen through slots, not through the denim (`tools/out/s12/af/pix.py` rebuilds
  the frames tool's carried orthographic camera in Blender and lists the layers along a pixel's ray): the slot between
  the band's top and the bib, and between the bib's side edge and the side panel, which stands up to 5 cm off the
  shirt at the waist's hollow. Each boundary edge of the band's rim (`band:up`), the bib and the side panels between
  zmin and zmax and within maxgap of the shirt gets a facing in to the shirt, its inner edge `off` outside it; a slot
  now shows the denim's dark inside. The facing is its own piece (its outer row a copy of the edge, not welded) on the
  edge's own weights, a flange moving with its panel: welded and on the shirt's weights (af24) it closed a little
  more, but Gate 2 read it as part of the band and the panels (the band 5.9 cm high and 1.5 cm deep, the back panel
  stretched 27 % in Jog: 53 checks off). `tools/out/s12/af/slots.py` counts the shirt's pixels in the waist (the
  join cameras rebuilt as above, posed z 0.98-1.16 m within 16 cm of the hips, the sleeves left out, every Jog and
  Sprint frame at jFw_L and jFw_R); up to 1.09 m they fell from 2394 (af20) to 1205 (af26), and the seat alone took
  `poke2.py`'s shirt-through-bib count over Jog and Sprint from 400 to 19 (af21). A cap from the band's rim to the
  panels behind it (tried, af27) brought white flecks back at jFw_R. What is left: the side panels stand off the
  waist and move on the chest's weights while the band moves on the hips', so in Jog the flank opens over the band
  (jFw_L frames 17-21), and their lower front corners buckle over the band (their stitching smeared in a small
  wedge, as before this round). Closing that needs the panels joined to the band, not a facing.
  Grading the side panels' weights from the hips at the band to the upper chest over 15 cm (tried, af31: a harmonic
  fill of their skin weights) took the slots to 1012 but broke the plates Gate 2 asks for: the back panel part (the
  side panels inside its box) stretched 45-68 % in Jog and Strafe against 2 %, 36 checks off. The panels stay plates
  on the 1 cm hinge (`--stiff ... hinge=1.054,1.064`).
- **The side panels' lap at the back** (`--back-lap reach,under,over`, back_lap, after `--side-overlap`): the side
  panel's back rim is meant to lie under the back panel and the back panel's rim over it, but at the right flank the
  two rims crossed (`tools/out/s12/af/lap.py`: the panel's rim 2-4 mm outside the back panel at z 1.058-1.068, 6 mm
  inside it at 1.09), so Idle showed a slit there with the panel's own stitching in it. Each side panel rim vertex
  within reach of the back panel now lies `under` inside it, each back panel rim vertex within reach of a side panel
  `over` outside that, the first ring inside the rim half as far; only the upright rims move (with the feet by the
  band moved too, af32, the band's top opened at jFw_R, Jog frames 6-11). Rest geometry only: `--side-join` gives the
  rims each other's weights.
- **The side join wider** (tried, af34: `--side-join 0.05`, the recipe keeps 0.03): the slot between the bib's side
  edge and the side panel's tucked front end opens in Jog as the bib swings off the panel (the panel's inside and the
  top's edge showing, `tools/out/s12/af/pix.py` at jFw_R frame 7). With the panel's ends on the plates' weights over
  5 cm, `slots.py`'s count fell from 1370 (af33) to 1088, but the panels' feet in the waistband's box then stretched
  it 6-7 % in Jog and Strafe and the back panel bent 19 mm (Gate 2: 29 checks off). The constant counts (jFw_L frames
  1-9, jFw_R 4 and 12-14) are the sleeve crossing the waist, not slots.
- **The side panels' twill through the flank** (clothes_denim_tex.twill_wrap's `through`, the side panels' texels):
  twill_wrap's two halves meet at y = yc, which runs down the middle of each side panel, so the lines folded there in
  a chevron, and where the panel's lower corner creased in Jog it read as a pinched starburst (af33's sweep, gapFR).
  The side panels now take the front's arc on round past the side (arctan2(x, -y)), so their lines run straight
  through it and on into the bib's; they meet the back panel's mirrored lines at the lapped seam. The bake tells the
  side panels' islands afresh (`twill_through_islands` in `denim.json`): the stage's first island kinds did not name
  the baked islands, so af35 changed nothing. The chevron that sideL shows in Idle on the side panel's front half
  (y < yc, where `through` changes nothing) is still there (af36); its cause is not found yet.
- **The crouch's teeth** (the sweep's gapF Crouch, every frame): white teeth between the bib's foot and the band.
  `poke2.py`: about 45 of the top's vertices a frame (rest z 1.04-1.09 m, |x| 0.06-0.09 and the centre) lie up to 6 mm
  in front of the bib's foot; Jog has 0-5. `--top-under` and `--top-under-back` now sample the crouch and strafe
  clips too, with a 10 mm cap (af35), but the count did not move: the top already lies on the skin there, and the
  bib's stiff foot sinks into the belly when the chest folds over the hips. Only a bib that bends with the belly (a
  wider hinge than Gate 2's boxes allow) closes it.
- **The shirt under the sunk bib** (r12 AI, the director's front gap in every Jog and Sprint frame): `pix.py` on
  af36's Jog frame 4 found the shirt first in front, 1-4 mm out over the bib's foot at z 1.00. Where the stiff bib
  sinks into the belly the ray from the skin outward never meets it, and the skin floor kept the shirt over it.
  `--top-under`'s seventh value, `dive`, starts the ray that far under the skin, and a negative skin lets the shirt go
  under the old skin (the body's faces under the shirt are removed, so nothing else shows): `1.06,0.004,-0.010,0.03,
  8,0.018,0.020` (af38) moves 169 vertices, up to 18 mm. af38's sweep: no shirt in the front gap in Crouch, in
  Sprint's key frames, nor in Jog's but one fleck in frame 8; the Crouch's teeth are gone too. Still there: the bib's
  and side panels' lower corners crumpling in Jog, Sprint and Strafe, grey-blue teeth along the band's top in Sprint
  and Strafe, and at the back a dark slit under the band (the shirt shows through it in Sprint: no denim lies in
  front of it there, so the tuck cannot help) and spikes where the back panel's corners meet the band.

## Specs: a garment's numbers before its build (Gate 1, art #196)
Every garment is specified before it is built (the pipeline approved 2026-10-31: concept, spec and drawing, then the
build). `specs/<garment>_dims.toml` holds every size in cm on the body it is made for and as a ratio to that body's
landmarks (sole, ankle, knee, crotch, waist, bust, armpit, collarbone, shoulder_top; widths waist_w, hip_w, bust_w,
chest_w, thigh_w, knee_w, ankle_w ...), a tolerance per size, which concept view wins, the concept's own landmark
rows, and each part's behaviour (flat, bends, moves with which bones). `tools/blender/garment_spec.py` (plain Python)
loads it and refuses a file whose cm and ratio disagree by more than 0.1 cm; it also measures the landmarks on a rest
dump (`body_landmarks`: triangle-connected plane sections). `garment_spec_probe.py` (headless Blender, read only)
dumps a character's rest meshes and bones; `garment_drawing.py` draws one sheet per view (the concept | the spec over
the concept, placed by its landmark rows | the spec over a flat-shaded render of her body at 5 px/cm) and, with
`--build`, measures a dressed build against the spec (`spec_vs_<tag>.md/.json/.png`):

```
blender.run_script("garment_spec_probe.py", ["--blend", <char.blend>, "--out", <probe.json>])
cd tools/blender && $PYTHON_BIN garment_drawing.py --spec ../../specs/dungarees_dims.toml --body <char probe>
    --out DIR [--build <dressed probe> --tag d79]
```

- **The dungarees** (`specs/dungarees_dims.toml`, on B13): bib top 119.81 cm (the concept's 336 px by its bust and
  collarbone rows), 22.0 wide at the top, 21.0 at the band; pocket 115.9-102.0, 14.5 wide; straps 3.8 wide,
  vertical at 9.5 cm from her centre, buckles at 117.9; waistband 99.8-95.8 (her waist; d79's at 93.3), 24.5 wide;
  side buttons 97.1; back panel top 118.7 (a shallow U between the straps, as on the concept), 24.1 / 21.7 wide;
  legs 18.65 / 13.0 / 11.5 at thigh, knee and turn-up; turn-up 17.8-23.3; a 6.7 cm bare ankle over the sneaker rim.
  The bib's lean is the taste point: (A) a rigid plane on the band and the bust peak leans 8.7 deg, its top 4.5 cm
  off her upper chest (d80-d82's board); (B, the spec's choice) straight across with one smooth side-view bend over
  the bust, the top edge 0.8 cm off the shirt. The d79 build is off in 14 of 21 measured sizes (bib top -8.9 cm,
  band -6.5, hem -5.2). Her rest is a T-pose: her armpit landmark is a T-pose armpit, higher than an A-pose one.
- **The dungarees outfit on the M8** (`specs/dungarees_m8_dims.toml`, art #199): the chameleon concept
  (`ch_overall.png`, drawn on the older, chunkier base body) on the slender M8 (waist 18.1 under hips of 31.3,
  1.94 m). One scale both ways on the concept (`px_per_cm` 4.64, its height scale, which also matches the M8's hips
  and bust depth), so the spec's lines show where it is slimmer than the concept: the band 24.0 against the
  concept's 28.2, the seat depth 21.4. Bib top 124.1, 24.0 wide to 21.5 at the band; straps 4.0 wide at 10.0 from
  the centre; a cross-back (the straps cross at 124.3 over a diamond patch down to 115.6; the drawing draws it when
  the spec has `patch_w`); legs 17.0 / 12.5 / 10.5; turn-ups 23.3-16.8; a 3.3 cm bare ankle over the sneaker rim
  at 13.5. Four taste points are marked `TASTE POINT` in the file. Besides `[dims]` (the dungarees, which Gate 2
  measures) a spec may hold `[dims_<part>]` tables for the outfit's other garments (`[dims_top]`, `[dims_shoes]`):
  the same format and checks (`garment_spec.all_dims`), not measured by `measure_build`. Its dims that
  `measure_build` does not measure count as unmeasured, so Gate 2 cannot pass before it learns them (since r12 AB
  it measures every M8 dim).
- **Placing the spec on the concept** (`garment_spec.concept_pairs`, `garment_drawing.concept_map`): heights go
  piecewise through the concept's landmark rows, except those in `[concept] unmapped`. The armpit is unmapped: her
  T-pose armpit (118.05) against the concept's A-pose one (367 px) made the band 113-125 cm 1 px/cm under it and
  8.25 px/cm over it, so the first sheets drew a spec-exact bib top at row 351 instead of the concept's 336 (G2t3).
  A test keeps every mapped segment within 0.6-1.6 times the median px/cm and the bib and back tops on the
  concept's rows within 1 px. Re-derived through the fixed mapping, the numbers read off the concept in that band
  moved by at most 0.14 cm (bib top 119.95 -> 119.81, buckles 117.98 -> 117.92, pocket top 115.94 -> 115.86, back
  top 118.73 -> 118.67), each well inside its tolerance.

## Gate 2: the build's automatic checks and its review page (art #196)
The ADR `docs/decisions/2026-10-31-asset-pipeline-gates.md` lets no garment pass Gate 2 without these numbers. They are
general for any garment with a spec: the spec's `[gate2]` section (`specs/dungarees_dims.toml`) names the clips, the
parts, the joins, the flat and stiff parts, the stations and every tolerance; heights and boxes may name a measure
(the build's measured value of a spec size, else the spec's cm, else her landmark; `spec:NAME` always the spec's).

```
tools/run.sh frames <build.glb> --clips Walk,Jog_Fwd --video Walk,Jog_Fwd --compare '' --look high
    --video-camera 'torso@0,1.06,0~Chest/0.55/0' --out <raw>/.../video
tools/run.sh gate2 --spec specs/dungarees_dims.toml --body <undressed probe.json> --blend <build .blend>
    --poke <clothes_proof poke.json> --video <raw>/.../video --out <raw>/.../gate2 --tag dNN
    [--dress <dress.json> (recorded only)] [--probe <build probe.json>] [--probe-stand <its stand dump>]
    [--motion <motion.json>]
```

- **Rows in the stand** (art #199, D1/D2: the engineer's option (a), 2026-12-05,
  [art#199 comment 7436219020](https://github.com/xperiaroco2/prime-game-art/issues/199#issuecomment-7436219020)):
  every number is measured on the build's rest dump except those the spec's `[gate2] stand = { dims = [...], views =
  [...] }` names, which are measured on a second dump of the build in the stand, `reference_clip`'s first frame
  (`garment_spec_probe.py --clip <clip>`: the armature takes that action, the meshes and bones are dumped posed and
  the dump records `"pose"`; `gate2` makes it as `OUT/probe_stand.json`, or takes `--probe-stand`), with the same
  targets and tolerances. The stand dump is first moved so that the stand's `align` bone's head (default `Hips`)
  sits where the rest has it: the concept is placed on her rest's landmarks, and the M8's stand is 3.7 cm further
  back and 2.9 cm lower at the hips (unaligned, the side view read 0.12). The M8's `bib_lean_deg` and side
  silhouette are measured so: at rest her T-pose chest recedes 1.7 cm toward the collarbone and the concept
  stands, so neither could pass on her rest (-7.2 deg, IoU 0.43). A stand row's `how` names the pose and keeps
  the rest value as `rest_cm`; a stand view's sheet and overlay are drawn from the stand dump. `check_gate2`
  refuses a stand with a key other than `dims`, `views` and `align`, a dim the spec does not size, a view Gate 2
  does not draw, or a spec with no `reference_clip` (an empty stand is no stand); `gate2` refuses a stand dump of
  another clip or a rest dump before its Blender motion run.
- **Views in the concept's stride** (art #199 r12 AB, the director's decision of 2026-12-05: "Measure D2 against a
  pose that matches the concept"; the threshold unchanged; what stays off is under named deviations, below): the views
  the spec's `[gate2] stride = { views = [...], aim = { Bone = deg, ... }, align = "Hips" }` names are drawn from a
  third dump, a measurement-only pose never shipped: `reference_clip`'s first frame with each named bone turned in the
  side plane to `deg` from straight down (+ to her front; `garment_spec_probe.py --clip <clip> --aim Bone=deg,...`,
  the dump's `"pose"` ends in `aim <the same text>`; `gate2` makes it as `OUT/probe_stride.json`, or takes
  `--probe-stride`, and refuses one whose clip or aim text differs from the spec's). It is aligned on the rest's
  `Hips` like the stand. The M8's side view: the near leg steps back, the far one forward and the near arm swings
  forward, fitted to the concept side mask's leg centre lines within 1-3 px. `check_gate2` refuses a stride with a key
  other than `views`, `aim` and `align`, a view the stand also names, an empty aim, an angle outside -90..90, or no
  `reference_clip`; a stand dump with an aim is no stand dump.

- **Spec numbers** (`garment_drawing.measure_build`): every spec size on the build against its `tol_cm`. The
  hardware and the pocket are measured on the mesh (`garment_drawing.mesh_hardware`): a button is a connected piece of
  hardware (`garment_gate2_geom.is_hardware`: every face in the spec's `[gate2.classify] hardware_material` slot,
  else at most `hardware_max_verts` vertices; art #199 r12 P: the round buttons have 121 vertices, the buckles 128
  and the pockets 110, so no vertex limit tells them apart) and 3 cm across, its diameter the disc's (`garment_spec.disc_size`: the
  widest width across its thinnest direction); the buckle buttons sit in front over the band's top + 5 cm, the side
  buttons over 6 cm off the centre near the band's top; the pocket is a `*pocket*` material's triangles, else a
  piece on the bib's front. A part looked for and not there (d79's pocket is texture only; its bib ends under her
  bust, so no bust stand-off) is **absent**, a failure; a size with no measure written counts as unmeasured, and
  Gate 2 does not pass with either. Every size is measured on the mesh, none read from `dress.json`: the lean is the
  chord of the garment's centre front from the band's top + 0.5 cm to the bib top - 0.5 cm; the band's and the
  turn-up's heights are those of the separate pieces holding the band's top and the leg's lowest vertex (absent when
  that piece is fused with the rest, over 15 cm tall); the back top is the highest vertex within 1 cm of the centre
  back, its widths sections 1.5 cm over it and 2.5 cm over the band; the back stand-off the most of five heights
  (art #199 r12 AB, the rows unmeasured until then: the band's depth its own piece's section 0.5 cm under its top at
  the centre; the back panel, the largest piece wholly behind from under the band + 5 cm to under her collarbone, its
  side tops the outline's points furthest up-and-out (the most |x| + z a side) and its width the section 0.5 cm under
  them; the diamond patch the V seam piece behind (`--back-patch`) whose lowest point is at the centre, its bottom the
  strip's middle there and its width the piece's x span; the seat's width the garment section 6.5 cm over her
  crotch, its outer span, and its depth the back - front of the trousers' own piece there, the largest across her
  centre, so the lifted seat pockets stay out); the
  turn-up's width its section's outer width at its mid-height; the bare ankle the hem less the `shoes` mesh's highest
  point on her left (d79: 12.5, the collar's top, not dress.json's 11.1 rim). A garment with no front or no band
  points gives every size absent, never an error.
- **The build id**: `garment_spec_probe.py` and `garment_motion.py` record their .blend's SHA-256 (`blend_sha256`),
  and `frames` records in its `spec.json` the GLB and .blend it drew with theirs (`source`); `gate2 --blend` refuses
  a `--probe` or `--motion` of another build or one with no id, and counts the videos only when `spec.json` has the
  `--video-camera` shot (one shot only; `frames` refuses several) and its GLB is unchanged and of this build (the
  .blend's hash, or the GLB beside the .blend with its name). `check_gate2` refuses a `[gate2]` section whose names
  or expressions do not resolve (a misspelt station `dim`, a join's part); a hand mask `mask_<view>` is a path from
  the spec's folder and must be the view's box in size.
- **Silhouettes** (`garment_gate2.py`, plain Python): per view the build's garment as seen (z-buffered against her
  body, the shirt and the shoes), drawn at the concept's scale by her landmark rows (`garment_drawing.concept_map`; in
  front and back the legs moved onto the concept's leg lines, as the drawing does), against the concept's garment
  mask (`garment_gate2_geom.concept_mask`: blue over red and green, an opening of 4 rows that drops the shirt's navy
  stripes, a closing, the large pieces, the holes filled; `concept_mask_<view>.png`; a hand mask `mask_<view>` in
  `[gate2]` replaces it; `[gate2] concept_add = { <view> = [[[x, y], ...], ...] }` adds traced convex polygons in
  concept pixels to the colour rule's mask, for garment parts it drops: the M8's straps over the shoulder in the
  side view, thin and edge-on in shadow). The overlap is the intersection over union (`overlap_min` per view; the side view's over
  the trunk only, `overlap_z`, as the concept's side legs stride). `overlay_<view>.png`: green both, blue the concept
  only, red the build only. The stations' table: per station the concept's, the spec's and the build's cm and the
  error in mm against the spec (against the concept where the spec has no size), only where both pictures show the
  garment plainly (the concept's side arm hides the back at the bust; its bib is narrower than the spec's).
- **Motion** (`garment_motion.py`, headless Blender, every frame of each clip, measured from `reference_clip`'s first
  frame, the stand; from the T-pose rest every panel moves as the arms come down): the garment's pieces are classed as
  `strap` (over the collarbone with points in front and behind), `hardware` (its faces all in the `hardware_material` slot, else at most 60 vertices) or `panel`; a part
  is those classes inside a box, cut out of the rest or, with `select_in = "reference"`, out of the stand (the
  M8's bib, r12: `--pose-rest` re-solves a plate's rest for the stand, which lifted the bib's hinge row 1-3 cm over
  the band at rest, and the rest box took that join's ramp in as a 12-33 mm fold). Slip at a join is clothes_bibmove's (each moving vertex tied at rest to its nearest
  point on the other part, turned back by that part's best fit), flatness the largest distance from the part's own
  rest shape moved rigidly onto it (change from rest: lean B's drawn bend is the rest shape, only a new bend counts),
  stretch the edges' |length / rest - 1|, judged on the 95th percentile (the largest beside it: one torn edge;
  plain Python, none for a part with no edges). Each part's vertex count is a check of its own: a part with none
  fails (its numbers would pass empty). Pokes come from `clothes_proof.py`'s
  `poke.json` (`--poke`; run clothes_proof first).
- **The page** (`index.html` in OUT, with `gate2.json`, `numbers.png`): per view concept | the spec drawn over the
  concept | the build with the spec's lines at 5 px/cm (`garment_drawing.view_sheet` on the build's probe), the
  overlays, the tables, and the front close-up Walk and Jog videos (`frames --video-camera`, copied in as
  `closeup_<clip>.mp4`). The verdict is PASS only with every number measured and within tolerance (or under a
  named deviation, below) and both videos.
- **Named deviations** (art #199 r12 AB, the engineer's decision of 2026-12-05, relayed by the director: "Так,
  приймаємо"; `docs/decisions/2026-12-05-gate2-body-deviations.md`): `[[gate2.deviations]]` entries in the spec, each
  an approved exception to one check for one body. `check` is `overlap:<view>` with `min_iou` (the worst IoU it
  covers) or `station:<view>:<station name>` with `max_mm`; `body_mesh`, `body_above` (a landmark) and `body_print`
  (garment_gate2.body_print: 16 hex of SHA-256 over that mesh's vertices at or over the landmark, to 0.1 mm, in that
  view's own dump before alignment: the stride or the stand) bind it to the body and its clip's pose; `approved`
  quotes the decision and `reason` gives the numbers. A deviation covers its check only when the check fails its own
  threshold, the print matches and the value is no worse than its bound; the page, `numbers.png` and `gate2.json`
  mark the check `deviation <id>`, and the summary counts them apart. The thresholds stay in the spec, so another
  body, another Idle (the print changes) or another garment's spec is gated in full. The print skips the feet: the
  dressing moves them under the shoes in each build; over the crotch it was the same for ab10d, ab11e and ab11i.
  The M8 dungarees carry two: `D2-m8-idle-side` (the side IoU in the stride, floor 0.547295) and
  `D2-m8-idle-bib-front` (the bib front at the bust, ceiling 17.241379 mm), both the body's and its Idle's (the
  section above, "D2 in the concept's stride"). The bounds are the unrounded values of the build he approved (ab10d,
  shown as 0.547 and 17.2 mm), and Gate 2 compares each build's unrounded values (`iou_exact`, `err_mm_exact`, to 6
  places), so a rerun of that build cannot fail on the displayed rounding.
