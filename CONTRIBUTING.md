# Contributing

Contributions are welcome! This is a solo hobby project, so PR reviews may take some time. Your patience is appreciated.

## Getting Started

### Prerequisites

- [OpenTofu](https://opentofu.org/): the exact release pinned in `infra/versions.tf`. `python3 scripts/opentofu_version.py` prints it ([OpenTofu version](docs/guides/GITOPS_SETUP.md#opentofu-version)).
- [pre-commit](https://pre-commit.com/)
- [TFLint](https://github.com/terraform-linters/tflint)

### First-Time Setup

```bash
# Install pre-commit hooks (runs automatically on every commit)
pip install pre-commit
pre-commit install

# Check that tofu is the release infra/versions.tf pins
make tofu-version

# Initialize OpenTofu (no backend credentials needed for development)
tofu -chdir=infra init -backend=false
```

> **Note:** The `-backend=false` flag skips remote state configuration so you can validate, lint, and format without S3 credentials. Pre-commit hooks use this flag automatically. Only maintainers deploying the cluster need backend credentials — see [infra/backend.tf](infra/backend.tf) for details.

## Development Workflow

This project uses **GitHub Flow** with an issue-first approach.

### 1. Open an Issue

For features, bugs, and significant refactoring — [open an issue](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/new/choose) first. This allows discussion before implementation. Minor fixes (typos, small doc updates) can skip this step.

### 2. Create a Branch

Include the issue number when applicable:

```
feature/<issue>-<description>    # e.g., feature/42-add-ingress
fix/<issue>-<description>        # e.g., fix/15-tailscale-timeout
docs/<description>
refactor/<description>
chore/<description>
```

### 3. Make Changes

Follow the commit format:

```
<type>: <short summary in imperative mood>

[optional body explaining WHY]
```

Types: `feat:`, `fix:`, `docs:`, `refactor:`, `chore:`, `test:`

### 4. Run Checks Locally

```bash
pre-commit run --all-files
```

Pre-commit runs the local CI hooks, including OpenTofu formatting and
validation, TFLint, ShellCheck, and secret scanning. Run the Python unit
suite directly with `python3 -m unittest discover -s scripts/tests`.
The GitHub workflow separately runs CodeQL and Trivy.

When adding major functionality, include an automated test for its observable
behavior. For a bug fix, include a regression test when the existing suite
would miss the failure. Use isolated inputs or mocks for cloud operations.
For changes that require a live environment, identify the appropriate
cluster-check or protected fixture run and include its result in the PR.
The [testing strategy](docs/TESTING_STRATEGY.md) describes the live suites.

### 5. Open a Pull Request

- Reference the issue in the PR body (e.g., `Fixes #42`)
- CI runs pre-commit hooks, a Trivy IaC scan, and CodeQL static analysis
  (a daily `cluster-checks` workflow also validates the live cluster, and
  SBOM/Scorecard workflows run on main — see `docs/TESTING_STRATEGY.md`)
- CRITICAL severity findings or secret leaks will fail the build

## For AI Agents

See [AGENTS.md](AGENTS.md) for detailed workflow instructions and [CLAUDE.md](CLAUDE.md) for Claude Code-specific guidance.

## Code of Conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). Please read it before participating.
