# Public benchmark report

This report is a reproducible summary of measured artifacts stored in this
repository. It combines cold/warm typed-kernel timings with the real-backend
corpus status matrix. Every number in the tables is taken directly from the
listed artifacts or their recorded companion metadata; no value is estimated
or copied from memory.

## Evidence sources

| Source | Schema or role | Scope |
| --- | --- | --- |
| `artifacts/benchmarks/typed-kernels-timings.json` | `pyprove.typed-kernels-timings.v1` | 8 kernel/backend entries with cold and warm observations |
| `artifacts/backend-corpus/matrix.json` | `pyprove.backend-corpus.matrix.v1` | 45 cases x 4 backends x 2 runs = 360 observations |
| `docs/benchmarks/typed-kernels.md` | narrative companion | Human-readable timing summary |

Companion metadata for the corpus matrix, which does not embed its own host,
date or backend tool versions, is recorded in
`artifacts/backend-corpus/timings.json` and
`artifacts/backend-corpus/report.md`.

## Recorded environment

### Typed-kernel timing artifact

- Date: `2027-01-02`.
- Host: `archlinux-fluffy-fix`, `Linux-7.3.11-arch1-2-x86_64-with-glibc2.44`, `x86_64`.
- Versions: pyprove `0.2.1`, Python `3.13.13`, touchstone-prover `1.62.0`, nagini `1.3.1`.
- Fixed environment: `COLUMNS=80`, `LC_ALL=C.UTF-8`, `NO_COLOR=1`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONHASHSEED=0`, `TZ=UTC`.
- Timing method: `time.perf_counter()` around each pyprove CLI subprocess (external wall-clock seconds); `host_dependent: true`.

### Backend corpus matrix artifact

- Mode: `real`.
- Corpus: schema `pyprove.backend-corpus.v1`, 45 cases; backends `crosshair`, `esbmc`, `touchstone`, `nagini`; 2 runs per case.
- Environment recorded in `matrix.json`: Python `3.13.13`, `LC_ALL=C.UTF-8`, `PYTHONHASHSEED=0`, `TZ=UTC`.
- Companion timing metadata: host `Linux-7.3.11-arch1-2-x86_64-with-glibc2.44`, `x86_64`; versions crosshair `0.0.119`, esbmc `9.0.2`, nagini `1.3.1`, touchstone `1.62.0`; date `2026-12-31` in the timing artifact (the companion research note is dated `2027-01-02`; `matrix.json` itself has no date field); 2 runs; wall threshold `1800.0` s per run; `within_wall_threshold: true`.
- Host-dependent companion run wall times: `923.248321` s and `870.057572` s; total `1793.305937` s.

## Commands

Timing benchmark command recorded in `typed-kernels-timings.json`:

```sh
scripts/install-dev-backends.sh --check && uv run python scripts/run_perf_benchmark.py --output artifacts/benchmarks/typed-kernels-timings.json
```

Per-run timing commands recorded in `typed-kernels-timings.json`:

```sh
<python> -m pyprove verify <project> --backend <backend> --fresh --all --format json
<python> -m pyprove verify <project> --backend <backend> --all --format json
```

Backend corpus matrix reproduction command recorded in the companion
`docs/research/backend-corpus-matrix-v2.md`:

```sh
uv run python scripts/run_backend_corpus.py --real
```

## Cold/warm typed-kernel results

Wall-clock values below are host-dependent and non-deterministic. They are
single-run observations from the recorded host; do not use them as
cross-machine thresholds or performance guarantees.

| Kernel | Backend | Obligation | Status | Cold wall (s) | Warm wall (s) | Cold hits/fresh/spawns | Warm hits/fresh/spawns |
| --- | --- | --- | --- | ---: | ---: | --- | --- |
| corpus-positive-double | touchstone | app.double:contract | proved | 0.466 | 0.144 | 0/1/2 | 1/0/0 |
| corpus-positive-double | nagini | app.double:contract | proved | 16.227 | 0.111 | 0/1/2 | 1/0/0 |
| typed-kernel-clamp-bounds | touchstone | app.clamp_bounds:contract | proved | 0.460 | 0.115 | 0/1/2 | 1/0/0 |
| typed-kernel-clamp-bounds | nagini | app.clamp_bounds:contract | proved | 22.334 | 0.144 | 0/1/2 | 1/0/0 |
| typed-kernel-accumulate-loop | nagini | app.accumulate:contract | proved | 22.222 | 0.313 | 0/1/2 | 1/0/0 |
| typed-kernel-optional-default | nagini | app.unwrap_or_zero:contract | proved | 34.463 | 0.218 | 0/1/2 | 1/0/0 |
| example-incremental-sum-first | nagini | app.sum_first:contract | proved | 43.012 | 0.221 | 0/1/2 | 1/0/0 |
| example-incremental-increment | nagini | app.increment:contract | proved | 41.345 | 0.394 | 0/1/2 | 1/0/0 |

Every recorded cold run used `--fresh` (0 cache hits, 1 fresh obligation,
2 adapter spawns); every warm run used the cache (1 cache hit, 0 fresh
obligations, 0 adapter spawns).

## Backend corpus status and unsupported breakdown

Summary invariants from `matrix.json`:

- 180 backend-case results (45 cases x 4 backends), 2 runs each = 360 observations.
- `matrix_stable: true`, `passed: true`.
- `classifications_mismatch: 0`, `forbidden_proved: 0`, `unstable_statuses: 0`, `unstable_observations: 0`.
- `witnesses_checked: 14`, `invalid_witness_replays: 0`, `invalid_diagnostic_replays: 0`.

Status counts per backend (backend-case results; every result is stable across
both runs):

| Backend | proved | bounded_proved | no_counterexample | failed | unknown | unsupported | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| crosshair | 0 | 0 | 23 | 12 | 0 | 10 | 45 |
| esbmc | 0 | 19 | 0 | 11 | 0 | 15 | 45 |
| touchstone | 19 | 0 | 0 | 11 | 2 | 13 | 45 |
| nagini | 22 | 0 | 0 | 12 | 0 | 11 | 45 |
| Total | 41 | 19 | 23 | 46 | 2 | 49 | 180 |

Unsupported breakdown by diagnostic code (counts are backend-case results):

| Backend | Unsupported | PYPROVE-UNSUPPORTED | PYPROVE-UNSUPPORTED-CAPABILITY | Backend-specific |
| --- | ---: | ---: | ---: | --- |
| crosshair | 10 | 2 | 8 | none |
| esbmc | 15 | 2 | 8 | `ESBMC-UNSUPPORTED`: 5 |
| touchstone | 13 | 2 | 8 | `TOUCHSTONE-STRING`: 3 |
| nagini | 11 | 2 | 4 | `NAGINI-FLOAT`: 2; `NAGINI-STRING`: 3 |
| Total | 49 | 8 | 28 | 13 |

Unsupported cases and diagnostics:

- `PYPROVE-UNSUPPORTED` (2 per backend): `out_of_subset_loop`, `out_of_subset_import`.
- `PYPROVE-UNSUPPORTED-CAPABILITY`: crosshair, esbmc and touchstone report 8 cases each (`v2_forall_implies`, `v2_loop_invariant`, `v2_class_method`, `v2_struct_return`, `v2_while_variant`, `v2_recursive_variant`, `typed_kernel_accumulate_loop`, `typed_kernel_accumulate_loop_negative`); nagini reports 4 (`v2_class_method`, `v2_struct_return`, `v2_while_variant`, `v2_recursive_variant`).
- `ESBMC-UNSUPPORTED` (5): `positive_string`, `typed_kernel_optional_default_positive`, `typed_kernel_optional_default_negative`, `typed_kernel_string_len_positive`, `typed_kernel_string_len_negative`.
- `TOUCHSTONE-STRING` (3): `positive_string`, `typed_kernel_string_len_positive`, `typed_kernel_string_len_negative`.
- `NAGINI-FLOAT` (2): `positive_float`, `negative_float`.
- `NAGINI-STRING` (3): `positive_string`, `typed_kernel_string_len_positive`, `typed_kernel_string_len_negative`.

## Thresholds

Recorded timeouts and wall thresholds:

| Artifact | Setting | Value |
| --- | --- | ---: |
| `typed-kernels-timings.json` | `backends.touchstone.timeout_ms` | 120000 |
| `typed-kernels-timings.json` | `backends.touchstone.options.touchstone_timeout_ms` | 30000 |
| `typed-kernels-timings.json` | `backends.nagini.timeout_ms` | 240000 |
| `typed-kernels-timings.json` | `backends.nagini.options.nagini_timeout_ms` | 120000 |
| `artifacts/backend-corpus/timings.json` | `configuration.runs` | 2 |
| `artifacts/backend-corpus/timings.json` | `configuration.max_wall_seconds_per_run` | 1800.0 |
| `artifacts/backend-corpus/timings.json` | `configuration.backends.crosshair.timeout_ms` | 90000 |
| `artifacts/backend-corpus/timings.json` | `configuration.backends.esbmc.timeout_ms` | 180000 |
| `artifacts/backend-corpus/timings.json` | `configuration.backends.esbmc.options.unwind` | 2 |
| `artifacts/backend-corpus/timings.json` | `configuration.backends.nagini.timeout_ms` | 240000 |
| `artifacts/backend-corpus/timings.json` | `configuration.backends.touchstone.timeout_ms` | 120000 |

## Caveats

- Wall times are host-dependent and non-deterministic. The typed-kernel timing artifact is a single cold/warm observation per kernel/backend on one host; it is not a threshold or a cross-machine performance claim.
- Version mismatch in the source artifacts: `artifacts/benchmarks/typed-kernels-timings.json` records `versions.pyprove` as `0.2.1`, while `docs/benchmarks/typed-kernels.md` states pyprove `0.3.0`. This report cites the artifact value `0.2.1` and does not attribute these measurements to a different release.
- `artifacts/backend-corpus/matrix.json` does not embed a date, host or backend tool versions; those values come from the companion timing and report artifacts. The companion timing artifact records date `2026-12-31`, while the companion research note is titled `2027-01-02`; this report records both without choosing one for the matrix file.
- Corpus outcomes cover only the declared narrow 45-case corpus and pinned development backends; they are not an external-tool soundness claim. `no_counterexample` and `bounded_proved` are not proofs, and only complete `proved` satisfies the strict gate. Unsupported outcomes are capability or encoding exclusions classified `ok`.
- `within_wall_threshold: true` and the recorded run wall times apply only to the recorded host run against the `1800.0` s per-run threshold.
