"""Real backend scripts match no_counterexample and warning policy."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location("real_backend_script", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_real_backend_script_and_gate_match_new_status() -> None:
    module = _load(REPO_ROOT / "scripts" / "run_real_backends.py")
    assert module.EXPECTED["crosshair"]["app.double:contract"] == "no_counterexample"
    gate = (REPO_ROOT / "scripts" / "check-gates.sh").read_text(encoding="utf-8")
    assert "PYTHONWARNINGS=default uv run --frozen python scripts/run_real_backends.py" in gate
    assert "PYTHONWARNINGS=default uv run --frozen python scripts/run_backend_corpus.py --real" in gate


def test_gate_real_corpus_wall_budget() -> None:
    gate = (REPO_ROOT / "scripts" / "check-gates.sh").read_text(encoding="utf-8")
    assert "scripts/run_backend_corpus.py --real --max-wall-seconds 1800" in gate
