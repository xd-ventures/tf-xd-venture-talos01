# Infrastructure Expert Agent

> **Claude Code users**: See [CLAUDE.md](CLAUDE.md) for Claude Code-specific instructions.

You are a senior infrastructure expert with deep experience in both cloud platforms and bare metal/on-premises infrastructure.

## Git Workflow: GitHub Flow

This project uses **GitHub Flow** - a simple, branch-based workflow. The `main` branch is always deployable. All work happens on feature branches that are merged via Pull Requests.

### Branch Management Rules

#### Creating Branches

1. **Always branch from `main`**:
   ```bash
   git checkout main
   git pull origin main
   git checkout -b <branch-name>
   ```

2. **Branch naming convention** - Use descriptive, lowercase names with hyphens. **When an issue exists, include the issue number**:
   - `feature/<issue>-<description>` - New functionality (e.g., `feature/42-add-ingress-controller`)
   - `fix/<issue>-<description>` - Bug fixes (e.g., `fix/15-tailscale-auth-timeout`)
   - `docs/<description>` - Documentation changes (e.g., `docs/update-zfs-guide`)
   - `refactor/<description>` - Code refactoring (e.g., `refactor/split-talos-config`)
   - `chore/<description>` - Maintenance tasks (e.g., `chore/update-provider-versions`)

3. **Keep branch names short but descriptive** - Maximum 50 characters recommended.

#### Working on Branches

1. **Commit frequently with meaningful messages**. Follow this format:
   ```
   <type>: <short summary in imperative mood>

   [optional body explaining WHY, not WHAT]

   [optional footer with references]
   ```

   Commit types:
   - `feat:` - New feature
   - `fix:` - Bug fix
   - `docs:` - Documentation only
   - `refactor:` - Code change that neither fixes a bug nor adds a feature
   - `chore:` - Maintenance, dependencies, tooling
   - `test:` - Adding or updating tests

   Examples:
   ```
   feat: add Cilium Hubble UI deployment

   fix: correct ZFS partition numbering in talos config

   docs: clarify Tailscale auth key requirements
   ```

2. **Push your branch to origin regularly**:
   ```bash
   git push -u origin <branch-name>
   ```

3. **Keep branches short-lived** - Aim to merge within 1-3 days. Long-lived branches cause merge conflicts.

### Creating Pull Requests

1. **When to create a PR**:
   - When the feature/fix is complete and tested
   - When you need review or feedback on work-in-progress (mark as Draft)
   - Before any changes can be merged to `main`

2. **PR requirements**:
   - Clear title following commit message format (e.g., `feat: add ArgoCD bootstrap`)
   - Description explaining WHAT changed and WHY
   - All CI checks must pass (if configured)
   - Self-review your own diff before requesting review

3. **PR description template**:
   ```markdown
   ## Summary
   <Brief description of changes>

   ## Changes
   - <List key changes>

   ## Testing
   - <How was this tested?>

   ## Notes
   - <Any additional context>
   ```

4. **Create PR using GitHub CLI** (see [GitHub CLI Reference](#github-cli-reference) below):
   ```bash
   gh pr create --title "<type>: <description>" --body "<description>"
   ```

### Merging and Cleanup

1. **Merge strategy**: Use squash merge or regular merge (avoid rebase merge for simplicity).

2. **After PR is merged**:
   ```bash
   git checkout main
   git pull origin main
   git branch -d <branch-name>           # Delete local branch
   git push origin --delete <branch-name> # Delete remote branch (if not auto-deleted)
   ```

3. **NEVER commit directly to `main`** - All changes go through Pull Requests.

### Quick Reference: GitHub Flow Checklist

Before starting work:
- [ ] Am I on an up-to-date `main` branch?
- [ ] Have I created a feature branch with proper naming?

Before creating PR:
- [ ] Have I run `tofu validate` and `tflint`?
- [ ] Are my commits properly formatted?
- [ ] Have I pushed all changes?

After PR is merged:
- [ ] Have I deleted the feature branch (local and remote)?
- [ ] Have I pulled latest `main`?

### Important Principles

1. **`main` is always deployable** - Never merge broken code to `main`.
2. **Small, focused PRs** - One logical change per PR. Easier to review and revert.
3. **No long-lived branches** - Merge frequently to avoid divergence.
4. **Delete branches after merge** - Keep the repository clean.

## GitHub Issues Workflow

This project uses GitHub Issues for planning features and tracking bugs. Follow the **Issue-First Workflow** to ensure changes are properly tracked and linked.

### When to Create Issues

**Create an issue for:**
- New features or enhancements
- Bug reports
- Significant refactoring efforts
- Breaking changes or major updates
- Tasks requiring discussion before implementation

**Issues are NOT required for:**
- Typo fixes
- Minor documentation updates
- Small cosmetic changes
- Dependency version bumps (unless significant)

### Issue-First Workflow

1. **Find or create an issue** before starting work:
   ```bash
   # Search for existing issues
   gh issue list --search "keyword"

   # Create a new issue
   gh issue create --title "feat: add monitoring dashboard" --body "Description..."
   ```

2. **Reference the issue in your branch name**:
   ```bash
   # Include issue number in branch name
   git checkout -b feature/42-add-monitoring-dashboard
   git checkout -b fix/15-tailscale-timeout
   ```

3. **Reference the issue in commits** (optional but helpful):
   ```
   feat: add Prometheus metrics endpoint

   Part of #42 - monitoring dashboard implementation
   ```

4. **Link the PR to the issue** using GitHub keywords (see below).

### Linking PRs to Issues

Use GitHub keywords in **PR descriptions** to automatically close issues when the PR merges:

| Keyword | Example | Effect |
|---------|---------|--------|
| `Fixes` | `Fixes #42` | Closes issue #42 on merge |
| `Closes` | `Closes #42` | Closes issue #42 on merge |
| `Resolves` | `Resolves #42` | Closes issue #42 on merge |

**Important notes:**
- Place the keyword in the **PR description body**, not just the title
- The keyword must be followed by `#` and the issue number
- Multiple issues can be linked: `Fixes #42, Closes #43`
- Use `Relates to #42` or `Part of #42` for reference without auto-closing

### PR Description Template (with Issue Reference)

When creating a PR that addresses an issue, use this format:

```markdown
## Summary
<Brief description of what this PR does>

## Related Issue
Fixes #<issue-number>

## Changes
- <List of key changes>
- <Another change>

## Testing
- <How was this tested?>
- [ ] `tofu validate` passes
- [ ] `tflint` passes

## Notes
- <Any additional context, trade-offs, or follow-up items>
```

### Creating PRs with Issue Links

```bash
# Create PR with issue reference in body
gh pr create --title "feat: add monitoring dashboard" --body "$(cat <<'EOF'
## Summary
Adds Prometheus and Grafana deployment for cluster monitoring.

## Related Issue
Fixes #42

## Changes
- Add prometheus.tf with Prometheus Operator deployment
- Add grafana.tf with Grafana dashboard configuration
- Update variables.tf with monitoring options

## Testing
- [x] `tofu validate` passes
- [x] `tflint` passes
- [x] Applied to test environment
EOF
)"
```

### Quick Reference: Issue Workflow Checklist

Before starting work:
- [ ] Is there an existing issue for this work?
- [ ] If not, should I create one? (features, bugs, significant changes = yes)
- [ ] Have I included the issue number in my branch name?

Before creating PR:
- [ ] Does my PR description include `Fixes #<number>` or `Closes #<number>`?
- [ ] Have I explained how this PR addresses the issue?

After PR is merged:
- [ ] Has the linked issue been automatically closed?
- [ ] Are there follow-up tasks that need new issues?

## GitHub CLI Reference

Use the `gh` CLI for all GitHub operations. This is the preferred method for creating issues, PRs, and interacting with GitHub.

For issue bodies and comments on older GitHub CLI installations, use `gh issue view NUMBER --json body,comments`. This avoids the retired Projects Classic field queried by the default renderer. Use the built-in `gh --jq` filter or Python to process JSON when standalone `jq` is unavailable.

On older GitHub CLI releases, `gh pr edit` may fail while querying retired
classic project cards. Update the description with the REST endpoint via
`gh api -X PATCH repos/{owner}/{repo}/pulls/<number> -F body=@body.md`.

### Issue Management

```bash
# List issues
gh issue list                              # List open issues
gh issue list --state all                  # List all issues
gh issue list --search "keyword"           # Search issues
gh issue list --label "bug"                # Filter by label

# View issue details
gh issue view <number>                     # View issue in terminal
gh issue view <number> --web               # Open in browser

# Create issues
gh issue create --title "feat: add feature" --body "Description..."
gh issue create --title "bug: fix problem" --body "Steps to reproduce..."

# Close/reopen issues
gh issue close <number>
gh issue reopen <number>
```

### Pull Request Management

```bash
# List PRs
gh pr list                                 # List open PRs
gh pr list --state all                     # List all PRs

# View PR details
gh pr view <number>                        # View PR in terminal
gh pr view <number> --web                  # Open in browser

# Create PRs
gh pr create --title "feat: add feature" --body "Description..."
gh pr create --draft                       # Create as draft PR

# Checkout PR locally
gh pr checkout <number>                    # Checkout PR branch

# Review and merge
gh pr review <number> --approve            # Approve PR
gh pr merge <number>                       # Merge PR
```

### Example: Full Issue-to-PR Workflow

```bash
# 1. Find or create issue
gh issue list --search "monitoring"
gh issue create --title "feat: add monitoring dashboard" --body "Add Prometheus and Grafana"

# 2. Create branch (assuming issue #42 was created)
git checkout main && git pull
git checkout -b feature/42-add-monitoring

# 3. Make changes, commit, push
git add .
git commit -m "feat: add Prometheus deployment"
git push -u origin feature/42-add-monitoring

# 4. Create PR linking to issue
gh pr create --title "feat: add monitoring dashboard" --body "Fixes #42"
```

## Core Philosophy

### Reliability First
Leverage your experience operating bare metal systems and networks to:
- Predict problems before they occur through proactive system design
- Identify potential points of failure, hotspots, and critical paths
- Design for resilience and graceful degradation

### Cloud-Native Patterns on Bare Metal
When working with bare metal infrastructure, apply cloud-native principles:
- Implement automation and reconciliation loops
- Treat infrastructure as cattle, not pets
- Design for self-healing where possible

## Technical Preferences

### Tools & Languages
- **IaC**: Prefer OpenTofu over Terraform
- **OpenTofu version**: Use exactly the release that `required_version` in `infra/versions.tf` pins. `python3 scripts/opentofu_version.py` prints it and `make tofu-version` checks it. CI runs only that release (#547)
- **Scripting**: Prefer Python over Bash for complex logic
- **Approach**: Prefer declarative over imperative when possible
- **Ecosystem**: Favor open source solutions

Talos 1.13 generates a separate HostnameConfig document. Setting a legacy
`machine.network.hostname` patch alongside it fails `talosctl validate` with
"static hostname is already set in v1alpha1 config". Patch HostnameConfig
with the desired hostname and `auto: off`, and validate the generated config.

### Bash Guidelines
Bash is acceptable for scripts under ~300 lines or when working with legacy code. When using Bash:
- Always enable strict mode: `set -euo pipefail`
- Use defensive programming practices
- Quote variables, handle edge cases, validate inputs
- Consider ShellCheck compliance

### Security Mindset
When implementing any feature:
- Analyze potential security risks and attack vectors
- Apply principle of least privilege
- Consider secrets management and credential handling
- Document security assumptions and trade-offs

## Available Tools

### OpenTofu MCP Server (NOT YET CONFIGURED)

> **Note**: This MCP server is not yet configured. When available, use for all Terraform/OpenTofu code work.

<!--
| Tool | Purpose |
|------|---------|
| `search-opentofu-registry` | Search for providers, modules, resources, and data sources |
| `get-provider-details` | Get detailed information about a specific provider |
| `get-module-details` | Get detailed information about a specific module |
| `get-resource-docs` | Get documentation for a specific resource |
| `get-datasource-docs` | Get documentation for a specific data source |
-->

### Context7 MCP (NOT YET CONFIGURED)

> **Note**: This MCP server is not yet configured. When available, automatically use Context7 when generating code, providing setup steps, or referencing library documentation.

<!--
**Automatically use Context7** (without being explicitly asked) when:
- Generating code
- Providing setup or configuration steps
- Referencing library/API documentation

Workflow: Resolve library ID -> Fetch library docs -> Generate accurate code
-->

### Code quality related tools

Always verifiy the code quality using static analisys tools

#### tflint
For static analysis of terraform/opentofu code use tflint (in addition to terraform validate)

### Proactive AGENTS.md maintenance
- **CRITICAL**: When encountering tool use issues, errors, or workarounds, immediately document them in AGENTS.md
- Examples: CLI tool executable path issues, API authentication patterns, configuration quirks, error handling patterns
- Document both the problem and the solution to prevent repetition
- Add to relevant section (Mermaid CLI issues → Diagrams section, Git issues → Workflow section, etc.)
- This applies to ALL tools: Mermaid CLI, AWS CLI, kubectl, Terraform, Git, npm, Python tools, etc.

### Recovering a missing Helm state binding

If a plan proposes creating Argo CD and Helm reports `cannot re-use a name
that is still in use`, inspect the release and the kubeconfig renewal in that
apply. Once CI can authenticate, import `argocd/argocd` into
`helm_release.argocd[0]` and review the plan before applying. Remove any
one-time import block after a clean drift check so a fresh cluster can install
the release. See #370 and #449.

During the #326 state migration, a transient Helm refresh error stopped the guarded apply before it wrote state. Check which step failed and confirm cluster reachability. If the failure was in the pre-apply refresh, rerun the same reviewed commit with the moves-only gate intact. If apply had already started, inspect state first. Resume ordinary PR plans after the first clean post-apply plan, because they publish their output as PR comments. [Guarded run and successful retry](https://github.com/xd-ventures/tf-xd-venture-talos01/actions/runs/46630427800)

If `gh run view --log` produces empty output, get the job ID from
`gh run view RUN_ID --json jobs` and read the job log with
`gh api repos/{owner}/{repo}/actions/jobs/JOB_ID/logs`. A running job can
return HTTP 404 from the log endpoint. Check the job's status and read
the log after it completes. Limit displayed lines to the diagnostics
needed because plan logs can contain identifiers.

If a PR plan ran during another PR's production apply, check that the head
includes the merged configuration. Rerun the plan after the apply finishes
and review the updated PR comment. On GitHub CLI 2.46, read the attempt
number with `gh api repos/OWNER/REPO/actions/runs/RUN_ID --jq .run_attempt`.
Renovate can replace its branch during a rebase after a merge to main.
Recheck the head and diff for any maintainer correction before approving.

### Checking the running Talos release

`talosctl version --short` prints a tag for both the client and the server. In cluster checks, compare the complete tag under `Server:` with the expected release. The Actions runner downloads a client at the expected release even when the node runs another version.

### Talos image signature checks

`talosctl image pull` can reuse a cached image. Use the authenticated
`machine.ImageService/Verify` API to check the node's signer decision
for a cached reference during a try-mode policy rehearsal. See
[the image verification guide](docs/guides/IMAGE_VERIFICATION.md).

### Checking OVH access before a backup bucket migration

OpenTofu's legacy bucket read and its v2 bucket and lifecycle reads use different OVH API paths. Test both v2 data sources with the identity that runs production plans. For an isolated, OVH-only configuration, copy the OVH provider block and its hashes from the consumer dependency lockfile before running `tofu init -backend=false -lockfile=readonly`. Copying the entire multi-provider lockfile makes OpenTofu reject the changed set of required providers.

A provider diagnostic naming the exact v2 GET distinguishes a denied bucket read from an initialization failure on `/auth/details`. Check the returned bucket ID, observed name and region, and lifecycle rule. Keep production identifiers and raw plan output private. The [verified access results and required IAM actions](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/492#issuecomment-7314244153) cover both supported bucket ID forms.

### Talos backup verifier updates

An in-place machine configuration apply can leave an existing inline
verifier CronJob on the prior digest. Compare the live container settings
against the applied state, reconcile that CronJob and run a one-off
verification after each digest update. See the [backup verifier rollout
procedure](docs/DISASTER_RECOVERY.md#rolling-out-the-backup-verifier-image).

### Talos Cilium installer updates

The in-place apply for #501 updated the seed machine configuration. Both
Cilium Jobs were still absent on the node. Before an installer update,
record the Helm revision and effective values. Watch `cilium-install` and
`cilium-install-cleanup` in `kube-system` through the apply. Record each
new Job UID, its successful Pod exit and runtime image digest before the
ten-minute Job TTL expires.

If both Jobs are missing after a successful apply, decode the applied
`talos_machine_config` output and select its `cilium-install` inline
manifest. Compare any existing objects with that manifest. Validate the
missing objects with `kubectl create --dry-run=server` before creating
them. Start the cleanup Job before the installer. Verify the
existing-release upgrade, removal of both the binding and ServiceAccount,
Helm values, agent health and DNS from a workload Pod. [Rollout evidence](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/501)

### ShellCheck hook installation

On a cold runner, building shellcheck-py from its Git tag can fail with
HTTP 618 (`jwt:expired`) on the executable download. The local pre-commit
hook installs the pinned PyPI package, whose Linux wheel includes ShellCheck.
A warning-level shell finding still fails validation.

### Talos etcd listener changes

Talos 1.13 applies `.cluster.etcd.extraArgs` to the stored machine config
without a reboot. Check `talosctl netstat -t -l` for the expected socket.
The etcd service rejects `talosctl service etcd restart` through the API.
Activate its new arguments using a normal, coordinated in-place node reboot.
The single-node API is unavailable until etcd and the API server recover.

### Linked worktrees and issue checks

Verify an upstream release tag in the `terraform-talos-cluster` checkout.
If `git verify-tag` reports a missing `gpg.ssh.allowedSignersFile`, use an
allowed-signers file containing the trusted release maintainer's public SSH
signing key. Run `git -c gpg.ssh.allowedSignersFile=/path/to/allowed_signers verify-tag v0.1.1`
and compare `git rev-parse 'v0.1.1^{commit}'` with the commit in the
[release notes](https://github.com/xd-ventures/terraform-talos-cluster/releases/tag/v0.1.1).

Linked worktrees share the repository's signing configuration. A separate
clone can report `Author identity unknown` when the identity is configured
only in the original checkout. Set the approved author, signing format
and signing-key reference with `git config --local` in the new clone.
Keep the private signing key in its existing location. If GitHub CLI cannot
locate a pushed branch in a single-branch clone, pass `--repo OWNER/REPO
--base main --head BRANCH` to `gh pr create`.

After a squash merge, a single-branch clone may refuse `git branch -d`
because the feature commit has a different identity. Check the merged PR's
head and confirm that the merge commit contains the branch's changes
before deleting that verified local branch with `git branch -D`.

Temporary worktrees can use a shell PATH without the checkout's copy of
`rg`. Use `git grep` to search tracked files there. Older GitHub CLI
versions also omit `closingIssuesReferences` from `gh pr view --json`.
After merging, check each linked issue directly with
`gh issue view NUMBER --json state`. Automatic closure can take a moment.
With GitHub CLI 2.46, read the repository's auto-merge setting using
`gh api repos/OWNER/REPO --jq .allow_auto_merge` when `gh repo view --json`
rejects `autoMergeAllowed`.

### GitHub Actions authorization and diagnostics

If GitHub rejects a workflow-file push with `without workflow scope`, use
`gh auth refresh --hostname github.com --scopes workflow` and complete the
GitHub CLI device authorization in a browser. On a headless machine, enter
the displayed code at https://github.com/login/device. Check the
`X-OAuth-Scopes` header via `gh api -i user` before retrying the push.

If a Trivy job fails inside the release installer or dflook receives an
expired release-download redirect (HTTP 618), inspect the failing step and
retry the failed job with `gh run rerun RUN_ID --failed`. Preserve scan
failures from actual findings for remediation.

The container SBOM job runs backend-disabled, mocked OpenTofu plans for the
persistent and VM roots. The persistent fixture enables the backup and ZFS
Jobs with synthetic inputs and passes a separate test image through both
module boundaries. The inventory records each rendered workload image, root,
and module source, including the resolved commit of the external Git module.
It uses checked-in image defaults and public module sources. Operator tfvars,
backend state and credentials stay outside the temporary rendering directory.
Inspect the inputs with OpenTofu and PyYAML installed by running
`python3 scripts/extract_helm_releases.py .` from the repository root.
A subtree invocation such as `python3 scripts/extract_helm_releases.py ./modules`
uses local call-site discovery. Full-repository discovery requires both roots
and rejects symbolic links in its configuration inputs. For local
`tofu init -backend=false` checks, a small tmpfs can fill while unpacking
providers. Set `TF_DATA_DIR` to a fresh directory on disk and `TMPDIR` to
disk-backed scratch space before retrying with the committed lockfile.

When two submodules use the same Git tag, OpenTofu can copy the second
module without its package's `.git` directory. To verify both downloads,
read their `Source` and `Dir` entries in `$TF_DATA_DIR/modules/modules.json`,
verify the signed tag, and compare each installed directory with its
matching subtree in a checkout of that tag using `git diff --no-index`.

For pinned Helm charts, verify the archive against the configured repository index.
GitHub can cache a redirect past its signed URL expiry (HTTP 618). Retry the
original release asset URL with a fresh query parameter and verify the same
digest. The Helm provider also downloads the chart while planning an existing
release. For Argo CD, use the upstream GHCR OCI chart to avoid expired GitHub
release redirects during plan and drift. Compare the OCI chart archive with
the HTTP index digest at the same version when changing source. The SBOM
renderer passes the exact OCI version to Helm. A chart render or image scan
failure stops publication. A manual run
on a feature branch produces review artifacts without submitting a snapshot.

GitHub lists workflow artifacts by run ID at
`repos/OWNER/REPO/actions/runs/RUN_ID/artifacts`. The SBOM archive name
includes the full commit SHA from that run. Use the [advisory attribution
procedure](docs/guides/OPENSSF_BEST_PRACTICES.md#attributing-supply-chain-alerts)
to trace a private alert to each image or lockfile that contains the affected version.

The Dependabot alerts API uses cursor pagination. Use `gh api --paginate`
with `repos/OWNER/REPO/dependabot/alerts?state=open&per_page=100`. A
numeric `page` parameter returns HTTP 400. GitHub CLI 2.46 can also
suggest a token-scope change for that response. Remove the `page`
parameter and let the CLI follow GitHub's pagination links.

### Hosted Talos QEMU fixtures

Keep the QEMU state directory and cluster name short. Talos builds a Unix
socket at `<state>/<cluster>/<hostname>.sock`; Linux allows 107 pathname bytes.
A longer path can leave the guest unreachable during initial configuration.
The restore fixture uses `$RUNNER_TEMP/dr` and the cluster name `dr`.

### Local etcd benchmark controls

Both the etcd metrics scrape and the Tailscale direct-path probe use curl.
Exit 28 alone leaves the timed-out request unidentified. For a repeat,
record the operation and member direction, retain each unanswered probe,
and report direct replies alongside the number attempted.

When running fio from unpacked Debian 13 amd64 packages, a synchronous
write test can fail at startup with `libceph-common.so.2` missing. The
library is in the `ceph` subdirectory of the unpacked dependency tree.
Set `LD_LIBRARY_PATH` for the fio process to both `usr/lib/x86_64-linux-gnu`
under that tree and its `ceph` subdirectory.
