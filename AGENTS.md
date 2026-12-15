# PrimeGame art

This repository produces character, prop, environment and animation packages for the Godot game.
Treat the GitHub repository as public. Keep private review material, raw inputs and restricted sources outside Git.
The engineer owns the look, scope, contract decisions, approvals and budget. Use Ukrainian in chat and English
in the repository. Read the card, its latest decisions, the active worktree and PR head before starting.
Check the sibling game's `AGENTS.md`, `docs/WORKSPACE.md` and release workflow for coordination.
The legacy client scripts are references. Use available tools and explicit checks in Codex.

Start with `tools\run.cmd doctor --quick` and `tools\run.cmd pins`. Read `docs/pipeline.md`,
`docs/contract.md`, `docs/likeness.md` and the relevant asset handoff. See the foundation and trust decisions
in `docs/decisions/` for provenance. Use the later release process and current approvals for delivery.

## Rules
- **Paid services and downloads.** Three standing permissions from the engineer need no separate yes:
  - Meshy generation within the plan's credits (2026-10-03);
  - free downloads from official sources (2026-10-03);
  - OpenAI image generation with `gpt-image-2.5-sunburst` from `OPENAI_API_KEY`, within a batch's `cost_cap_usd`:
    medium for exploration and many variants, high for focused work on one piece (2026-10-20,
    [#196, comment 6291187194](https://github.com/xperiaroco2/prime-game-art/issues/196#issuecomment-6291187194);
    xperiaroco2/prime-game#1095; `docs/openai-images.md`).

  Every Meshy or OpenAI batch still has a batch file with its `approval_ref`, and the spend goes into the plan issue's
  reports. These still need the engineer's yes: purchases, subscriptions, paid generation beyond the plan's credits,
  OpenAI image generation beyond the prepaid balance he funds, on another model, or above a batch's `cost_cap_usd`,
  generation on any other paid service, any other download (mirrors, re-uploads, unofficial sources), and
  installing anything. Reading web documentation is fine.
- **No Godot or Blender window on screen.**
  - Blender runs only as `blender -b` through `tools/runner/blender.py`.
  - Godot checks run with `--headless`.
  - Godot pictures come from a window kept off-screen, never minimized, never headless (a headless Godot draws
    nothing). `--position -30000,-30000` alone does not do it: Godot 4.7.2 on Windows clamps a new window into the
    primary screen (#214). Every window run goes through `_godot.window()`: one borderless, unfocused pixel that the
    clamp leaves just past the screen's right edge, which `godot/lib/offscreen.gd` moves off-screen before growing
    it; the runner refuses a run whose script did not report its window off every screen (`docs/godot.md`, "The
    off-screen window").
- **Every source and asset has its licence recorded**:
  - a downloaded pack or library in `sources/<id>.toml`;
  - an asset in its `manifest.toml` (`docs/manifest.md`).

  Each record holds the licence, the licence URL, `public_repo_ok` and `ai_generated`. Never put any of these in
  anything that may go public: free-plan AI output, Mixamo, store packs (Synty, Fab, Unity Asset Store), ActorCore or
  Rokoko raw files, or non-commercial data.
- **Raw generations and downloads live in the raw root** (`ART_RAW_DIR`, default `prime-art-raw` beside the main
  checkout, e.g. `C:/prime-art-raw`; written `<raw>` in docs; `D:/prime-art-raw` is gone since 2026-11-18, #136),
  copies of chosen originals in `OneDrive/prime-art-raw`;
  never in git (`raw/` is ignored). Manifests and source records hold their relative paths and SHA-256.
- **Review images go to the engineer through private pages or local files**, never committed. Committed files are sources,
  approved exports, manifests and reports.
- **The Meshy key comes from `MESHY_API_KEY`** (the user environment) and is never printed, logged or committed. Agents
  never enter keys, passwords or payment details anywhere; the engineer buys plans and sets keys.
- **The OpenAI key comes from `OPENAI_API_KEY`** (the user environment; a prepaid balance) and is never printed,
  logged or committed, like the Meshy key.
- **Release quality, one piece at a time** (the engineer, 2026-10-17, #196): what is made from now on is meant for the
  final release, or close to it; no throwaway breadth. Characters: one base character first, then interchangeable
  parts (eyes, mouths, noses, hairstyles, skin colours, outfits), one part at a time, each polished until nothing about
  it looks dumb or ugly, and judged alone. No invented names, personas, backstories or per-character gags unless he
  asks. Variant grids stay for tuning a parameter, never for making many whole characters at once
  (`docs/decisions/2026-10-17-release-quality.md`).
- **Asset gates** (the engineer, 2026-10-31, #196): every part, garment and hero prop passes Gates 0-5 (concept on the
  frozen body, an `<asset>_dims.toml` spec, a rough build judged in motion, detail, defect hunt, his look); briefs cite
  the spec (`docs/decisions/2026-10-31-asset-pipeline-gates.md`, `docs/pipeline.md`).
- **The likeness gate** (the engineer, 2026-12-10, prime-game#1799): a player-facing build is scored against its
  approved concept by fresh critics (`likeness render`, then `record`; `docs/likeness.md`) before any picture of it
  goes to the engineer; its PR leaves draft and merges only with a passing verdict for its current head (`likeness
  check --pr <n>`), or its body says `Likeness: not a player-facing piece (<why>)`. Two failed builds stop the loop:
  ask the director for a route change.
- **AI rules:** never name How to Fish or any other game or character in a prompt and never upload their screenshots;
  no personal photos; `ai_generated` is recorded per asset.
- **Git:**
  - Use the game repository's art merge gate after review and explicit approval.
  - Task branches are pushed with `git push -u origin <branch>`; nobody pushes to `main` directly.
  - No force push by hand. The pre-push hook refuses a push to `main` or a deletion of it.
  - No `git stash`: set work aside with a WIP commit.
  - A merged PR closes its issue through its `Closes` reference.
  - Agents do not close issues by hand; a merged PR's `Closes #n` closes its issue.
- **English and small steps:** the repo is English (code, docs, commits, issues, PRs); Conventional Commits, one
  logical change per commit; commits made by an agent end with its `Co-Authored-By` trailer.
- **Game code is never touched from here.** Approved assets enter xperiaroco2/prime-game through a game-repo PR under
  the character contract (`contract/`, `docs/contract.md`), through the game repository's own approval and merge process.
- **Verify before claiming.** Never say something works unless you ran it; show the command and its result. Check the
  environment live (`doctor`, `pins`) rather than trusting docs or memory; fix a doc that is wrong.
- **No secrets in git** (tokens, keys, passwords). This is a hobby project: protections prevent accidents, not attacks.

## Layout
| Path | What |
|---|---|
| `assets/<kind>/<id>/` | One asset: `manifest.toml`, `source/` (.blend), `export/` (.glb), `report.json` |
| `batches/` | Meshy and OpenAI image batch files with their recorded approval (`docs/meshy.md`, `docs/openai-images.md`) |
| `catalogue/` | The parts catalogue of the Ultimate Modular packs with compatibility rules, regenerated by `catalogue` (`docs/catalogue.md`) |
| `contract/` | The character contract: skeleton, slots, sockets, budgets (`docs/contract.md`); `bone_maps/` |
| `.claude/agents/` | Lean workflow agent types `art-reader` and `art-writer` (`docs/agents.md`, #44) |
| `docs/` | `agents.md` (cost rules), `pipeline.md`, `assembly.md`, `godot.md`, `catalogue.md`, `faces.md`, `kit.md`, `house.md`, `house-outdoor.md`, `house-garden.md`, `ship.md`, `lobby.md`, `props.md`, `clothes.md` (clothes from Meshy: clean, fit, dress), `animations.md`, `manifest.md`, `blender.md`, `meshy.md`, `openai-images.md`, `contract.md`; `decisions/` (ADRs), `research/` |
| `kits/` | Modular kit specs (`house.json`): the grid, budgets, materials, paints and pieces the `kit` command builds (`docs/kit.md`) |
| `layouts/` | Map layouts as data: `ship/` (the empty ship: numbers, the interior and exterior lanes' pieces and placements, `docs/ship.md`), `house/` (the House map's levels: rooms, doors, windows, holes, stairs; `house.toml` holds the kit path), turned into Godot scenes by `house` (`docs/house.md`) |
| `layouts/lobby/` | The lobby hall (`hall.toml`): the approved drawing's numbers (hall, window arc, vault and ribs, arch and corridor, doors, spawns), art #263's ship in place, the review views and the walk; checked by `lobby_layout.py`, built and shot by `lobby` (`docs/lobby.md`, #356) |
| `props/` | Prop specs: `library.toml`, the House dressing library's mapping file (per prop its pack source or procedural shape, size, paints, pivot, collision; the `props-library` command checks and builds it), and `tasks.toml`, the task-station props the `props` command builds (`docs/props.md`) |
| `specs/` | Garment specs, one `<garment>_dims.toml` each: every size in cm on her body and as a ratio to her landmarks, the concept's landmark rows, the behaviour per part and the `[gate2]` checks (`docs/clothes.md`, "Specs" and "Gate 2") |
| `faces/` | The face kit's style families (`styles.json`), review settings and review heads (`docs/faces.md`) |
| `godot/` | The Godot 4.7.2 import-check project for `godot-check`, `frames`, `showroom`, `kit`, `props` and `props-library` (`props/lineup.gd`: the dressing library's line-up; `ragdoll/`: the ragdoll proof with `builder.gd`, the reference builder the game copies, #115); `import/` and `.godot/` ignored; one run at a time (`docs/godot.md`); `plush/`: the vault plush's material and review shots, art #297; `crystal/`: the energy crystal's look (`crystal.gd`, two states by one charge) and review shots, art #263 |
| `recipes/` | Character recipes for the assembler (`docs/assembly.md`) |
| `sources/` | Source records of downloaded packs and libraries: licence, page, raw paths and hashes (`docs/manifest.md`) |
| `tools/run.py`, `run.cmd`, `run.sh` | The runner; commands are modules in `tools/runner/commands/` |
| `tools/runner/` | `cli.py`, `common.py`, `pins.py` (tool versions and paths), `blender.py` (headless Blender) |
| `tools/blender/` | Scripts that run inside Blender (`docs/blender.md`): `um/` (the Ultimate Modular assembler, `docs/assembly.md`), `retarget*.py` with `retarget_maps/` (bone maps), `anim_*.py` with `anim_review.toml`, `anim_edit*.py` (the clip edits), `anim_set*.py` with `anim_sets/` (animation sets: the MVP, `docs/animations.md`), `catalogue*.py`, `faces_*.py`, `kit_build.py` and `kit_geom.py` (`docs/kit.md`), `props_task*.py` (the task props), `prop_geom.py`, `prop_lib.py` (the shared prop helper) and `prop_build.py` (the dressing library; `docs/props.md`), `plush_*.py` (the vault plush, a hero prop from a concept: clean, mouth, paint, bake, with `plush_run.py` the plain-Python driver; `docs/props.md`), `crystal_build.py` (the ship engine's energy crystal, a hero prop built from code from its drawing `crystal_dims.toml`, drawn by `crystal_drawing.py`, with `crystal_run.py` the driver; `docs/props.md`), `export_glb.py` |
| `tools/workflows/` | Workflow script templates: `art-lab-round.js` (a lab round: builder steps and one critic on the per-launch `critic_model`; with `control_model`, the A/B's control critic and blind judge), checked by `workflow-check` (`docs/agents.md`) |
| `tools/godot/` | The headless Godot project that generates the contract |
| `tools/githooks/` | `pre-push`; `doctor` sets `core.hooksPath` to it |
| `tools/tests/` | unittest tests, `test_<area>_*.py`; a test needing Blender, Godot or the raw files skips when they are missing |
| `tools/out/` | Runner output and temporary files (ignored) |

Git LFS stores every binary (`.gitattributes`). All of the account's repos share 10 GiB of LFS storage: commit only
approved exports and the sources they need.

## Commands
Use `tools\run.cmd <command> --help` and the [command reference](docs/runner-commands.md).

## Shell and verification

Use PowerShell 5.1, explicit worktree paths and files for multiline arguments. Run long commands once in the
background and inspect their log and exit code. Keep heavy Blender, Godot and render jobs sequential.
Use `git worktree list` to locate active art branches, including the sibling `prime-game-art-wt` collection.
Never clean or overwrite another worktree or a raw folder.

1. Follow the asset gates, including the spec, motion checks, calibrated blind review and the engineer's look.
   Read `docs/agents.md` for the critic protocol. A blind comparison needs fresh independent eyes.
   A probe score cannot certify a build. Respect the two-failure route change and the issue's approval scope.
2. Run `tools\run.cmd verify` against the correct base. Capture the result. Also check manifests, actual game
   packaging, licence, hashes, clips, scale, poses and the contract as applicable. Record any unresolved finding.
3. Keep visible work in draft until `likeness check --pr <n>` passes for that exact commit. Recheck after any new
   commit. Technical PRs must justify the exemption per `docs/likeness.md`. Review images and video privately.
4. For authorized delivery include the linked card, commands, review evidence and handoff. The coordinating
   session checks the exact PR head and opens each private review artifact before sharing it. It runs the
   game runner's `merge <pr> --repo art --base main --dry-run` before any approved merge.
   Integrate in the game separately. Card sessions never merge.

## Decisions

Take routine implementation decisions and report them. Stop for approval of the look, game rules, paid work
outside a documented allowance, licence exceptions, changes to an established character contract, installations,
new dependencies, destructive actions and any loosening of rules, hooks or gates. Confirm actual remaining budget
and current authorization before a billable batch. The presence of a key alone grants no permission.
