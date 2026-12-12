"""Bug Zoo command line interface.

Commands (see CONTRACT.md):

- ``zoo list`` — table of specimens with status (metadata only; tests
  are not run).
- ``zoo reproduce <id>`` — exit 0 if the bug reproduces (specimen tests
  fail against the shipped module), 2 if it does not, 1 on error.
- ``zoo cure <id>`` — try the fixer agents in registry order, stop at
  the first verified cure, write one run record under ``runs/``, update
  the specimen metadata, and regenerate ``specimens/index.json``.
  Exit 0 cured, 2 no agent could cure, 1 on error.  The shipped
  ``module.py`` is never modified; the cure lives in the run record.
- ``zoo index`` — regenerate ``specimens/index.json`` (a JSON list with
  verified ``reproduces`` flags) and print the specimen count.

``--root <path>`` selects the zoo root (the directory containing
``specimens/``).  It defaults to the repository root — the parent of
this package — when that contains ``specimens/``, else the current
working directory.
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

from zoo.agents import AGENTS
from zoo.harness import attempt_cure, reproduce
from zoo.specimens import build_index, load_specimens

__all__ = ["main"]


class _Parser(argparse.ArgumentParser):
    """ArgumentParser that reports usage errors with exit code 1."""

    def error(self, message: str) -> None:  # noqa: D102 - argparse hook
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise SystemExit(1)


def _default_root() -> Path:
    repo_root = Path(__file__).resolve().parent.parent
    if (repo_root / "specimens").is_dir():
        return repo_root
    return Path.cwd()


def _build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="zoo", description="Bug Zoo: a living museum of real, reproducible bugs.")
    parser.add_argument(
        "--root",
        metavar="PATH",
        default=None,
        help="zoo root containing specimens/ (default: repository root, else cwd)",
    )
    subparsers = parser.add_subparsers(dest="command", metavar="command")

    def add_command(name: str, help_text: str) -> argparse.ArgumentParser:
        sub = subparsers.add_parser(name, help=help_text)
        # Also accept --root after the subcommand; SUPPRESS keeps the
        # global value unless the flag is repeated here.
        sub.add_argument(
            "--root", metavar="PATH", default=argparse.SUPPRESS,
            help="zoo root containing specimens/",
        )
        return sub

    add_command("list", "list specimens with status")
    reproduce_parser = add_command(
        "reproduce", "check that a specimen bug reproduces"
    )
    reproduce_parser.add_argument("id", help="specimen id")
    cure_parser = add_command(
        "cure", "try fixer agents on a specimen and record the run"
    )
    cure_parser.add_argument("id", help="specimen id")
    add_command("index", "regenerate specimens/index.json")
    return parser


def _resolve_root(args: argparse.Namespace) -> Path:
    return Path(args.root).expanduser() if args.root else _default_root()


def _find_specimen(root: Path, specimen_id: str):
    for specimen in load_specimens(root):
        if specimen.id == specimen_id:
            return specimen
    return None


def _regenerate_index(root: Path) -> list:
    """Write specimens/index.json as a JSON list; return its entries."""
    specimens_dir = root / "specimens"
    if not specimens_dir.is_dir():
        raise FileNotFoundError(f"specimens directory not found: {specimens_dir}")
    entries = build_index(root)["specimens"]
    index_path = specimens_dir / "index.json"
    index_path.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
    return entries


def _cmd_list(root: Path) -> int:
    specimens = load_specimens(root)
    if not specimens:
        print("No specimens found.")
        return 0
    id_width = max(len("ID"), *(len(s.id) for s in specimens))
    status_width = max(len("STATUS"), *(len(s.status) for s in specimens))
    print(f"{'ID':<{id_width}}  {'STATUS':<{status_width}}  SPECIES")
    for specimen in specimens:
        print(
            f"{specimen.id:<{id_width}}  "
            f"{specimen.status:<{status_width}}  {specimen.species}"
        )
    return 0


def _cmd_reproduce(root: Path, specimen_id: str) -> int:
    specimen = _find_specimen(root, specimen_id)
    if specimen is None:
        print(f"error: unknown specimen: {specimen_id}", file=sys.stderr)
        return 1
    result = reproduce(specimen.path)
    if result.timed_out:
        print(f"{specimen_id}: error: specimen tests timed out", file=sys.stderr)
        if result.output:
            print(result.output)
        return 1
    if result.reproduced:
        print(f"{specimen_id}: reproduces (tests fail as expected)")
    else:
        print(f"{specimen_id}: does not reproduce (tests pass)")
    if result.output:
        print(result.output)
    return 0 if result.reproduced else 2


def _cmd_cure(root: Path, specimen_id: str) -> int:
    specimen = _find_specimen(root, specimen_id)
    if specimen is None:
        print(f"error: unknown specimen: {specimen_id}", file=sys.stderr)
        return 1

    attempts = []
    curing = None
    for agent in AGENTS.values():
        outcome = attempt_cure(specimen.path, agent)
        attempts.append(outcome)
        print(f"  {outcome.agent}: {outcome.summary}")
        if outcome.cured:
            curing = outcome
            break

    today = datetime.date.today().isoformat()
    result = "cured" if curing is not None else "failed"
    if curing is not None:
        summary = curing.summary
    else:
        summary = (
            f"no agent could cure {specimen_id} "
            f"({len(attempts)} agents tried)"
        )

    runs_dir = root / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    run_name = f"{specimen_id}-{today}.json"
    suffix = 2
    while (runs_dir / run_name).exists():
        run_name = f"{specimen_id}-{today}-{suffix}.json"
        suffix += 1

    record = {
        "specimen_id": specimen_id,
        "date": today,
        "result": result,
        "agent": curing.agent if curing is not None else None,
        "strategy": curing.strategy if curing is not None else None,
        "summary": summary,
        "diff": curing.diff if curing is not None else "",
        "output": curing.output if curing is not None else "",
        "attempts": [
            {
                "agent": attempt.agent,
                "strategy": attempt.strategy,
                "patched": attempt.patched,
                "cured": attempt.cured,
                "summary": attempt.summary,
                "diff": attempt.diff,
                "output": attempt.output,
            }
            for attempt in attempts
        ],
    }
    (runs_dir / run_name).write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8"
    )

    metadata_path = specimen.path / "specimen.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if curing is not None:
        metadata["status"] = "cured"
    history = metadata.setdefault("cure_history", [])
    history.append(
        {
            "agent": curing.agent if curing is not None else "all-agents",
            "date": today,
            "result": result,
            "summary": summary,
            "run": f"runs/{run_name}",
        }
    )
    metadata_path.write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )

    _regenerate_index(root)

    if curing is not None:
        print(f"{specimen_id}: cured by {curing.agent} (runs/{run_name})")
        return 0
    print(f"{specimen_id}: no agent could cure it (runs/{run_name})")
    return 2


def _cmd_index(root: Path) -> int:
    entries = _regenerate_index(root)
    print(f"Indexed {len(entries)} specimens -> specimens/index.json")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the CLI; return the process exit code."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_usage(sys.stderr)
        print("zoo: error: a command is required", file=sys.stderr)
        return 1
    root = _resolve_root(args)
    try:
        if args.command == "list":
            return _cmd_list(root)
        if args.command == "reproduce":
            return _cmd_reproduce(root, args.id)
        if args.command == "cure":
            return _cmd_cure(root, args.id)
        if args.command == "index":
            return _cmd_index(root)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
