# Agents and workflows: the cost rules

On Windows this lowercase filename can match an instruction lookup for `AGENTS.md`. Start with the
[repository instructions](../AGENTS.md). The review protocol and asset gates below still apply. Model
names, transcript metrics, session types and launch scripts describe the legacy Claude Code workflows.
Use the active session's permissions and tools for Codex work. Follow the game workflow §5 for bounded
native subagents and §7.2 for handoff. Give each fresh critic the relevant protocol, evidence paths and
expected verdict. Record model and effort when shown by the host and retain any required model and
calibration gates. Inspect the private review page or local file before sending it to the director.

Measured on 2026-10-08 (#51): both art tracks spent a Max week in about two days. The cache works (95.7% of input
tokens are cache reads), but agents carry too much context for too long. Every workflow prompt carries the rules that
apply to its agents; the manager checks a script against this page before a launch.

## Where the money went (2026-10-06 to 2026-10-08)
The drivers overlap: a long agent pays every one of the others on every call.
- **Full cache rewrites after idle gaps: ~25%.**
  - A subagent's prompt cache lives 5 minutes. After a longer gap, the next call writes the whole context again, at
    12.5x the price of reading it.
  - There were 211 such rewrites of 150k+ tokens, after foreground bakes of 5-9 minutes and 600 s timeouts.
- **Long agents: 48%.** The 17 agents with 150 or more calls averaged 400-560k context per call and peaked at 890k.
- **Base context: ~16%.** The system prompt, tool definitions (including browser and docs MCP tools) and the brief come
  to a median of 59k tokens per agent, carried on every call.
- **Tool outputs: ~18%.** Bash logs (3.7M tokens), whole-file reads (2.7M), images (3.3M), Godot and Blender logs
  (2.1M), all carried on every later call.
- **Scripts the agent wrote: ~6%.** Write, Edit and Bash inputs (3.9M tokens), also carried.

## The rules
1. **No idle gap inside an agent near the 5-minute cache life** (the cache rewrites).
   - The [shell rules](../AGENTS.md#shell-and-verification) apply: no tool call blocks over 180 s, and a long run goes to the
     background.
   - The agent checks a background run with one short call, with gaps of at most 180 s: `tools/run.sh wait <log>`
     waits up to 170 s (the default and maximum `--max`, under the 180 s of one call) for the log's last line
     `exit=<n>`, prints the `verify:` lines or the last 8 lines and returns n, or 124 while the run goes on (then call
     it again; never start the run again).
   - No Monitor or wait tool may hold the agent idle longer than that.
   - A task's `verify` is the affected run (the fast tests in parallel, the heavy tests its change needs: a few
     minutes, not the old 10-18); `verify --full` is the art manager's night run on `main` (`nightly`)
     (`docs/decisions/2026-10-14-verify-affected.md`). Both still go to the background.
2. **Short agents** (the long agents).
   - A builder step ends at about 60 calls (this replaces the 120 calls of #51's first levers), or earlier at the
     step's natural end.
   - The agent then writes a handoff note (done, next, files, open problems) and stops. A fresh agent continues from
     the note.
   - Workflow scripts split builds into such steps.
3. **Lean briefs and tools** (the base context).
   - A brief gives the goal, the files to touch and the acceptance checks. It does not paste history; the agent reads
     only what it needs.
   - Each role gets only the tools it needs, through the lean agent types below.
4. **Quiet runs** (the tool outputs).
   - A run writes its full output to a log and shows only its end: `<command> > <log> 2>&1; echo "exit=$?" >> <log>;
     tail -n 8 <log>`.
   - The agent greps the log only when the end shows a failure.
   - Large files are read by line range.
   - The runner keeps its own output short: `tools/runner` prints only the tail of a failing Blender run.
5. **Small images, read once** (the tool outputs).
   - Review images for agents are contact sheets of at most about 1280 px on the long side: one sheet per question, not
     one frame per call.
   - A full-resolution crop is fine when a detail needs it.
   - Full-size frames are for the review page.
6. **Grids instead of trial and error** (the long agents).
   - When a parameter is tuned (a size, an offset, an angle), one script run renders and measures a grid of variants,
     with one table and one sheet.
   - The agent picks from the grid; it does not nudge, render and look again in a loop.
7. **Roles and models.**
   - Opus at high effort, not xhigh, runs only builders that write code, IK or Blender geometry.
   - Sonnet runs critics, judges, reviewers, verifiers and research that only reads. The exception is the art
     critic's A/B (#46, `docs/decisions/2026-10-08-art-critic-model-ab.md`): its control critic and its blind judge
     run on Opus. A critic of a hand's shape also runs on Opus: in the critic protocol's dry run (prime-game#1790) a
     fresh Opus critic caught all eight known-bad crops and a Sonnet one missed the crooked thumb. Any critic's
     verdict counts only after it caught its calibration crops (below).
   - A lab round (a research iteration outside git, in `<raw>/research/`) keeps one critic. From a short
     brief and the contact sheet, it ranks the variants, lists its remarks and gives the engineer a recommendation, so
     he judges a ranked shortlist, not raw output.
   - The critic's model is a per-launch arg (`critic_model`); no shared script names a default. On the A/B's trial
     rounds the manager also passes `control_model: 'opus'` and `round`, saves the result's `ab_record` as
     `<out_dir>/ab-judge.json` with its `cost_usd`, and counts the rounds with `tools/run.sh ab-tally`.
   - Fixers get only the blocker and major findings. A revision covers only the judged winners.
8. **Check, estimate and measure.**
   - Before every launch, the manager runs `tools/run.sh workflow-check <script.js>...` on the workflow script; a
     refused script is fixed first (see "Checking a workflow script" below).
   - Before a launch, the manager estimates the agents, calls and % of the week.
   - A launch over about 5% of the week stops after its first phase (the engineer, prime-game#302). The manager reports
     the measured cost and asks the engineer before the next phase.
   - The historical 85% budget ceiling applied to those workflows. See the active approval rules in
     [AGENTS.md](../AGENTS.md#decisions).
   - After a run, the launch report gives each agent's calls, its average and peak context, and its rewrites after
     gaps. Two ways to get them:
     - `tools/run.sh cost [--since ISO] [--session PREFIX...]` in this repo: one row per agent of this repo's
       Claude Code transcripts (label or agentType, model, calls, first, average and peak context, cache rewrites of
       50k+ tokens after a gap longer than their cache's life, list $), a total, and `tools/out/cost/cost.json`.
       - It reads the main checkout's transcript folder and its worktrees' (`C--prime-game-art-wt-<name>` for
         `C:/prime-game-art-wt/<name>`), each API call once. A worktree elsewhere has a folder of another name: name
         it with `--project`.
       - The usage tells 5-minute from 1-hour cache writes. A 1-hour write (main sessions use them) counts as a
         rewrite only after a gap over an hour;
     - `tools/run.sh metrics` run read-only in a checkout of the game repo.

## Briefs under the asset gates (2026-10-31)
The manager writes every brief for an asset's step under the gates of
`docs/decisions/2026-10-31-asset-pipeline-gates.md` (the engineer's yes of 2026-10-31, #196). On top of rule 3:
- **Cite the spec and its tolerances.** The brief names the asset's `<asset>_dims.toml` (`docs/pipeline.md`, "The
  spec file") and the numbers the step must hit, each with its tolerance. A target that is not in the spec goes into
  the spec first; no target lives only in a script argument or in the brief.
- **Motion before detail.** A step that changes shape is judged on the skinned build playing the game's clips (Gate
  2) and the engineer's yes on its shape and motion comes before any texture, stitching or hardware step is
  briefed; a detail step re-runs Gate 2's numbers and they must not move.
- **No sheet or video counts until viewed.** A handoff that lists a sheet or an MP4 says it was viewed and what it
  showed; "not viewed" means the step's check is not done, and the next brief starts by viewing it.
- **Two steps on one defect mean a change of route.** When two steps in a row have fixed the same kind of defect,
  the next brief changes the route (regenerate, or build the part in code) instead of a third fix.
- **Critics get the spec and the concept**, never an intermediate image as the target; they judge the build against
  them, with the numbers table beside it.
- **Every critic of a visible piece follows the critic protocol** of prime-game, `docs/critic/README.md` (its prompt
  and its calibration crops in `docs/critic/calibration/`; read them in the game's main checkout or on GitHub)
  <!-- see prime-game#1789 -->:
  - an open question in an art lead's role ("what looks wrong or unfinished, as a player would notice it?") with the
    protocol's questions for the kind (a hand: each digit on its own, the layout for the count, every frame of a
    fist); the prompt never names the defects already known, and a fix check comes only after that blind pass;
  - one subject per image (a hand, a join, a cuff), at least 512 px across, at most 1568 px on the long side; motion
    as strips of 4 to 6 key frames, never one sheet of a whole clip: each key frame is rendered close with
    `frames --closeups ... --closeup-clip <clip> --closeup-time <t>` (512x640 cells); a sheet of 320x400 whole-body
    frames is never cut into a critic's strips, its subject is far too small;
  - the concept or an approved build, labelled "reference", beside the build, labelled "build";
  - two or three independent critics on the same images, neutral file names, shuffled, before and after unnamed;
    every finding is checked by eye;
  - one or two known-bad crops of the same kind hidden among the images; a critic that misses one gives no verdict
    until the images or the prompt change;
  - before "done", a blind sweep: every close-up angle and every frame of every clip, close up and at game distance.

  A lab round's ranking critic (rule 7) compares variants and is not this protocol's verdict: the variant it picks
  goes through the protocol before it reaches the engineer.

## Checking a workflow script (#56)
`workflow-check <script.js>...` refuses a script, one line per refusal (`<file>:<line>: <reason>`), when:
- its line endings are not LF (a CRLF script is refused at resume);
- it does not start with `export const meta = {...}`, or `meta` is not a pure literal (strings, numbers, `true`,
  `false`, `null`, arrays and objects of them);
- `node --check` fails on it. The check parses a module copy under `tools/out/workflow-check/`, with the body after
  `meta` wrapped in an async function (top-level `await` and `return`) on the same line, so line numbers match; a
  `;` ends `meta` first when the script has none, and strings and comments inside `meta` are skipped when its end is
  found. It is skipped with a note when node is missing;
- an `agent(` call has no `agentType: 'art-reader' | 'art-writer'` in its options, unless a
  `/* general-agent: <reason> */` comment comes right before the call (or its `await`, or the start of its
  `const x = await agent(` statement);
- it calls `agent` as a member (`x.agent(`, `x?.agent(`): only the global `agent()` is read, so such a call is refused;
- an effort is `xhigh` or `max`, or an agent's `effort` is not a string literal;
- an agent's `model` is not a string literal, unless a `/* per-launch-model: <reason> */` comment comes right before
  the call (the manager passes the model per launch and the script checks it, as the lab round's critic does);
- an `art-reader` call has `model: 'opus'`, unless a `/* opus-reader: <reason> */` comment comes right before the
  call (a read-only role that must run on Opus: the A/B's judge, #46);
- an agent prompt has no `BOUNDS: at most N tool calls` with N <= 60, written in one string literal (N not in a
  `${...}`). The prompt's text includes the strings of the consts and functions it names;
- an agent prompt never states the 180 s wait rule ("no tool call blocks over 180 s" in one string literal of the
  prompt's text, as for `BOUNDS`);
- it calls `Date.now()`, `Math.random()` or `new Date()` (a resumed script must replay the same way), also written
  `Date?.now()` or `Date['now']()`. The check reads tokens, not values: an alias (`const D = Date; D.now()`) passes,
  so the manager still reads a script for them.

The options of an `agent(` call are an object literal or a const bound to one; `...SPREAD` of such a const is read too.
Each exemption comment (`general-agent`, `per-launch-model`, `opus-reader`) grants only its own exemption, and only
with a reason.

`tools/workflows/art-lab-round.js` is the template for a lab round (rule 7). Its args are `brief`, `lab_dir`,
`out_dir`, `steps` (1 to 4) and `critic_model` (required: `opus`, `sonnet` or `haiku`), plus `control_model` and
`round` for the A/B. The builder (`art-writer`, Opus, high effort) works in steps of at most 60 calls; each step
writes `handoff-step-<n>.md` in `out_dir`, and the next step reads only that note. The last step renders
`contact-sheet.png` (about 1280 px). One critic (`art-reader`, on `critic_model`) ranks the variants from that sheet,
lists its remarks, writes `ranking.md` and recommends one. With `control_model`, a control critic with the same prompt
runs beside it (`ranking-A.md`, `ranking-B.md`), and a blind judge (`art-reader`, Opus) rules every remark and pairs
the shared ones; the result's `ab_record` is what `ab-tally` reads (the ADR above has its shape and the stop rule). A
lab round copies the template, edits the brief and limits, and passes `workflow-check`. `tools/tests/test_workflow_check_scripts.py` holds a fixture per refusal
(`tools/tests/fixtures/workflows/`).

## Agent types (#44)
`.claude/agents/` holds two lean types. A general workflow agent carries every tool of the session: the desktop,
browser, docs and connector tools and the skill listing. Its first call measured 54.6k tokens on 2026-10-08 (a Sonnet
probe in this repo). A typed agent carries only its allowlist. prime-game-ui's types of the same shape start at about
18k.

| Type | Model | Tools | For |
|---|---|---|---|
| `art-reader` | Sonnet | Read, Grep, Glob, Bash, PowerShell, WebFetch, WebSearch, TaskStop | Critics, judges, reviewers, verifiers, read-only research |
| `art-writer` | Opus | The reader's tools, plus Edit and Write | Builders (code, Blender scripts, IK, geometry), fixers, publishers |

- **Every agent of an art workflow passes `agentType`:** `art-reader` or `art-writer`. The only exception is an agent
  that needs a tool neither type has; the launch report gives the reason.
- **A launch's `model` and `effort` still win per call.**
  - Builders of code, IK or geometry keep Opus at high effort.
  - A writer that only fixes docs or publishes a PR is launched with `model: 'sonnet'`.
- **Review pages are published by the manager.** Neither type has the Artifact tool; the manager adds the links to the
  PR.
- **Neither type has Agent, Skill or NotebookEdit.** When a prompt names a skill, the agent reads its `SKILL.md` by
  path.
- **Neither type sets `permissionMode`.** A subagent runs in the session's mode, so the types only narrow what a
  general agent can do.
- **Monitor is left out on purpose.** A long run is checked with short calls (rule 1).
- **A session sees a new `.claude/agents/` folder only after a restart.** It sees a new file in an existing folder
  within seconds.
- `tools/tests/test_agents_types.py` checks the files.
