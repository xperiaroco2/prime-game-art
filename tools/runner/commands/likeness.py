"""`likeness`: the likeness gate (prime-game#1799, docs/likeness.md). A build is scored against its approved concept by
fresh-context critics before it reaches the engineer:
- `render`: the build rendered by `frames` (off-screen Godot, the review look) at the concept's views; per view the
  concept's figure and the build's side by side at one scale (`sheets/<view>.png`), all views on one sheet
  (`sheet.png`), a decoy (the build flattened to a grey silhouette) and the critics' folder with neutral names and
  their prompt;
- `record`: the critics' answers into `verdict.json` beside the sheet, the piece's history, the stop after
  `max_fails` failures (a route change through the director), and the verdict posted as a comment;
- `check --pr <n>`: whether an art PR may leave draft and merge (a passing verdict for its current head, or its body
  says it is no player-facing piece). The game repo's `merge --repo art` reads the same block."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from .. import common
from . import _frames
from . import _likeness as lk
from . import _likeness_img as im

NAME = "likeness"
HELP = "the likeness gate: a build against its concept, side by side, scored by fresh critics; record; check a PR"
ART_REPO = "xperiaroco2/prime-game-art"
EXIT = {"pass": 0, "fail": 1, "no-verdict": 2}
STOP_EXIT = 3


def add_arguments(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="action", metavar="<action>", required=True)
    p = sub.add_parser("render", help="render the build at the concept's views; the sheets, the decoy, the critics' folder")
    p.add_argument("--piece", required=True, help="the piece's id, e.g. suit (its history: <raw>/likeness/<piece>/)")
    p.add_argument("--concept", type=Path, required=True, help="the approved concept image (PNG), its views left to right")
    p.add_argument("--build", type=Path, required=True, help="the build: a GLB, or a character .blend (exported first)")
    p.add_argument("--desc", required=True,
                   help="one line on what the piece is and is meant to be, the critics' only words about it")
    p.add_argument("--commit", default="", help="the full commit the build was made from (the PR head the verdict is for)")
    p.add_argument("--views", default="", help="frames --closeups shots, one per concept view (default: likeness.toml)")
    p.add_argument("--concept-boxes", default="",
                   help="the concept's figure per view 'x,y,w,h;...' (default: the concept cut into equal strips)")
    p.add_argument("--clip", default="", help="the pose's clip (default: likeness.toml)")
    p.add_argument("--time", type=float, default=None, help="the pose's time in the clip in seconds")
    p.add_argument("--look", choices=("studio", "high"), default="", help="the renders' look (default: likeness.toml)")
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
    cfg = lk.load_config()
    if args.action == "render":
        return render(args, cfg)
    if args.action == "record":
        return record(args, cfg)
    return check(args.pr)


# ---------------------------------------------------------------- render


def piece_dir(piece: str) -> Path:
    if not piece or any(c in piece for c in "/\\:. "):
        raise common.Failure(f"a piece id is one word without / \\ : . or spaces: {piece!r}")
    return common.raw_dir() / "likeness" / piece


def _sub(module: object, argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    module.add_arguments(parser)  # type: ignore[attr-defined]
    return int(module.run(parser.parse_args(argv)))  # type: ignore[attr-defined]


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
    if not build.is_file() or build.suffix.lower() not in (".glb", ".blend"):
        raise common.Failure(f"no build {args.build} (a .glb or a .blend)")
    out = (args.out or home / lk.now().replace(":", "").replace("-", "")).resolve()
    if out.exists() and any(out.iterdir()):
        raise common.Failure(f"{out} is not empty: a round goes into a new folder (raw files are never overwritten)")
    out.mkdir(parents=True, exist_ok=True)
    r = cfg["render"]
    views = args.views or r["views"]
    try:
        shots = _frames.parse_closeups(views)
    except ValueError as e:
        raise common.Failure(f"--views: {e}") from e
    labels = [s["label"] for s in shots]
    if len(set(labels)) != len(labels):
        raise common.Failure(f"--views: two views share a label: {', '.join(labels)}")

    glb = build
    if build.suffix.lower() == ".blend":
        from . import export
        if _sub(export, [str(build), "--out", str(out / "export")]) != 0:
            raise common.Failure(f"export of {build.name} failed")
        found = sorted((out / "export").rglob("*.glb"))
        if not found:
            raise common.Failure(f"export wrote no GLB under {out / 'export'}")
        glb = found[0]
    from . import frames
    clip = args.clip or r["clip"]
    t = r.get("time", 0.0) if args.time is None else args.time
    common.say(f"likeness: {args.piece}: rendering {glb.name} at {len(shots)} views ({', '.join(labels)})")
    code = _sub(frames, [str(glb), "--clips", clip, "--compare", "", "--look", args.look or r["look"],
                         "--closeups", views, "--closeup-clip", clip, "--closeup-time", str(t), "--closeup-cells",
                         "--window", r["window"], "--out", str(out / "render")])
    if code != 0:
        raise common.Failure(f"frames exited {code}")

    files, sheet = sheets(out, concept, labels, args.concept_boxes, args.piece, cfg)
    kinds = [*labels, "decoy"]
    build_sha = lk.sha256(build)
    key = lk.neutral_names(kinds, build_sha)
    critic = out / "critic"
    critic.mkdir()
    for name, kind in key.items():
        shutil.copyfile(files[kind], critic / name)
    text = lk.prompt(args.desc, critic.as_posix(), sorted(key))
    (out / "prompt.md").write_text(text + "\n", encoding="utf-8", newline="\n")
    (out / "key.json").write_text(json.dumps(key, indent=1) + "\n", encoding="utf-8")
    (out / "answers").mkdir()
    if args.route:
        history.setdefault("routes", []).append({"id": args.route, "ref": args.route_ref, "at": lk.now()})
        home.mkdir(parents=True, exist_ok=True)
        history_path.write_text(json.dumps(history, indent=1) + "\n", encoding="utf-8")
    round_ = {"v": lk.VERSION, "piece": args.piece, "desc": args.desc, "made_at": lk.now(),
              "concept": {"path": concept.as_posix(), "sha256": lk.sha256(concept)},
              "build": {"path": build.as_posix(), "sha256": build_sha}, "head": args.commit,
              "views": views, "clip": clip, "time": t, "look": args.look or r["look"],
              "sheet": {"path": sheet.as_posix(), "sha256": lk.sha256(sheet)},
              "route": (history.get("routes") or [{}])[-1].get("id", "first")}
    (out / "round.json").write_text(json.dumps(round_, indent=1) + "\n", encoding="utf-8")
    common.ok(f"sheet {sheet.as_posix()}; per view {', '.join(p.name for k, p in files.items() if k != 'decoy')}")
    common.say(
        f"likeness: next, {cfg['critics']} fresh-context critics (Agent tool, a read-only type: art-reader here, "
        f"Explore in a game-repo session; model {cfg['critic_model']}), not told about each other, each given "
        f"exactly {(out / 'prompt.md').as_posix()} and nothing else; save each answer as {(out / 'answers').as_posix()}/<critic>.json, then run "
        f"`likeness record {out.as_posix()} --comment pr:<n>`. Never open key.json before the answers are in."
    )
    return 0


def sheets(out: Path, concept: Path, labels: list[str], boxes: str, piece: str, cfg: dict) -> tuple[dict, Path]:
    """The sheets from the concept and the renders in out/render/closeups/: per view sheets/<view>.png, the decoy
    (the first view's build flattened to its silhouette) and sheet.png. Returns ({view or "decoy": path}, sheet)."""
    tol = int(cfg["sheet"]["tolerance"])
    src = im.read_png(concept)
    regions = lk.parse_boxes(boxes) if boxes else lk.strips(src.w, src.h, len(labels))
    if len(regions) != len(labels):
        raise common.Failure(f"{len(regions)} concept boxes for {len(labels)} views")
    pairs, files = [], {}
    for label, region in zip(labels, regions):
        try:
            ref = (src, im.figure_box(src, tol, region), region)
            cell = im.read_png(out / "render" / "closeups" / f"{label}.png")
            whole = (0, 0, cell.w, cell.h)
            bld = (cell, im.figure_box(cell, tol), whole)
        except ValueError as e:
            raise common.Failure(f"view {label}: {e}") from e
        view = label.replace("_", " ")
        pair = lk.pair_sheet(ref, bld, view, cfg)
        files[label] = im.write_png(out / "sheets" / f"{label}.png", pair)
        pairs.append(pair)
        if len(pairs) == 1:
            flat = im.silhouette(cell)
            decoy = lk.pair_sheet(ref, (flat, im.figure_box(flat, tol), whole), view, cfg)
            files["decoy"] = im.write_png(out / "decoy.png", decoy)
    title = f"LIKENESS  {piece}  REFERENCE (CONCEPT) / BUILD"
    return files, im.write_png(out / "sheet.png", lk.row_sheet(pairs, title))


# ---------------------------------------------------------------- record


def record(args: argparse.Namespace, cfg: dict) -> int:
    out = args.dir.resolve()
    try:
        round_ = json.loads((out / "round.json").read_text(encoding="utf-8"))
        key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    except OSError as e:
        raise common.Failure(f"{out} is no round folder from `likeness render`: {e}") from e
    answers = {}
    for path in sorted((out / "answers").glob("*")):
        if path.suffix.lower() not in (".json", ".txt", ".md"):
            continue
        try:
            answers[path.stem] = lk.parse_answer(path.read_text(encoding="utf-8"), sorted(key))
        except ValueError as e:
            raise common.Failure(f"{path.name}: {e}") from e
    verdict = {"v": lk.VERSION, "piece": round_["piece"], "round": out.name, "head": round_.get("head", ""),
               "concept": round_["concept"], "build": round_["build"], "sheet": round_["sheet"],
               "route": round_.get("route", "first"), "made_at": lk.now(), **lk.judge(answers, key, cfg)}
    home = piece_dir(round_["piece"])
    history_path = home / "history.json"
    history = lk.load_history(history_path)
    history["rounds"] = [r for r in history.get("rounds", []) if r.get("round") != out.name]
    history["rounds"].append({"round": out.name, "dir": out.as_posix(), "status": verdict["status"],
                              "score": verdict["score"], "head": verdict["head"], "at": round_["made_at"]})
    home.mkdir(parents=True, exist_ok=True)
    history_path.write_text(json.dumps(history, indent=1) + "\n", encoding="utf-8")
    stop = lk.route_stop(round_["piece"], history, cfg) if verdict["status"] == "fail" else ""
    if stop:
        verdict["stop"] = stop
    (out / "verdict.json").write_text(json.dumps(verdict, indent=1) + "\n", encoding="utf-8")
    body = lk.comment(verdict, args.page)
    (out / "comment.md").write_text(body, encoding="utf-8", newline="\n")
    for target in args.comment:
        kind, _, number = target.partition(":")
        if kind not in ("issue", "pr") or not number.isdigit():
            raise common.Failure(f"--comment takes issue:<n> or pr:<n>, not {target!r}")
        res = common.run(["gh", kind, "comment", number, "--repo", ART_REPO, "--body-file", str(out / "comment.md")],
                         timeout=120)
        if res.returncode != 0:
            raise common.Failure(f"gh {kind} comment {number}: {res.stderr.strip()[-300:]}")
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
    data = json.loads(res.stdout)
    comments = [str(c.get("body") or "") for c in sorted(data.get("comments") or [],
                                                           key=lambda c: str(c.get("createdAt") or ""))]
    passed, why = lk.pr_check(str(data.get("headRefOid") or ""), str(data.get("body") or ""), comments)
    (common.ok if passed else common.bad)(f"likeness: art#{number}: {why}")
    return 0 if passed else 1
