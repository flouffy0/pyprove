# Continuous integration

This repository defines GitHub Actions workflows under `.github/workflows/`.
The branch model is described in `docs/branching.md`: pull requests target
`dev` for integration, and dedicated `dev -> main` pull requests are
releases. Rulesets live in `.github/rulesets/` and are applied with
`scripts/apply-github-rulesets.sh`.

## Hermetic CI (`.github/workflows/ci.yml`)

Runs on pull requests and pushes for `dev` and `main`, plus manual dispatch.
The hermetic gate matrix runs on Linux (`ubuntu-latest`) for Python 3.12, 3.13
and 3.14, and a separate `hermetic gate (macOS)` job runs on macOS
(`macos-latest`) with Python 3.13 using the same pinned `setup-uv` action and
`scripts/check-gates.sh` hermetic gate. A `reduced gate (Windows)` job runs on
`windows-latest` with Python 3.13 and Git Bash; it runs only the portable
checks described below because the full gate has known POSIX dependencies. CI
pins uv 0.11.17 and the full gate runs:

```sh
scripts/check-gates.sh
```

The workflow has no step that downloads ESBMC, Nagini, Java or any external
proof binary. The gate itself runs `uv sync --locked`, verifies exact pinned
ruff 0.17.8 and ty 1.5.0, runs `ruff format --check`, `ruff check --no-fix`,
`ty check --error-on-warning`, pytest, the benchmark contract test,
`scripts/run_verification.py`, `uv build` and
`scripts/check_production_install.py --dist dist`. The production-install
check installs the exact built wheel in an isolated offline venv, verifies it
contains only the `pyprove` distribution and no backend or solver
distribution, probes all five lazy adapter entry points, checks the installed
CLI version, and runs a real mock-adapter `pyprove verify` smoke test.

The `reduced gate (Windows)` job runs `uv sync --locked` and then, through
`uv run --frozen`, `ruff check --no-fix`, `ty check --error-on-warning` and
the portable test subset `tests/ci`, `tests/compat`, `tests/docs` and
`tests/test_public_api.py`. It does not run `scripts/check-gates.sh`, the
production-install check or real backends. Windows is therefore explicitly
unsupported for the full gate; the reasons and the 1.0 blocker are recorded in
[stability.md](stability.md#operating-system-targets).

Real-backend work is skipped on macOS and Windows: those jobs never download
ESBMC, Nagini, Java or any external proof binary. The `--real-backends` gate
mode and `.github/workflows/real-backends.yml` remain Ubuntu-only (Linux);
macOS support is limited to the hermetic gate, and Windows support is limited
to the reduced portable job.

A separate `package` job builds the sdist and wheel once with `uv build`,
runs `uvx --from twine==7.0.0 twine check dist/*`, installs that exact wheel
through `scripts/check_production_install.py --dist dist`, and uploads the
`python-dist` artifact. CI uses a concurrency group with cancellation for
superseded runs and `require-checksums: true` on `setup-uv`.

Required checks on pull requests to `dev` are the three matrix jobs:
`hermetic gate (Python 3.12)`, `hermetic gate (Python 3.13)` and
`hermetic gate (Python 3.14)`. The macOS and Windows jobs report additional
evidence but are not required checks, and the Windows job is not a full-gate
support claim. The `package` job and security jobs below are available to
promote in the versioned rulesets after rollout.

## Composite GitHub Action

The repository root publishes a composite action in `action.yml` for user
workflows (for example `flouffy0/pyprove@<commit-sha>`). The action does not
check out the target repository: run `actions/checkout` before it. It sets up
uv 0.11.17 with Python 3.13, installs pyprove with uv or pip, runs
`pyprove verify` with the selected gate mode, and fails when verification
returns a non-zero exit code.

```yaml
name: pyprove
on:
  pull_request:
permissions:
  contents: read
jobs:
  verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - id: pyprove
        uses: flouffy0/pyprove@<commit-sha>
        with:
          path: .
          require: proved
          # backend: touchstone
          # version: "0.3.0"
          # install: uv
          # sarif-path: pyprove.sarif
          # args: "--all --color never"
      - if: always()
        run: echo "pyprove exit code: ${{ steps.pyprove.outputs.return-code }}"
```

For the explicit no-counterexample falsification gate, set
`require: no-counterexample` (and usually `backend: crosshair`). The action
still fails on non-zero `pyprove verify` exits and reports the exit code in
the `return-code` output.

| Input | Default | Description |
| --- | --- | --- |
| `path` | `.` | Project path to verify. |
| `require` | `proved` | Gate mode: `proved` or `no-counterexample`. |
| `backend` | empty | Configured backend id, or comma-separated ids, passed as repeated `--backend` options. |
| `version` | empty | Empty installs this action checkout; a numeric value installs `pyprove==<version>` from PyPI; another value is a git ref of `flouffy0/pyprove`. |
| `install` | `uv` | Install strategy: `uv` or `pip`. |
| `args` | empty | Extra whitespace-separated arguments appended to `pyprove verify`. |
| `sarif-path` | empty | When set, run `--format sarif --output <path>` and expose the path. |

| Output | Description |
| --- | --- |
| `return-code` | Candidate exit code returned by `pyprove verify`. |
| `sarif-path` | SARIF output path when `sarif-path` is set. |

## pre-commit hooks

The repository root publishes `.pre-commit-hooks.yaml` with two hooks:
`pyprove` runs `pyprove verify . --all --color never` (the strict `proved`
gate), and `pyprove-falsify` runs the same command with
`--require no-counterexample` for falsification checks. Both hooks use
`language: python`, set `pass_filenames: false` and `always_run: true` so
they verify the whole project once per commit, and require pre-commit 3.5.0
or newer.

```yaml
repos:
  - repo: https://github.com/flouffy0/pyprove
    rev: <commit-sha>
    hooks:
      - id: pyprove
```

To run only the falsification gate, or to add a configured backend, use
`pyprove-falsify` or append arguments with `args` (pre-commit appends
`args` to the hook `entry`):

```yaml
repos:
  - repo: https://github.com/flouffy0/pyprove
    rev: <commit-sha>
    hooks:
      - id: pyprove-falsify
        args: [--backend, crosshair]
```

Users can override `entry` in their own configuration when a different path
or flag set is needed. Run the hooks manually with
`pre-commit run pyprove --all-files` or
`pre-commit run pyprove-falsify --all-files`.

## Security workflows (`.github/workflows/security.yml`)

Runs on pull requests and pushes for `dev`/`main`, weekly on Monday 04:00
UTC, branch-protection-rule events and manual dispatch. Every action is pinned
to a full commit SHA; jobs have explicit least-privilege permissions and
timeouts:

- `zizmor`: pinned `zizmorcore/zizmor-action` v0.9.2 with zizmor 1.33.1,
  collection of all workflows/actions/dependabot config, strict collection,
  online audits and SARIF upload to code scanning.
- `codeql`: CodeQL Python analysis with `security-events: write`.
- `dependency-review`: pull-request dependency review failing on high
  severity vulnerabilities.
- `scorecard`: OpenSSF Scorecard on the default `dev` branch for pushes,
  schedule, branch-protection-rule events and manual dispatch (skipped on
  `main` pushes and pull requests); publishes results and uploads SARIF.

Local workflow validation uses the same pinned tooling:

```sh
uvx --from zizmor==1.33.1 zizmor --persona=regular --format=plain .github/workflows
actionlint
```

## Real backend job (`.github/workflows/real-backends.yml`)

Runs on pull requests to `main`, manual `workflow_dispatch`, and the weekly
Monday 03:00 UTC schedule. Pull-request runs are skipped for forked heads;
the required `source-branch` check rejects those pull requests. It installs:

- uv 0.11.17 with Python 3.13;
- OpenJDK 27 (Temurin) for Nagini;
- the pinned development backends via `scripts/install-dev-backends.sh`:
  CrossHair 0.0.119 and Touchstone 1.62.0 from `uv.lock`, ESBMC 9.0.2
  verified against its pinned SHA-256, and Nagini 1.3.1 in an isolated
  `uv tool` environment.

It then runs `scripts/install-dev-backends.sh --check`,
`uv run python scripts/run_real_backends.py` and
`uv run python scripts/run_backend_corpus.py --real --max-wall-seconds 1800`
(1800 s per-run budget for the 45-case corpus; wall times are host-dependent),
and uploads `artifacts/backend-corpus/` for 14 days. The corpus job fails on any
forbidden `proved`, unstable status across the two runs, CPython replay
failure or wall time above 15 minutes per run.

The required checks on pull requests to `main` are the hermetic Python 3.12,
3.13 and 3.14 jobs, `source-branch`, `release-metadata` and
`real-backends`.

## Branch policy checks (`.github/workflows/branch-policy.yml`)

Runs on pull requests targeting `main` for `opened`, `reopened`,
`synchronize` and `edited`. It exposes two required jobs:

- `source-branch`: accepts only `head_ref == dev` from the same repository
  `flouffy0/pyprove`; fork pull requests and other head branches fail.
- `release-metadata`: checks that the `pyproject.toml` version is not
  already tagged and that `CHANGELOG.md` has a heading for that version.

## Release workflow (`.github/workflows/release.yml`)

Runs on pushes to `main` after a dedicated `dev -> main` release pull request
is rebase-merged, plus manual `workflow_dispatch` on `main`. It keeps the
workflow filename `release.yml` required by PyPI Trusted Publishing and
splits least-privilege jobs:

1. `build` (contents read, no `id-token`, cache disabled, checksum-verified
   `setup-uv`): reads `project.version`, builds wheel and sdist with
   `uv build`, runs `twine check`, installs the exact built wheel through
   `scripts/check_production_install.py --dist dist`, and uploads the
   `python-dist` artifact.
2. `github-release` (contents write only): downloads the built artifact,
   creates annotated tag `v<version>` through the GitHub API if absent, fails
   if an existing tag points to a different commit, and creates the GitHub
   Release with both assets idempotently.
3. `publish-to-pypi` (environment `pypi`, `id-token: write` and
   `actions: read` only): downloads the exact `python-dist` artifact, checks
   whether the PyPI version already exists, and publishes with
   `pypa/gh-action-pypi-publish` (Trusted Publishing; PEP 740 attestations
   are produced by the action) only when missing.
4. `sync-dev` (contents read, deploy key secret): resets `dev` to the
   `main` release commit after a successful build even if publishing failed,
   using the `pyprove-dev-sync` deploy-key bypass on the `dev` ruleset only.
5. `verify-release` (contents read): retries against GitHub and PyPI APIs to
   confirm tag `v<version>`, GitHub Release wheel/sdist assets, PyPI version
   `<version>`, both published files and empty runtime `requires_dist`.

The GitHub `pypi` environment remains restricted to the `main` branch and
release tags.

Trusted Publishing prerequisites on PyPI for project `pyprove`:

- owner: `flouffy0`;
- repository: `pyprove`;
- workflow filename: `release.yml`;
- environment: `pypi`.

No PyPI token or password secret is stored in the repository. The GitHub
`pypi` environment is restricted to the `main` branch and release tags.

## Branch policy checks

`.github/workflows/branch-policy.yml` runs on `main` pull requests with
concurrency, timeouts, checksum-verified `setup-uv` and non-persisted checkout
credentials. It keeps `source-branch` (only same-repository `dev` heads) and
`release-metadata` (version greater than latest tag, absent tag, changelog
heading).

## Supply-chain hardening

GitHub Actions are pinned to full commit SHAs with version comments,
including zizmor via `zizmorcore/zizmor-action` with its exact zizmor version
input. Every `setup-uv` use requests checksum verification, and release
builds disable the uv cache explicitly. `.github/dependabot.yml` monitors
`uv` dependencies and GitHub Actions weekly against `dev` with grouped
update pull requests. Vulnerability alerts, Dependabot security updates,
secret scanning, secret scanning push protection and private vulnerability
reporting are enabled on the public repository.

## Local verification and limitations

The local equivalents are:

```sh
scripts/check-gates.sh
uv run --frozen python scripts/check_production_install.py --dist dist
actionlint
uvx --from zizmor==1.33.1 zizmor --persona=regular --format=plain .github/workflows
scripts/install-dev-backends.sh --check
scripts/check-gates.sh --real-backends
```

Remote GitHub Actions execution is verified separately in the release
verification evidence under `artifacts/github/`. CodeQL, Scorecard and
dependency review run on GitHub; their first-run results and ruleset
promotion happen on the remote repository after the workflow changes land.


## GitHub code-scanning SARIF upload

Projects can upload pyprove SARIF results to GitHub code scanning. Run
`pyprove verify --format sarif --output pyprove.sarif` and upload the
result with the pinned `github/codeql-action/upload-sarif` action. Follow the
repository action pinning policy: pin every action to a full commit SHA with a
version comment (the same pinned `github/codeql-action` SHA used by this
repository's security workflow is shown below).

```yaml
name: pyprove-sarif
on:
  pull_request:
permissions:
  contents: read
  security-events: write
jobs:
  verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2
        with:
          version: "0.11.17"
          require-checksums: true
      - run: uv sync --locked
      - run: uv run pyprove verify . --format sarif --output pyprove.sarif
        continue-on-error: true
      - if: always()
        uses: github/codeql-action/upload-sarif@536ab0cf61cdc964bbc218ac93b5274e7c297b2c # v4.39.7
        with:
          sarif_file: pyprove.sarif
```

The `security-events: write` permission is required for SARIF upload and
should be scoped to the upload job or workflow. With the composite action
`flouffy0/pyprove`, set `sarif-path: pyprove.sarif` instead of running the
command directly.

Obligations with status `no_counterexample` appear in SARIF at level
`note`, not `error`. They are falsification evidence only and never satisfy
the strict `proved` gate; use `--require no-counterexample` when that mode is
intended.

