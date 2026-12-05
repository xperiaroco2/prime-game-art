# The alien hand with four digits: references (art#431)

The engineer on 2026-12-04: the hand "looks odd"; he wants it reworked to a very high standard, ideally with four
digits instead of five. This note gathers the references the rework starts from, step 2 of the hero-piece path
(`docs/pipeline.md`).

## What we already decided and built (the strongest reference)
- **The split is decided.** Four digits means a thumb and three fingers. The engineer said so on 2026-10-28 (art#196
  comment 6467823137, "Four is the rule from now on") and again on 2026-11-20, after five digits were tried on the
  first-person hand: "five digits tried, four stand: three fingers and a thumb, the final word"
  (`docs/decisions/2026-10-19-alien-overlaid-face-four-fingers.md`). The contract holds it as
  `[kinds.alien] fingers_unweighted = ["Little"]`. No reference below argues for thumb plus two, so no other split
  is offered.
- **The first-person hand is approved and has four digits.** This is concept A refined, the engineer's pick of
  2026-11-11 (`specs/fp_hand_dims.toml`, built by `tools/blender/fp_hand_model.py` as a signed distance field).
  Its words, which are the design brief for this card too:
  - three thick, rounded fingers and a thumb;
  - soft rounded knuckles, and gentle creases so each finger reads in the fist;
  - smooth teal skin with a faint vinyl sheen, a lighter palm and fingertips.

  Its numbers (mm, a 208 mm hand from wrist to the middle finger's tip):

  | Part | Size |
  |---|---|
  | Fingers | 37 / 38 / 35 wide, thickness 0.88 of the width |
  | Middle finger | the longest, 110 mm knuckle to tip; the index and ring 97 |
  | Knuckle row | 131 mm wide, with 3-5 mm of palm between the knuckles |
  | Gaps | wider toward the tips |
  | Thumb | 36 mm wide, its root low in the mound, standing apart from the palm from 75 mm up |
  | Phalanges | 0.42 / 0.32 / 0.26 of knuckle to tip |
  | Fist | the knuckles bent about 60°, the middle joints 65°, the thumb laid across the first two fingers' middle phalanges; a palm-flesh fill (`cavity`) where the curled fingers leave a tunnel |

  The third-person hand takes this design at each body's scale, so the player's own hand and everyone else's are
  one hand.
- **What went wrong before.** These are all symptoms of the five-digit hand on recovered meshes:
  - art#416: fists with fingers inside each other;
  - art#415: crossed fingers on body B;
  - art#430: the v8 run fist's curled digit sinks into the palm;
  - art#419: crooked talking fingers;
  - art#422: jump fingers in the thighs.

  Five slim fingers on a palm built for them leave no room in a fist. Three thick fingers on a palm of the same
  width leave room for each one.

## Stylised hands elsewhere (web reading, 2026-12-05)
The web turned up little that is concrete about 3D game hands. Searches returned store models of four-finger
cartoon gloves (ArtStation, CGTrader) and general rigging tutorials, but no studio breakdown of a four-digit hand's
fist. One secondary source, a fan site rather than the studio, says a well-known platformer's furry hero was first
designed with four fingers and changed to five for a regional market. The common practice below is shared by
drawing guides and hand-rigging tutorials. It is a check list, not a measurement:
- **Fingers.** Fingers read at game distance by their silhouette. Give them thick tubes with rounded tips, gaps
  between them at the knuckles, and gaps that widen toward the tips; without gaps they merge into a mitten.
  The middle finger is the longest; equal fingers look more toy-like and flatter.
- **Thumb.** It sits low on the palm's side, off the fingers' line, about as thick as a finger or a little more.
  It is the main cue of a hand at a distance, so it must show open and in the fist.
- **The fist.** The fingertips go onto the palm's surface, never into it. The thumb crosses over the index's and
  middle finger's middle phalanges, outside the fist. A corrective shape keeps the curled joints' volume, and the
  palm leaves room for the curled fingers.
- **Relaxed.** The curl grows from the index to the outer finger. Our H1 `relaxed` grip already does this:
  12/10/2 to 28/22/6 degrees.
- **Rig.** Keep the five-finger humanoid skeleton with the unused chain present and unweighted. Our contract
  already does this.

Pages read for this note:
- https://design.tutsplus.com/articles/cartoon-fundamentals-how-to-draw-cartoon-hands--vector-21315
- https://www.cbr.com/ratchet-clank-things-didnt-know-lombaxes/
- https://www.artstation.com/marketplace/p/VXgXj/cartoon-glove-hand-with-4-fingers-low-poly-3d-model-uv-mapped
- https://80.lv/articles/intricate-finger-rigging-in-blender-by-ryan-lykos/
- https://subscription.packtpub.com/book/game-development/9781849513203/1/ch01lvl1sec11/using-corrective-shape-keys

## What this card does with it
- **Concepts.** The concepts are three variants of the approved design, built on the frozen body and judged by a
  fresh critic:
  - c1: the design as approved;
  - c2: slimmer, longer fingers, the tips further apart;
  - c3: chunkier, shorter fingers with a fuller thumb.

  No image generation is involved.
- **The build.** The hand is grafted onto each package's own mesh, and the four digits' joints move to the design's
  joints. Each joint keeps its rest rotation, so every clip's keys turn the new fingers about the axes they turned the
  old ones (`tools/runner/commands/_alien_hand4.py`).

## The second round: the centred layout (2026-12-05)
The engineer saw the first build (c1) and said it "looks as if we simply removed the little finger" and asked to
centre the fingers. He then drew what he wants in Paint, beside how it is now: the fingers centred like an ordinary
hand's, an alien one with four digits, organic, "so that at first a person might not even notice the missing finger".
The sketch is kept in the side-session notes (`hand-sketch/engineer-sketch-2026-12-05.png`), not in git.

What the sketch shows, and what the drawing guides say about stylised hands:
- **The middle finger is the hand's axis.** Construction guides start from the palm's block with the middle finger
  the tallest, and the knuckle line peaks at it. Cartoon hands with three fingers keep it so; the count is a known
  stylisation, as long as the middle stays the tallest.
- **The palm is built for the fingers it carries.** c1 kept a five-digit palm: its knuckle row's middle sat 18 mm
  toward the little side, with the little side's mound and 10 mm of palm past the ring. That empty shoulder is what
  read as a missing finger. In the sketch the palm flares from the wrist and the outer finger's edge runs on from the
  wrist's line.
- **The outer fingers fan out.** The ring leans out more than the index, because the thumb crowds the index's side.
- **The fingers are fuller,** narrower at the root and round at the tip, so three of them fill the hand.
- **The thumb sits low on the side and angles out.**

Pages read for this round:
- https://design.tutsplus.com/articles/cartoon-fundamentals-how-to-draw-cartoon-hands--vector-21315
- https://design.tutsplus.com/tutorials/human-anatomy-fundamentals-how-to-draw-hands--cms-21440
- https://sketchfab.com/3d-models/stylished-alien-creature-hand-96bd5806fea649a68b35d3a91430ff39

The concepts, the critic's scores and the chosen `sketch_1r` are in `docs/animations.md`, "The centred layout", and
`specs/alien_hand_dims.toml`.
