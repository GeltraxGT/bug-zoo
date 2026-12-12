"""Programmatic fixer agents for Bug Zoo specimens.

Each agent is a pattern-based source transformation: it inspects the
specimen's ``module.py`` source (and, for matching, the failing test
output) and returns a patched source, or ``None`` when its strategy does
not apply.  Giving up honestly is a feature — a cure only counts when the
harness verifies the specimen tests pass against the patched source.

No agent knows any specimen id; every patch is a general transformation
of a recognisable buggy pattern.  No LLM is required or called.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional

__all__ = ["Agent", "AGENTS"]


@dataclass
class Agent:
    """A programmatic fixer: a name, a strategy, and match/patch hooks.

    ``match(source, failure_output)`` decides whether the strategy looks
    applicable; ``patch(source)`` returns the transformed source or
    ``None`` to give up.
    """

    name: str
    strategy: str
    _match: Callable[[str, str], bool]
    _patch: Callable[[str], Optional[str]]

    def match(self, source: str, failure_output: str = "") -> bool:
        return bool(self._match(source, failure_output or ""))

    def patch(self, source: str) -> Optional[str]:
        patched = self._patch(source)
        if patched is None or patched == source:
            return None
        return patched


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

_DEF_RE = re.compile(
    r"^(?P<indent>[ \t]*)def\s+(?P<name>\w+)\s*\((?P<params>[^)]*)\)\s*(?:->[^:]*)?:(?P<rest>.*)$"
)


def _param_names(params: str) -> list[str]:
    """Parameter names from a def's parameter list, minus self/cls."""
    names = []
    for part in params.split(","):
        part = part.strip().lstrip("*")
        if not part:
            continue
        name = re.split(r"[:=]", part, maxsplit=1)[0].strip()
        if name and name not in ("self", "cls"):
            names.append(name)
    return names


def _indent_of(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


# --------------------------------------------------------------------------
# 1. identity-hash — code derived from len(...) instead of the value itself
# --------------------------------------------------------------------------

_LEN_MOD_STR_RE = re.compile(
    r"str\(\s*len\(\s*(?P<arg>[^()]+?)\s*\)\s*%\s*\d+\s*\)(?:\s*\.zfill\(\s*\d+\s*\))?"
)
_LEN_MOD_RETURN_RE = re.compile(
    r"(?P<prefix>return\s+)len\(\s*(?P<arg>[^()]+?)\s*\)\s*%\s*\d+"
)


def _identity_match(source: str, failure_output: str) -> bool:
    return bool(
        _LEN_MOD_STR_RE.search(source) or _LEN_MOD_RETURN_RE.search(source)
    )


def _identity_patch(source: str) -> Optional[str]:
    def hashed(arg: str) -> str:
        return f"hashlib.sha256(str({arg.strip()}).encode()).hexdigest()[:8]"

    patched, count = _LEN_MOD_STR_RE.subn(
        lambda m: hashed(m.group("arg")), source
    )
    if not count:
        patched, count = _LEN_MOD_RETURN_RE.subn(
            lambda m: m.group("prefix")
            + f"int({hashed(m.group('arg'))}, 16)",
            source,
        )
    if not count:
        return None
    if not re.search(r"^\s*(?:import\s+hashlib\b|from\s+hashlib\s+import)", patched, re.M):
        lines = patched.splitlines(keepends=True)
        insert_at = 0
        # Keep __future__ imports first; they must precede other code.
        while insert_at < len(lines) and (
            lines[insert_at].startswith("#!")
            or re.match(r"from\s+__future__\s+import", lines[insert_at])
        ):
            insert_at += 1
        lines.insert(insert_at, "import hashlib\n")
        patched = "".join(lines)
    return patched


# --------------------------------------------------------------------------
# 2. missing-key-guard — return <dict>[<key>] raising KeyError for unknowns
# --------------------------------------------------------------------------

_RETURN_SUBSCRIPT_RE = re.compile(
    r"^(?P<indent>[ \t]*)return\s+(?P<obj>[\w.]+)\[(?P<key>[A-Za-z_]\w*(?:\.\w+)*)\]\s*$"
)
_LOOKUP_METHOD_RE = re.compile(
    r"(resolve|get|lookup|fetch|find|expand|retrieve|decode|translate|dereference)",
    re.IGNORECASE,
)
_DICT_LIKE_RE = re.compile(
    r"(urls?|map|mapping|store|registry|cache|table|index|records?|data|dict|by_\w+)$",
    re.IGNORECASE,
)


def _missing_key_candidates(source: str) -> list[int]:
    """Line indexes of ``return obj[key]`` in a lookup-like context."""
    candidates = []
    current_def: Optional[str] = None
    current_def_indent = -1
    for i, line in enumerate(source.splitlines()):
        def_match = _DEF_RE.match(line)
        if def_match:
            current_def = def_match.group("name")
            current_def_indent = _indent_of(line)
            continue
        if line.strip() and _indent_of(line) <= current_def_indent:
            current_def = None
        sub = _RETURN_SUBSCRIPT_RE.match(line)
        if not sub:
            continue
        obj_tail = sub.group("obj").rsplit(".", 1)[-1].lstrip("_")
        if (current_def and _LOOKUP_METHOD_RE.search(current_def)) or _DICT_LIKE_RE.search(
            obj_tail
        ):
            candidates.append(i)
    return candidates


def _missing_key_match(source: str, failure_output: str) -> bool:
    return bool(_missing_key_candidates(source))


def _missing_key_patch(source: str) -> Optional[str]:
    candidates = _missing_key_candidates(source)
    if not candidates:
        return None
    lines = source.splitlines()
    for i in candidates:
        sub = _RETURN_SUBSCRIPT_RE.match(lines[i])
        assert sub is not None
        lines[i] = (
            f"{sub.group('indent')}return "
            f"{sub.group('obj')}.get({sub.group('key')})"
        )
    return "\n".join(lines) + ("\n" if source.endswith("\n") else "")


# --------------------------------------------------------------------------
# 3. url-validation — shorten() accepting anything instead of raising
# --------------------------------------------------------------------------


def _shorten_def(source: str) -> Optional[re.Match]:
    for match in re.finditer(r"^.*$", source, re.M):
        def_match = _DEF_RE.match(match.group(0))
        if def_match and def_match.group("name") == "shorten":
            params = _param_names(def_match.group("params"))
            if params:
                return def_match
    return None


def _url_validation_match(source: str, failure_output: str) -> bool:
    if _shorten_def(source) is None:
        return False
    lowered = failure_output.lower()
    return "valueerror" in lowered or "invalid" in lowered


def _url_validation_patch(source: str) -> Optional[str]:
    if 'startswith(("http://"' in source or "startswith(('http://" in source:
        return None  # guard already present
    lines = source.splitlines()
    for i, line in enumerate(lines):
        def_match = _DEF_RE.match(line)
        if not def_match or def_match.group("name") != "shorten":
            continue
        if def_match.group("rest").strip():
            return None  # one-line body; don't guess at restructuring it
        params = _param_names(def_match.group("params"))
        if not params:
            return None
        url_param = params[0]
        def_indent = _indent_of(line)
        body_indent = None
        for following in lines[i + 1 :]:
            if following.strip():
                body_indent = _indent_of(following)
                break
        if body_indent is None or body_indent <= def_indent:
            return None
        pad = " " * body_indent
        guard = [
            f"{pad}if not isinstance({url_param}, str) or not "
            f'{url_param}.startswith(("http://", "https://")):',
            f'{pad}    raise ValueError(f"invalid url: {{{url_param}!r}}")',
        ]
        lines[i + 1 : i + 1] = guard
        return "\n".join(lines) + ("\n" if source.endswith("\n") else "")
    return None


# --------------------------------------------------------------------------
# 4. pipe-escape — markdown table cells containing raw "|" break the table
# --------------------------------------------------------------------------

_PIPE_JOIN_GEN_RE = re.compile(
    r"(?P<sep>(?P<q>[\"'])[^\"']*\|[^\"']*(?P=q)\.join\(\s*)"
    r"str\((?P<var>\w+)\)"
    r"(?P<tail>\s+for\s+(?P=var)\s+in\s+)"
)
_PIPE_JOIN_MAP_RE = re.compile(
    r"(?P<sep>(?P<q>[\"'])[^\"']*\|[^\"']*(?P=q)\.join\(\s*)"
    r"map\(\s*str\s*,\s*(?P<row>[\w.]+)\s*\)"
)


def _pipe_match(source: str, failure_output: str) -> bool:
    if '.replace("|"' in source or ".replace('|'" in source:
        return False
    return bool(
        _PIPE_JOIN_GEN_RE.search(source) or _PIPE_JOIN_MAP_RE.search(source)
    )


def _pipe_patch(source: str) -> Optional[str]:
    patched, count = _PIPE_JOIN_GEN_RE.subn(
        lambda m: (
            f"{m.group('sep')}str({m.group('var')})"
            f'.replace("|", "\\\\|"){m.group("tail")}'
        ),
        source,
    )
    if not count:
        patched, count = _PIPE_JOIN_MAP_RE.subn(
            lambda m: (
                f"{m.group('sep')}str(_cell).replace(\"|\", \"\\\\|\") "
                f"for _cell in {m.group('row')}"
            ),
            source,
        )
    return patched if count else None


# --------------------------------------------------------------------------
# 5. word-boundary-chunk — slicing text[i:i+size] splits words mid-way
# --------------------------------------------------------------------------

_SLICE_CHUNK_RE = re.compile(
    r"(?P<text>\w+)\[\s*(?P<idx>\w+)\s*:\s*(?P=idx)\s*\+\s*(?P<size>\w+)\s*\]"
)


def _chunk_def(source: str) -> Optional[tuple[int, re.Match]]:
    """(line index, match) of the first chunk-like def, if any."""
    for i, line in enumerate(source.splitlines()):
        def_match = _DEF_RE.match(line)
        if def_match and "chunk" in def_match.group("name"):
            return i, def_match
    return None


def _word_boundary_match(source: str, failure_output: str) -> bool:
    return _chunk_def(source) is not None and bool(
        _SLICE_CHUNK_RE.search(source)
    )


def _word_boundary_patch(source: str) -> Optional[str]:
    found = _chunk_def(source)
    if found is None or not _SLICE_CHUNK_RE.search(source):
        return None
    def_index, def_match = found
    if def_match.group("rest").strip():
        return None
    params = _param_names(def_match.group("params"))
    if len(params) < 2:
        return None
    text_param, size_param = params[0], params[1]
    lines = source.splitlines()
    def_indent = _indent_of(lines[def_index])
    end = def_index + 1
    while end < len(lines):
        line = lines[end]
        if line.strip() and _indent_of(line) <= def_indent:
            break
        end += 1
    pad = " " * (def_indent + 4)
    body = [
        f"{pad}words = {text_param}.split()",
        f"{pad}chunks = []",
        f'{pad}current = ""',
        f"{pad}for word in words:",
        f"{pad}    if not current:",
        f"{pad}        current = word",
        f"{pad}    elif len(current) + 1 + len(word) <= {size_param}:",
        f'{pad}        current = current + " " + word',
        f"{pad}    else:",
        f"{pad}        chunks.append(current)",
        f"{pad}        current = word",
        f"{pad}if current:",
        f"{pad}    chunks.append(current)",
        f"{pad}return chunks",
    ]
    new_lines = lines[: def_index + 1] + body + lines[end:]
    return "\n".join(new_lines) + ("\n" if source.endswith("\n") else "")


# --------------------------------------------------------------------------
# 6. overlap-honour — chunker ignoring its overlap parameter
# --------------------------------------------------------------------------

_RANGE_STEP_RE = re.compile(
    r"range\(\s*0\s*,\s*len\(\s*\w+\s*\)\s*,\s*(?P<size>\w+)\s*\)"
)


def _overlap_context(source: str) -> Optional[tuple[str, str]]:
    """(size_param, overlap_param) if a chunk def takes overlap, else None."""
    found = _chunk_def(source)
    if found is None:
        return None
    _, def_match = found
    params = _param_names(def_match.group("params"))
    overlap = next((p for p in params if "overlap" in p), None)
    if overlap is None or len(params) < 2:
        return None
    return params[1], overlap


def _overlap_match(source: str, failure_output: str) -> bool:
    context = _overlap_context(source)
    if context is None:
        return False
    size_param, _ = context
    return any(
        m.group("size") == size_param for m in _RANGE_STEP_RE.finditer(source)
    )


def _overlap_patch(source: str) -> Optional[str]:
    context = _overlap_context(source)
    if context is None:
        return None
    size_param, overlap_param = context

    def replace(match: re.Match) -> str:
        if match.group("size") != size_param:
            return match.group(0)
        whole = match.group(0)
        return whole[: whole.rfind(size_param)] + (
            f"max(1, {size_param} - {overlap_param}))"
        )

    patched, count = _RANGE_STEP_RE.subn(replace, source)
    return patched if count and patched != source else None


# --------------------------------------------------------------------------
# registry — overlap-honour precedes word-boundary-chunk: an overlap bug
# also slices, and honouring overlap is the narrower cure.  Verification
# in the harness is the real gate either way.
# --------------------------------------------------------------------------

AGENTS: dict[str, Agent] = {
    agent.name: agent
    for agent in [
        Agent(
            name="identity-hash",
            strategy=(
                "Code derived from len(...) collides for same-length "
                "inputs; derive it from a SHA-256 hash of the value itself."
            ),
            _match=_identity_match,
            _patch=_identity_patch,
        ),
        Agent(
            name="missing-key-guard",
            strategy=(
                "Lookup returns dict[key], raising KeyError for unknown "
                "keys; use dict.get(key) so unknowns resolve to None."
            ),
            _match=_missing_key_match,
            _patch=_missing_key_patch,
        ),
        Agent(
            name="url-validation",
            strategy=(
                "shorten() accepts any string; guard it to raise "
                "ValueError unless the URL starts with http:// or https://."
            ),
            _match=_url_validation_match,
            _patch=_url_validation_patch,
        ),
        Agent(
            name="pipe-escape",
            strategy=(
                "Table cells joined with ' | ' break when a cell contains "
                "a pipe; escape pipes inside each cell."
            ),
            _match=_pipe_match,
            _patch=_pipe_patch,
        ),
        Agent(
            name="overlap-honour",
            strategy=(
                "Chunker accepts an overlap parameter but steps by the "
                "full chunk size; step by max(1, size - overlap)."
            ),
            _match=_overlap_match,
            _patch=_overlap_patch,
        ),
        Agent(
            name="word-boundary-chunk",
            strategy=(
                "Chunker slices text[i:i+size], splitting words; pack "
                "whole words into chunks of at most size characters."
            ),
            _match=_word_boundary_match,
            _patch=_word_boundary_patch,
        ),
    ]
}
