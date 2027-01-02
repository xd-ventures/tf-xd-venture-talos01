# Talos Kubernetes Cluster on OVH Bare Metal

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![PR Validation](https://github.com/xd-ventures/tf-xd-venture-talos01/actions/workflows/pr-validation.yml/badge.svg?event=pull_request)](https://github.com/xd-ventures/tf-xd-venture-talos01/actions/workflows/pr-validation.yml)
[![CodeQL](https://github.com/xd-ventures/tf-xd-venture-talos01/actions/workflows/codeql.yml/badge.svg)](https://github.com/xd-ventures/tf-xd-venture-talos01/actions/workflows/codeql.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/xd-ventures/tf-xd-venture-talos01/badge)](https://scorecard.dev/viewer/?uri=github.com/xd-ventures/tf-xd-venture-talos01)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/12196/badge)](https://www.bestpractices.dev/en/projects/12196/passing)
[![OpenTofu](https://img.shields.io/badge/OpenTofu-exact%20pin-blue.svg)](infra/versions.tf)

This repository deploys and operates a single-node Talos Kubernetes cluster on an OVH dedicated server using OpenTofu.

## Features

- **Immutable OS**: Talos Linux - secure, minimal, API-managed Kubernetes OS
- **Modern Networking**: Cilium CNI with eBPF dataplane, kube-proxy replacement, and Hubble observability
- **Operator access** uses Tailscale for the Talos and Kubernetes APIs. The deployed host firewall blocks public access to both.
- **Data Redundancy**: ZFS mirror for persistent storage across NVMe drives
- **GitOps Ready**: ArgoCD integration for application deployment
- **Automated Bootstrapping**: Single `tofu apply` provisions the cluster, including ZFS pool creation (when enabled)

The persistent cluster runs on one dedicated server with `upgrade_mode = "upgrade"`. OpenTofu stages Talos version and extension changes in place, preserving etcd and ZFS across the reboot. The consumer default for new deployments, `reinstall`, reprovisions the disks. Check the current mode and the planned actions before changing either the image or mode. [Upgrade lifecycle](docs/adr/0013-upgrade-lifecycle-architecture.md) · [Operations runbook](docs/OPERATIONS_RUNBOOK.md)

The production root under `infra/` consumes the signed `v0.1.1` Talos core and OVH bare-metal adapter. Its local wrapper supplies storage and backup configuration. The consumer VM root and upstream Public Cloud examples have separate state and test roles. [Signed release](https://github.com/xd-ventures/terraform-talos-cluster/releases/tag/v0.1.1) · [Consumer wrapper](modules/talos-cluster/main.tf) · [Architecture and test coverage](docs/ARCHITECTURE.md)

OpenEBS ZFS LocalPV keeps volumes on the server's mirror. Recovery after losing that server uses encrypted etcd snapshots in OVH Object Storage and offsite copies in Backblaze B2, including filesystem claims with a successful export. The recovery runbook records the restore drills. Persistent HA waits for a workload, second-worker or renewal trigger, a rehearsed restore and a passing fabric benchmark. Longhorn requires at least two workers on a low-latency, same-provider storage network. [Recovery runbook](docs/DISASTER_RECOVERY.md) · [Migration gate](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/341) · [Storage decision](docs/adr/0018-backup-restore-and-disaster-recovery.md)

## Architecture Overview

```mermaid
flowchart TD
    root["Persistent consumer · infra/"] --> wrapper["Local wrapper · modules/talos-cluster/"]
    subgraph upstream["Signed module release"]
        core["talos-core"]
        adapter["node-ovh-baremetal"]
    end
    wrapper --> core
    wrapper --> adapter
    core -->|Machine config and disk image URL| adapter
    adapter -->|OVH provisioning| host["One OVH dedicated server"]
    core -->|Bootstrap and live configuration| host
    host -->|Encrypted etcd snapshots| ovh["OVH backup bucket"]
    ovh -->|Daily offsite copy| b2["Backblaze B2"]
    host -->|Filesystem PV exports via Offsite Backup| b2
```

The architecture guide covers the node's network and disk layout, the separate VM test root and the module's protected test environments. [Architecture guide](docs/ARCHITECTURE.md)

## Quick Start

### Prerequisites

- [OpenTofu](https://opentofu.org/): the exact release pinned in [`infra/versions.tf`](infra/versions.tf), which CI also runs ([OpenTofu version](docs/guides/GITOPS_SETUP.md#opentofu-version)). The modules stay Terraform-compatible, but this root runs on OpenTofu.
- OVH account with API credentials
- Tailscale account with OAuth client (see [ADR-0008](docs/adr/0008-tailscale-authentication-strategy.md))
- Existing OVH dedicated server

> **Cost & Hardware**: Talos requires a minimum of 2 CPU cores, 2 GiB RAM, and 10 GiB disk for a control plane node — modest hardware is sufficient for playground or homelab use. [OVH Eco servers](https://eco.ovhcloud.com/en-ie/) offer budget-friendly dedicated servers starting from ~10 EUR/month (Kimsufi, limited availability) or ~30 EUR/month (So You Start). [Tailscale](https://tailscale.com/pricing/) is free for personal use.

### 1. Configure Credentials

#### OVH API

Create API credentials at [api.ovh.com/createToken](https://api.ovh.com/createToken). Grant the access rules listed in the [OVH BYOI guide](docs/guides/OVH_BYOI_GUIDE.md#required-api-permissions) (read/update server, trigger reinstall, monitor tasks):

```bash
export OVH_ENDPOINT="ovh-eu"
export OVH_APPLICATION_KEY="your-app-key"
export OVH_APPLICATION_SECRET="your-app-secret"
export OVH_CONSUMER_KEY="your-consumer-key"
```

> [!TIP]
> Instead of exporting variables manually, copy [`.env.example`](.env.example) to `.env`
> and load it with [direnv](https://direnv.net/). `.env` is gitignored.

#### Tailscale OAuth

This project uses a [Tailscale OAuth client](https://tailscale.com/kb/1215/oauth-clients) for automated device registration (see [ADR-0008](docs/adr/0008-tailscale-authentication-strategy.md) for rationale).

**Setup steps:**

1. **Configure ACL tags** — add [tag ownership](https://tailscale.com/kb/1068/acl-tags) to your tailnet policy file so the OAuth client can assign tags to devices:
   ```json
   {
     "tagOwners": {
       "tag:k8s-cluster": ["tag:terraform"],
       "tag:terraform": []
     }
   }
   ```
2. **Create an OAuth client** — in the Tailscale admin console under [Settings > OAuth clients](https://login.tailscale.com/admin/settings/oauth), create a credential with scopes:
   - `auth_keys` (required) — generate pre-auth keys for device registration
   - `devices:read` (recommended) — discover the node's Tailscale IP for management API access
   - `devices:core` (recommended) — automatically remove the stale device record during a
     reinstall ([#156](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/156)); without
     it, the first reinstall with a stale device fails with a 403 and you must delete the old
     device from the admin console by hand
3. **Export credentials:**
   ```bash
   export TAILSCALE_OAUTH_CLIENT_ID="your-client-id"
   export TAILSCALE_OAUTH_CLIENT_SECRET="tskey-client-xxx"
   ```

> [!NOTE]
> Without `devices:read`, automatic Tailscale IP discovery is disabled and you must
> manage the node's Tailscale IP manually. See [ADR-0008](docs/adr/0008-tailscale-authentication-strategy.md) for full scope details.

See the [Tailscale Terraform provider docs](https://tailscale.com/kb/1210/terraform-provider) for more on provider authentication.

### 2. Configure Variables

Run the OpenTofu and tfvars commands below from `infra/`. Run `make` targets from the repository root. The sample pins Talos `v1.13.5` and Kubernetes `1.36.2` together. Check the support matrix for the target Talos release when changing either version. [Consumer sample](infra/terraform.tfvars.example) · [Talos 1.13 support matrix](https://docs.siderolabs.com/talos/v1.13/getting-started/support-matrix)

```bash
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with your values
```

Key variables:
```hcl
ovh_subsidiary     = "FR"                    # OVH subsidiary where the server was ordered
cluster_name       = "talos-cluster"         # Cluster name
tailscale_hostname = "talos-cluster"         # Tailscale hostname
tailscale_tailnet  = "tail12345"             # Your tailnet name
```

### 3. Deploy

```bash
# Configure backend (see "Remote State" section below)
cp backend.tfvars.example backend.tfvars
# Edit backend.tfvars with your bucket, region, and endpoint

make -C .. tofu-version    # tofu must be the release infra/versions.tf pins
tofu init -backend-config=backend.tfvars

# Import your existing dedicated server into state (one-time step).
# Find the service name (e.g. ns1234567.ip-10-20-30.eu) in the OVH control
# panel or via: GET /dedicated/server on api.ovh.com/console
tofu import module.talos.module.node.ovh_dedicated_server.this <service_name>

tofu plan
tofu apply
```

> [!IMPORTANT]
> Skipping the import makes `tofu apply` try to **order a new dedicated server**
> instead of reinstalling your existing one — the resource manages an existing
> server and must be imported into fresh state first.

### 4. Access the Cluster

```bash
# Save client credentials in a private operator directory
umask 077
tofu output -raw kubeconfig > kubeconfig
export KUBECONFIG=$PWD/kubeconfig

# Verify access (via Tailscale)
kubectl get nodes

# Save talosconfig for node management
tofu output -raw talosconfig > talosconfig
export TALOSCONFIG=$PWD/talosconfig
```

## Deployment Demo

<details>
<summary><strong>Example first deployment</strong></summary>

The exact actions depend on enabled features. After importing the dedicated server and reviewing the plan, selected resource addresses on a first deployment with Tailscale enabled look like this:

```console
module.talos.module.node.ovh_dedicated_server.this: Refreshing state...
module.talos.module.core.talos_machine_secrets.this: Creating...
module.talos.module.core.talos_image_factory_schematic.class["baremetal"]: Creating...
module.talos.module.core.tailscale_tailnet_key.node["seed"]: Creating...
module.talos.module.node.ovh_dedicated_server_reinstall_task.this: Creating...
module.talos.module.core.talos_machine_bootstrap.seed: Creating...
module.talos.module.core.talos_cluster_kubeconfig.this: Creating...
```

```console
$ tofu output -raw kubeconfig > kubeconfig && chmod 600 kubeconfig
$ export KUBECONFIG=$PWD/kubeconfig

$ kubectl get nodes -o wide
NAME           STATUS   ROLES           AGE   VERSION   INTERNAL-IP   OS-IMAGE
talos-cluster  Ready    control-plane   2m    v1.35.0   100.64.1.42   Talos (v1.12.3)

$ kubectl get pods -n kube-system
NAME                                       READY   STATUS      RESTARTS   AGE
cilium-operator-6f4d8b7c95-xk2mp          1/1     Running     0          90s
cilium-rn7kq                               1/1     Running     0          90s
coredns-5c5d6b8b7f-abcde                  1/1     Running     0          90s
hubble-relay-7f9d8c6b5d-fg2h1             1/1     Running     0          60s
kube-apiserver-talos-cluster               1/1     Running     0          2m
kube-controller-manager-talos-cluster      1/1     Running     0          2m
kube-scheduler-talos-cluster               1/1     Running     0          2m
zfs-pool-setup-abc12                       0/1     Completed   0          60s

$ kubectl logs -n kube-system job/zfs-pool-setup
=== ZFS Pool Setup ===
Pool: tank | Mount: /var/mnt/data
Creating partition 3 on /dev/nvme0n1...
Creating partition 1 on /dev/nvme1n1...
Creating ZFS pool 'tank' with mirror: /dev/nvme0n1p3 /dev/nvme1n1p1
=== ZFS Pool Created ===
  pool: tank
 state: ONLINE
config:

	NAME           STATE     READ WRITE CKSUM
	tank           ONLINE       0     0     0
	  mirror-0     ONLINE       0     0     0
	    nvme0n1p3  ONLINE       0     0     0
	    nvme1n1p1  ONLINE       0     0     0

errors: No known data errors
```

The console transcript is from an earlier Talos v1.12.3 deployment. Its IPs and hostnames are sanitized. The initial deployment took about 15 minutes, mostly for the OVH server reinstall.

</details>

## Post-Installation: ZFS Setup

ZFS pool creation is **automated** when `zfs_pool_enabled = true`. An inline manifest Job runs during bootstrap to partition the disks and create the mirror pool. No manual intervention is needed.

```hcl
# In terraform.tfvars:
zfs_pool_enabled = true
zfs_pool_disks = [
  { device = "/dev/nvme0n1", partition = 3 },  # Remaining space on OS disk
  { device = "/dev/nvme1n1", partition = 1 },  # First partition on data disk
]
```

Verify the pool after deployment:

```bash
kubectl logs -n kube-system job/zfs-pool-setup
```

Once created, the pool is automatically imported on every boot by the `ext-zpool-importer` service. See [ADR-0004](docs/adr/0004-storage-strategy.md) for the full storage strategy.

## Directory Structure

```
.
├── infra/                     # Consumer root, backend, provider config, Argo CD and backup storage
│   └── clusters/vm-e2e/        # Disposable OVH Public Cloud cluster with separate state
├── modules/talos-cluster/      # Compatibility wrapper for the signed core and OVH adapter
│   └── templates/              # Consumer-owned ZFS and etcd backup manifests
├── modules/talos-cluster-vm/   # Multi-node OpenStack VM fixture
├── gitops/                    # Kubernetes applications and storage configuration
├── scripts/                   # Cluster checks, rescue and verification tools
├── docs/                      # Decisions, operations and disaster recovery
└── Makefile                   # Run from the repository root
```

## Security Model

| Access Type | Method | Ports |
|------------|--------|-------|
| Admin (kubectl, talosctl) | Tailscale VPN | 6443, 50000 |
| Public Services | Cloudflare Tunnel (planned) | 443 |
| Public Internet | Blocked by firewall | - |

> [!WARNING]
> The firewall is **disabled by default** so you can verify Tailscale connectivity before cutting public access — enabling it prematurely locks you out (recovery requires iKVM or rescue mode). While disabled, the Talos API (port 50000) and Kubernetes API (port 6443) are exposed on the public internet. Enable the firewall as soon as Tailscale connectivity is verified.

Once enabled, the firewall rules are baked into the config drive and active from the very first boot of the reinstalled node — there is no post-boot exposure window.

Enable the firewall after verifying Tailscale connectivity:

```bash
# 1. Verify Tailscale access works (kubectl/talosctl via the ts.net endpoint)
kubectl get nodes

# 2. Enable the firewall (triggers a reinstall)
# Set enable_firewall = true in terraform.tfvars
make -C .. tofu-version    # tofu must be the release infra/versions.tf pins
tofu apply

# 3. Verify: public-IP checks should FAIL, Tailscale checks should SUCCEED
tofu output firewall_verification_commands
```

## Remote State

The S3 backend is active by default. Environment-specific values (bucket, region, endpoint) are supplied via a `-backend-config` file so nothing sensitive is committed to the repository.

The production OpenTofu state lives in OVH Object Storage. The offsite workflow also copies an encrypted recovery bundle to Backblaze B2 for use during provider loss. [Off-provider recovery](docs/DISASTER_RECOVERY.md#scenario-8-full-loss-recovery-from-the-off-provider-copy-ovh-gone)

### Setup

```bash
# 1. Copy and fill in backend config
cp backend.tfvars.example backend.tfvars
# Edit: set bucket name, region, and endpoint for your provider

# 2. Set credentials via environment variables
export AWS_ACCESS_KEY_ID="<your-access-key>"
export AWS_SECRET_ACCESS_KEY="<your-secret-key>"

# 3. Initialize with backend, using the release infra/versions.tf pins
make -C .. tofu-version
tofu init -backend-config=backend.tfvars
```

See [ADR-0006](docs/adr/0006-remote-state-backend.md) for the decision rationale and [ADR-0010](docs/adr/0010-terraform-state-migration-to-ovh-object-storage.md) for the full migration guide.

### Contributors

Contributors don't need backend credentials. Use `-backend=false` to skip remote state:

```bash
make -C .. tofu-version     # tofu must be the release infra/versions.tf pins
tofu init -backend=false    # works without any credentials
tofu validate               # validate HCL syntax
tofu fmt -check             # check formatting
```

## Upgrades

### OpenTofu release

Renovate proposes each OpenTofu upgrade as a pull request that changes the exact pin in `infra/versions.tf`, and that pull request's checks run the new release. Merge it only after every check passes and the plan shows no unexpected changes. Then bring other open infrastructure pull requests up to date with main, so that they plan with the new release, and install the same release locally. [Upgrading OpenTofu](docs/guides/GITOPS_SETUP.md#upgrading)

### Module release

Verify the signed upstream tag and review the release diff. Update both exact Git source references in the wrapper in one consumer PR. Check the production plan for the expected changes, particularly the reinstall trigger and machine secrets. After the approved apply, verify the affected workload and scheduled drift. The consumer uses Git sources today. The rollout guide gives the three source lookups to verify after v1 registry publication. [Consumer wrapper](modules/talos-cluster/main.tf) · [v0.1.1 release rollout](https://github.com/xd-ventures/tf-xd-venture-talos01/pull/527) · [Registry source verification](docs/guides/MODULE_ROLLOUT.md#verify-the-published-registry-sources)

### Talos version or extensions

For the deployed node, change `talos_version` or `talos_extensions` in the protected consumer inputs. Schedule the single-node outage, verify backups, and review a saved plan from the operator environment with `talosctl` and tailnet access. The expected in-place path replaces the upgrade resource. A planned OVH reinstall requires a separate disk-recovery decision. The runbook gives the exact plan checks, apply command and post-reboot verification. [Talos upgrade procedure](docs/OPERATIONS_RUNBOOK.md#talos-version-upgrade)

### Configuration Updates (no reinstall)

OpenTofu applies inline-manifest changes to the node's Talos machine configuration. For Cilium, also verify the running agent version. A healthy DaemonSet and a TTL-cleaned installer Job can coexist with an older Helm release. [In-place Cilium recovery](docs/OPERATIONS_RUNBOOK.md#recover-a-cilium-version-mismatch)

> [!NOTE]
> For the adopted server, the adapter ignores the legacy trigger entries for cluster endpoint SANs and the derived host entry. Check the full plan for any other changes requiring a reinstall. [BYOI trigger rules](docs/guides/OVH_BYOI_GUIDE.md#what-triggers-a-reinstall)

## Troubleshooting

### Server Not Responding

```bash
# Check server status via OVH API
./scripts/ovh-server-status.sh

# Boot to rescue mode for debugging
./scripts/ovh-rescue-boot.sh
```

### Visual Console Debugging (iKVM)

When the server is unreachable over the network (boot failure, kernel panic, misconfigured networking), use the [ovh-ikvm-mcp](https://github.com/xd-ventures/ovh-ikvm-mcp) tool to capture screenshots of the server's physical console. This gives Claude Code (or any MCP-capable LLM) direct visual access to what's on screen.

**Setup (pick one):**

```bash
# Option A: Docker (recommended)
docker run --rm \
  -e OVH_ENDPOINT=eu \
  -e OVH_APPLICATION_KEY="your-app-key" \
  -e OVH_APPLICATION_SECRET="your-app-secret" \
  -e OVH_CONSUMER_KEY="your-consumer-key" \
  -p 3001:3001 \
  ghcr.io/xd-ventures/ovh-ikvm-mcp:latest

# Option B: Bun (local)
git clone https://github.com/xd-ventures/ovh-ikvm-mcp.git ~/ovh-ikvm-mcp
cd ~/ovh-ikvm-mcp && bun install
export OVH_ENDPOINT="eu"
export OVH_APPLICATION_KEY="your-app-key"
export OVH_APPLICATION_SECRET="your-app-secret"
export OVH_CONSUMER_KEY="your-consumer-key"
bun start
```

> [!NOTE]
> The OVH API credentials require additional IPMI permissions beyond what this project needs.
> Request them when creating your consumer key — see the [ovh-ikvm-mcp README](https://github.com/xd-ventures/ovh-ikvm-mcp#ovh-api-credentials) for the exact access rules.

The project includes a `.mcp.json` that auto-registers the iKVM server with Claude Code. Once the server is running on `localhost:3001`, ask Claude to take a screenshot:

```
Take a screenshot of the server console using the ikvm MCP and tell me what you see.
```

### Tailscale Connection Issues

```bash
# Verify node is in your tailnet
tailscale status

# Test direct connectivity
TSIP=$(dig +short <hostname>.ts.net)
tailscale ping $TSIP
```

### Cluster Health

```bash
# Check Talos services
talosctl --endpoints $TSIP service

# Check Kubernetes components
talosctl --endpoints $TSIP health
```

## Documentation

- [Documentation Index](docs/README.md)
- [Architecture Overview](docs/ARCHITECTURE.md)
- [Operations Runbook](docs/OPERATIONS_RUNBOOK.md)
- [Disaster Recovery](docs/DISASTER_RECOVERY.md)
- [Secret Rotation](docs/SECRET_ROTATION.md)
- [Testing Strategy](docs/TESTING_STRATEGY.md)
- [OVH BYOI Guide](docs/guides/OVH_BYOI_GUIDE.md)
- [Console Access](docs/guides/CONSOLE_ACCESS.md)
- [Architecture Decision Records](docs/adr/README.md)

## Contributing

Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for setup instructions, workflow, and guidelines.

For AI agents, see [AGENTS.md](AGENTS.md) for detailed workflow instructions.

## References

- [Talos 1.13 documentation](https://docs.siderolabs.com/talos/v1.13/getting-started/getting-started)
- [Cilium Documentation](https://docs.cilium.io/)
- [OVH BYOI Guide](https://help.ovhcloud.com/csm/en-dedicated-servers-bringyourownimage)
- [Tailscale Documentation](https://tailscale.com/kb/)
