"""`likeness`: the likeness gate (prime-game#1799, docs/likeness.md). A build is scored against its approved concept by
fresh-context critics before it reaches the engineer:
- `render`: the build rendered by `frames` (off-screen Godot, the review look) at the concept's views, or given as
  renders (`--build-images`, a prop or a room); per view the concept's figure and the build's side by side at one
  scale (`sheets/<view>.png`), all views on one sheet (`sheet.png`), a decoy (the build's front with its design
  broken: the lower part gone, its colours turned) and the critics' folder with neutral names and their prompt;
- `record`: the critics' answers into `verdict.json` beside the sheet, the piece's history, the stop after
  `max_fails` failures (a route change through the director), and the verdict posted as a comment;
- `check --pr <n>`: whether an art PR may leave draft and merge (a passing verdict for its current head, or its body
  says it is no player-facing piece). The game repo's `merge --repo art` reads the same block.
Exit codes: 0 pass, 1 fail (check: refused), 2 no verdict, 3 the loop stops, 4 the tool could not do its work."""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path
from typing import Any

from .. import common
from . import _frames
from . import _likeness as lk
from . import _likeness_img as im

NAME = "likeness"
HELP = "the likeness gate: a build against its concept, side by side, scored by fresh critics; record; check a PR"
ART_REPO = "xperiaroco2/prime-game-art"
EXIT = {"pass": 0, "fail": 1, "no-verdict": 2}
STOP_EXIT = 3
TOOL_EXIT = 4  # an error, never a verdict: an agent reading the code tells "it failed" from "it could not run"


def add_arguments(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="action", metavar="<action>", required=True)
    p = sub.add_parser("render",
                       help="render the build at the concept's views; the sheets, the decoy, the critics' folder")
    p.add_argument("--piece", required=True, help="the piece's id, e.g. suit (its history: <raw>/likeness/<piece>/)")
    p.add_argument("--concept", type=Path, required=True,
                   help="the approved concept image (PNG), its views left to right")
    p.add_argument("--build", type=Path, required=True,
                   help="the build: a skinned character's GLB or .blend (exported first), or with --build-images the "
                        "file the renders show (its hash is the verdict's)")
    p.add_argument("--desc", required=True,
                   help="one line on what the piece is and is meant to be, the critics' only words about it")
    p.add_argument("--commit", required=True,
                   help="the commit the build was made from, the PR head the verdict is for (resolved to its full SHA)")
    p.add_argument("--build-images", default="",
                   help="'a.png;b.png': the build's renders, one per view in the views' order, in the review look on a "
                        "plain background (`shot`); for a prop, a room or a field, which `frames` cannot pose")
    p.add_argument("--textured", action="store_true",
                   help="export a .blend build textured (`export --textured`): a baked or textured build's colours")
    p.add_argument("--fixed", default="",
                   help="'part; part; ...': parts that are approved and that this build cannot change (an approved "
                        "head, a body's proportions, the pose); the critics are told not to score them")
    p.add_argument("--views", default="",
                   help="frames --closeups shots, one per concept view, level (pitch 0) (default: likeness.toml)")
    p.add_argument("--concept-boxes", default="",
                   help="the concept's figure per view 'x,y,w,h;...' (default: the concept cut into equal strips)")
    p.add_argument("--clip", default="", help="the pose's clip (default: likeness.toml)")
    p.add_argument("--time", type=float, default=None, help="the pose's time in the clip in seconds")
    p.add_argument("--look", choices=("studio", "high"), default="", help="the renders' look (default: likeness.toml)")
    p.add_argument("--look-off", default=None,
                   help="with the high look, its parts switched off, comma-separated (frames --look-off; default: "
                        "likeness.toml, its cast shadows; '' for none)")
    p.add_argument("--out", type=Path, help="a new folder (default <raw>/likeness/<piece>/<UTC time>)")
    p.add_argument("--route", default="", help="after a stop: the new route's id from likeness.toml's [[routes]]")
    p.add_argument("--route-ref", default="", help="with --route: the link to the director's or the engineer's answer")
    p = sub.add_parser("record", help="the critics' answers -> verdict.json, the history and the comments")
    p.add_argument("dir", type=Path, help="the round's folder from render")
    p.add_argument("--comment", action="append", default=[],
                   help="post the verdict: issue:<n> or pr:<n> in the art repo (repeatable)")
    p.add_argument("--page", default="", help="the review page's link (a private artifact) for the comment")
    p = sub.add_parser("check", help="may an art PR leave draft and merge? (exit 0 yes, 1 no)")
    p.add_argument("--pr", type=int, required=True)


def run(args: argparse.Namespace) -> int:
    try:
        try:
            cfg = lk.load_config()
        except ValueError as e:
            raise common.Failure(str(e)) from e
        if args.action == "render":
            return render(args, cfg)
        if args.action == "record":
            return record(args, cfg)
        return check(args.pr)
    except common.Failure as e:
        common.bad(f"likeness {args.action}: {e} (exit {TOOL_EXIT}: no verdict was made or changed by this error)")
        return TOOL_EXIT


def write_json(path: Path, data: Any) -> None:
    """Written beside, then moved into place: a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------- render


def piece_dir(piece: str) -> Path:
    if not piece or any(c in piece for c in "/\\:. "):
        raise common.Failure(f"a piece id is one word without / \\ : . or spaces: {piece!r}")
    return common.raw_dir() / "likeness" / piece


def resolve_commit(commit: str) -> str:
    """The full SHA of commit in this repo (worktrees share its objects): a verdict's head must equal the PR's head."""
    res = common.run(["git", "rev-parse", "--verify", "--quiet", f"{commit.strip()}^{{commit}}"], timeout=30,
                     cwd=common.ROOT)
    sha = res.stdout.strip()
    if not commit.strip() or res.returncode != 0 or len(sha) != 40:
        raise common.Failure(f"--commit {commit!r} is no commit of this repo: give the commit the build was made from "
                             "(push or fetch it first)")
    return sha


def _sub(module: object, argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    module.add_arguments(parser)  # type: ignore[attr-defined]
    return int(module.run(parser.parse_args(argv)))  # type: ignore[attr-defined]


def frames_argv(glb: Path, out: Path, cfg: dict, views: str, clip: str, t: float, look: str, look_off: str,
                dress: Path | None) -> list[str]:
    """The `frames` call that renders the build's views: the review look, its parts off, the game's tone and glow, and
    the game look on the character (dress: its package's look file, or None for a build without one)."""
    env = lk.look_env(cfg) if look == "high" else ""
    return ([str(glb), "--clips", clip, "--compare", "", "--look", look, "--closeups", views, "--closeup-clip", clip,
             "--closeup-time", str(t), "--closeup-cells", "--window", cfg["render"]["window"], "--out", str(out)]
            + (["--look-off", look_off] if look_off else []) + (["--look-env", env] if env else [])
            + (["--dress", str(dress)] if dress else []))


def concept_figures(concept: Path, boxes: str, labels: list[str], tol: int) -> list[lk.Figure]:
    """The concept's figure per view, read before any render so a bad concept or box fails in seconds."""
    try:
        src = im.read_png(concept)
        regions = lk.parse_boxes(boxes) if boxes else lk.strips(src.w, src.h, len(labels))
    except ValueError as e:
        raise common.Failure(f"--concept or --concept-boxes: {e}") from e
    if len(regions) != len(labels):
        raise common.Failure(f"{len(regions)} concept boxes for {len(labels)} views ({', '.join(labels)})")
    figures = []
    for label, region in zip(labels, regions):
        try:
            figures.append((src, im.figure_box(src, tol, region), region))
        except ValueError as e:
            raise common.Failure(f"the concept's {label} view {region}: {e}") from e
    return figures


def render(args: argparse.Namespace, cfg: dict) -> int:
    home = piece_dir(args.piece)
    history_path = home / "history.json"
    history = lk.load_history(history_path)
    if args.route:
        ids = [r["id"] for r in cfg["routes"]]
        if args.route not in ids:
            raise common.Failure(f"--route is one of {', '.join(ids)}")
        if not args.route_ref.startswith("https://"):
            raise common.Failure("--route needs --route-ref, the link to the director's or the engineer's answer")
    else:
        stop = lk.route_stop(args.piece, history, cfg)
        if stop:
            common.bad(stop)
            return STOP_EXIT
    concept = args.concept.resolve()
    build = args.build.resolve()
    if not concept.is_file() or concept.suffix.lower() != ".png":
        raise common.Failure(f"no concept PNG {args.concept}")
    images = [Path(p.strip()).resolve() for p in args.build_images.split(";") if p.strip()]
    if not build.is_file() or (not images and build.suffix.lower() not in (".glb", ".blend")):
        raise common.Failure(f"no build {args.build} (a .glb or a .blend, or any file with --build-images)")
    head = resolve_commit(args.commit)
    r = cfg["render"]
    views = args.views or r["views"]
    try:
        shots = _frames.parse_closeups(views)
    except ValueError as e:
        raise common.Failure(f"--views: {e}") from e
    labels = [s["label"] for s in shots]
    if len(set(labels)) != len(labels):
        raise common.Failure(f"--views: two views share a label: {', '.join(labels)}")
    if images:
        if len(images) != len(labels):
            raise common.Failure(f"--build-images: {len(images)} images for {len(labels)} views ({', '.join(labels)})")
        missing = [p.as_posix() for p in images if not p.is_file() or p.suffix.lower() != ".png"]
        if missing:
            raise common.Failure(f"--build-images: no PNG {', '.join(missing)}")
    elif any(s["pitch_deg"] for s in shots):
        raise common.Failure("--views: the likeness views look level (pitch 0): a pitched camera sees the floor plane "
                             "around the figure, and its outline cannot be cut out")
    tol = int(cfg["sheet"]["tolerance"])
    refs = concept_figures(concept, args.concept_boxes, labels, tol)
    out = (args.out or home / lk.now().replace(":", "").replace("-", "")).resolve()
    if out.exists() and any(out.iterdir()):
        raise common.Failure(f"{out} is not empty: a round goes into a new folder (raw files are never overwritten)")
    out.mkdir(parents=True, exist_ok=True)

    clip = args.clip or r["clip"]
    t = r.get("time", 0.0) if args.time is None else args.time
    look = args.look or r["look"]
    look_off = str(r.get("look_off", "") if args.look_off is None else args.look_off) if look == "high" else ""
    dressed: dict[str, str] | None = None
    if images:
        cells = dict(zip(labels, images))
        common.say(f"likeness: {args.piece}: the build's renders as given ({', '.join(labels)})")
    else:
        glb = build
        if build.suffix.lower() == ".blend":
            from . import export
            argv = [str(build), "--out", str(out / "export")] + (["--textured"] if args.textured else [])
            if _sub(export, argv) != 0:
                raise common.Failure(f"export of {build.name} failed")
            found = sorted((out / "export").rglob("*.glb"))
            if not found:
                raise common.Failure(f"export wrote no GLB under {out / 'export'}")
            glb = found[0]
        from . import frames
        try:
            dress = lk.game_look(glb) if r.get("dress", "auto") == "auto" else None
        except ValueError as e:
            raise common.Failure(f"the game look: {e}") from e
        if dress:
            dressed = {"path": dress.as_posix(), "sha256": lk.sha256(dress)}
            common.say(f"likeness: {args.piece}: in the game look {dress.relative_to(common.ROOT).as_posix()}")
        common.say(f"likeness: {args.piece}: rendering {glb.name} at {len(shots)} views ({', '.join(labels)})")
        code = _sub(frames, frames_argv(glb, out / "render", cfg, views, clip, t, look, look_off, dress))
        if code != 0:
            raise common.Failure(f"frames exited {code} (a prop or a room: give its renders with --build-images)")
        cells = {label: out / "render" / "closeups" / f"{label}.png" for label in labels}

    files, sheet = sheets(out, refs, cells, args.piece, cfg)
    kinds = [*labels, "decoy"]
    build_sha = lk.sha256(build)
    key = lk.neutral_names(kinds, build_sha)
    critic = out / "critic"
    critic.mkdir()
    for name, kind in key.items():
        shutil.copyfile(files[kind], critic / name)
    fixed = [f.strip() for f in args.fixed.split(";") if f.strip()]
    text = lk.prompt(args.desc, critic.as_posix(), sorted(key), fixed)
    (out / "prompt.md").write_text(text + "\n", encoding="utf-8", newline="\n")
    (out / "key.json").write_text(json.dumps(key, indent=1) + "\n", encoding="utf-8")
    (out / "answers").mkdir()
    if args.route:
        history.setdefault("routes", []).append({"id": args.route, "ref": args.route_ref, "at": lk.now()})
        write_json(history_path, history)
    routes = history.get("routes") or []
    round_ = {"v": lk.VERSION, "piece": args.piece, "desc": args.desc, "made_at": lk.now(),
              "concept": {"path": concept.as_posix(), "sha256": lk.sha256(concept)},
              "build": {"path": build.as_posix(), "sha256": build_sha}, "head": head,
              "build_images": [p.as_posix() for p in images], "views": views, "clip": clip, "time": t, "look": look,
              "look_off": look_off, "look_env": lk.look_env(cfg) if look == "high" else "", "dress": dressed,
              "fixed": fixed,
              "sheet": {"path": sheet.as_posix(), "sha256": lk.sha256(sheet)},
              "route": routes[-1]["id"] if routes else "first", "route_index": len(routes)}
    (out / "round.json").write_text(json.dumps(round_, indent=1) + "\n", encoding="utf-8")
    common.ok(f"sheet {sheet.as_posix()}; per view {', '.join(p.name for k, p in files.items() if k != 'decoy')}")
    common.say(
        f"likeness: next, {cfg['critics']} fresh-context critics (Agent tool, a read-only type: art-reader here, "
        f"Explore in a game-repo session; model {cfg['critic_model']}), not told about each other, each given "
        f"exactly {(out / 'prompt.md').as_posix()} and nothing else; save each answer as "
        f"{(out / 'answers').as_posix()}/<critic>.json, then run `likeness record {out.as_posix()} --comment pr:<n>`. "
        "Never open key.json before the answers are in."
    )
    return 0


def sheets(out: Path, refs: list[lk.Figure], cells: dict[str, Path], piece: str,
           cfg: dict) -> tuple[dict[str, Path], Path]:
    """The sheets from the concept's figures and the build's renders (one per view, in the views' order): per view
    sheets/<view>.png, the decoy (the first view's build with its design broken, `[decoy]`) and sheet.png. Returns
    ({view or "decoy": path}, sheet). A build figure that touches its render's edge is cut, so it is refused; a decoy
    that keeps too much of the build's look (under `min_unlike`, a build all black, say) is refused too."""
    tol = int(cfg["sheet"]["tolerance"])
    pairs, files = [], {}
    for ref, (label, path) in zip(refs, cells.items()):
        try:
            cell = im.read_png(path)
            box = im.figure_box(cell, tol)
        except ValueError as e:
            raise common.Failure(f"view {label}: {e}") from e
        if box[0] <= 0 or box[1] <= 0 or box[2] >= cell.w or box[3] >= cell.h:
            raise common.Failure(f"view {label}: the build's figure touches the edge of its render {box} in "
                                 f"{cell.w}x{cell.h}: it is cut, so it cannot be compared at one scale; give the view "
                                 "a larger size in --views (or a render with a margin)")
        whole = (0, 0, cell.w, cell.h)
        view = label.replace("_", " ")
        pair = lk.pair_sheet(ref, (cell, box, whole), view, cfg)
        files[label] = im.write_png(out / "sheets" / f"{label}.png", pair)
        pairs.append(pair)
        if len(pairs) == 1:
            d = cfg["decoy"]
            broken = im.decoy(cell, float(d["keep"]), float(d["hue_turn_deg"]), float(d["grey_below"]),
                              float(d["grey_hue_deg"]), float(d["grey_sat"]))
            share = im.unlike(cell, broken)
            if share < float(d["min_unlike"]):
                raise common.Failure(f"view {label}: the decoy keeps too much of the build's look ({share:.2f} of its "
                                     f"figure changed, at least {d['min_unlike']}): it cannot calibrate the critics")
            decoy = lk.pair_sheet(ref, (broken, im.figure_box(broken, tol), whole), view, cfg)
            files["decoy"] = im.write_png(out / "decoy.png", decoy)
    title = f"LIKENESS  {piece}  REFERENCE (CONCEPT) / BUILD"
    return files, im.write_png(out / "sheet.png", lk.row_sheet(pairs, title))


# ---------------------------------------------------------------- record


def comment_targets(targets: list[str]) -> list[tuple[str, str]]:
    out = []
    for target in targets:
        kind, _, number = target.partition(":")
        if kind not in ("issue", "pr") or not number.isdigit():
            raise common.Failure(f"--comment takes issue:<n> or pr:<n>, not {target!r}")
        out.append((kind, number))
    return out


def read_answers(folder: Path, files: list[str]) -> dict[str, dict[str, dict[str, Any]]]:
    answers: dict[str, dict[str, dict[str, Any]]] = {}
    for path in sorted(folder.glob("*")):
        if path.suffix.lower() not in (".json", ".txt", ".md"):
            continue
        if path.stem in answers:
            raise common.Failure(f"two answers from critic {path.stem!r} in {folder}: one file per critic")
        try:
            answers[path.stem] = lk.parse_answer(path.read_text(encoding="utf-8"), files)
        except ValueError as e:
            raise common.Failure(f"{path.name}: {e}") from e
    if not answers:
        raise common.Failure(f"no answers in {folder}: save each critic's answer as <critic>.json first")
    return answers


def record(args: argparse.Namespace, cfg: dict) -> int:
    targets = comment_targets(args.comment)
    out = args.dir.resolve()
    try:
        round_ = json.loads((out / "round.json").read_text(encoding="utf-8"))
        key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    except OSError as e:
        raise common.Failure(f"{out} is no round folder from `likeness render`: {e}") from e
    if (out / "verdict.json").exists():
        raise common.Failure(f"{out} is recorded already ({(out / 'verdict.json').as_posix()}): a verdict is never "
                             "rewritten; run a new round. To post it again: gh issue|pr comment <n> --body-file "
                             f"{(out / 'comment.md').as_posix()}")
    answers = read_answers(out / "answers", sorted(key))
    verdict = {"v": lk.VERSION, "piece": round_["piece"], "round": out.name, "head": round_.get("head", ""),
               "concept": round_["concept"], "build": round_["build"], "sheet": round_["sheet"],
               "route": round_.get("route", "first"), "fixed": round_.get("fixed", []), "made_at": lk.now(),
               **lk.judge(answers, key, cfg)}
    home = piece_dir(round_["piece"])
    history_path = home / "history.json"
    history = lk.load_history(history_path)
    history["rounds"] = [r for r in history.get("rounds", []) if r.get("dir") != out.as_posix()]
    history["rounds"].append({"round": out.name, "dir": out.as_posix(), "status": verdict["status"],
                              "score": verdict["score"], "head": verdict["head"], "at": round_["made_at"],
                              "build_sha256": verdict["build"]["sha256"],
                              "route_index": int(round_.get("route_index", 0))})
    write_json(history_path, history)
    stop = lk.route_stop(round_["piece"], history, cfg) if verdict["status"] == "fail" else ""
    if stop:
        verdict["stop"] = stop
    (out / "verdict.json").write_text(json.dumps(verdict, indent=1) + "\n", encoding="utf-8")
    body = lk.comment(verdict, args.page)
    (out / "comment.md").write_text(body, encoding="utf-8", newline="\n")
    for kind, number in targets:
        res = common.run(["gh", kind, "comment", number, "--repo", ART_REPO, "--body-file", str(out / "comment.md")],
                         timeout=120)
        if res.returncode != 0:
            raise common.Failure(f"gh {kind} comment {number}: {res.stderr.strip()[-300:]} (the verdict is recorded; "
                                 f"post {(out / 'comment.md').as_posix()} by hand)")
        common.ok(f"posted on {kind} {number}: {res.stdout.strip()}")
    words = f"{verdict['status']} ({verdict['score']:g}/10, pass at {verdict['threshold']})"
    for reason in verdict["reasons"]:
        common.warn(reason)
    (common.ok if verdict["status"] == "pass" else common.bad)(f"likeness: {round_['piece']}: {words}; "
                                                               f"{(out / 'verdict.json').as_posix()}")
    if stop:
        common.bad(stop)
        return STOP_EXIT
    return EXIT[verdict["status"]]


# ---------------------------------------------------------------- check


def check(number: int) -> int:
    res = common.run(["gh", "pr", "view", str(number), "--repo", ART_REPO, "--json", "headRefOid,body,comments,state"],
                     timeout=120)
    if res.returncode != 0:
        raise common.Failure(f"gh pr view {number}: {res.stderr.strip()[-300:]}")
    try:
        data = json.loads(res.stdout)
    except ValueError as e:
        raise common.Failure(f"gh pr view {number} gave no JSON: {e}") from e
    comments = [str(c.get("body") or "") for c in sorted(data.get("comments") or [],
                                                           key=lambda c: str(c.get("createdAt") or ""))]
    passed, why = lk.pr_check(str(data.get("headRefOid") or ""), str(data.get("body") or ""), comments)
    (common.ok if passed else common.bad)(f"likeness: art#{number}: {why}")
    return 0 if passed else 1
