# CLAUDE.md - Claude Code Instructions

> Talos Kubernetes cluster on OVH bare metal with Tailscale VPN access

## Project Overview

This OpenTofu project deploys and operates a single-node Talos Kubernetes cluster on an OVH dedicated server. The production root in `infra/` uses the signed [terraform-talos-cluster](https://github.com/xd-ventures/terraform-talos-cluster) release (`talos-core` and `node-ovh-baremetal`) that the local wrapper `modules/talos-cluster/` pins. Key components:
- **OS**: Talos Linux (immutable, API-managed)
- **CNI**: Cilium with eBPF dataplane and Hubble observability
- **Access**: Tailscale VPN (zero-trust, no public IP exposure)
- **Storage**: ZFS mirror across NVMe drives
- **GitOps**: ArgoCD for application deployment
- **Delivery**: dflook GitOps workflows: plan on pull requests, apply on merge and a daily drift check (ADR-0014)

## Tech Stack & Tools

- **IaC**: OpenTofu (prefer over Terraform), exactly the release that `required_version` in `infra/versions.tf` pins. CI runs only that release, and `make tofu-version` checks yours
- **Scripting**: Python over Bash for complex logic
- **Style**: Declarative over imperative
- **Validation**: Run `pre-commit run --all-files` before commits. It runs the hooks of the required Pre-commit Checks job, including `tofu validate` and `tflint` for every OpenTofu directory. Run OpenTofu with `-chdir=infra`: the repository root has no configuration, so a bare `tofu validate` there checks nothing

## GitHub CLI Commands

Use `gh` CLI for all GitHub operations:

```bash
# Issues
gh issue list                              # List open issues
gh issue list --search "keyword"           # Search issues
gh issue create --title "..." --body "..." # Create new issue
gh issue view <number>                     # View issue details

# Pull Requests
gh pr create --title "..." --body "..."    # Create PR
gh pr list                                  # List open PRs
gh pr view <number>                         # View PR details
gh pr checkout <number>                     # Checkout PR locally
```

## Git Workflow: GitHub Flow

The `main` branch is always deployable. All work happens on feature branches merged via PRs.

### Branch Naming

Include issue number when applicable:
- `feature/<issue>-<description>` (e.g., `feature/42-add-ingress`)
- `fix/<issue>-<description>` (e.g., `fix/15-tailscale-timeout`)
- `docs/<description>`, `refactor/<description>`, `chore/<description>`

### Commit Format

```
<type>: <short summary in imperative mood>

[optional body explaining WHY]

[optional footer with refs]
```

Types: `feat:`, `fix:`, `docs:`, `refactor:`, `chore:`, `test:`

### Creating PRs

When a PR addresses an issue, use `Fixes #<number>` in the body:

```bash
gh pr create --title "feat: add monitoring" --body "$(cat <<'EOF'
## Summary
Brief description of changes.

## Related Issue
Fixes #42

## Changes
- Key change 1
- Key change 2

## Testing
- [x] `pre-commit run --all-files` passes
- [x] `tofu validate` passes
- [x] `tflint` passes
EOF
)"
```

## Issue-First Workflow

Create issues for: features, bugs, significant refactoring, breaking changes.

Skip issues for: typos, minor doc updates, small cosmetic changes.

```bash
# Find existing issues first
gh issue list --search "keyword"

# Create if none exists
gh issue create --title "feat: add dashboard" --body "Description..."

# Reference in branch name
git checkout -b feature/42-add-dashboard
```

## Architecture Decision Records (ADRs)

ADRs live in `docs/adr/` and document significant architectural decisions.

### ADR Immutability

ADRs are **append-only records** — never modify the original content. The only allowed change is adding a note at the top indicating the ADR is superseded:

```markdown
> **Note**: This ADR is superseded by [ADR-NNNN](NNNN-new-decision.md).
> See also: #<ticket-number> for context.
```

### ADR-First Workflow

When analysis of a change, issue, or task reveals the need for **multiple tickets** (indicating an architectural decision), follow this workflow:

1. **Create an ADR ticket first** — before any implementation tickets
2. **Create all related implementation tickets** — reference the ADR ticket in each
3. **Work on the ADR** — spend time on deep topic research, code analysis, and exploring alternatives. Consult the infrastructure architect and/or open-source community consultant as needed.
4. **Merge the ADR** — via PR with normal review process
5. **Update existing tickets** — add references to the ADR, refine scope based on findings
6. **Create new tickets / close invalid ones** — only for tickets related to this ADR
7. **Implement** — work on the implementation tickets in order
8. **After all ADR-related tickets are done** — update `docs/ARCHITECTURE.md` and `README.md` to reflect the new architecture

### When to create an ADR

- Choosing between competing approaches (e.g., reinstall vs in-place upgrade)
- Introducing a new component or pattern (e.g., KubePrism for endpoint resolution)
- Changing how a core system works (e.g., upgrade lifecycle)
- Any decision that future contributors would ask "why did we do it this way?"

### ADR format

Follow the existing pattern in `docs/adr/`:
- Sequential numbering: `0013-short-description.md`
- Sections as in [docs/adr/README.md](docs/adr/README.md#adr-format): Status, Date, Context, Considered Options, Decision, Consequences. Existing ADRs end with References
- Reference related issues and PRs
- Add the ADR to the index in `docs/adr/README.md`

## PR Review Comment Policy

Every comment on a PR (from bots, reviewers, or maintainers) **must** receive a reply describing the action taken. No comment should go unanswered.

### Required Actions

For each comment, choose exactly one response:

1. **Fix immediately** — The concern is valid and within scope. Push a fix commit to the PR branch and reply with a reference to the commit that addresses it.
2. **Explain why it's invalid** — The concern is based on a misunderstanding or incorrect assumption. Reply with a clear explanation of why no change is needed.
3. **Acknowledge and defer** — The concern is valid but out of scope for this PR. Reply explaining this, create a new GitHub issue immediately, and reference the issue number in the reply.

### Rules

- Act on the chosen response **immediately** — do not leave comments pending
- When deferring, the new issue must be created before replying to the comment
- When fixing, the fix commit must be pushed before replying to the comment
- Use `gh api` to reply to PR review comments programmatically:
  ```bash
  # Reply to a review comment
  gh api repos/{owner}/{repo}/pulls/{pr}/comments/{comment_id}/replies \
    -f body="Fixed in <commit>. <explanation>"
  ```

## Code Quality Checklist

Before creating a PR:
- [ ] `pre-commit run --all-files` passes (OpenTofu fmt, validate and TFLint for `infra/`, `infra/clusters/vm-e2e/` and `modules/*`, plus ShellCheck, license headers, template YAML and unit tests). Its gitleaks hook detects nothing yet: `.gitleaks.toml` has no rules and does not extend gitleaks' defaults, and the hook scans only staged changes (#548)
- [ ] `make validate` passes after `tofu -chdir=infra init -backend=false`
- [ ] Commits follow format (`feat:`, `fix:`, etc.)
- [ ] Branch includes issue number if applicable
- [ ] PR description includes `Fixes #<number>` if addressing an issue

## Technical Guidelines

### Bash Scripts
- Enable strict mode: `set -euo pipefail`
- Quote variables, validate inputs
- Use ShellCheck compliance
- Prefer Python for scripts >300 lines

### Security
- Apply principle of least privilege
- Consider secrets management
- Document security assumptions

### Naming Conventions

All identifiers use `snake_case`. The existing codebase follows these patterns — apply them to new resources.

#### Resource & Data Source Names

| Pattern | When | Examples |
|---------|------|---------|
| `this` | Singleton resources (only one instance ever) | `talos_machine_secrets.this`, `talos_machine_bootstrap.this` (`modules/talos-cluster-vm/talos.tf`) |
| Descriptive | Resource has a distinguishing role/purpose | `helm_release.argocd`, `shodan_alert.server`, `ovh_cloud_project_user.talos_backup`, `data.talos_machine_configuration.cp` |

The production cluster's OVH server, Talos configuration and bootstrap, Tailscale keys and firewall are declared in the external module. Their state addresses start with `module.talos.module.node.` and `module.talos.module.core.`, for example `module.talos.module.node.ovh_dedicated_server.this`.

#### Variables

- Prefix with feature/component: `tailscale_*`, `argocd_*`, `zfs_pool_*`, `shodan_*`
- Boolean flags: `{thing}_enabled` (e.g., `argocd_enabled`, `zfs_pool_enabled`)
- Network: `{network}_cidr`, `{network}_ip`
- Grandfathered exceptions (pre-v0.1.0 names kept to avoid breaking operator
  tfvars; rename only at the next major version): `enable_firewall`,
  `use_raw_image`, `ephemeral_max_size` (lacks its `zfs_pool_` prefix).
  Do not model new variables on these.

#### Locals

- Group by function with comments: endpoints, config patches (`*_config_patch`), manifests (`*_manifest`), boolean flags
- Derived locals may mirror a variable for readability (e.g., `argocd_enabled = var.argocd_enabled`)

#### Outputs

- Group by component with comment headers
- Informational: `{component}_info` or `{component}_access_info`
- Status/flags: `{component}_enabled`, `{component}_status`
- Commands: `*_command`, `*_save_command`
- Tool configs: match tool names exactly (`talosconfig`, `kubeconfig` — not `talos_config`)
- Conditional outputs: both branches must have matching object keys (use `null` for disabled state)
- Never shadow a variable name with an output whose value differs — disambiguate
  (e.g. output `tailscale_fqdn` vs var `tailscale_hostname`, output
  `cluster_endpoint_actual` vs var `cluster_endpoint`, output
  `server_state_actual` vs var `server_state`)

## iKVM Console Debugging (MCP)

When a server is unreachable over the network, use [ovh-ikvm-mcp](https://github.com/xd-ventures/ovh-ikvm-mcp) to capture console screenshots via iKVM/IPMI. This project's `.mcp.json` auto-registers it.

### Start the server

```bash
# Docker (recommended). The image refuses to start without MCP_AUTH_TOKEN. Publish on loopback only.
# Run this block from this repository: a local-scope MCP entry applies only to the project it was added in.
export OVH_ENDPOINT="eu" OVH_APPLICATION_KEY="..." OVH_APPLICATION_SECRET="..." OVH_CONSUMER_KEY="..."
export MCP_AUTH_TOKEN="$(openssl rand -hex 32)"
# The checked-in .mcp.json sends no token. This local-scope entry (private, in ~/.claude.json)
# overrides it and sends the header. Add it before docker run, which stays in the foreground.
# Each run makes a new token and claude mcp add refuses an existing name, so remove the previous
# entry first. claude mcp list then warns about conflicting scopes: keep .mcp.json.
claude mcp remove ikvm -s local 2>/dev/null || true
claude mcp add --transport http ikvm http://127.0.0.1:3001/mcp --header "Authorization: Bearer $MCP_AUTH_TOKEN"
docker run --rm --read-only --cap-drop=ALL --security-opt=no-new-privileges \
  -e OVH_ENDPOINT -e OVH_APPLICATION_KEY -e OVH_APPLICATION_SECRET -e OVH_CONSUMER_KEY \
  -e MCP_AUTH_TOKEN -p 127.0.0.1:3001:3001 ghcr.io/xd-ventures/ovh-ikvm-mcp:latest

# Or local Bun. It binds 127.0.0.1 and needs a token only if MCP_AUTH_TOKEN is set in its shell.
# Upstream asks for one when other users share the host; then register the header as above.
git clone https://github.com/xd-ventures/ovh-ikvm-mcp.git ~/ovh-ikvm-mcp
(cd ~/ovh-ikvm-mcp && bun install --frozen-lockfile --ignore-scripts)
export OVH_ENDPOINT="eu" OVH_APPLICATION_KEY="..." OVH_APPLICATION_SECRET="..." OVH_CONSUMER_KEY="..."
(cd ~/ovh-ikvm-mcp && bun start)   # listens on http://127.0.0.1:3001/mcp
# The checked-in .mcp.json uses http://localhost:3001/mcp. If localhost resolves to ::1
# first and the client does not connect, register the IPv4 loopback address locally,
# from this repository:
claude mcp add --transport http ikvm http://127.0.0.1:3001/mcp
```

The [upstream README](https://github.com/xd-ventures/ovh-ikvm-mcp#readme) has the current options.

### MCP tools

- `list_servers` — list bare metal servers with their IDs
- `get_screenshot(serverId)` — capture a PNG screenshot of the server console (optimized for LLM vision)

### When to use

Use this when the server is stuck during boot, shows a kernel panic, has networking issues, or is otherwise unreachable. Take a screenshot, read the console output, and diagnose the problem.

## Key Files

```
infra/                          # Production consumer root; run OpenTofu with -chdir=infra
├── main.tf                     # module "talos" (../modules/talos-cluster) + moved{} blocks from the old flat root
├── versions.tf                 # Exact OpenTofu pin (required_version), required_providers, provider configuration
├── backend.tf                  # S3 state on OVH Object Storage with native locking (use_lockfile)
├── backend.tfvars.example      # Template for the gitignored backend.tfvars
├── terraform.tfvars.example    # Template for the gitignored terraform.tfvars (CI writes both from secrets)
├── variables.tf                # Consumer inputs (the operator tfvars contract)
├── outputs.tf                  # Re-exported module outputs + ArgoCD, Shodan and backup-secret outputs
├── argocd.tf                   # Argo CD Helm release and Kubernetes/Helm provider credentials
├── backup.tf                   # etcd backup bucket (object lock, lifecycle) and its delete-less S3 user
├── shodan.tf                   # Shodan alert for the server's public IPv4
├── .terraform.lock.hcl         # Provider lock file (the only committed one)
└── clusters/vm-e2e/            # Disposable OVH Public Cloud VM test cluster, local gitignored state
modules/
├── talos-cluster/              # Wrapper around the signed terraform-talos-cluster release
│   ├── main.tf                 # module "core" (talos-core) + module "node" (node-ovh-baremetal)
│   ├── talos.tf                # Consumer-owned ZFS, EPHEMERAL and backup patches and manifests, legacy trigger
│   ├── moved.tf                # State moves into module.core / module.node
│   ├── variables.tf            # Mirrors infra/variables.tf
│   ├── outputs.tf              # Legacy output contract re-exported by infra/outputs.tf
│   └── templates/              # zfs-pool-job and talos-backup manifests
└── talos-cluster-vm/           # In-repo multi-node OpenStack VM module (used by infra/clusters/vm-e2e)
gitops/                         # Argo CD app-of-apps: bootstrap/root-app.yaml, apps/, manifests/storage/
scripts/                        # cluster_checks.py + checks/ (TAP suites), OVH rescue/IPMI helpers,
                                # backup/restore drills, SBOM tooling, opentofu_version.py (prints
                                # the OpenTofu pin), tests/ (unit tests)
docs/                           # ARCHITECTURE, OPERATIONS_RUNBOOK, DISASTER_RECOVERY, SECRET_ROTATION,
                                # TESTING_STRATEGY, adr/, guides/, incidents/
.github/workflows/              # pr-validation (required checks), tofu-plan/-apply/-drift (dflook GitOps),
                                # cluster-checks, offsite-backup, sbom, codeql, scorecard, vm-cilium, recovery-fixture
.github/actions/setup-pinned-opentofu/  # Checks and installs the pinned OpenTofu for every CI job that runs it
Makefile                        # Repo-root targets (tofu -chdir=infra, cluster checks, pre-commit)
.pre-commit-config.yaml         # Hooks run locally and by the "Pre-commit Checks" job
.tflint.hcl                     # TFLint: terraform ruleset, recommended preset
.mcp.json                       # Registers the ikvm MCP server (http://localhost:3001/mcp)
renovate.json                   # Renovate dependency updates, including OpenTofu upgrade PRs
```

The OVH server and reinstall task, Talos machine configuration and bootstrap, Tailscale auth keys and firewall rules are defined in the external module, not in this repository: see `talos-core` and `node-ovh-baremetal` in [terraform-talos-cluster](https://github.com/xd-ventures/terraform-talos-cluster), at the release `modules/talos-cluster/main.tf` pins.

## Quick Commands

Run these from the repository root. OpenTofu commands target `infra/` through `-chdir`: the root has no configuration, so a bare `tofu validate` or `tflint` there succeeds without checking anything. Use exactly the OpenTofu release pinned in `infra/versions.tf`. OpenTofu 1.12 and later do not enforce that pin themselves ([OpenTofu version](docs/guides/GITOPS_SETUP.md#opentofu-version)).

```bash
# OpenTofu version
python3 scripts/opentofu_version.py   # Print the pinned release
make tofu-version                     # Fail unless the installed tofu is that release

# Pre-commit (the hooks behind the required "Pre-commit Checks" job)
pre-commit install          # First-time setup
pre-commit run --all-files  # Run all checks; use a feature branch (no-commit-to-branch fails on main)

# Initialize (no backend credentials needed)
tofu -chdir=infra init -backend=false

# Validate
make validate               # make tofu-version, then tofu -chdir=infra validate && tflint --chdir=infra
tofu fmt -check -recursive
python3 -m unittest discover -s scripts/tests

# Plan and apply: open a PR. Tofu Plan posts the plan as a PR comment, and merging
# a change to *.tf, templates or the lock file runs Tofu Apply with that plan
# (docs/guides/GITOPS_SETUP.md). Operator-run applies such as Talos upgrades use a
# saved plan: docs/OPERATIONS_RUNBOOK.md#talos-version-upgrade

# Operator backend (credentials required; backend.tfvars is gitignored)
cp infra/backend.tfvars.example infra/backend.tfvars   # then fill in bucket, region and endpoint
export AWS_ACCESS_KEY_ID="..." AWS_SECRET_ACCESS_KEY="..."
tofu -chdir=infra init -backend-config=backend.tfvars   # path is relative to infra/

# Get kubeconfig
make kubeconfig
export KUBECONFIG=$PWD/kubeconfig

# Get talosconfig
make talosconfig
export TALOSCONFIG=$PWD/talosconfig
```
