# The likeness gate

A build is scored against its approved concept by fresh-context critics before it reaches the engineer
([prime-game#1799](https://github.com/xperiaroco2/prime-game/issues/1799)). The numeric gates (gaps, pokes, finger
counts, spec sizes) measure numbers, not likeness: the suit of art#439 passed them with a cylinder "drum" where its
concept has a tunic hem, slipper boots and unlit rings. This gate asks the question the engineer asks: does the build
look like the concept?

The engineer, 2026-12-10, on the pinball clip and the suit's Gate 2 renders (paraphrased): we had a gorgeous, juicy
concept and keep arriving at a maximally raw simplification; build something so these misses stop happening.

## When it runs
- On every player-facing piece (a character part, a garment, a hero prop, a room or a field the player sees) whose
  approved concept exists: after each build step that changes its shape or look, before any review picture goes to
  the engineer, before the PR leaves draft and before it merges.
- Its settings are one file, `tools/likeness.toml`: the threshold (pass at 8), the decoy's limit, the number of critics
  and their model, the failures before a route change, the render and sheet settings, the route options.

## The command
`render` runs Godot and can pass 180 s: start it in the background with a log and read the log with `wait`
(`CLAUDE.md`, the 180 s rule):
```
tools/run.sh likeness render --piece <id> --concept <concept.png> --build <build.glb|.blend> \
    --desc "<one line: what the piece is and is meant to be>" --commit <the commit the build was made from> \
    > tools/out/likeness/render.log 2>&1; echo "exit=$?" >> tools/out/likeness/render.log
tools/run.sh wait tools/out/likeness/render.log
```
- **Checks first**, in seconds and before any render: the concept and its boxes, the views, and `--commit`, resolved
  to its full SHA in this repo (it must exist here: push or fetch it first). The verdict is for that commit, and a
  PR's verdict must name the PR's full head.
- **Renders** a skinned character's build through `frames` (an off-screen Godot window, `--look high` by default:
  the look the review pages show, with its cast shadows off, `[render] look_off`: the key light threw a hand's shadow
  across a thigh and dark streaks down the inner legs, on the plain alien body too, and the critics scored them as
  the build's; the concept is lit like a soft studio), with the game's own tonemap, exposure and glow over it
  (`[render.env]`, `frames --look-env`: prime-game's lobby environment, AgX at 1.15, glow 0.5 above 1.2), so emissive
  parts glow as in play and the colours are the game's, never pushed past them. The character wears its **game look**:
  `[render] dress = "auto"` (`frames --dress`) puts its package's look on a build with an alien's head (a
  `<id>_static_skin` material: `assets/character/alien_<id>/export/look/alien_<id>_look.json`). That look is
  alien_static.gdshader with the mask, the constant maps, the base skin and the levers, on the head and body
  surfaces, the way the game's `character_rig` dresses every player; the GLB's own head material is never what a
  player sees. A head whose look file is missing is refused. The skin keeps the art's own colour (the game's white
  tint): a player's colour pick is not the concept's. It stands in the pose of `[render] clip` at the concept's views: `[render] views` are `frames
  --closeups` shots, one per figure in the concept, left to right (default: the front and the three-quarter at yaw
  35, 2.4 m tall around 1.05 m). The views look level (pitch 0): a pitched camera sees the floor around the figure.
  `--views` and `--concept-boxes` (each figure's `x,y,w,h` in the concept, when its figures do not stand in equal
  strips) match another concept's framing. A `.blend` is exported first; a baked or textured one with `--textured`,
  or its colours are lost and the critics judge clay.
- **A prop, a room or a field**, which `frames` cannot pose: render it yourself at the concept's views in the review
  look on a plain background (`shot`) and give the PNGs with `--build-images 'front.png;three-quarter.png'` (one per
  view, in the views' order; `--views` still names the views). `--build` is then the file the renders show; its hash
  goes into the verdict.
- **Fixed parts** (`--fixed 'part; part'`): parts that are approved and that this build cannot change (an approved
  head asset, the body's proportions, the hands, the pose) are named in the prompt; the critics do not score them and
  list no difference about them. The decoy still has to score low: the calibration holds with them. `round.json`
  and the comment name them.
- **A cut figure is refused:** a build figure that touches the edge of its render cannot be scaled as a whole; give
  the view a larger size.
- **Sheets.** Per view, the concept's figure (labelled REFERENCE) and the build's (BUILD), cut from their plain
  backgrounds and scaled to one figure height (`[sheet] figure_h`): `sheets/<view>.png`, each under the critic
  protocol's 1568 px; all views on one sheet, `sheet.png`, for the engineer and the PR.
- **The decoy:** the build's own front render with its design broken (`[decoy]`), beside the same reference:
  - only the top 45 % of the figure is kept and the rest is background, so parts are missing; on the sheet the kept
    part is scaled to the figure's height, which gives a different silhouette class;
  - every colour's hue is turned 180°, and a grey part is coloured green, so no part keeps its colour;
  - the render's light, shading and finish stay, so it still looks like a real build and a lenient critic still
    rates its polish.

  It goes to the critics among the real images under a neutral name. A critic that scores it above `decoy_max` (4)
  is too lenient, and its round gives no verdict. This is the critic protocol's calibration (prime-game
  `docs/critic/README.md`, rule 5) for a likeness question. The decoy stays unlike the concept however good the build
  gets.

  The first decoy, the build's front flattened to a grey silhouette, did not. Once the suit's outline was close (step
  P, 88f80b13: 6 and 5), the silhouette earned outline credit (7 and 6), and the gate could give no verdict on a good
  build. A build that the decoy cannot change enough is refused, because it cannot calibrate the critics: under
  `min_unlike` (0.8) of the build's figure gone or recoloured, an all-black build for example.
- **The critics' folder** `critic/`: the sheets and the decoy as `i01.png ...`, shuffled by the build's hash;
  `prompt.md` beside it (not in it): the protocol's open question in an art lead's role, asked against the reference,
  with only the one-line description; never the build notes, the history or a known defect. `key.json` maps the
  names back; nobody opens it before the answers are in.
- A new folder per round, `<raw>/likeness/<piece>/<UTC time>/` (raw files are never overwritten); `round.json`
  records the concept, the build (path and SHA-256), the commit, the views and the route.

Then the session launches `critics` (2) fresh-context critics with the Agent tool, a read-only type (`art-reader`;
from a game-repo session, where that type is missing, `Explore`), model
`critic_model` (Opus: the gate exists because lenient reviews let simplifications through), not told about each
other, each given exactly `prompt.md`. Each answers one JSON object: per image a likeness score 1 to 10, "pass" or
"fail", and every difference with where it is, what the concept has there and what the build has instead, and a
severity. The session saves each answer as `answers/<critic>.json` and records:
```
tools/run.sh likeness record <round folder> --comment pr:<n> [--comment issue:<n>] [--page <artifact link>]
```
- **The verdict** (`verdict.json` beside the sheet): the score is the lowest any critic gave any real view; it
  passes when that is at the threshold or above and every critic said "pass"; no verdict when a critic was too
  lenient on the decoy or an answer is missing. The differences are listed by severity, each with its view and critic.
- **The comment** (`comment.md`, posted with `--comment`): the score, the critics, the differences as a table and a
  machine block `<!-- likeness-verdict {...} -->` with the piece, the status, the score, the threshold, the commit
  (`head`) and the build's and the sheet's SHA-256. The sheet goes to the engineer as a private artifact page
  (`--page`), never committed.
- A round is recorded once: `record` refuses a folder that has a `verdict.json` (a verdict is never rewritten), a
  folder with no answers, two answers from one critic, and a malformed `--comment` before it writes anything.
- Exit codes: 0 pass, 1 fail (`check`: refused), 2 no verdict, 3 the loop stops, 4 the tool could not do its work
  (a bad input, gh or git failed); 4 never changes a verdict.

## The game look, checked against the game
2026-12-12 (prime-game#1799): the shipped chameleon in the game's lobby. It was set up by a scratch scene
(`levels/lobby/lobby.tscn` with the GLB, dressed by the client's `AlienDress.dress_from`) and taken with `shot`, then
measured against the likeness render of the same GLB and of the suit's art#445 head (3b50a80a, `buildX2`). Forehead
mean sRGB:

| Source | Forehead |
|---|---|
| The concept (`2026-12-09-suit-abstract/neutral_a`) | 92, 145, 143 |
| The lobby, the game look | 151, 190, 187 |
| The lobby, the GLB's own material | 164, 193, 189 |
| The likeness render, the game look (`buildX2`, and the plain body) | 152, 197, 197 |
| The likeness render before, the GLB's own material (`buildX2`'s round) | 147, 191, 191 |

- The render matches the game within 10 per channel.
- The head is pale in the game too: the look's own base skin is sRGB 111, 191, 190 (`base_skin`), lighter than the
  concept's teal. That is the approved head, and the engineer's call, not the render's. Since art #450 the look wears
  its own darker `skin` (#3e6f6d) instead: 102, 146, 139 in the lobby.

## Probes: a round that is not recorded
A probe is a round that is rendered and scored but never recorded. Use it to check the tool, its light or its decoy
against a build, or to try a build that is not yet a step. A probe leaves the piece's history and its PR alone:
- `render --piece probe-<what> --out <a folder under tools/out/likeness/>`. A `probe-` piece keeps its own history
  folder, which `render` reads only for the route stop. `--out` keeps the round out of the piece's raw folder.
- `--build-images` takes renders that already exist, such as a round's `render/closeups/<view>.png`. The build is
  then judged on the same pixels without a new Godot render.
- The critics get `prompt.md` exactly as for a real round, and their answers go to `answers/`. Read the scores
  against `key.json`, or run `lk.judge` in a script, but never run `record`: it writes the verdict, the history and
  the comment.
- Say in the PR or the issue that it was a probe, with its folder and scores; a probe is never a verdict.

## Two failures change the route
The piece's history, `<raw>/likeness/<piece>/history.json`, counts the builds that failed since its last route
change (one build judged again counts once: a round run again after a tool fix is no new attempt). At `max_fails` (2), `record` and the next `render` stop the loop (exit 3) and print the route options of
`tools/likeness.toml`: another modelling method, a base model, or image-to-3D (which costs money and needs the
engineer's yes). The session asks the director with the sheets and the differences; `render --route <id> --route-ref
<the answer's link>` starts the new route. This is the asset gates' rule "two steps on one kind of defect mean a
change of route" (`docs/decisions/2026-10-31-asset-pipeline-gates.md`), made automatic.

## The PR gate
`tools/run.sh likeness check --pr <n>` passes (exit 0) when the PR's newest likeness verdict for its current head
commit passed, or when its body says `Likeness: not a player-facing piece (<why>)` with a real reason (code with no
build of its own, docs, research, concept batches) and no verdict was ever posted on it: a PR that went through the
critics is a player-facing piece. Every new commit needs a new verdict: the verdict's `head` must equal the PR's head,
so a rebase or a docs commit on a player-facing PR costs a new round (a render and two critics). Push the build's
last commit, run the gate, then leave the branch alone until it merges.
- A player-facing art PR leaves draft (`gh pr ready`) only after `likeness check` passes.
- The game repo's merge gate (`tools\run.cmd merge <pr> --repo art --base main`, run by the director) reads the same
  block from GitHub and refuses an art PR without it (prime-game `tools/runner/merge_art.py`).

## The first run: the suit (art#439)
The suit's build of e20fe9b5 (`<raw>/439-suit/gate2/buildE2/suit_chameleon.glb`) against its Gate 1 concept
(`<raw>/2026-12-09-suit-abstract/neutral_a/image-0.png`): FAIL 3/10, the decoy 1 and 1; the verdict and the
differences (the hip drum, the unlit collar and wrist rings, the slipper boots, the blocky torso) are on art#439. Its
first round framed the views 2.0 m tall and cut the crown of the head; the cut-figure check came from it, and the
second round (`<raw>/likeness/suit/20261210T154010Z/`) is the one that counts.
