# Release checklist

Use this checklist for every release. It ties semantic versioning, required
gates, release artifacts and explicit publish approval together. Branch
protection, merge policy, workflow job details and dev synchronization are
defined in [branching.md](branching.md) and [ci.md](ci.md); this checklist
links to those rules rather than repeating them.

## Versioning

Releases follow semantic versioning with versions `MAJOR.MINOR.PATCH` and
GitHub tags `vMAJOR.MINOR.PATCH`. The public stability contract and
deprecation policy are in [stability.md](stability.md).

- Bump the patch version for backward-compatible fixes, the minor version
  for backward-compatible features and the major version for breaking
  changes.
- Keep `project.version` in `pyproject.toml` and the matching heading in
  `CHANGELOG.md` in the same release preparation pull request.
- Never create or move tags by hand, and never reuse a published version.

## 1. Start from a clean dev branch

Fetch the latest integration branch and confirm a clean tree before release
preparation or merging:

```sh
git switch dev
git fetch origin
git pull --ff-only origin dev
git status --short
```

The release preparation pull request must already be merged into `dev`,
updating `pyproject.toml`, `CHANGELOG.md` and any user-facing docs.

## 2. Check release metadata

Run the release metadata check from the repository root:

```sh
uv run --frozen python scripts/check_release_metadata.py
```

It must exit 0 with `release metadata ok`. The check verifies that the
version is greater than every existing release tag, that the matching tag
does not exist yet and that `CHANGELOG.md` has a heading for the version.
Fix failures in a release preparation pull request to `dev`, never by
creating a tag by hand.

## 3. Run the required gates

Run both the hermetic gate and the real-backends gate from the repository
root:

```sh
scripts/check-gates.sh
scripts/check-gates.sh --real-backends
```

Both commands must exit 0. The hermetic gate checks pinned tool versions,
formatting, lint, types, the test suite, the benchmark contract, verification
artifacts, the distribution build and production install isolation. The
real-backends gate additionally checks the pinned development backends and
runs the real backend smoke test and corpus. The release pull request to
`main` must also pass the required `source-branch`, `release-metadata`,
hermetic and `real-backends` checks.

## 4. Verify the release artifacts in a clean environment

Build the distributions and verify that the wheel installs offline into a
fresh isolated environment with only the base package and a working CLI:

```sh
rm -rf dist
uv build
uv run --frozen python scripts/check_production_install.py --dist dist
```

The check command exits 0 only when the isolated environment contains
only `pyprove`, no backend dependencies are installed and the installed CLI
runs the mock quickstart. Do not commit build output; the release workflow
rebuilds and uploads the artifacts from `main`.

## 5. Review the changelog and user notes

- Confirm `CHANGELOG.md` has user-facing notes for the version covering new
  behavior, breaking changes and required migrations or deprecations.
- Confirm the notes match the documented stability policy and do not claim
  unproved capabilities.
- Confirm no secrets, tokens or private paths appear in the changelog,
  documentation or release notes.

## 6. Open the dev to main release pull request

Open one dedicated `dev -> main` pull request from `dev` in the same
repository, with a summary, the commands run and their exit codes. Wait for
all required checks to pass. Follow the rebase-only merge rules in
[branching.md](branching.md); do not squash or create merge commits.

## 7. Obtain explicit owner publish approval

Merging the release pull request into `main` triggers
`.github/workflows/release.yml`, which creates the tag and GitHub Release
and publishes to PyPI. Before merging, obtain explicit publish approval from
the owner and record it in the release pull request or issue.

If approval is not given, stop without merging. Never publish, tag, push to
`main` or upload from a workstation by hand, and never handle release
tokens or secrets outside the workflow. Publishing uses PyPI Trusted
Publishing from the workflow only.

## 8. Verify the release workflow

After the approved merge, verify that the release workflow run succeeds and
that its `build`, `github-release`, `publish-to-pypi`, `sync-dev` and
`verify-release` jobs complete. Confirm the annotated tag
`vMAJOR.MINOR.PATCH`, the GitHub Release assets (wheel and sdist), the PyPI
version and files, and that the published metadata has no runtime
dependencies.

If a job fails, do not create the tag or upload artifacts by hand. Let the
idempotent workflow retry or recover as described in
[branching.md](branching.md).

## 9. Confirm dev synchronization

Confirm that the workflow synchronized `dev` to the rebased `main` release
commit. If synchronization failed, restore `dev` to `main` before the next
release pull request. Never force-push `dev` or `main`.

## 10. Record post-release evidence

Record the release evidence in the release issue and the roadmap evidence
section: version, date, approval, release pull request URL, merge commit,
workflow run URL, tag and GitHub Release URL, PyPI files URL, and the exit
codes of the commands run. Confirm the next `dev` branch contains the
release commit and any follow-up items are tracked separately.
