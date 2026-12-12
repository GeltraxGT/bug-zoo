"""Specimen loading, validation, and index generation.

A specimen is a directory ``specimens/<id>/`` containing exactly
``specimen.json`` (metadata), ``module.py`` (the buggy module), and
``test_specimen.py`` (unittest acceptance tests that fail against the
shipped module and pass after a real cure).  See CONTRACT.md.
"""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Union

__all__ = ["Specimen", "load_specimens", "validate_specimen", "build_index"]

STATUSES = ("uncured", "cured", "cured-by-hand")
CURE_RESULTS = ("cured", "failed")
REQUIRED_FILES = ("specimen.json", "module.py", "test_specimen.py")
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


@dataclass
class Specimen:
    id: str
    species: str
    habitat: str
    symptoms: str
    provenance: dict[str, Any]
    status: str
    diagnosis: str
    cure_history: list[dict[str, Any]] = field(default_factory=list)
    path: Path = field(default_factory=Path)

    def to_dict(self) -> dict[str, Any]:
        """Metadata as stored in specimen.json / the generated index."""
        return {
            "id": self.id,
            "species": self.species,
            "habitat": self.habitat,
            "symptoms": self.symptoms,
            "provenance": dict(self.provenance),
            "status": self.status,
            "diagnosis": self.diagnosis,
            "cure_history": [dict(entry) for entry in self.cure_history],
        }


def _specimens_dir(root: Path) -> Path:
    """Accept either a repo root (containing specimens/) or specimens/."""
    nested = root / "specimens"
    return nested if nested.is_dir() else root


def validate_specimen(specimen_dir: Union[str, Path]) -> list[str]:
    """Return a list of validation errors; empty means the specimen is sound."""
    specimen_dir = Path(specimen_dir)
    errors: list[str] = []
    if not specimen_dir.is_dir():
        return [f"specimen directory not found: {specimen_dir}"]

    for required in REQUIRED_FILES:
        if not (specimen_dir / required).is_file():
            errors.append(f"missing required file: {required}")
    for entry in sorted(specimen_dir.iterdir()):
        if entry.name in REQUIRED_FILES or entry.name == "__pycache__":
            continue
        if entry.name.startswith("."):
            continue
        errors.append(f"unexpected file in specimen directory: {entry.name}")

    for python_file in ("module.py", "test_specimen.py"):
        path = specimen_dir / python_file
        if path.is_file():
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"), filename=python_file)
            except SyntaxError as exc:
                errors.append(f"{python_file} does not parse: {exc}")
                continue
            if python_file == "test_specimen.py" and not _defines_tests(tree):
                errors.append("test_specimen.py defines no unittest tests")

    metadata_path = specimen_dir / "specimen.json"
    if not metadata_path.is_file():
        return errors
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"specimen.json is not valid JSON: {exc}")
        return errors
    if not isinstance(metadata, dict):
        errors.append("specimen.json must contain a JSON object")
        return errors

    for key in ("id", "species", "habitat", "symptoms", "status", "diagnosis"):
        value = metadata.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"specimen.json: {key!r} must be a non-empty string")

    specimen_id = metadata.get("id")
    if isinstance(specimen_id, str) and specimen_id:
        if not _ID_RE.match(specimen_id):
            errors.append(
                f"specimen.json: id {specimen_id!r} must be lowercase "
                "letters, digits, and hyphens"
            )
        if specimen_id != specimen_dir.name:
            errors.append(
                f"specimen.json: id {specimen_id!r} does not match "
                f"directory name {specimen_dir.name!r}"
            )

    status = metadata.get("status")
    if isinstance(status, str) and status and status not in STATUSES:
        errors.append(
            f"specimen.json: status {status!r} must be one of {list(STATUSES)}"
        )

    provenance = metadata.get("provenance")
    if not isinstance(provenance, dict):
        errors.append("specimen.json: 'provenance' must be an object")
    else:
        for key in ("project", "reference", "note"):
            value = provenance.get(key)
            if not isinstance(value, str) or not value.strip():
                errors.append(
                    f"specimen.json: provenance.{key} must be a non-empty string"
                )

    cure_history = metadata.get("cure_history")
    if not isinstance(cure_history, list):
        errors.append("specimen.json: 'cure_history' must be a list")
    else:
        for i, entry in enumerate(cure_history):
            if not isinstance(entry, dict):
                errors.append(f"specimen.json: cure_history[{i}] must be an object")
                continue
            for key in ("agent", "date", "summary"):
                value = entry.get(key)
                if not isinstance(value, str) or not value.strip():
                    errors.append(
                        f"specimen.json: cure_history[{i}].{key} must be a "
                        "non-empty string"
                    )
            if entry.get("result") not in CURE_RESULTS:
                errors.append(
                    f"specimen.json: cure_history[{i}].result must be one of "
                    f"{list(CURE_RESULTS)}"
                )
    return errors


def _defines_tests(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and any(
            isinstance(base, ast.Attribute) and base.attr == "TestCase"
            or isinstance(base, ast.Name) and base.id == "TestCase"
            for base in node.bases
        ):
            return True
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
            return True
    return False


def _load_one(specimen_dir: Path) -> Specimen:
    errors = validate_specimen(specimen_dir)
    if errors:
        raise ValueError(
            f"invalid specimen {specimen_dir.name}: " + "; ".join(errors)
        )
    metadata = json.loads(
        (specimen_dir / "specimen.json").read_text(encoding="utf-8")
    )
    return Specimen(
        id=metadata["id"],
        species=metadata["species"],
        habitat=metadata["habitat"],
        symptoms=metadata["symptoms"],
        provenance=metadata["provenance"],
        status=metadata["status"],
        diagnosis=metadata["diagnosis"],
        cure_history=metadata.get("cure_history", []),
        path=specimen_dir,
    )


def load_specimens(root: Union[str, Path]) -> list[Specimen]:
    """Load every specimen under root (repo root or specimens/ dir).

    Sorted by id.  Raises ValueError if any specimen directory is
    invalid — a broken specimen should be loud, not silently skipped.
    Returns [] when there is no specimens directory yet.
    """
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"root directory not found: {root}")
    specimens_dir = _specimens_dir(root)
    if not specimens_dir.is_dir():
        return []
    specimens = [
        _load_one(entry)
        for entry in sorted(specimens_dir.iterdir(), key=lambda p: p.name)
        if entry.is_dir() and not entry.name.startswith(".")
        and entry.name != "__pycache__"
    ]
    return sorted(specimens, key=lambda s: s.id)


def build_index(root: Union[str, Path]) -> dict[str, Any]:
    """Generated index: specimen metadata plus a verified reproduces flag.

    Each specimen's tests are actually run (in a temp copy, via the
    harness) at generation time, so ``reproduces`` is evidence, not a
    claim.  The result is JSON-serialisable and deterministic.
    """
    from zoo.harness import reproduce  # deferred: avoids import cycle cost

    entries = []
    for specimen in load_specimens(root):
        entry = specimen.to_dict()
        entry["reproduces"] = reproduce(specimen.path).reproduced
        entries.append(entry)
    return {"count": len(entries), "specimens": entries}
