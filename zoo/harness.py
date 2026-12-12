"""Reproduction and cure harness.

Every run happens in a fresh temporary copy of the specimen directory, so
the shipped (buggy) ``module.py`` is never touched: the zoo preserves the
specimen, and a verified cure lives in the run record.

- ``reproduce(dir)`` — run the specimen tests against the shipped module;
  the bug reproduces when the tests fail.
- ``attempt_cure(dir, agent)`` — run the tests to capture the failure,
  let the agent patch ``module.py`` in the temp copy, re-run; cured only
  when every test passes.
- ``try_agents(dir, agents)`` — first verified cure, or ``None``.
"""

from __future__ import annotations

import difflib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional, Union

from zoo.agents import AGENTS, Agent

__all__ = ["ReproResult", "CureResult", "reproduce", "attempt_cure", "try_agents"]

DEFAULT_TIMEOUT = 30.0
_OUTPUT_LIMIT = 4000


@dataclass
class ReproResult:
    specimen_id: str
    reproduced: bool
    returncode: Optional[int]
    output: str
    timed_out: bool = False
    duration_s: float = 0.0


@dataclass
class CureResult:
    specimen_id: str
    agent: str
    strategy: str
    cured: bool
    patched: bool  # False when the agent gave up (no patch produced)
    diff: str
    output: str  # test output excerpt from the patched run
    returncode: Optional[int]
    summary: str
    timed_out: bool = False
    duration_s: float = 0.0


def _excerpt(output: str) -> str:
    output = output.strip()
    if len(output) <= _OUTPUT_LIMIT:
        return output
    return "…\n" + output[-_OUTPUT_LIMIT:]


def _check_specimen_dir(specimen_dir: Path) -> None:
    if not specimen_dir.is_dir():
        raise FileNotFoundError(f"specimen directory not found: {specimen_dir}")
    for required in ("module.py", "test_specimen.py"):
        if not (specimen_dir / required).is_file():
            raise FileNotFoundError(
                f"specimen {specimen_dir.name} is missing {required}"
            )


def _run_tests(work_dir: Path, timeout: float) -> tuple[Optional[int], str, bool, float]:
    """Run `python -m unittest test_specimen` inside work_dir."""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(work_dir)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    start = time.monotonic()
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "test_specimen", "-v"],
            cwd=str(work_dir),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return (
            proc.returncode,
            _excerpt(proc.stdout + proc.stderr),
            False,
            time.monotonic() - start,
        )
    except subprocess.TimeoutExpired as exc:
        partial = (exc.stdout or b"") + (exc.stderr or b"")
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", "replace")
        return None, _excerpt(partial), True, time.monotonic() - start


def _temp_copy(specimen_dir: Path) -> tempfile.TemporaryDirectory:
    tmp = tempfile.TemporaryDirectory(prefix=f"bug-zoo-{specimen_dir.name}-")
    shutil.copytree(
        specimen_dir,
        tmp.name,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    return tmp


def reproduce(
    specimen_dir: Union[str, Path], timeout: float = DEFAULT_TIMEOUT
) -> ReproResult:
    """Run the specimen tests against the shipped module in a temp copy.

    ``reproduced`` is True when the tests fail (the bug is present) and
    the run completed; a timeout is reported separately, not as a
    reproduction.
    """
    specimen_dir = Path(specimen_dir)
    _check_specimen_dir(specimen_dir)
    with _temp_copy(specimen_dir) as work:
        returncode, output, timed_out, duration = _run_tests(Path(work), timeout)
    return ReproResult(
        specimen_id=specimen_dir.name,
        reproduced=bool(returncode) and not timed_out,
        returncode=returncode,
        output=output,
        timed_out=timed_out,
        duration_s=duration,
    )


def _resolve_agent(agent: Union[str, Agent]) -> Agent:
    if isinstance(agent, Agent):
        return agent
    try:
        return AGENTS[agent]
    except KeyError:
        raise KeyError(
            f"unknown fixer agent {agent!r}; known: {sorted(AGENTS)}"
        ) from None


def attempt_cure(
    specimen_dir: Union[str, Path],
    agent: Union[str, Agent],
    timeout: float = DEFAULT_TIMEOUT,
) -> CureResult:
    """Let one agent attempt a cure; cured only if all tests then pass.

    The agent first sees the real failure output (from an unpatched run
    in the temp copy) for its match decision, then its patch is applied
    to ``module.py`` in that same copy and the tests re-run.  The shipped
    specimen is never modified.
    """
    specimen_dir = Path(specimen_dir)
    _check_specimen_dir(specimen_dir)
    fixer = _resolve_agent(agent)
    source = (specimen_dir / "module.py").read_text(encoding="utf-8")

    def result(**kwargs) -> CureResult:
        base = dict(
            specimen_id=specimen_dir.name,
            agent=fixer.name,
            strategy=fixer.strategy,
            cured=False,
            patched=False,
            diff="",
            output="",
            returncode=None,
            summary="",
        )
        base.update(kwargs)
        return CureResult(**base)

    with _temp_copy(specimen_dir) as work:
        work_dir = Path(work)
        returncode, failure_output, timed_out, duration = _run_tests(
            work_dir, timeout
        )
        if timed_out:
            return result(
                output=failure_output,
                timed_out=True,
                duration_s=duration,
                summary="specimen tests timed out before a cure could be attempted",
            )
        if returncode == 0:
            return result(
                output=failure_output,
                returncode=returncode,
                duration_s=duration,
                summary="specimen does not reproduce (tests already pass); nothing to cure",
            )
        if not fixer.match(source, failure_output):
            return result(
                output=failure_output,
                returncode=returncode,
                duration_s=duration,
                summary=f"{fixer.name} does not recognise this failure; gave up",
            )
        patched_source = fixer.patch(source)
        if patched_source is None:
            return result(
                output=failure_output,
                returncode=returncode,
                duration_s=duration,
                summary=f"{fixer.name} matched but produced no patch; gave up",
            )
        diff = "".join(
            difflib.unified_diff(
                source.splitlines(keepends=True),
                patched_source.splitlines(keepends=True),
                fromfile="module.py",
                tofile="module.py (patched)",
            )
        )
        (work_dir / "module.py").write_text(patched_source, encoding="utf-8")
        returncode, output, timed_out, cure_duration = _run_tests(
            work_dir, timeout
        )
    cured = returncode == 0 and not timed_out
    return result(
        cured=cured,
        patched=True,
        diff=diff,
        output=output,
        returncode=returncode,
        timed_out=timed_out,
        duration_s=duration + cure_duration,
        summary=(
            f"{fixer.name} cured the specimen: {fixer.strategy}"
            if cured
            else f"{fixer.name} patched the module but the tests still fail"
        ),
    )


def try_agents(
    specimen_dir: Union[str, Path],
    agents: Optional[Iterable[Union[str, Agent]]] = None,
    timeout: float = DEFAULT_TIMEOUT,
) -> Optional[CureResult]:
    """Try agents in order; return the first verified cure, else None."""
    candidates = list(AGENTS.values()) if agents is None else list(agents)
    for agent in candidates:
        outcome = attempt_cure(specimen_dir, agent, timeout=timeout)
        if outcome.cured:
            return outcome
    return None
