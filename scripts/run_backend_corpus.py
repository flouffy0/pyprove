"""Deterministic backend corpus runner with CPython counterexample replay.

The runner copies each corpus fixture into an isolated temporary project,
verifies it through the pyprove CLI, and classifies the observed status against
the case contract. It never treats unknown as a failure and never allows a
negative or out-of-subset case to pass with proved.
"""

from __future__ import annotations

import argparse
import ast
import importlib.metadata
import importlib.util
import inspect
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pyprove.contracts import get_contracts
from pyprove.runtime import evaluate_contract_expression
from pyprove.status import ALL_STATUSES, Status

if TYPE_CHECKING:
    from collections.abc import Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS = REPO_ROOT / "tests" / "fixtures" / "backends" / "corpus"
DEFAULT_ARTIFACTS = REPO_ROOT / "artifacts" / "backend-corpus"
STUB_ADAPTER = REPO_ROOT / "tests" / "backends" / "stub_adapter.py"
CORPUS_SCHEMA = "pyprove.backend-corpus.v1"
MATRIX_SCHEMA = "pyprove.backend-corpus.matrix.v1"
TIMINGS_SCHEMA = "pyprove.backend-corpus.timings.v1"
REAL_BACKENDS = ("crosshair", "esbmc", "touchstone", "nagini")
STUB_STRENGTHS = {"crosshair": "none", "esbmc": "bounded", "touchstone": "unbounded", "nagini": "unbounded"}
REAL_TOOL_NAMES = {"crosshair": "crosshair", "esbmc": "esbmc", "touchstone": "touchstone", "nagini": "nagini"}
CASE_KINDS = frozenset({"positive", "negative", "out_of_subset"})
STATUS_VALUES = frozenset(status.value for status in ALL_STATUSES)
ALLOWED_POSITIVE = frozenset({"proved", "bounded_proved", "no_counterexample", "unknown", "unsupported", "error"})
ALLOWED_NEGATIVE = frozenset({"failed", "no_counterexample", "unknown", "unsupported", "error"})
ALLOWED_OUT_OF_SUBSET = frozenset({"no_counterexample", "unknown", "unsupported", "error"})
PROVED_CAPABLE_BACKENDS = frozenset({"touchstone", "nagini"})
REAL_TIMEOUTS_MS = {"crosshair": 90_000, "esbmc": 180_000, "touchstone": 120_000, "nagini": 240_000}
MAX_WALL_SECONDS = 900.0
CLI_TIMEOUT_SECONDS = 600
_ASSIGNMENT_RE = re.compile(
    r"(?<![\w.])([A-Za-z_]\w*)\s*=\s*(\"[^\"]*\"|'[^']*'|True|False|None|true|false|null|[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)"
)
_CALL_RE = re.compile(r"when calling\s+[A-Za-z_]\w*\(([^)]*)\)")


class CorpusError(Exception):
    """Raised when the corpus manifest or a fixture is invalid."""


class BackendUnavailableError(Exception):
    """Raised when a configured real backend executable is missing."""


@dataclass(frozen=True, slots=True)
class CorpusCase:
    """One corpus case contract with witnesses and expectations."""

    id: str
    family: str
    function: str
    kind: str
    path: str
    witnesses: tuple[dict[str, Any], ...]
    forbid_proved: frozenset[str]
    expected: dict[str, tuple[str, ...]]


@dataclass(frozen=True, slots=True)
class Corpus:
    """Validated backend corpus root and ordered cases."""

    root: Path
    cases: tuple[CorpusCase, ...]

    def source_path(self, case: CorpusCase) -> Path:
        """Return the absolute fixture source path for a case."""
        return self.root / case.path


def _require_str(raw: dict[str, Any], key: str, context: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value:
        msg = f"{context}.{key} must be a non-empty string"
        raise CorpusError(msg)
    return value


def _parse_case_header(
    item: dict[str, Any],
    context: str,
    seen: set[str],
) -> tuple[str, str, str, str, str, Path]:
    case_id = _require_str(item, "id", context)
    if case_id in seen:
        msg = f"duplicate corpus case id {case_id!r}"
        raise CorpusError(msg)
    seen.add(case_id)
    family = _require_str(item, "family", context)
    function = _require_str(item, "function", context)
    kind = _require_str(item, "kind", context)
    if kind not in CASE_KINDS:
        msg = f"{context}.kind must be one of {sorted(CASE_KINDS)}"
        raise CorpusError(msg)
    rel_path = _require_str(item, "path", context)
    relative = Path(rel_path)
    if relative.is_absolute() or ".." in relative.parts:
        msg = f"{context}.path must stay inside the corpus directory"
        raise CorpusError(msg)
    return case_id, family, function, kind, rel_path, relative


def _fixture_params(root: Path, relative: Path, rel_path: str, function: str, context: str) -> list[str]:
    source_path = root / relative
    if not source_path.is_file():
        msg = f"{context}.path does not exist: {rel_path}"
        raise CorpusError(msg)
    try:
        tree = ast.parse(source_path.read_text(encoding="utf-8"), filename=str(source_path))
    except (OSError, SyntaxError) as exc:
        msg = f"{context}.path cannot be parsed: {exc}"
        raise CorpusError(msg) from exc
    parts = function.split(".")
    node: ast.Module | ast.ClassDef | ast.FunctionDef = tree
    for part in parts:
        matches: list[ast.FunctionDef | ast.ClassDef] = [
            child for child in node.body if isinstance(child, (ast.FunctionDef, ast.ClassDef)) and child.name == part
        ]
        if len(matches) != 1:
            msg = f"{context} function {function!r} must appear exactly once in {rel_path}"
            raise CorpusError(msg)
        node = matches[0]
    if not isinstance(node, ast.FunctionDef):
        msg = f"{context} function {function!r} is not a function in {rel_path}"
        raise CorpusError(msg)
    return [arg.arg for arg in node.args.args]


def _parse_witnesses(
    item: dict[str, Any],
    context: str,
    params: list[str],
    kind: str,
) -> tuple[dict[str, Any], ...]:
    witnesses_raw = item.get("witnesses", [])
    if not isinstance(witnesses_raw, list) or not all(isinstance(w, dict) for w in witnesses_raw):
        msg = f"{context}.witnesses must be a list of objects"
        raise CorpusError(msg)
    witnesses: list[dict[str, Any]] = []
    for witness in witnesses_raw:
        unknown = sorted(set(witness) - set(params))
        if unknown:
            msg = f"{context} witness has unknown parameters: {unknown}"
            raise CorpusError(msg)
        if not witness:
            msg = f"{context} witness must not be empty"
            raise CorpusError(msg)
        witnesses.append({key: witness[key] for key in sorted(witness)})
    if kind == "negative" and not witnesses:
        msg = f"{context} negative case needs at least one CPython witness"
        raise CorpusError(msg)
    return tuple(witnesses)


def _parse_forbid(item: dict[str, Any], context: str) -> list[str]:
    forbid_raw = item.get("forbid_proved", [])
    if not isinstance(forbid_raw, list) or not all(isinstance(b, str) for b in forbid_raw):
        msg = f"{context}.forbid_proved must be a list of backend ids"
        raise CorpusError(msg)
    unknown_forbid = sorted(set(forbid_raw) - set(REAL_BACKENDS))
    if unknown_forbid:
        msg = f"{context}.forbid_proved has unknown backends: {unknown_forbid}"
        raise CorpusError(msg)
    return [item for item in forbid_raw if isinstance(item, str)]


def _parse_expected(
    item: dict[str, Any],
    context: str,
    kind: str,
    forbid_raw: list[str],
) -> dict[str, tuple[str, ...]]:
    expected_raw = item.get("expected", {})
    if not isinstance(expected_raw, dict):
        msg = f"{context}.expected must be an object"
        raise CorpusError(msg)
    expected: dict[str, tuple[str, ...]] = {}
    for backend, values in expected_raw.items():
        if backend not in REAL_BACKENDS:
            msg = f"{context}.expected has unknown backend {backend!r}"
            raise CorpusError(msg)
        if not isinstance(values, list) or not values or not all(isinstance(v, str) for v in values):
            msg = f"{context}.expected.{backend} must be a non-empty list of statuses"
            raise CorpusError(msg)
        if len(set(values)) != len(values):
            msg = f"{context}.expected.{backend} contains duplicates"
            raise CorpusError(msg)
        unknown_status = sorted(set(values) - STATUS_VALUES)
        if unknown_status:
            msg = f"{context}.expected.{backend} has unknown statuses: {unknown_status}"
            raise CorpusError(msg)
        if kind != "positive" and Status.PROVED.value in values:
            msg = f"{context} cannot expect proved for a {kind} case"
            raise CorpusError(msg)
        if backend in forbid_raw and Status.PROVED.value in values:
            msg = f"{context} forbids proved for {backend} but expects it"
            raise CorpusError(msg)
        expected[backend] = tuple(values)
    return expected


def _validate_case_allowed(case: CorpusCase, expected: dict[str, tuple[str, ...]], context: str) -> None:
    for backend, values in expected.items():
        allowed = allowed_statuses(case, backend)
        forbidden = sorted(set(values) - allowed)
        if forbidden:
            msg = f"{context}.expected.{backend} not allowed for {case.id}: {forbidden}"
            raise CorpusError(msg)


def _parse_corpus_case(root: Path, index: int, item: object, seen: set[str]) -> CorpusCase:
    context = f"cases[{index}]"
    if not isinstance(item, dict):
        msg = f"{context} must be an object"
        raise CorpusError(msg)
    case_id, family, function, kind, rel_path, relative = _parse_case_header(item, context, seen)
    params = _fixture_params(root, relative, rel_path, function, context)
    witnesses = _parse_witnesses(item, context, params, kind)
    forbid_raw = _parse_forbid(item, context)
    expected = _parse_expected(item, context, kind, forbid_raw)
    case = CorpusCase(
        id=case_id,
        family=family,
        function=function,
        kind=kind,
        path=rel_path,
        witnesses=witnesses,
        forbid_proved=frozenset(forbid_raw),
        expected=expected,
    )
    _validate_case_allowed(case, expected, context)
    return case


def _validate_manifest(root: Path, raw: Any) -> Corpus:
    if not isinstance(raw, dict):
        msg = "corpus manifest must be a JSON object"
        raise CorpusError(msg)
    if raw.get("schema") != CORPUS_SCHEMA:
        msg = f"corpus schema must be {CORPUS_SCHEMA!r}"
        raise CorpusError(msg)
    raw_cases = raw.get("cases")
    if not isinstance(raw_cases, list) or not raw_cases:
        msg = "corpus cases must be a non-empty list"
        raise CorpusError(msg)
    seen: set[str] = set()
    cases = tuple(_parse_corpus_case(root, index, item, seen) for index, item in enumerate(raw_cases))
    return Corpus(root=root, cases=cases)


def load_corpus(root: Path | str = DEFAULT_CORPUS) -> Corpus:
    """Load and validate a corpus manifest from a directory."""
    root_path = Path(root).resolve()
    manifest_path = root_path / "corpus.json"
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        msg = f"cannot read corpus manifest {manifest_path}: {exc}"
        raise CorpusError(msg) from exc
    return _validate_manifest(root_path, raw)


def allowed_statuses(case: CorpusCase, backend: str) -> frozenset[str]:
    """Return statuses allowed for a case and backend."""
    if case.kind == "positive":
        allowed = set(ALLOWED_POSITIVE)
    elif case.kind == "negative":
        allowed = set(ALLOWED_NEGATIVE)
    else:
        allowed = set(ALLOWED_OUT_OF_SUBSET)
    if backend not in PROVED_CAPABLE_BACKENDS or backend in case.forbid_proved:
        allowed.discard(Status.PROVED.value)
    if case.kind != "positive":
        allowed.discard(Status.PROVED.value)
        allowed.discard(Status.BOUNDED_PROVED.value)
    return frozenset(allowed)


def classify(case: CorpusCase, backend: str, status: str) -> str:
    """Classify an observed status as ok or mismatch for a case."""
    if status not in STATUS_VALUES:
        return "mismatch"
    if backend in case.expected:
        if status in case.expected[backend]:
            return "ok" if status in allowed_statuses(case, backend) else "mismatch"
        return "mismatch"
    return "ok" if status in allowed_statuses(case, backend) else "mismatch"


def proved_forbidden(case: CorpusCase, backend: str, status: str) -> bool:
    """Return whether an observed proved status violates the case contract."""
    return status == Status.PROVED.value and Status.PROVED.value not in allowed_statuses(case, backend)


def _parse_literal(raw: str) -> Any:
    text = raw.strip()
    replacements = {"true": "True", "false": "False", "null": "None"}
    if text in replacements:
        text = replacements[text]
    try:
        return ast.literal_eval(text)
    except (ValueError, SyntaxError) as exc:
        msg = f"not a literal: {raw!r}"
        raise ValueError(msg) from exc


def _parse_json_counterexample(stripped: str, params: tuple[str, ...]) -> dict[str, Any] | None:
    if not stripped.startswith("{"):
        return None
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, dict) and set(parsed) == set(params):
        return {name: parsed[name] for name in sorted(params)}
    return None


def _parse_call_counterexample(message: str, params: tuple[str, ...]) -> dict[str, Any] | None:
    call_match = _CALL_RE.search(message)
    if call_match is None:
        return None
    raw_args = [item.strip() for item in call_match.group(1).split(",") if item.strip()]
    values: dict[str, Any] = {}
    positional: list[str] = []
    try:
        for item in raw_args:
            if "=" in item:
                key, raw_value = item.split("=", 1)
                key = key.strip()
                if key in params:
                    values[key] = _parse_literal(raw_value)
            else:
                positional.append(item)
        for name, raw_value in zip(params, positional, strict=False):
            values.setdefault(name, _parse_literal(raw_value))
    except ValueError:
        return None
    if set(values) == set(params):
        return {name: values[name] for name in sorted(params)}
    return None


def _parse_assignment_counterexample(message: str, params: tuple[str, ...]) -> dict[str, Any] | None:
    assignments: dict[str, Any] = {}
    try:
        for key, raw_value in _ASSIGNMENT_RE.findall(message):
            if key in params:
                assignments[key] = _parse_literal(raw_value)
    except ValueError:
        return None
    if set(assignments) == set(params):
        return {name: assignments[name] for name in sorted(params)}
    return None


def parse_counterexample(message: str, param_names: list[str] | tuple[str, ...]) -> dict[str, Any] | None:
    """Extract complete parameter assignments from a backend diagnostic, if possible."""
    params = tuple(param_names)
    if not params or not message.strip():
        return None
    stripped = message.strip()
    result = _parse_json_counterexample(stripped, params)
    if result is not None:
        return result
    result = _parse_call_counterexample(message, params)
    if result is not None:
        return result
    return _parse_assignment_counterexample(message, params)


def _load_fixture_function(
    source_path: Path, function_name: str
) -> tuple[Callable[..., Any], dict[str, list[str]], tuple[str, ...]]:
    module_name = "_pyprove_corpus_" + re.sub(r"[^a-zA-Z0-9_]", "_", source_path.parent.name)
    spec = importlib.util.spec_from_file_location(module_name, source_path)
    if spec is None or spec.loader is None:
        msg = f"cannot import fixture {source_path}"
        raise CorpusError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    function: Any = module
    for part in function_name.split("."):
        function = getattr(function, part, None)
    if not callable(function):
        msg = f"function {function_name!r} is not callable in {source_path}"
        raise CorpusError(msg)
    signature = inspect.signature(function)
    param_names = tuple(signature.parameters)
    bundle = get_contracts(function)
    contracts: dict[str, list[str]] = {"requires": [], "ensures": []}
    for clause in bundle.clauses:
        if clause.kind not in contracts:
            continue
        contracts[clause.kind].append(clause.expression)
    return function, contracts, param_names


def _evaluate_contract(expression: str, env: dict[str, Any], *, param_names: tuple[str, ...], ensures: bool) -> bool:
    old_values = {name: env[name] for name in param_names if name in env}
    return bool(
        evaluate_contract_expression(
            expression,
            params=param_names,
            values=env,
            allow_result=ensures,
            allow_old=ensures,
            old_values=old_values,
        )
    )


def _json_value(value: Any) -> Any:
    if isinstance(value, (bool, int, float, str)) or value is None:
        return value
    return repr(value)


def _replay_with_function(
    function: Callable[..., Any],
    contracts: dict[str, list[str]],
    param_names: tuple[str, ...],
    inputs: dict[str, Any],
) -> dict[str, Any]:
    env = {name: inputs[name] for name in param_names}
    try:
        precondition_holds = all(
            _evaluate_contract(expression, env, param_names=param_names, ensures=False)
            for expression in contracts["requires"]
        )
    except Exception as exc:  # noqa: BLE001 - fixture code is untrusted test input
        return {"status": "error", "inputs": inputs, "detail": f"precondition evaluation failed: {exc}"}
    if not precondition_holds:
        return {"status": "invalid_precondition", "inputs": inputs, "precondition_holds": False}
    try:
        result = function(**inputs)
    except Exception as exc:  # noqa: BLE001 - fixture code is untrusted test input
        return {"status": "error", "inputs": inputs, "detail": f"function raised {type(exc).__name__}: {exc}"}
    result_env = {**env, "result": result}
    try:
        failed_ensures = [
            expression
            for expression in contracts["ensures"]
            if not _evaluate_contract(expression, result_env, param_names=param_names, ensures=True)
        ]
    except Exception as exc:  # noqa: BLE001 - fixture code is untrusted test input
        return {
            "status": "error",
            "inputs": inputs,
            "result": _json_value(result),
            "detail": f"postcondition evaluation failed: {exc}",
        }
    return {
        "status": "valid_counterexample" if failed_ensures else "not_violating",
        "inputs": inputs,
        "precondition_holds": True,
        "result": _json_value(result),
        "failed_ensures": failed_ensures,
    }


def replay_inputs(source_path: Path, function_name: str, inputs: dict[str, Any]) -> dict[str, Any]:
    """Replay one candidate input against the CPython fixture and its contracts."""
    try:
        function, contracts, param_names = _load_fixture_function(source_path, function_name)
    except (CorpusError, ImportError, OSError) as exc:
        return {"status": "error", "inputs": inputs, "detail": str(exc)}
    if set(inputs) != set(param_names):
        return {
            "status": "error",
            "inputs": inputs,
            "detail": f"expected parameters {list(param_names)}, got {sorted(inputs)}",
        }
    return _replay_with_function(function, contracts, param_names, inputs)


def replay_case_witnesses(corpus: Corpus, case: CorpusCase) -> list[dict[str, Any]]:
    """Replay every manifest witness for a corpus case in CPython."""
    return [replay_inputs(corpus.source_path(case), case.function, witness) for witness in case.witnesses]


def format_witness(witness: dict[str, Any]) -> str:
    """Format a witness as deterministic key=value text."""
    return " ".join(f"{key}={witness[key]!r}" for key in sorted(witness))


class CLISession:
    """Invokes the pyprove CLI directly and records a deterministic transcript."""

    def __init__(self, env: dict[str, str]) -> None:
        """Store the environment and initialize an empty transcript."""
        self.env = env
        self.transcript: list[dict[str, Any]] = []

    def verify(self, root: Path, *, backend: str, meta: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        """Invoke the direct CLI verify command and record the exchange."""
        command = [
            sys.executable,
            "-m",
            "pyprove",
            "verify",
            str(root),
            "--backend",
            backend,
            "--fresh",
            "--all",
            "--format",
            "json",
        ]
        completed = subprocess.run(  # noqa: S603 - fixed local CLI invocation
            command,
            cwd=REPO_ROOT,
            env=self.env,
            text=True,
            capture_output=True,
            timeout=CLI_TIMEOUT_SECONDS,
            check=False,
        )
        payload = {
            "ok": completed.returncode == 0,
            "exit_code": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
        self.transcript.append(
            {
                "sequence": len(self.transcript) + 1,
                **meta,
                "command": command,
                "exit_code": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
        )
        report: dict[str, Any] = {}
        if completed.stdout.strip():
            try:
                parsed = json.loads(completed.stdout)
            except json.JSONDecodeError as exc:
                msg = f"CLI verify stdout is not JSON: {exc}"
                raise CorpusError(msg) from exc
            if not isinstance(parsed, dict):
                msg = "CLI verify stdout JSON is not an object"
                raise CorpusError(msg)
            report = parsed
        return payload, report


def _toml_value(value: object) -> str:
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{json.dumps(str(key))} = {_toml_value(item)}" for key, item in value.items()) + " }"
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value)
    return str(value)


def _find_executable(name: str) -> str | None:
    found = shutil.which(name)
    if found is not None:
        return found
    fallback = Path.home() / ".local" / "bin" / name
    if fallback.is_file() and os.access(fallback, os.X_OK):
        return str(fallback)
    return None


def _real_backend_setup(backend: str) -> dict[str, Any]:
    adapter = _find_executable(f"pyprove-adapter-{backend}")
    tool = _find_executable(REAL_TOOL_NAMES[backend])
    if adapter is None:
        msg = f"pyprove-adapter-{backend} entry point is missing; run uv sync"
        raise BackendUnavailableError(msg)
    if tool is None:
        msg = f"{REAL_TOOL_NAMES[backend]} is missing; run scripts/install-dev-backends.sh"
        raise BackendUnavailableError(msg)
    if backend == "crosshair":
        options: dict[str, Any] = {"crosshair_command": [tool, "check"]}
    elif backend == "esbmc":
        options = {"esbmc_command": [tool], "unwind": 2}
    elif backend == "touchstone":
        options = {"touchstone_command": [tool], "touchstone_timeout_ms": 30_000}
    else:
        options = {"nagini_command": [tool], "nagini_timeout_ms": 120_000}
    return {
        "adapter_command": [adapter],
        "options": options,
        "timeout_ms": REAL_TIMEOUTS_MS[backend],
        "tool_path": tool,
    }


def _stub_backend_setup(backend: str) -> dict[str, Any]:
    if not STUB_ADAPTER.is_file():
        msg = f"stub adapter is missing: {STUB_ADAPTER}"
        raise BackendUnavailableError(msg)
    return {
        "adapter_command": ["{python}", str(STUB_ADAPTER), "--backend", backend, "--strength", STUB_STRENGTHS[backend]],
        "options": {},
        "timeout_ms": 30_000,
        "tool_path": str(STUB_ADAPTER),
    }


def _stub_observation(case: CorpusCase, backend: str) -> tuple[str, str]:
    expected = case.expected.get(backend)
    if expected is not None:
        status = expected[0]
    elif case.kind == "negative":
        status = Status.FAILED.value
    elif case.kind == "out_of_subset":
        status = Status.UNSUPPORTED.value
    elif backend not in PROVED_CAPABLE_BACKENDS or backend in case.forbid_proved:
        status = Status.UNSUPPORTED.value if backend in case.forbid_proved else Status.UNKNOWN.value
    elif backend == "esbmc":
        status = Status.BOUNDED_PROVED.value
    else:
        status = Status.PROVED.value
    if status == Status.BOUNDED_PROVED.value and case.kind != "positive":
        status = Status.UNKNOWN.value
    if status == Status.PROVED.value and Status.PROVED.value not in allowed_statuses(case, backend):
        status = Status.UNSUPPORTED.value
    message = ""
    if status == Status.FAILED.value and case.witnesses:
        message = format_witness(case.witnesses[0])
    return status, message


def _write_project(
    root: Path,
    source: str,
    *,
    backend: str,
    setup: dict[str, Any],
    options: dict[str, Any],
) -> None:
    root.mkdir(parents=True)
    (root / "app.py").write_text(source, encoding="utf-8")
    lines = [
        "[tool.pyprove]",
        f"backend = {json.dumps(backend)}",
        'cache_dir = ".pyprove/cache"',
        "preflight = false",
        'paths = ["."]',
        "",
        f"[tool.pyprove.backends.{backend}]",
        f"command = {_toml_value(setup['adapter_command'])}",
        f"timeout_ms = {int(setup['timeout_ms'])}",
        f"options = {_toml_value(options)}",
        "",
    ]
    (root / "pyproject.toml").write_text("\n".join(lines), encoding="utf-8")


def _fixture_parameters(corpus: Corpus, case: CorpusCase) -> tuple[str, ...]:
    tree = ast.parse(corpus.source_path(case).read_text(encoding="utf-8"))
    node: ast.Module | ast.ClassDef | ast.FunctionDef = tree
    for part in case.function.split("."):
        matches: list[ast.FunctionDef | ast.ClassDef] = [
            child for child in node.body if isinstance(child, (ast.FunctionDef, ast.ClassDef)) and child.name == part
        ]
        if len(matches) != 1:
            msg = f"function {case.function!r} not found in {case.path}"
            raise CorpusError(msg)
        node = matches[0]
    if not isinstance(node, ast.FunctionDef):
        msg = f"function {case.function!r} not found in {case.path}"
        raise CorpusError(msg)
    return tuple(arg.arg for arg in node.args.args)


def _sanitize(value: Any, replacements: list[tuple[str, str]]) -> Any:
    if isinstance(value, str):
        text = value
        for old, new in replacements:
            if old:
                text = text.replace(old, new)
        return text
    if isinstance(value, list):
        return [_sanitize(item, replacements) for item in value]
    if isinstance(value, dict):
        return {str(key): _sanitize(item, replacements) for key, item in value.items()}
    return value


def _diagnostic_entries(raw_diagnostics: Any) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    if not isinstance(raw_diagnostics, list):
        return entries
    for item in raw_diagnostics:
        if not isinstance(item, dict):
            continue
        entries.append({"code": str(item.get("code", "")), "message": str(item.get("message", ""))})
    return entries


def _diagnostic_replays(
    diagnostics: list[dict[str, Any]],
    *,
    source_path: Path,
    function_name: str,
    param_names: tuple[str, ...],
) -> list[dict[str, Any]]:
    replays: list[dict[str, Any]] = []
    for diagnostic in diagnostics:
        inputs = parse_counterexample(diagnostic["message"], param_names)
        if inputs is None:
            continue
        replays.append(
            {
                "code": diagnostic["code"],
                "inputs": inputs,
                "replay": replay_inputs(source_path, function_name, inputs),
            }
        )
    return replays


def _run_case(  # noqa: PLR0913 - explicit per-case scenario configuration
    corpus: Corpus,
    case: CorpusCase,
    backend: str,
    setup: dict[str, Any],
    *,
    run_index: int,
    base: Path,
    session: CLISession,
    mode: str,
) -> tuple[dict[str, Any], float]:
    source = corpus.source_path(case).read_text(encoding="utf-8")
    root = base / f"run{run_index}-{backend}-{case.id}"
    if mode == "stub":
        status, message = _stub_observation(case, backend)
        options = {**setup["options"], "corpus_status": status, "corpus_message": message}
    else:
        options = setup["options"]
    _write_project(root, source, backend=backend, setup=setup, options=options)
    started = time.perf_counter()
    payload, report = session.verify(
        root,
        backend=backend,
        meta={"phase": "verify", "run": run_index, "backend": backend, "case_id": case.id},
    )
    elapsed = time.perf_counter() - started
    exit_code = payload.get("exit_code")
    if not isinstance(report.get("obligations"), list):
        stderr = str(payload.get("stderr", "")).strip()
        msg = f"CLI verify produced no report for {backend}/{case.id} (exit {exit_code}): {stderr[:500]}"
        raise CorpusError(msg)
    expected_item = f"app.{case.function}"
    rows = [row for row in report["obligations"] if isinstance(row, dict) and row.get("item_path") == expected_item]
    if len(rows) != 1:
        observed_items = [row.get("item_path") for row in report["obligations"] if isinstance(row, dict)]
        msg = f"expected one obligation for {expected_item} in {backend}/{case.id}, observed {observed_items}"
        raise CorpusError(msg)
    row = rows[0]
    status = str(row.get("status", "error"))
    param_names = _fixture_parameters(corpus, case)
    diagnostics = _diagnostic_entries(row.get("diagnostics", []))
    diagnostic_replays = _diagnostic_replays(
        diagnostics,
        source_path=corpus.source_path(case),
        function_name=case.function,
        param_names=param_names,
    )
    replacements = [(str(base), "<tmp>"), (str(root), "<project>")]
    observation = {
        "backend": backend,
        "case_id": case.id,
        "run": run_index,
        "exit_code": exit_code,
        "status": status,
        "classification": classify(case, backend, status),
        "proved_forbidden": proved_forbidden(case, backend, status),
        "diagnostics": _sanitize(diagnostics, replacements),
        "diagnostic_replays": _sanitize(diagnostic_replays, replacements),
        "bounds": _sanitize(row.get("bounds"), replacements),
        "assumptions": _sanitize(row.get("assumptions", []), replacements),
        "trusted_items": _sanitize(row.get("trusted_items", []), replacements),
        "provenance": row.get("provenance"),
    }
    return observation, elapsed


def _run_once(  # noqa: PLR0913 - explicit per-run scenario configuration
    corpus: Corpus,
    backends: tuple[str, ...],
    setups: dict[str, dict[str, Any]],
    *,
    run_index: int,
    base: Path,
    session: CLISession,
    mode: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], float]:
    observations: list[dict[str, Any]] = []
    timings: list[dict[str, Any]] = []
    started = time.perf_counter()
    for backend in backends:
        for case in corpus.cases:
            observation, elapsed = _run_case(
                corpus,
                case,
                backend,
                setups[backend],
                run_index=run_index,
                base=base,
                session=session,
                mode=mode,
            )
            observations.append(observation)
            timings.append(
                {
                    "run": run_index,
                    "backend": backend,
                    "case_id": case.id,
                    "seconds": round(elapsed, 6),
                    "diagnostics": observation["diagnostics"],
                }
            )
    return observations, timings, time.perf_counter() - started


def _esbmc_version(tool_path: str) -> str:
    completed = subprocess.run(  # noqa: S603 - fixed local tool version probe
        [tool_path, "--version"], text=True, capture_output=True, timeout=20, check=False
    )
    match = re.search(r"ESBMC version\s+(\S+)", completed.stdout + completed.stderr)
    if match is not None:
        return str(match.group(1))
    return "unknown"


def _nagini_version(tool_path: str) -> str:
    try:
        first_line = Path(tool_path).read_text(encoding="utf-8").splitlines()[0]
    except (OSError, IndexError):
        return "unknown"
    if first_line.startswith("#!"):
        interpreter = first_line[2:].strip().split()[0]
        completed = subprocess.run(  # noqa: S603 - read package metadata of the isolated tool env
            [interpreter, "-c", "import importlib.metadata as m; print(m.version('nagini'))"],
            text=True,
            capture_output=True,
            timeout=20,
            check=False,
        )
        if completed.returncode == 0 and completed.stdout.strip():
            return completed.stdout.strip()
    return "unknown"


def _tool_version(backend: str, tool_path: str) -> str:
    if backend == "crosshair":
        return importlib.metadata.version("crosshair-tool")
    if backend == "touchstone":
        return importlib.metadata.version("touchstone-prover")
    if backend == "esbmc":
        return _esbmc_version(tool_path)
    if backend == "nagini":
        return _nagini_version(tool_path)
    return "unknown"


def _run_payload(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": item["status"],
        "classification": item["classification"],
        "proved_forbidden": item["proved_forbidden"],
        "diagnostic_codes": [entry["code"] for entry in item["diagnostics"]],
        "diagnostic_replays": item["diagnostic_replays"],
        "bounds": item["bounds"],
        "assumptions": item["assumptions"],
        "trusted_items": item["trusted_items"],
        "provenance": item["provenance"],
    }


def _diagnostic_replay_failures(case_runs: list[dict[str, Any]]) -> int:
    failures = 0
    for item in case_runs:
        for replay_entry in item["diagnostic_replays"]:
            replay = replay_entry.get("replay", {})
            if not isinstance(replay, dict) or replay.get("status") != "valid_counterexample":
                failures += 1
    return failures


def _witness_totals(corpus: Corpus) -> tuple[int, int]:
    checks = 0
    invalid = 0
    for case in corpus.cases:
        for replay in replay_case_witnesses(corpus, case):
            checks += 1
            if replay.get("status") != "valid_counterexample":
                invalid += 1
    return checks, invalid


def _build_matrix(
    corpus: Corpus,
    backends: tuple[str, ...],
    observations: list[dict[str, Any]],
    *,
    runs: int,
    mode: str,
) -> dict[str, Any]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for observation in observations:
        key = (str(observation["backend"]), str(observation["case_id"]))
        grouped.setdefault(key, []).append(observation)
    results: list[dict[str, Any]] = []
    mismatches = 0
    forbidden_count = 0
    diagnostic_replay_failures = 0
    unstable_statuses = 0
    unstable_observations = 0
    for backend in backends:
        for case in corpus.cases:
            case_runs = sorted(grouped[(backend, case.id)], key=lambda item: int(item["run"]))
            statuses = [str(item["status"]) for item in case_runs]
            classifications = [str(item["classification"]) for item in case_runs]
            signatures = [json.dumps(_run_payload(item), sort_keys=True) for item in case_runs]
            status_stable = len(set(statuses)) == 1
            stable = len(set(signatures)) == 1
            if not status_stable:
                unstable_statuses += 1
            if not stable:
                unstable_observations += 1
            mismatches += sum(1 for value in classifications if value != "ok")
            forbidden_count += sum(1 for item in case_runs if bool(item["proved_forbidden"]))
            diagnostic_replay_failures += _diagnostic_replay_failures(case_runs)
            witness_replays = replay_case_witnesses(corpus, case)
            results.append(
                {
                    "backend": backend,
                    "case_id": case.id,
                    "family": case.family,
                    "function": case.function,
                    "kind": case.kind,
                    "status": statuses[0],
                    "statuses": statuses,
                    "classification": classifications[0]
                    if all(value == "ok" for value in classifications)
                    else "mismatch",
                    "classifications": classifications,
                    "expected": list(case.expected.get(backend, ())),
                    "allowed": sorted(allowed_statuses(case, backend)),
                    "proved_forbidden": any(bool(item["proved_forbidden"]) for item in case_runs),
                    "stable_across_runs": stable,
                    "witness_replays": witness_replays,
                    "runs": [{"run": item["run"], **_run_payload(item)} for item in case_runs],
                }
            )
    witness_checks, invalid_witness_replays = _witness_totals(corpus)
    summary = {
        "cases": len(corpus.cases),
        "backends": len(backends),
        "runs": runs,
        "observations": len(observations),
        "classifications_mismatch": mismatches,
        "forbidden_proved": forbidden_count,
        "witnesses_checked": witness_checks,
        "invalid_witness_replays": invalid_witness_replays,
        "invalid_diagnostic_replays": diagnostic_replay_failures,
        "unstable_statuses": unstable_statuses,
        "unstable_observations": unstable_observations,
        "matrix_stable": unstable_statuses == 0 and unstable_observations == 0,
        "passed": (
            mismatches == 0
            and forbidden_count == 0
            and invalid_witness_replays == 0
            and diagnostic_replay_failures == 0
            and unstable_statuses == 0
            and unstable_observations == 0
        ),
    }
    return {
        "schema": MATRIX_SCHEMA,
        "mode": mode,
        "corpus": {
            "schema": CORPUS_SCHEMA,
            "case_count": len(corpus.cases),
            "case_ids": [case.id for case in corpus.cases],
        },
        "environment": {
            "python": platform.python_version(),
            "pythonhashseed": "0",
            "tz": "UTC",
            "lc_all": "C.UTF-8",
        },
        "backends": list(backends),
        "results": results,
        "summary": summary,
    }


def _build_timings(  # noqa: PLR0913 - timing report fields are explicit keyword inputs
    *,
    mode: str,
    backends: tuple[str, ...],
    setups: dict[str, dict[str, Any]],
    runs: int,
    run_elapsed: list[float],
    timing_rows: list[dict[str, Any]],
    total_elapsed: float,
    max_wall_seconds: float,
) -> dict[str, Any]:
    home = str(Path.home())
    replacements = [(str(REPO_ROOT), "<repo>"), (home, "~")]
    versions: dict[str, str] = {}
    configuration: dict[str, Any] = {}
    for backend in backends:
        setup = setups[backend]
        version = "stub-0.1.0" if mode == "stub" else _tool_version(backend, str(setup["tool_path"]))
        versions[backend] = version
        configuration[backend] = _sanitize(
            {
                "adapter_command": setup["adapter_command"],
                "options": setup["options"],
                "timeout_ms": setup["timeout_ms"],
            },
            replacements,
        )
    return {
        "schema": TIMINGS_SCHEMA,
        "mode": mode,
        "date": os.environ.get("PYPROVE_TODAY", "2026-12-31"),
        "environment": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "pythonhashseed": "0",
            "tz": "UTC",
            "lc_all": "C.UTF-8",
        },
        "versions": versions,
        "configuration": {
            "runs": runs,
            "backends": configuration,
            "max_wall_seconds_per_run": max_wall_seconds,
        },
        "run_elapsed_seconds": [round(value, 6) for value in run_elapsed],
        "total_elapsed_seconds": round(total_elapsed, 6),
        "within_wall_threshold": all(value <= max_wall_seconds for value in run_elapsed),
        "observations": timing_rows,
    }


def _render_report(matrix: dict[str, Any], timings: dict[str, Any] | None) -> str:
    summary = matrix["summary"]
    backends = matrix["backends"]
    by_key = {(item["backend"], item["case_id"]): item for item in matrix["results"]}
    lines = [
        "# Backend corpus report",
        "",
        f"- Mode: {matrix['mode']}",
        f"- Corpus: {matrix['corpus']['schema']} ({matrix['corpus']['case_count']} cases)",
        f"- Backends: {', '.join(backends)}",
        f"- Runs per case: {summary['runs']}",
        f"- Environment: PYTHONHASHSEED=0, TZ=UTC, LC_ALL=C.UTF-8, Python {matrix['environment']['python']}",
    ]
    if timings is not None:
        versions = ", ".join(f"{backend}={timings['versions'].get(backend, 'unknown')}" for backend in backends)
        lines.append(f"- Tool versions: {versions}")
    lines += [
        "",
        "## Status matrix",
        "",
        "| Case | Kind | " + " | ".join(backends) + " |",
        "| --- | --- | " + " | ".join("---" for _ in backends) + " |",
    ]
    for case_id in matrix["corpus"]["case_ids"]:
        case_kind = next(
            (item["kind"] for item in matrix["results"] if item["case_id"] == case_id),
            "",
        )
        cells: list[str] = []
        for backend in backends:
            item = by_key[(backend, case_id)]
            cells.append(f"{item['status']} ({item['classification']})")
        lines.append(f"| {case_id} | {case_kind} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Invariants",
        "",
        f"- Observations: {summary['observations']} ({summary['cases']} cases x {summary['backends']} backends x {summary['runs']} runs)",
        f"- Status mismatches: {summary['classifications_mismatch']}",
        f"- Forbidden proved results: {summary['forbidden_proved']}",
        f"- Witnesses checked in CPython: {summary['witnesses_checked']}",
        f"- Invalid witness replays: {summary['invalid_witness_replays']}",
        f"- Invalid diagnostic counterexample replays: {summary['invalid_diagnostic_replays']}",
        f"- Unstable statuses across runs: {summary['unstable_statuses']}",
        f"- Unstable full observations across runs: {summary['unstable_observations']}",
        f"- Passed: {summary['passed']}",
    ]
    if timings is not None:
        run_times = ", ".join(f"{value:.2f}s" for value in timings["run_elapsed_seconds"])
        lines += [
            "",
            "## Observed timings",
            "",
            f"- Run wall time: {run_times}",
            f"- Total wall time: {timings['total_elapsed_seconds']:.2f}s",
            f"- Within per-run wall threshold: {timings['within_wall_threshold']}",
            "- Per-observation timings are host-dependent and stored in timings.json.",
        ]
    lines.append("")
    return "\n".join(lines)


def _transcript_text(entries: list[dict[str, Any]], base: Path) -> str:
    replacements = [(str(base), "<tmp>")]
    lines = [
        json.dumps(_sanitize(entry, replacements), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        for entry in entries
    ]
    return "\n".join(lines) + ("\n" if lines else "")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")


def run_corpus(  # noqa: PLR0913 - corpus run configuration is explicit keyword API
    *,
    corpus_root: Path,
    backends: tuple[str, ...],
    mode: str,
    runs: int,
    artifacts_dir: Path,
    output: Path | None,
    max_wall_seconds: float,
) -> int:
    """Run the corpus against selected backends and write artifacts."""
    corpus = load_corpus(corpus_root)
    ordered_backends = tuple(backend for backend in REAL_BACKENDS if backend in backends)
    if not ordered_backends:
        msg = "no backends selected"
        raise CorpusError(msg)
    setups: dict[str, dict[str, Any]] = {}
    for backend in ordered_backends:
        setups[backend] = _real_backend_setup(backend) if mode == "real" else _stub_backend_setup(backend)
    env = os.environ.copy()
    env.update(
        {
            "PYTHONHASHSEED": "0",
            "TZ": "UTC",
            "LC_ALL": "C.UTF-8",
            "PYPROVE_TODAY": os.environ.get("PYPROVE_TODAY", "2026-12-31"),
        }
    )
    all_observations: list[dict[str, Any]] = []
    timing_rows: list[dict[str, Any]] = []
    run_elapsed: list[float] = []
    transcript_entries: list[dict[str, Any]] = []
    total_elapsed = 0.0
    with tempfile.TemporaryDirectory(prefix="pyprove-corpus-") as raw:
        base = Path(raw)
        session = CLISession(env)
        started = time.perf_counter()
        for run_index in range(runs):
            observations, timings, elapsed = _run_once(
                corpus,
                ordered_backends,
                setups,
                run_index=run_index,
                base=base,
                session=session,
                mode=mode,
            )
            all_observations.extend(observations)
            timing_rows.extend(timings)
            run_elapsed.append(elapsed)
        total_elapsed = time.perf_counter() - started
        transcript_entries = list(session.transcript)
        matrix = _build_matrix(corpus, ordered_backends, all_observations, runs=runs, mode=mode)
        timings_payload = _build_timings(
            mode=mode,
            backends=ordered_backends,
            setups=setups,
            runs=runs,
            run_elapsed=run_elapsed,
            timing_rows=timing_rows,
            total_elapsed=total_elapsed,
            max_wall_seconds=max_wall_seconds,
        )
        transcript = _transcript_text(transcript_entries, base)
    passed = bool(matrix["summary"]["passed"])
    if mode == "real" and not bool(timings_payload["within_wall_threshold"]):
        passed = False
        print(
            f"corpus exceeded wall-time threshold ({max_wall_seconds:.0f}s per run): {run_elapsed}",
            file=sys.stderr,
        )
    if mode == "stub":
        if output is not None:
            _write_json(output, matrix)
        else:
            print(json.dumps(matrix, indent=2, sort_keys=True, ensure_ascii=True))
        if not passed:
            print(f"stub corpus check failed: {matrix['summary']}", file=sys.stderr)
        return 0 if passed else 1
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    _write_json(artifacts_dir / "matrix.json", matrix)
    _write_json(artifacts_dir / "timings.json", timings_payload)
    (artifacts_dir / "cli-transcript.jsonl").write_text(transcript, encoding="utf-8")
    (artifacts_dir / "report.md").write_text(_render_report(matrix, timings_payload), encoding="utf-8")
    if output is not None:
        _write_json(output, matrix)
    summary = matrix["summary"]
    print(
        f"corpus {mode}: {summary['cases']} cases x {summary['backends']} backends x {runs} runs; "
        f"mismatches={summary['classifications_mismatch']} forbidden_proved={summary['forbidden_proved']} "
        f"replay_failures={summary['invalid_witness_replays'] + summary['invalid_diagnostic_replays']} "
        f"stable={summary['matrix_stable']} elapsed={[round(value, 2) for value in run_elapsed]}"
    )
    if not passed:
        print(f"backend corpus failed; artifacts in {artifacts_dir}", file=sys.stderr)
    return 0 if passed else 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--real", action="store_true", help="run the four real backends instead of the stub adapter")
    parser.add_argument("--stub", action="store_true", help="run the hermetic stub adapter (default)")
    parser.add_argument("--backend", action="append", choices=REAL_BACKENDS, dest="backends")
    parser.add_argument("--runs", type=int, default=None, help="repetitions per case (default: 2 real, 1 stub)")
    parser.add_argument("--artifacts-dir", type=Path, default=DEFAULT_ARTIFACTS)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--max-wall-seconds", type=float, default=MAX_WALL_SECONDS)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse arguments and run the stub or real corpus."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.real and args.stub:
        parser.error("--real and --stub are mutually exclusive")
    mode = "real" if args.real else "stub"
    backends = tuple(args.backends) if args.backends else REAL_BACKENDS
    runs = args.runs if args.runs is not None else (2 if mode == "real" else 1)
    if runs < 1:
        parser.error("--runs must be positive")
    if args.max_wall_seconds <= 0:
        parser.error("--max-wall-seconds must be positive")
    try:
        return run_corpus(
            corpus_root=args.corpus,
            backends=backends,
            mode=mode,
            runs=runs,
            artifacts_dir=args.artifacts_dir,
            output=args.output,
            max_wall_seconds=args.max_wall_seconds,
        )
    except BackendUnavailableError as exc:
        print(f"backend unavailable: {exc}", file=sys.stderr)
        return 2
    except CorpusError as exc:
        print(f"corpus error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
