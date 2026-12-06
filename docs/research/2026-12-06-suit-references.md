# Suit references (art #439, step 1)

The M8 avatar is a swappable alien head plus a full-body suit (art #439, supersedes the dungarees of #199). Step 1 of
its hero-piece path is the references: six games with full-body suits, their Steam store screenshots and every suit
or outfit DLC page, read for what the suits need. The review page with the images is the private artifact "Suit
references" (https://claude.ai/artifact/6cURXJpowaxLn9Ynh1rgWH, 2026-12-06).

## The board
`<raw>/refs/suits/<app id>/`: each store page's screenshots (`ss_NN.jpg`, full size), Steam's thumbnails
(`thumb/ss_NN.jpg`), the header capsule (`header.jpg`) and `refs.toml` (store URL, each file's source URL and SHA-256,
`public_repo_ok = false`, `ai_prompt_ok = false`, `ai_generated = false`), in the schema of the `refs` command;
`sheet_NN.jpg` are contact sheets of the thumbnails. Fetched 2026-12-06 under the standing yes for free downloads from
official sources. Private: never committed, never shipped, never in an AI prompt; we copy ideas, never the art.

The `refs` command is not on `main` yet (PR #380, branch `feat/reference-first`, still open), so the
board was fetched by a one-off script writing the same `refs.toml`, with the thumbnails and capsules the command does
not fetch, and the sheets drawn by that branch's `refs_frames.py` through `tools/runner/blender.py`.

| Game | Store pages (app id) | Screenshots |
|---|---|---|
| Lockdown Protocol | base 2780980; DLC Characters 3391970, Contrast 3391950, Holidays 3391960 | 42 |
| Deep Rock Galactic | base 548430 (the first 16 of 89); 14 armour and cosmetic DLCs: 801860, 2291670, 2934390, 2165590, 1283090, 3481460, 4207910, 4207920, 2416900, 1946960, 1797340, 1283091, 1430610, 1530640 | 92 |
| Among Us | 945360 (no DLC on Steam) | 10 |
| Lethal Company | 1966720 (no DLC) | 9 |
| Helldivers 2 | 553850 (its armour is sold in game, not as Steam DLC) | 15 |
| Astroneer | base 361420; Suit Bundle 2567000, Athleisure 2567010, Essential 2566990, Glitchwalkers 3042220, its cosmetic pack 3315070, Megatech cosmetic pack 4144820 | 33 |

201 screenshots from 29 store pages. Deep Rock Galactic's soundtrack DLC and Astroneer's soundtrack and evolution
bundle are left out (no suits).

What the store media lack: Lethal Company's and Deep Rock Galactic's base pages are mostly first-person gameplay;
their suits show only in a few frames. The DLC pages (Lockdown Protocol's, Deep Rock Galactic's, Astroneer's) are
the best suit references: line-ups and turnarounds on plain grounds.

## Findings
1. **The read at game distance is one big colour mass broken by dark joints.** One saturated colour on the largest
   flat masses (chest, back, upper arms, thighs), dark neutral breaks at joints, belt, gloves and boots. Fine detail
   disappears at mid distance (our judgement from the screenshots; step 4's game-distance sweep measures it).
   Helldivers 2 is the counter-example: dark, realistic armour in coloured light, where teammates in its screenshots
   are hard to tell apart by sight.
2. **Silhouettes differ by add-on shells over one body.** Deep Rock Galactic's armour sets all sit on one dwarf and
   change shoulder shells, chest plates, backpacks and collars; Lockdown Protocol keeps one middle-sized body and varies
   padding, plates, collars, belts and the tone layout; Astroneer varies helmet and pack. For us that is also the technical answer: each
   hard shell is rigid on one bone (chest, upper arm, thigh, shin), the joints between are soft bands, rings or
   bellows, and nothing hard crosses a joint.
3. **The head shows through an open collar or a clear dome.** Closed helmets (Helldivers 2, Astroneer's visors, some
   Deep Rock Galactic sets) hide the face and are out for a visible, swappable head. Every suit gets a hard neck ring
   that the head plugs into and that hides the join of the two meshes; a clear dome is an option per suit (it costs
   transparency sorting and must clear every head's crest and ears), not a rule.
4. **The glove is the part of the suit a player sees most.** Lockdown Protocol's first-person glove has dark fingers
   and palm, a suit-coloured back and cuff, and a metal wrist ring. Ours keeps the v8 four-digit hand's bones and
   proportions; fingers and palm a shared dark neutral, back and cuff in the colour zone, a wrist ring hiding the
   sleeve-glove join. Suits vary only the cuff and back plate.
5. **The player colour goes on the biggest masses, with one lit accent.** At least half of the visible front and back
   in the player colour (Lockdown Protocol and Among Us tint the whole suit; Deep Rock Galactic tints the plates and
   adds lamps or strips in the same colour, which read in the dark). Each suit ships one colour zone (a mask the game
   tints, flat and saturated, never a pattern), shared neutrals, and one emissive accent (neck ring, chest strip or
   back lamp) in the player colour.
6. **Fitted and bulky are two shell sets on one middle body.** Lockdown Protocol already mixes slimmer plated suits
   and padded puffy ones on one middle-sized body. Bulk is added outside by padding and shells, never by changing the
   body or the skeleton.

**Leave out:** closed helmets; dark low-contrast armour; detail that turns to noise at mid distance; patterns in the colour
zone; copies of any reference's look (Lockdown Protocol's dome and mask, Deep Rock Galactic's dwarf proportions, the
Among Us bean).

## Three directions for step 2
- **A. Work coverall (fitted):** a one-piece flight suit close to the body, the colour zone on torso and limbs, a flat
  chest plate with a lit strip, thin knee and elbow pads, a slim back unit.
- **B. Padded shell (bulky):** quilted volumes, big shoulder shells, a high padded collar round the neck ring, chunky
  boots and cuffs, a boxy backpack with a lamp in the player colour.
- **C. Segmented hard suit (middle):** rounded hard plates on chest, upper arms, thighs and shins, ribbed bellows at
  every joint, a half-dome visor collar that frames the head without closing over it, ring lights at neck and wrists.

All three keep the v8 skeleton, the four-digit glove, the neck and wrist rings and one tinted colour zone. Step 2
draws each with the head as a concept, scored by blind critics (prime-game#1790's protocol), after the engineer has
looked at the references. The concept briefs state these findings as plain design rules and name no game, and no
reference image goes into a prompt (CLAUDE.md, AI rules).
