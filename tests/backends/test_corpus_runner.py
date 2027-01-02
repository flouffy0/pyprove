"""Tests for the deterministic backend corpus runner and stub matrix."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS_ROOT = REPO_ROOT / "tests" / "fixtures" / "backends" / "corpus"


def _load_runner() -> ModuleType:
    path = REPO_ROOT / "scripts" / "run_backend_corpus.py"
    spec = importlib.util.spec_from_file_location("pyprove_corpus_runner", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


runner = _load_runner()


def _manifest_raw() -> dict[str, Any]:
    return json.loads((CORPUS_ROOT / "corpus.json").read_text(encoding="utf-8"))


def _observation(case: Any, backend: str, status: str, run: int = 0) -> dict[str, Any]:  # noqa: ANN401 - dynamically loaded CorpusCase
    return {
        "backend": backend,
        "case_id": case.id,
        "run": run,
        "exit_code": 1,
        "status": status,
        "classification": runner.classify(case, backend, status),
        "proved_forbidden": runner.proved_forbidden(case, backend, status),
        "diagnostics": [],
        "diagnostic_replays": [],
        "bounds": None,
        "assumptions": [],
        "trusted_items": [],
        "provenance": "fresh",
    }


def test_allowed_statuses_never_include_proved_for_negative_or_out_of_subset() -> None:
    corpus = runner.load_corpus(CORPUS_ROOT)
    for case in corpus.cases:
        for backend in runner.REAL_BACKENDS:
            allowed = runner.allowed_statuses(case, backend)
            if case.kind in {"negative", "out_of_subset"}:
                assert "proved" not in allowed, (case.id, backend)
                assert "bounded_proved" not in allowed, (case.id, backend)
            if backend in {"crosshair", "esbmc"}:
                assert "proved" not in allowed, (case.id, backend)
            if backend in case.forbid_proved:
                assert "proved" not in allowed, (case.id, backend)


def test_manifest_validation_rejects_proved_expectation_for_negative_case() -> None:
    raw = _manifest_raw()
    negative = next(case for case in raw["cases"] if case["kind"] == "negative")
    negative["expected"]["touchstone"] = ["proved"]
    with pytest.raises(runner.CorpusError):
        runner._validate_manifest(CORPUS_ROOT, raw)


def test_manifest_validation_rejects_unsafe_paths_and_unknown_statuses() -> None:
    unsafe = _manifest_raw()
    unsafe["cases"][0]["path"] = "../outside.py"
    with pytest.raises(runner.CorpusError):
        runner._validate_manifest(CORPUS_ROOT, unsafe)
    bad_status = _manifest_raw()
    bad_status["cases"][0]["expected"]["crosshair"] = ["verified"]
    with pytest.raises(runner.CorpusError):
        runner._validate_manifest(CORPUS_ROOT, bad_status)


def test_classify_accepts_unknown_and_rejects_forbidden_proved() -> None:
    corpus = runner.load_corpus(CORPUS_ROOT)
    division = next(case for case in corpus.cases if case.id == "positive_division")
    assert runner.classify(division, "touchstone", "proved") == "ok"
    assert runner.classify(division, "nagini", "proved") == "ok"
    assert runner.classify(division, "touchstone", "unsupported") == "mismatch"
    assert runner.classify(division, "crosshair", "proved") == "mismatch"
    assert runner.classify(division, "esbmc", "proved") == "mismatch"
    string_case = next(case for case in corpus.cases if case.id == "positive_string")
    assert runner.classify(string_case, "touchstone", "proved") == "mismatch"
    assert runner.classify(string_case, "nagini", "proved") == "mismatch"
    negative_divisor = next(case for case in corpus.cases if case.id == "positive_negative_divisor")
    assert runner.classify(negative_divisor, "touchstone", "proved") == "ok"
    assert runner.classify(negative_divisor, "nagini", "proved") == "ok"
    assert runner.classify(negative_divisor, "nagini", "unsupported") == "mismatch"
    negative_modulo = next(case for case in corpus.cases if case.id == "positive_modulo_negative_divisor")
    assert runner.classify(negative_modulo, "touchstone", "proved") == "ok"
    assert runner.classify(negative_modulo, "nagini", "proved") == "ok"
    min_max_arity3 = next(case for case in corpus.cases if case.id == "positive_min_max_arity3")
    assert runner.classify(min_max_arity3, "touchstone", "proved") == "ok"
    assert runner.classify(min_max_arity3, "nagini", "proved") == "ok"
    variable_floor = next(case for case in corpus.cases if case.id == "positive_variable_divisor_floor")
    assert runner.classify(variable_floor, "touchstone", "proved") == "ok"
    assert runner.classify(variable_floor, "nagini", "proved") == "ok"
    variable_floor_negative = next(case for case in corpus.cases if case.id == "negative_variable_divisor_floor")
    assert runner.classify(variable_floor_negative, "nagini", "failed") == "ok"
    assert runner.classify(variable_floor_negative, "nagini", "proved") == "mismatch"
    variable_modulo = next(case for case in corpus.cases if case.id == "positive_variable_divisor_modulo")
    assert runner.classify(variable_modulo, "touchstone", "proved") == "ok"
    assert runner.classify(variable_modulo, "nagini", "proved") == "ok"
    baseline = next(case for case in corpus.cases if case.id == "positive_double")
    assert runner.classify(baseline, "crosshair", "no_counterexample") == "ok"
    assert runner.classify(baseline, "crosshair", "unknown") == "mismatch"
    assert runner.classify(baseline, "crosshair", "proved") == "mismatch"
    assert runner.classify(baseline, "esbmc", "bounded_proved") == "ok"
    assert runner.classify(baseline, "touchstone", "proved") == "ok"


def test_classify_generic_unknown_is_allowed_for_every_case_kind() -> None:
    corpus = runner.load_corpus(CORPUS_ROOT)
    positive = runner.CorpusCase(
        id="p",
        family="f",
        function="double",
        kind="positive",
        path="positive_double/app.py",
        witnesses=(),
        forbid_proved=frozenset(),
        expected={},
    )
    negative = runner.CorpusCase(
        id="n",
        family="f",
        function="bad",
        kind="negative",
        path="negative_bad/app.py",
        witnesses=({"x": 0},),
        forbid_proved=frozenset(),
        expected={},
    )
    out_of_subset = runner.CorpusCase(
        id="o",
        family="f",
        function="count_up",
        kind="out_of_subset",
        path="out_of_subset_loop/app.py",
        witnesses=(),
        forbid_proved=frozenset(),
        expected={},
    )
    assert runner.classify(positive, "nagini", "unknown") == "ok"
    assert runner.classify(positive, "nagini", "failed") == "mismatch"
    assert runner.classify(negative, "nagini", "unknown") == "ok"
    assert runner.classify(negative, "nagini", "proved") == "mismatch"
    assert runner.classify(out_of_subset, "touchstone", "unknown") == "ok"
    assert runner.classify(out_of_subset, "touchstone", "proved") == "mismatch"
    assert runner.classify(out_of_subset, "touchstone", "unsupported") == "ok"
    assert corpus.cases


@pytest.mark.parametrize(
    ("message", "params", "expected"),
    [
        ("mock counterexample x=0", ["x"], {"x": 0}),
        ('{"x": 1}', ["x"], {"x": 1}),
        ("when calling bad(0)", ["x"], {"x": 0}),
        ("when calling under(x=1)", ["x"], {"x": 1}),
        ("x=1, y='a'", ["x", "y"], {"x": 1, "y": "a"}),
        ("x=true y=false", ["x", "y"], {"x": True, "y": False}),
        ("counterexample x=0.5", ["x"], {"x": 0.5}),
        ("only x=0 here", ["x", "y"], None),
        ("no assignment", ["x"], None),
        ('{"x": 1, "z": 2}', ["x"], None),
        ("x=not_a_literal", ["x"], None),
    ],
)
def test_parse_counterexample(message: str, params: list[str], expected: dict[str, Any] | None) -> None:
    assert runner.parse_counterexample(message, params) == expected


def test_cpython_replay_confirms_negative_witnesses() -> None:
    corpus = runner.load_corpus(CORPUS_ROOT)
    for case in corpus.cases:
        if case.kind != "negative":
            continue
        replays = runner.replay_case_witnesses(corpus, case)
        assert replays
        for replay in replays:
            assert replay["status"] == "valid_counterexample", (case.id, replay)
            assert replay["failed_ensures"]
    bad = next(case for case in corpus.cases if case.id == "negative_bad")
    under = next(case for case in corpus.cases if case.id == "negative_under")
    assert runner.replay_inputs(corpus.source_path(bad), "bad", {"x": -1})["status"] == "invalid_precondition"
    assert runner.replay_inputs(corpus.source_path(under), "under", {"x": 0})["status"] == "not_violating"
    positive = next(case for case in corpus.cases if case.id == "positive_double")
    assert runner.replay_inputs(corpus.source_path(positive), "double", {"x": 2})["status"] == "not_violating"


def test_build_matrix_flags_forbidden_proved_and_unstable_runs() -> None:
    corpus = runner.load_corpus(CORPUS_ROOT)
    cases = corpus.cases
    observations: list[dict[str, Any]] = []
    for case in cases:
        status = "unknown" if case.kind == "positive" else "failed"
        if "crosshair" in case.expected:
            status = case.expected["crosshair"][0]
        elif case.kind == "out_of_subset":
            status = "unsupported"
        observations.append(_observation(case, "crosshair", status))
    matrix = runner._build_matrix(corpus, ("crosshair",), observations, runs=1, mode="stub")
    assert matrix["summary"]["passed"] is True

    negative_index = next(index for index, case in enumerate(cases) if case.kind == "negative")
    tampered = copy.deepcopy(observations)
    tampered[negative_index] = _observation(cases[negative_index], "crosshair", "proved")
    bad_matrix = runner._build_matrix(corpus, ("crosshair",), tampered, runs=1, mode="stub")
    assert bad_matrix["summary"]["forbidden_proved"] == 1
    assert bad_matrix["summary"]["classifications_mismatch"] == 1
    assert bad_matrix["summary"]["passed"] is False

    two_runs = copy.deepcopy(observations) + copy.deepcopy(observations)
    two_runs[len(cases) + negative_index]["status"] = "unknown"
    two_runs[len(cases) + negative_index]["classification"] = "ok"
    unstable = runner._build_matrix(corpus, ("crosshair",), two_runs, runs=2, mode="stub")
    assert unstable["summary"]["matrix_stable"] is False
    assert unstable["summary"]["unstable_statuses"] == 1
    assert unstable["summary"]["passed"] is False


def test_expanded_corpus_declares_guarded_proved_boundaries() -> None:
    corpus = runner.load_corpus(CORPUS_ROOT)
    by_id = {case.id: case for case in corpus.cases}
    assert len(by_id) == 45
    assert {
        "v2_typed_result",
        "v2_forall_implies",
        "v2_loop_invariant",
        "v2_class_method",
        "v2_struct_return",
        "v2_while_variant",
        "v2_recursive_variant",
        "v2_negative_bad",
        "positive_floor_negative_dividend",
        "positive_modulo_negative_dividend",
        "positive_negative_divisor",
        "positive_modulo_negative_divisor",
        "positive_min_max_arity3",
        "positive_variable_divisor_floor",
        "positive_variable_divisor_modulo",
        "negative_old",
        "negative_float",
        "negative_negative_divisor",
        "negative_modulo_negative_divisor",
        "negative_min_max_arity3",
        "negative_variable_divisor_floor",
        "negative_variable_divisor_modulo",
    } <= set(by_id)
    expected = {
        "positive_old": {"touchstone": "proved", "nagini": "proved"},
        "positive_division": {"touchstone": "proved", "nagini": "proved"},
        "positive_modulo": {"touchstone": "proved", "nagini": "proved"},
        "positive_float": {"touchstone": "proved", "nagini": "unsupported"},
        "positive_min_max": {"touchstone": "proved", "nagini": "proved"},
        "positive_string": {"touchstone": "unsupported", "nagini": "unsupported"},
        "positive_floor_negative_dividend": {"touchstone": "proved", "nagini": "proved"},
        "positive_modulo_negative_dividend": {"touchstone": "proved", "nagini": "proved"},
        "positive_negative_divisor": {"touchstone": "proved", "nagini": "proved"},
        "positive_modulo_negative_divisor": {"touchstone": "proved", "nagini": "proved"},
        "positive_min_max_arity3": {"touchstone": "proved", "nagini": "proved"},
        "positive_variable_divisor_floor": {"touchstone": "proved", "nagini": "proved"},
        "positive_variable_divisor_modulo": {"touchstone": "proved", "nagini": "proved"},
    }
    for case_id, backend_status in expected.items():
        case = by_id[case_id]
        for backend, status in backend_status.items():
            assert status in case.expected[backend], (case_id, backend, case.expected[backend])
    assert "nagini" not in by_id["positive_negative_divisor"].forbid_proved
    assert by_id["positive_negative_divisor"].expected["nagini"] == ("proved",)
    assert "nagini" in by_id["positive_string"].forbid_proved
    assert "touchstone" in by_id["positive_string"].forbid_proved
    for case_id in (
        "negative_negative_divisor",
        "negative_modulo_negative_divisor",
        "negative_min_max_arity3",
        "negative_variable_divisor_floor",
        "negative_variable_divisor_modulo",
    ):
        assert by_id[case_id].kind == "negative"
        assert by_id[case_id].witnesses


def test_expanded_positive_cases_replay_python_semantics() -> None:
    corpus = runner.load_corpus(CORPUS_ROOT)
    by_id = {case.id: case for case in corpus.cases}
    checks = [
        ("positive_floor_negative_dividend", "half_negative", {"x": -7}),
        ("positive_modulo_negative_dividend", "mod_negative", {"x": -7}),
        ("positive_negative_divisor", "half_negative_divisor", {"x": 7}),
        ("positive_modulo_negative_divisor", "mod_negative_divisor", {"x": 7}),
        ("positive_min_max_arity3", "clamp_three", {"x": 2, "y": 0}),
        ("positive_variable_divisor_floor", "floor_variable", {"x": -7, "y": 2}),
        ("positive_variable_divisor_modulo", "mod_variable", {"x": -7, "y": 2}),
    ]
    for case_id, function, inputs in checks:
        replay = runner.replay_inputs(corpus.source_path(by_id[case_id]), function, inputs)
        assert replay["status"] == "not_violating", (case_id, replay)


def test_stub_corpus_run_is_hermetic_and_deterministic(tmp_path: Path) -> None:
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    arguments = ["--stub", "--runs", "1", "--backend", "crosshair", "--backend", "nagini"]
    code = runner.main([*arguments, "--output", str(first)])
    assert code == 0
    code = runner.main([*arguments, "--output", str(second)])
    assert code == 0
    assert first.read_bytes() == second.read_bytes()
    matrix = json.loads(first.read_text(encoding="utf-8"))
    assert matrix["schema"] == "pyprove.backend-corpus.matrix.v1"
    assert matrix["backends"] == ["crosshair", "nagini"]
    assert matrix["summary"]["cases"] == len(runner.load_corpus(CORPUS_ROOT).cases)
    assert matrix["summary"]["observations"] == matrix["summary"]["cases"] * 2
    assert matrix["summary"]["passed"] is True
    assert matrix["summary"]["forbidden_proved"] == 0
    assert matrix["summary"]["invalid_witness_replays"] == 0
    for result in matrix["results"]:
        assert result["classification"] == "ok"
        if result["kind"] in {"negative", "out_of_subset"}:
            assert result["status"] != "proved"


def test_matrix_stability_ignores_host_dependent_diagnostic_timing_text() -> None:
    corpus = runner.load_corpus(CORPUS_ROOT)
    first: list[dict[str, Any]] = []
    second: list[dict[str, Any]] = []
    for case in corpus.cases:
        status = "unknown" if case.kind == "positive" else "failed"
        if "crosshair" in case.expected:
            status = case.expected["crosshair"][0]
        elif case.kind == "out_of_subset":
            status = "unsupported"
        run_zero = _observation(case, "crosshair", status, run=0)
        run_one = _observation(case, "crosshair", status, run=1)
        run_zero["diagnostics"] = [{"code": "STABLE-CODE", "message": "Verification took 1.00 seconds."}]
        run_one["diagnostics"] = [{"code": "STABLE-CODE", "message": "Verification took 9.99 seconds."}]
        first.append(run_zero)
        second.append(run_one)
    matrix = runner._build_matrix(corpus, ("crosshair",), first + second, runs=2, mode="real")
    assert matrix["summary"]["unstable_statuses"] == 0
    assert matrix["summary"]["unstable_observations"] == 0
    assert matrix["summary"]["matrix_stable"] is True
    assert matrix["results"][0]["runs"][0]["diagnostic_codes"] == ["STABLE-CODE"]
    assert "diagnostics" not in matrix["results"][0]["runs"][0]


def test_typed_kernel_clamp_bounds_cases_are_classified() -> None:
    corpus = runner.load_corpus(CORPUS_ROOT)
    ids = {case.id for case in corpus.cases}
    assert {"typed_kernel_clamp_bounds", "typed_kernel_clamp_bounds_negative"} <= ids
    neg = next(case for case in corpus.cases if case.id == "typed_kernel_clamp_bounds_negative")
    for backend in runner.REAL_BACKENDS:
        assert "proved" not in runner.allowed_statuses(neg, backend)


def test_typed_kernel_accumulate_loop_cases_exist() -> None:
    corpus = runner.load_corpus(CORPUS_ROOT)
    cases = {case.id: case for case in corpus.cases}
    assert "typed_kernel_accumulate_loop" in cases and "typed_kernel_accumulate_loop_negative" in cases  # noqa: PT018
    assert cases["typed_kernel_accumulate_loop"].family == "typed_kernel"
    assert "proved" in cases["typed_kernel_accumulate_loop"].expected.get("nagini", ())


def test_typed_kernel_family_has_non_scalar_measured_cases() -> None:
    corpus = runner.load_corpus(CORPUS_ROOT)
    typed = [case for case in corpus.cases if case.family == "typed_kernel"]
    assert len(typed) >= 6
    assert sum(case.kind == "positive" for case in typed) >= 3
    assert sum(case.kind == "negative" for case in typed) >= 2
    assert any("list" in case.id or "string" in case.id for case in typed)
    for case in typed:
        if case.kind == "negative":
            for backend in runner.REAL_BACKENDS:
                assert "proved" not in runner.allowed_statuses(case, backend)


def test_classify_accepts_no_counterexample_for_positive_only() -> None:
    corpus = runner.load_corpus(CORPUS_ROOT)
    positive = next(case for case in corpus.cases if case.kind == "positive" and "crosshair" not in case.expected)
    assert runner.classify(positive, "crosshair", "no_counterexample") == "ok"
    negative = next(case for case in corpus.cases if case.kind == "negative" and "crosshair" in case.expected)
    assert runner.classify(negative, "crosshair", "no_counterexample") == "mismatch"


def test_classify_accepts_no_counterexample_for_unscripted_negative() -> None:
    corpus = runner.load_corpus(CORPUS_ROOT)
    case = next(case for case in corpus.cases if case.id == "typed_kernel_string_len_negative")
    assert runner.classify(case, "crosshair", "no_counterexample") == "ok"
    assert runner.classify(case, "crosshair", "proved") == "mismatch"
