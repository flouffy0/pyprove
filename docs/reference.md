# Documentation reference

This is the index for pyprove documentation. Start with the
[tutorial](tutorial.md) for the first proof and first falsification, use the
[how-to guides](how-to.md) for task recipes, and return here for detailed
references. All maintained documents remain linked below; the index does not
replace them.

## Contracts and language

| Topic | Document |
| --- | --- |
| Complete v2 specification grammar and supported-versus-backend-limited features | [grammar.md](grammar.md) |
| Contract model, runtime subset, manifest v2 and preflight | [contracts.md](contracts.md) |
| Public Python, CLI, adapter entry point and schema inventory | [api.md](api.md) |
| Adapter JSON Lines protocol and capability fields | [adapter-protocol.md](adapter-protocol.md) |

## Command line, statuses and diagnostics

| Topic | Document |
| --- | --- |
| CLI commands, options, formats, gate modes and exit codes | [cli.md](cli.md) |
| Statuses, guarantee scope, aggregation and gate semantics | [statuses.md](statuses.md) |
| Project rules, overrides, baselines and retirement validation | [rules.md](rules.md) |
| Complete diagnostic-code catalog | [diagnostics.md](diagnostics.md) |
| Deterministic verification artifacts and scripts | [verification.md](verification.md) |

## Backends, evidence and scope

| Topic | Document |
| --- | --- |
| Backend setup, measured scope, mock-only features and corpus evidence | [backends.md](backends.md) |
| v2 coverage, capability matrix and measured evidence | [v2-coverage.md](v2-coverage.md) |
| Backend bakeoff research | [research/backend-bakeoff.md](research/backend-bakeoff.md) |
| Backend corpus matrix research | [research/backend-corpus-matrix.md](research/backend-corpus-matrix.md) |
| v2 backend corpus matrix | [research/backend-corpus-matrix-v2.md](research/backend-corpus-matrix-v2.md) |
| Typed-kernel backend probe | [research/typed-kernel-probe.md](research/typed-kernel-probe.md) |
| Benchmark scope and contracts | [benchmarks.md](benchmarks.md) |
| Reproducible public benchmark report | [benchmarks/benchmark-report.md](benchmarks/benchmark-report.md) |

## Operations and project process

| Topic | Document |
| --- | --- |
| Continuous integration, composite action, pre-commit and release workflows | [ci.md](ci.md) |
| Cache reuse, freshness and safe clearing | [cache.md](cache.md) |
| SARIF output and code-scanning integration | [sarif.md](sarif.md) |
| Public stability contract and supported versions | [stability.md](stability.md) |
| Branching, review and release policy | [branching.md](branching.md) |
| Test retirement record schema | [test-retirement.md](test-retirement.md) |
| Architecture decision records | [adr/README.md](adr/README.md) |

## Research notes and templates

- [research/adoption-pilots.md](research/adoption-pilots.md)
- [research/backend-expansion.md](research/backend-expansion.md)
- [research/pep316-frontend.md](research/pep316-frontend.md)
- [research/pytest-runtime-plugin.md](research/pytest-runtime-plugin.md)
- Historical coverage reports: [v0-3-coverage.md](v0-3-coverage.md),
  [v0-4-coverage.md](v0-4-coverage.md), [v0-6-coverage.md](v0-6-coverage.md)
  and [v0-verdict.md](v0-verdict.md).
