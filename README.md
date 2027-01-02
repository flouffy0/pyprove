# pyprove

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![License: MIT OR Apache-2.0](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-green.svg)](LICENSE-MIT)
[![Status: experimental](https://img.shields.io/badge/status-experimental-orange.svg)](CHANGELOG.md)

pyprove is experimental design-by-contract and static proof orchestration for
typed Python. Contracts are valid Python calls placed in the body of an
opt-in target, with lazy lambdas so normal execution never evaluates the
specification:

```python
from pyprove import ensures, pyprove, requires, result


@pyprove
def double(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() >= x)
    return 2 * x
```

Capability-first summary:

- **Contract extraction without imports**: CPython's AST extracts a canonical
  v2 manifest from `@pyprove` targets and lazy body clauses, with type,
  placement, scope, quantifier, loop and variant validation plus a typed
  preflight gate (`ty` and `ruff`).
- **Real proof where measured**: Touchstone 1.62.0 and Nagini 1.3.1 prove the
  narrow documented scalar and Nagini loop/quantifier shapes; ESBMC gives
  bounded evidence and never `proved`.
- **Falsification for broader typed Python**: CrossHair reports
  `no_counterexample` or `failed` with a witness. `no_counterexample` is
  explicitly **not a proof** and never satisfies the strict `proved` gate.
- **Honest statuses and fail-closed aggregation**: only complete unbounded
  `proved` evidence passes `--require proved`; `--require no-counterexample`
  accepts `proved` or `no_counterexample` for falsification workflows.
- **Zero runtime dependencies**: `pyprove` never bundles, installs, imports
  or downloads a proof engine or solver. Adapters are external executables
  speaking `pyprove-adapter/1`.

New users should start with the [tutorial](docs/tutorial.md); task recipes are
in [docs/how-to.md](docs/how-to.md) and the complete documentation index is in
[docs/reference.md](docs/reference.md).

## Quickstart

```sh
uv sync --locked
uv run pyprove setup examples/kernel --backend touchstone
uv run pyprove verify examples/kernel --fresh --require proved --all
uv run pytest
```

`examples/kernel` is a minimal typed kernel with one `@pyprove` target.
`pyprove setup` installs pinned Touchstone 1.62.0 in an isolated `uv tool`
environment, verifies its version and writes the managed `[tool.pyprove]`
configuration; it never installs on import or verify. Configure any external
adapter that speaks `pyprove-adapter/1` for other proofs (see
[Backends](#backends)).

Running bare `uv run pyprove` is equivalent to `uv run pyprove verify . --all`
with the pytest-like default `human` format, and `pyprove [PATH]` plus verify
options work without the subcommand. `--format detailed` keeps the detailed
per-obligation report, while `--format json` and `--format sarif` stay
deterministic and color-free:

```text
$ uv run pyprove examples/kernel --fresh
============================= proof session starts =============================
platform linux -- Python 3.13.13, pyprove 0.3.0
collected 1 obligation

app.py .                                                                  [100%]
cache: hits=0 fresh=1 adapter_spawns=2

=================================== 1 proved ===================================
```

`pyprove verify` checks every contracted target under the configured `paths`
(or exact `--function` filters). It never generates, updates, deletes or
rewrites test files. `--fresh` skips cache reads and re-proves while still
writing fresh cache entries; `--no-cache` disables both cache reads and
writes.

## Statuses and gates

The status model is deliberately honest. `proved` requires complete
unbounded backend evidence with a full Python guarantee scope, no bounds, no
assumptions and no trusted items. `bounded_proved`, `runtime_only`,
`trusted`, `uncontracted`, `failed`, `unknown`, `unsupported` and
`error` never satisfy the strict gate. `no_counterexample` is a separate
falsification status that is never rendered or serialized as `proved`.

- Default gate: `--require proved` exits 0 only when at least one obligation
  is selected and every selected obligation is `proved` and rules pass.
- Falsification gate: `--require no-counterexample` exits 0 only when every
  selected obligation is `proved` or `no_counterexample` and rules pass.
  `failed` and `error` still fail.

See [docs/statuses.md](docs/statuses.md) for the full precedence and
aggregation rules, and [docs/cli.md](docs/cli.md) for options and exit codes.

## Falsification for broader typed Python

For typed functions with list, string, optional or other shapes outside the
Touchstone/Nagini proved fragment, configure CrossHair and use the explicit
falsification gate:

```sh
uv run pyprove setup examples/falsify --profile falsify
uv run pyprove verify examples/falsify --fresh --require no-counterexample --all
```

A clean CrossHair run yields `no_counterexample`, which means only that no
counterexample was found in what it explored. It is not a proof, it is never
cached, and it never satisfies `--require proved`. A violated contract yields
`failed` with a diagnostic witness. See [docs/tutorial.md](docs/tutorial.md)
for the first proof and first falsification walkthrough, and
[docs/backends.md](docs/backends.md) for measured backend scope.

## Specification grammar at a glance

The v2 surface uses `@pyprove(opts...)` as the only target decorator and
literal no-op calls as clauses:

- function and method prologue: `requires(lambda: EXPR)`,
  `ensures(lambda: EXPR)`, and `variant(lambda: MEASURE)` for recursive
  functions;
- loop body head: `invariant(lambda: EXPR)` and
  `variant(lambda: MEASURE)` (a finite `for range(...)` needs no variant);
- class body head: `invariant(lambda self: EXPR)`;
- expressions: `forall`, `exists`, `implies`, `iff`, `let`, `typed`,
  `result()` / `result(Type)`, and `old(EXPR)`.

```python
from pyprove import ensures, invariant, let, pyprove, requires, result, typed


@pyprove
def sum_first(n: int) -> int:
    requires(lambda: n >= 0)
    ensures(lambda: result() >= typed(0, int))
    ensures(lambda: let(0, int, lambda zero: result() >= zero))
    total = 0
    for _ in range(n):
        invariant(lambda: total >= 0)
        total += 1
    return total
```

The complete grammar is in [docs/grammar.md](docs/grammar.md). Extraction
accepts the full v2 surface, but proof adapters are capability-gated and
return `unsupported` for features outside their declared `v2_features`;
the supported-versus-backend-limited split is documented in
[docs/grammar.md](docs/grammar.md) and [docs/backends.md](docs/backends.md).

## Backends

Adapters are external executables speaking `pyprove-adapter/1` JSON Lines on
stdin/stdout. `pyprove` is backend-agnostic: any user-supplied adapter can be
configured by name, and the lazy reference entry points shipped with
`pyprove` (`pyprove-adapter-{mock,crosshair,esbmc,touchstone,nagini}`) are
optional convenience shims. Measured scope and corpus evidence live in
[docs/backends.md](docs/backends.md) and
[docs/research/typed-kernel-probe.md](docs/research/typed-kernel-probe.md).

Configure one or more named backends in `pyproject.toml`. A string selects a
single backend, while an ordered list selects multiple candidates for each
obligation:

```toml
[tool.pyprove]
backend = ["primary", "secondary"]
max_parallel = 2
cache_dir = ".pyprove/cache"

[tool.pyprove.backends.primary]
command = ["path/to/primary-adapter"]
options = { mode = "strict" }

[tool.pyprove.backends.secondary]
command = ["path/to/secondary-adapter"]
```

- **Selection**: repeated CLI `--backend ID` options override
  `PYPROVE_BACKEND` and `[tool.pyprove].backend`. A target can override
  candidates with `@pyprove(backends=("a", "b"))` or the single-backend
  shorthand `@pyprove(backend="a")`. Unknown, empty or duplicate backend
  names fail closed. Backend identifiers are named keys; numeric slot tables
  such as `[tool.pyprove.backends.0]` and implicit 0..9 ordering are
  rejected, and digits are ordinary named ids only when an adapter descriptor
  advertises them.
- **Capability gates**: each candidate's adapter descriptor is checked against
  the obligation's required `v2_features` before `verify` is invoked. A
  missing capability becomes an `unsupported` attempt without calling that
  candidate, and can never be upgraded to `proved`.
- **Execution and aggregation**: eligible candidates run independently and
  concurrently up to `max_parallel`, with attempts ordered by configured
  candidate order. Any `failed` attempt makes the obligation `failed`;
  otherwise any `error` attempt makes it `error`; conflicting complete
  `proved` and `failed`/`error` attempts report
  `PYPROVE-BACKEND-CONFLICT`.
- **Attempts and cache**: every candidate verdict stays attached as a
  deterministic `attempts` list in JSON, human and SARIF output. The cache is
  local, per candidate and only reused for complete `proved` evidence.

Production installs of `pyprove` carry zero backend dependencies. Development
installs test the real reference backends with
`scripts/install-dev-backends.sh`, `scripts/run_real_backends.py` and
`scripts/run_backend_corpus.py --real`; `scripts/check-gates.sh` runs the
hermetic local gate and `--real-backends` adds the pinned tool check, smoke
test and real corpus. See [docs/adapter-protocol.md](docs/adapter-protocol.md)
and [docs/research/backend-bakeoff.md](docs/research/backend-bakeoff.md).

## Cache and incremental proof

`pyprove verify` caches only complete `proved` evidence keyed by contract,
implementation, tool, options and environment digests. `--fresh` skips cache
reads and re-proves; `--no-cache` disables both reads and writes.
`examples/incremental` contains two Nagini-provable targets and its measured
cold/warm run is recorded by `scripts/run_incremental_timing.py` in
`artifacts/verification/incremental-timing.json`. The full host-dependent
measurements and output are in [docs/how-to.md](docs/how-to.md); a warm cached
run uses zero adapter spawns, and `--format detailed` shows per-obligation
provenance. See [docs/cache.md](docs/cache.md) for cache safety rules.

## Conformance fixtures

The following fixtures exercise protocol, syntax and report plumbing. They are
**not proof showcases** and do not demonstrate real backend capability:

- `pyprove-adapter-mock` is a conformance fixture for pipeline and status
  tests. It advertises every v2 feature name for testing but is never a proof
  engine.
- `examples/struct_return` configures the mock conformance fixture to exercise
  struct/dataclass returns, class/field syntax, type-domain quantifiers,
  loop invariants and variants. Those constructs are grammar-level features;
  real backends return `unsupported` for the parts outside their measured
  scope.
- `examples/multi-backend` configures two mock conformance candidates
  (`primary` proves, `secondary` returns `unknown`) to show ordered
  `attempts` evidence and deterministic first-`proved` selection without a
  real solver:

```sh
uv run pyprove verify examples/multi-backend --fresh --require proved --all
```

Mock-only feature names (variants/recursion, methods/classes/class invariants,
field access, struct returns and pure-contract calls) are listed explicitly in
[docs/backends.md](docs/backends.md) and [docs/v2-coverage.md](docs/v2-coverage.md).

## What this does not do

- It does not prove arbitrary dynamic Python, async code, generators,
  comprehensions, exceptions, C extensions, native kernels or complete Python
  semantics.
- It does not infer loop invariants or termination measures; missing
  invariants/variants are fail-closed diagnostics.
- It does not claim all adapters support every grammar feature: capabilities
  are declared per adapter and enforced by the core. The mock adapter is not a
  proof engine, CrossHair is only a falsifier, and ESBMC is bounded.
- It does not turn `no_counterexample` into a proof or satisfy the strict
  `proved` gate with non-proved evidence.
- The opt-in runtime checker supports finite but bounded quantifiers, typed
  built-in/container literals, declared pure/predicate calls, `old`/`result`
  and safe builtins; it fails closed on type domains, heap/struct access,
  methods/classes and loop invariants/variants.
- It never generates, updates or deletes tests; retirement validation only
  checks explicit evidence records.
- It does not treat local cache hits as portable proof certificates.
- It does not install proof backends automatically or use the network on
  import/verify.

## Documentation

- [docs/tutorial.md](docs/tutorial.md): first real proof and first
  falsification walkthrough.
- [docs/how-to.md](docs/how-to.md): CI, backends, cache and fixture recipes.
- [docs/reference.md](docs/reference.md): index of grammar, contracts, CLI,
  statuses, backends, diagnostics and ADR documentation.
- Detailed references: [docs/grammar.md](docs/grammar.md),
  [docs/contracts.md](docs/contracts.md), [docs/cli.md](docs/cli.md),
  [docs/statuses.md](docs/statuses.md), [docs/backends.md](docs/backends.md),
  [docs/diagnostics.md](docs/diagnostics.md), [docs/api.md](docs/api.md),
  [docs/adapter-protocol.md](docs/adapter-protocol.md),
  [docs/cache.md](docs/cache.md), [docs/rules.md](docs/rules.md),
  [docs/ci.md](docs/ci.md), [docs/sarif.md](docs/sarif.md),
  [docs/stability.md](docs/stability.md), [docs/benchmarks.md](docs/benchmarks.md),
  [docs/benchmarks/benchmark-report.md](docs/benchmarks/benchmark-report.md),
  [docs/verification.md](docs/verification.md),
  [docs/test-retirement.md](docs/test-retirement.md) and
  [docs/adr/README.md](docs/adr/README.md).
- Research evidence: [docs/v2-coverage.md](docs/v2-coverage.md),
  [docs/research/backend-corpus-matrix.md](docs/research/backend-corpus-matrix.md),
  [docs/research/backend-bakeoff.md](docs/research/backend-bakeoff.md) and
  [docs/research/typed-kernel-probe.md](docs/research/typed-kernel-probe.md).

## Development

```sh
uv sync --locked
scripts/check-gates.sh
uv run pytest
uv run python scripts/run_verification.py
uv run --frozen python scripts/run_incremental_timing.py   # optional Nagini timing
scripts/check-gates.sh --real-backends   # optional pinned development backends
```

The gate pins `ruff==0.17.8` and `ty==1.5.0` exact versions, runs
`ruff format --check`, `ruff check --no-fix` and
`ty check --error-on-warning`, the test suite, the benchmark contract test,
the deterministic verification artifact script, wheel/sdist build and a
production-install isolation check. Source, docs, schemas and tests are ASCII.
`uv.lock` is committed and `--frozen` is used in reproducible commands.

## Contributing and security

See `CONTRIBUTING.md` for contribution guidance. Report vulnerabilities
privately through GitHub private vulnerability reporting as described in
`SECURITY.md`; do not open a public issue for security reports.

## License

pyprove is dual-licensed under `MIT OR Apache-2.0` at your option. See
`LICENSE-MIT` and `LICENSE-APACHE`.
