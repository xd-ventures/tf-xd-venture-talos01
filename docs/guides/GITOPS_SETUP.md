# GitOps Setup (dflook workflows)

Implementation of [ADR-0014](../adr/0014-tacos-selection.md): plan-on-PR,
apply-on-merge, and scheduled drift detection via
[dflook/terraform-github-actions](https://github.com/dflook/terraform-github-actions)
(`tofu-*` actions), with state on OVH Object Storage using native S3 locking
(`use_lockfile`, see #278).

## Workflows

| Workflow | Trigger | What it does |
|----------|---------|--------------|
| `tofu-plan.yml` | PRs to `main` | Posts/updates the `tofu plan` as a PR comment |
| `tofu-apply.yml` | Push to `main` (`*.tf`, `templates/`, lockfile) | Applies the plan approved on the merged PR; **fails if the plan changed since review** — re-run after re-approval |
| `tofu-drift.yml` | Daily 06:30 UTC + manual | `tofu-check`; on drift opens/updates a `drift`-labeled issue, auto-closes it when drift clears |

`tofu-apply` and `tofu-drift` share the `tofu-state-ops` concurrency group
(`cancel-in-progress: false`) so state-mutating operations are serialized at
the CI level — belt-and-braces on top of the native S3 lock.

## OpenTofu version

`required_version` in [`infra/versions.tf`](../../infra/versions.tf) pins one
exact OpenTofu release, and every CI job runs that release (#547):

- dflook's plan, apply and drift actions read the pin themselves. Given a
  range, they take the newest matching release without a pull request, so the
  value must stay a bare `X.Y.Z`.
- Every job that runs OpenTofu calls
  [`setup-pinned-opentofu`](../../.github/actions/setup-pinned-opentofu/action.yml).
  It reads the pin with `scripts/opentofu_version.py` and fails unless the pin
  is a published, stable OpenTofu release. It then installs that release and
  confirms the installed version. Without this check, dflook would quietly
  use another version for a pin it cannot find.
- `scripts/tests/test_opentofu_version.py` guards this setup. It fails when
  a committed file adds a second version source, when a workflow or local
  action installs or selects OpenTofu another way, when a job can run OpenTofu
  before the action or skip it, when a workflow that uses the action stops
  running on pull requests that change the pin, or when the Renovate rule
  below stops matching the pin, stops looking it up in OpenTofu's releases,
  is disabled, may automerge, drops its three-day wait or stops being the last
  package rule.

### Upgrading

Renovate opens an "update opentofu" pull request that changes only
`required_version`. It waits three days after a release and never merges on
its own. These checks run the new release on that pull request:

- **Pre-commit Checks** validates every root and module.
- **Tofu Plan** plans production.
- **SBOM Generation** runs `tofu test`, and **VM Cilium bootstrap** runs
  `tofu console`.

Of these, the ruleset requires only Pre-commit Checks. Merge only after every
check passes and the plan shows no unexpected changes.

After the merge, Tofu Apply and the next drift check run the new release. If
the plan is empty, Tofu Apply changes nothing. Otherwise it applies only the
plan reviewed on the pull request.

Other open pull requests that change infrastructure were planned with the
previous release. Before merging one, fetch main, bring the branch up to date
and push: `git fetch origin`, then `git merge origin/main` and `git push`, or
`git rebase origin/main` and `git push --force-with-lease`. The new push runs
Tofu Plan on a fresh merge commit with the new release. Re-running the old
Tofu Plan run is not enough, because a re-run checks out the same merge commit
and therefore the old pin. Tofu Apply refuses a plan that no longer matches
the one on the pull request. Renovate rebases its own pull requests on its
next run after main moves.

To roll back, revert the pull request and check the next plan, then bring the
other open infrastructure pull requests up to date with main again. Renovate
proposes the same release again after the revert, because a merged pull
request does not stop it. Close that pull request without merging, and
Renovate skips the release until a newer one appears.

### Local runs

Use exactly the pinned release: `python3 scripts/opentofu_version.py` prints
it, and `make tofu-version` checks the installed `tofu`. OpenTofu 1.11 and
older refuse `init`, `validate`, `plan` and `apply` in `infra/` with
"Unsupported OpenTofu Core version" unless they are the pinned release.
OpenTofu 1.12 and later no longer enforce `required_version` from `.tf` files,
so:

- `make init`, `make validate`, `make plan` and `make apply` run
  `make tofu-version` first.
- Before running `tofu` directly, run `make tofu-version` from the repository
  root, or `make -C .. tofu-version` from `infra/`.
- The pre-commit `terraform_validate` hook runs the first `tofu` on `PATH`.
- `make kubeconfig` and `make talosconfig` skip the check. Use the pinned
  release for them too: a release whose S3 backend differs from the one that
  ran `tofu init` stops with "Backend initialization required".

## Enabling (operator checklist)

The workflows are **inert until you flip the switch**: every job is gated on
`vars.GITOPS_ENABLED == 'true'`.

1. Populate the **`production` environment secrets** (Settings → Environments
   → production → Secrets):

   | Secret | Content |
   |--------|---------|
   | `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | S3 credentials for the state bucket — create a **dedicated least-privilege user** scoped to the bucket, not your personal keys. `scripts/rotate-s3-credentials.py` provisions/rotates and pushes these two automatically without exposing the secret. |
   | `BACKEND_TFVARS` | Verbatim contents of your local `backend.tfvars` |
   | `TERRAFORM_TFVARS` | Verbatim contents of your local `terraform.tfvars` (keep in sync when you change it!) |
   | `OVH_APPLICATION_KEY` / `OVH_APPLICATION_SECRET` / `OVH_CONSUMER_KEY` | OVH API credentials (see the [BYOI guide](OVH_BYOI_GUIDE.md#required-api-permissions) for the minimum access rules) |
   | `TAILSCALE_OAUTH_CLIENT_ID` / `TAILSCALE_OAUTH_CLIENT_SECRET` | OAuth client with `auth_keys` + `devices:read` + `devices:core`; must own `tag:ci` (used by the runners) and `tag:k8s-cluster` |
   | `SHODAN_API_KEY` | Shodan API key (mapped to `TF_VAR_shodan_api_key`) |

2. Set **repository variables** (Settings → Variables):

   | Variable | Value |
   |----------|-------|
   | `OVH_ENDPOINT` | `ovh-eu` |
   | `GITOPS_ENABLED` | `true` (the master switch — set this **last**) |

3. Configure the **tailnet ACL** for the CI runners (they join as `tag:ci`).
   Two entries are required — CI is otherwise blocked by the zero-trust
   policy even though the node firewall allows the whole tailnet CIDR:

   - **Tag ownership** — so the OAuth client can mint `tag:ci` keys:
     ```jsonc
     "tagOwners": {
         "tag:k8s-cluster": ["tag:terraform"],
         "tag:ci":          ["tag:terraform"],  // same owner as tag:k8s-cluster
     }
     ```
   - **Access grant** — so `tag:ci` runners can reach the cluster APIs
     (Talos 50000, Kubernetes 6443). Without this, `cluster-checks` and any
     GitOps apply that pushes machine config hang until timeout:
     ```jsonc
     "acls": [
         {
             "action": "accept",
             "src": ["tag:ci"],
             "dst": ["tag:k8s-cluster:50000", "tag:k8s-cluster:6443"]
         }
     ]
     ```
   (Note: `tofu plan`/`apply` of an *unchanged* config never dials the node —
   the machine config is computed from variables — so the pipeline appears
   healthy without this grant; the checks that actually connect will not.)

4. Recommended: add a **deployment protection rule** on the `production`
   environment (required reviewer = you) if you want a manual gate before
   apply/drift runs touch the cluster.

These are the same credentials `cluster-checks.yml` needs (#258) — if you
enable GitOps, finishing the cluster-checks environment (plus its
`TALOSCONFIG`/`KUBECONFIG` secrets and `CHECK_*` variables) is marginal
extra work.

## Caveats

- **Public repo, public logs**: plan/drift output on *changes* can include
  infrastructure identifiers — tracked in #282 with mitigation options (the
  TAP redaction from #237 covers cluster-checks, not OpenTofu's own plan
  rendering). Drift runs with no drift print no diff, so steady-state
  exposure is nil.
- **Fork PRs get no plan** — GitHub withholds secrets from fork workflows.
- **`TERRAFORM_TFVARS` drift**: the secret is a copy of your gitignored
  tfvars; if you change the local file, update the secret or CI will plan
  against stale values.
- **Tailscale**: runners join the tailnet as ephemeral `tag:ci` nodes (same
  pattern as cluster-checks) because the Talos/K8s APIs are only reachable
  over Tailscale with the firewall enabled.
- **In-place upgrades not wired**: `upgrade_mode = "upgrade"` (#210) runs
  `talosctl upgrade` via local-exec, and the apply runner has no talosctl or
  talosconfig — run version-bump applies locally while in upgrade mode, or
  extend `tofu-apply.yml` first.
- Rollback: set `GITOPS_ENABLED` to `false` — all three workflows skip.
