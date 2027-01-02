# Contributing to pyprove

pyprove is experimental. Contributions are welcome through focused pull
requests against the `dev` branch.

## Issues

Open an issue before starting a large change. Describe what is wrong or
missing, why it matters, and the behavior or outcome you expect. For bugs,
include a minimal reproduction, the version, and the expected and actual
results.

Keep each issue focused on one problem or behavior. Report security issues
privately as described in SECURITY.md.

Share reproducible usage with the
[case study template](docs/community/case-study-template.md) and
[feedback template](docs/community/feedback-template.md).

## Pull requests

Open pull requests against the `dev` branch. Keep each pull request focused on
one change and link the issue it addresses with `Closes #...`.

In the pull request description, explain the approach: a summary of how the
change solves the issue, the changes made, and the tests and checks run with
their results.

Before opening a pull request:

- Run the hermetic gate: `scripts/check-gates.sh`.
- Add tests for behavior changes, including fail-closed diagnostics and
  strict-gate behavior.
- Keep production installs dependency-free; proof backends stay external
  adapters.
- Keep source, documentation, and commit messages ASCII; write English docs
  and code comments.
- Keep changes limited to the issue scope and avoid unrelated edits.

## Review and merge

- Release managers follow the [release checklist](docs/release-checklist.md);
  publishing requires explicit owner approval.
- Keep your pull request rebased on `dev` with no merge commits.
- Address review comments and make sure the required checks pass.
- Pull requests are merged with Rebase and merge; squash and merge commits are
  disabled on `dev` and `main`.
