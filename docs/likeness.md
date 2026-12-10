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
```
tools/run.sh likeness render --piece <id> --concept <concept.png> --build <build.glb|.blend> \
    --desc "<one line: what the piece is and is meant to be>" --commit <the commit the build was made from>
```
- **Renders** the build through `frames` (an off-screen Godot window, `--look high` by default: the look the review
  pages show) in the pose of `[render] clip` at the concept's views: `[render] views` are `frames --closeups` shots,
  one per figure in the concept, left to right (default: the front and the three-quarter at yaw 35). `--views` and
  `--concept-boxes` (each figure's `x,y,w,h` in the concept, when its figures do not stand in equal strips) match
  another concept's framing.
- **Sheets.** Per view, the concept's figure (labelled REFERENCE) and the build's (BUILD), cut from their plain
  backgrounds and scaled to one figure height (`[sheet] figure_h`): `sheets/<view>.png`, each under the critic
  protocol's 1568 px; all views on one sheet, `sheet.png`, for the engineer and the PR.
- **The decoy:** the build's own front view flattened to one grey silhouette, its outline kept and every detail gone,
  beside the same reference: the "raw simplification" made literal. It goes to the critics among the real images
  under a neutral name. A critic that scores it above `decoy_max` (4) is too lenient: its round gives no verdict.
  This is the critic protocol's calibration (prime-game `docs/critic/README.md`, rule 5) for a likeness question.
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
- Exit codes: 0 pass, 1 fail, 2 no verdict, 3 the loop stops.

## Two failures change the route
The piece's history, `<raw>/likeness/<piece>/history.json`, counts failed verdicts since its last route change. At
`max_fails` (2), `record` and the next `render` stop the loop (exit 3) and print the route options of
`tools/likeness.toml`: another modelling method, a base model, or image-to-3D (which costs money and needs the
engineer's yes). The session asks the director with the sheets and the differences; `render --route <id> --route-ref
<the answer's link>` starts the new route. This is the asset gates' rule "two steps on one kind of defect mean a
change of route" (`docs/decisions/2026-10-31-asset-pipeline-gates.md`), made automatic.

## The PR gate
`tools/run.sh likeness check --pr <n>` passes (exit 0) when the PR's newest likeness verdict for its current head
commit passed, or when its body says `Likeness: not a player-facing piece (<why>)` (code with no build of its own,
docs, research, concept batches). Every new commit needs a new verdict: the verdict's `head` must equal the PR's head.
- A player-facing art PR leaves draft (`gh pr ready`) only after `likeness check` passes.
- The game repo's merge gate (`tools\run.cmd merge <pr> --repo art --base main`, run by the director) reads the same
  block from GitHub and refuses an art PR without it (prime-game `tools/runner/merge_art.py`).

## The first run: the suit (art#439)
The suit's build of e20fe9b5 (`<raw>/439-suit/gate2/buildE2/suit_chameleon.glb`) against its Gate 1 concept
(`<raw>/2026-12-09-suit-abstract/neutral_a/image-0.png`); the verdict is on art#439.
