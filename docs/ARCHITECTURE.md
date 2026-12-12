# Architecture Overview

The persistent cluster runs on one OVH dedicated server. The consumer owns its backend, provider configuration, Argo CD, Shodan monitoring and backup storage. The reusable module owns Talos configuration and node provisioning. Three OpenTofu configurations exercise different parts of this architecture.

| Configuration | Module and ownership | What its results establish |
|---|---|---|
| [Persistent consumer](../infra/main.tf) | The [local wrapper](../modules/talos-cluster/main.tf) supplies storage and backup manifests to the signed `talos-core` and provisions the server through `node-ovh-baremetal` at the same tag. | Production plans, applies, cluster checks and scheduled drift cover the deployed single node. |
| [Consumer VM test root](../infra/clusters/vm-e2e/main.tf) | This repository's [OpenStack VM module](../modules/talos-cluster-vm) has its own implementation and state. | Its disposable clusters exercise the consumer's VM configuration. |
| [Upstream Public Cloud examples](https://github.com/xd-ventures/terraform-talos-cluster/tree/main/examples) | The module repository's single-node and three-control-plane examples share a [fixture](https://github.com/xd-ventures/terraform-talos-cluster/tree/main/fixtures/publiccloud), the `node-ovh-publiccloud` adapter and an isolated e2e backend. | The protected workflow tests the exact revision under review. Live [install and teardown](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/331) and [staged upgrades](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/334) await passing OVH runs. |

The original `v0.1.0` cutover moved eleven state addresses. The apply, cluster checks and first scheduled drift check all passed. A later consumer PR advanced both source pins to the signed `v0.1.1` release and applied it in production. Review subsequent tag changes together in the consumer PR and inspect the production plan for resource or reinstall-trigger changes. [Cutover apply](https://github.com/xd-ventures/tf-xd-venture-talos01/actions/runs/46630427800) · [Cluster checks](https://github.com/xd-ventures/tf-xd-venture-talos01/actions/runs/46631014576) · [Scheduled drift](https://github.com/xd-ventures/tf-xd-venture-talos01/actions/runs/47062165110) · [v0.1.1 pin change](https://github.com/xd-ventures/tf-xd-venture-talos01/pull/527) · [Production apply](https://github.com/xd-ventures/tf-xd-venture-talos01/actions/runs/48913113841)

## System Architecture

```
                                    INTERNET
                                        │
                        ┌───────────────┴───────────────┐
                        │                               │
                   [Cloudflare]                    [Blocked]
                   (Planned)                       (Firewall)
                        │                               │
                        ▼                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│                    OVH Dedicated Server                              │
│  ┌────────────────────────────────────────────────────────────────┐  │
│  │                     Talos Linux (GRUB Boot)                    │  │
│  │                                                                │  │
│  │  ┌────────────────────┐  ┌─────────────────────────────────┐   │  │
│  │  │   Tailscale        │  │         Cilium CNI              │   │  │
│  │  │   Extension        │  │   • eBPF dataplane              │   │  │
│  │  │   (100.x.x.x)      │  │   • Hubble observability        │   │  │
│  │  │                    │  │   • VXLAN overlay (pinned)      │   │  │
│  │  └────────────────────┘  └─────────────────────────────────┘   │  │
│  │                                                                │  │
│  │  ┌────────────────────────────────────────────────────────┐    │  │
│  │  │              Kubernetes Control Plane                  │    │  │
│  │  │   • API Server (6443) - operator access via Tailscale  │    │  │
│  │  │   • etcd - one member, metrics on loopback             │    │  │
│  │  │   • Controller Manager, Scheduler                      │    │  │
│  │  └────────────────────────────────────────────────────────┘    │  │
│  │                                                                │  │
│  │  ┌────────────────────────────────────────────────────────┐    │  │
│  │  │                      Workloads                         │    │  │
│  │  │   • Argo CD and the guestbook application              │    │  │
│  │  │   • OpenEBS ZFS LocalPV                                │    │  │
│  │  │   • etcd snapshot and verification jobs                │    │  │
│  │  └────────────────────────────────────────────────────────┘    │  │
│  └────────────────────────────────────────────────────────────────┘  │
│                                                                      │
│  ┌────────────────────────────────────────────────────────────────┐  │
│  │                     Storage Layer                              │  │
│  │                                                                │  │
│  │  NVMe 0 (960GB)              NVMe 1 (960GB)                    │  │
│  │  ┌──────────────────┐        ┌──────────────────┐              │  │
│  │  │ Talos system     │        │                  │              │  │
│  │  │ and EPHEMERAL    │        │                  │              │  │
│  │  ├──────────────────┤        │                  │              │  │
│  │  │ ZFS Partition    │◄──────►│ ZFS Partition    │  MIRROR      │  │
│  │  │ (remaining space)│        │ (data disk)      │              │  │
│  │  └──────────────────┘        └──────────────────┘              │  │
│  │           │                          │                         │  │
│  │           └──────────┬───────────────┘                         │  │
│  │                      ▼                                         │  │
│  │              ┌───────────────┐                                 │  │
│  │              │  ZFS Pool     │                                 │  │
│  │              │  "tank"       │                                 │  │
│  │              │  (mirror)     │                                 │  │
│  │              └───────┬───────┘                                 │  │
│  │                      ▼                                         │  │
│  │              /var/mnt/data                                     │  │
│  │              (ZFS pool mount)                                  │  │
│  └────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────┘
                        │
                   [Tailscale]
                   (VPN Mesh)
                        │
            ┌───────────┴───────────┐
            │                       │
     [Admin Laptop]          [Other Tailnet Nodes]
     • talosctl                • kubectl access
     • kubectl
```

## Component Summary

### Infrastructure Layer

| Component | Technology | Purpose |
|-----------|------------|---------|
| Server | OVH Dedicated (Bare Metal) | Physical compute |
| OS | Talos Linux | Immutable Kubernetes OS |
| Bootloader | GRUB | OVH BYOI compatibility |
| Platform | OpenStack | Config drive detection |

### Networking Layer

| Component | Technology | Purpose |
|-----------|------------|---------|
| CNI | Cilium | Container networking |
| Observability | Hubble | Network flow visibility |
| Ingress | None yet — Gateway API planned with the ingress milestone (ADR-0015) | HTTP/HTTPS routing |
| Admin Access | Tailscale | Zero-trust VPN |
| Public Access | Cloudflare Tunnel (planned) | Secure public exposure |
| Firewall | Talos NetworkRuleConfig | Block public IP |

### Storage Layer

| Component | Technology | Purpose |
|-----------|------------|---------|
| System Disk | NVMe (Talos-managed) | OS, etcd, ephemeral |
| Data Storage | ZFS mirror | The OS disk contributes space left after Talos partitions, including EPHEMERAL. The smaller mirror member limits usable capacity. The consumer defaults to a 100 GiB EPHEMERAL cap at initial provisioning. [Consumer input](../infra/variables.tf) · [Disk layout](adr/0004-storage-strategy.md#disk-layout) |
| PV provisioner | OpenEBS ZFS LocalPV CSI | The default `openebs-zfspv` StorageClass binds filesystem claims to the pool-labelled node. [StorageClass](../gitops/manifests/storage/storageclass.yaml) |
| Backup | talos-backup and the Offsite Backup workflow | Encrypted etcd snapshots in OVH and an off-provider B2 copy. B2 also holds the encrypted configuration bundle and streams for backed-up filesystem PVCs. [Recovery coverage](DISASTER_RECOVERY.md#what-is-and-isnt-backed-up) |

### Management Layer

| Component | Technology | Purpose |
|-----------|------------|---------|
| IaC | OpenTofu/Terraform | Infrastructure as Code |
| State Backend | OVH Object Storage | Remote state |
| GitOps | Argo CD, enabled on the persistent cluster | OpenTofu manages the Helm release. The root Application reconciles the guestbook, CSI driver and storage-class Application manifests. [Consumer release](../infra/argocd.tf) · [GitOps applications](../gitops/apps/) |
| Recovery keys | Operator custody | The etcd and offsite decryption identities are held outside the cluster and repository. [Recovery key inventory](DISASTER_RECOVERY.md#what-is-and-isnt-backed-up) |

## Security Model

### Access Control

The deployed single control plane uses Talos host ingress filtering with a default block action. Its consumer supplies no inter-node CIDRs or extra fabric rules. The table shows the explicit source classes allowed by its signed rules. “Tailnet” covers the configured IPv4 and IPv6 ranges. A rule permits traffic to a port independently of whether a service is listening. [Signed firewall rules](https://github.com/xd-ventures/terraform-talos-cluster/blob/v0.1.1/modules/talos-core/firewall.tf) · [Consumer inputs](../modules/talos-cluster/main.tf)

| Service | Protocol and port | Allowed source classes |
| --- | --- | --- |
| Talos API | TCP 50000 | Loopback, pod, tailnet |
| Trust service | TCP 50001 | Loopback, tailnet |
| Kubernetes API | TCP 6443 | Loopback, pod, service, tailnet |
| Kubelet | TCP 10250 | Loopback, pod, tailnet |
| etcd client and peer | TCP 2379–2380 | Loopback |
| Cilium VXLAN | UDP 8472 | Loopback |
| Cilium health | TCP 4240 | Loopback, pod |
| Hubble peer | TCP 4244 | Loopback, pod |
| Hubble relay | TCP 4245 | Loopback, pod, tailnet |

### Encryption

| Layer | Technology | Notes |
|-------|------------|-------|
| Network (Admin) | WireGuard (Tailscale) | End-to-end encrypted |
| Network (Public) | TLS (Cloudflare, planned) | TLS 1.3 |
| Disk (STATE) | Not encrypted | Talos supports LUKS2 STATE encryption; this project does not configure it |
| Disk (Data) | ZFS encryption (optional, not configured) | At-rest encryption |

## Deployment Topology

This project deploys a **single control plane node** with `allowSchedulingOnControlPlanes = true`. This is a deliberate choice — see [ADR-0012](adr/0012-single-node-destructive-upgrades.md) for the full rationale.

### Upgrade Mechanics

The upgrade lifecycle is defined in [ADR-0013](adr/0013-upgrade-lifecycle-architecture.md):

- The core applies inline-manifest changes to the node's Talos machine configuration. Confirm the Kubernetes object and running workload separately. Cilium chart updates and the etcd backup verifier each have a reconciliation procedure. [Cilium recovery](OPERATIONS_RUNBOOK.md#recover-a-cilium-version-mismatch) · [Backup verifier rollout](DISASTER_RECOVERY.md#rolling-out-the-backup-verifier-image)
- The deployed server uses `upgrade_mode = "upgrade"`. An image or schematic change runs `talosctl upgrade --stage --preserve --wait` and reboots the single node while preserving etcd and ZFS. The default `reinstall` mode provisions the disk again. A mode change itself can replace the adopted server's reinstall trigger. [Operations runbook](OPERATIONS_RUNBOOK.md#talos-version-upgrade)
- The signed adapter ignores the adopted legacy trigger entries for cluster-wide SANs, the derived host entry and network ranges. The firewall toggle and EPHEMERAL volume layout still participate in the trigger. [BYOI trigger rules](guides/OVH_BYOI_GUIDE.md#what-triggers-a-reinstall)

### Single-Node Trade-offs

| Aspect | Implication |
|--------|-------------|
| Availability | No fault tolerance — any node failure is a total cluster outage |
| Maintenance | A Talos image or extension upgrade reboots the only node and interrupts the API and workloads. Inline-manifest changes can apply while the node stays up. [Upgrade lifecycle](adr/0013-upgrade-lifecycle-architecture.md) |
| etcd | Quorum of 1 — no redundancy for cluster state |
| Data | ZFS pools do not survive reinstall — external backups required for persistent data |
| Monitoring | Observability stack runs on the node it monitors |

## Extension Points

### Persistent multi-node migration

The migration gate opens for a workload requiring node-level HA, a second worker, or a server renewal that forces the decision. A rehearsed restore and a passing fabric benchmark precede the build. The proposed topology uses three dedicated-vCPU control-plane nodes in one metro at under 10 ms RTT. The proposal calls for building that tier in parallel, verifying etcd, redeploying through GitOps, and then restoring the storage server as a worker. Cross-provider workers and the proposed Tailscale fabric depend on measured results. [Topology proposal](adr/0017-multi-node-topology-fabric-and-endpoint.md) · [Migration gate](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/341)

### Storage and recovery

OpenEBS ZFS LocalPV provisions volumes on the labelled storage node's existing mirror. A mirror tolerates a single device failure. Recovery from loss of the server requires an independent copy of the datasets. Longhorn becomes a candidate once two workers share a low-latency, same-provider storage network. etcd keeps its WAL on local storage. [Storage and recovery decisions](adr/0018-backup-restore-and-disaster-recovery.md)

Talos-backup uploads encrypted etcd snapshots to OVH. A verification job checks decryption, and the daily offsite workflow copies snapshots and the encrypted configuration bundle to B2. It also exports encrypted ZFS streams for bound filesystem claims. A disposable PVC passed a byte-verified restore. Recoverability of each production claim depends on its latest successful export. The outstanding full etcd and replacement-provider restore evidence is tracked in issue 318. [Recovery runbook](DISASTER_RECOVERY.md) · [Restore drill](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/318)

## Talos Host Binary Reference

Talos Linux is an immutable, shell-less OS. Understanding what's available on the host is critical
for any Jobs that use `nsenter` or `hostPID`.

| Host Path | Binaries | Provided By |
|-----------|----------|-------------|
| `/sbin/` | LVM (lvcreate, lvchange, etc.), iptables/arptables, mkfs.* (ext4, xfs, vfat), cryptsetup, containerd, dmsetup | Talos base OS |
| `/usr/local/sbin/` | zpool, zfs, zdb, zed, zstream | `siderolabs/zfs` extension (overlayfs) |

**Not available on host**: `/bin/sh`, `/bin/bash`, `sfdisk`, `sgdisk`, `fdisk`, `partprobe`, `test`, `curl`, `wget`

### Implications for Privileged Jobs

- **nsenter works** for host binaries: `nsenter --mount=/proc/1/ns/mnt -- /usr/local/sbin/zpool`
- **nsenter fails** for commands not on the host (no shell, no partition tools)
- Use full paths: `nsenter ... -- /usr/local/sbin/zpool` (not just `zpool`)
- For missing tools: install them in the container image and run directly (privileged containers have `/dev/` access)

### Adding Public Services (planned)
1. Install the Gateway API CRDs + enable `gatewayAPI` in Cilium (ADR-0015), deploy workload with Gateway API
2. Configure Cloudflare Tunnel route
3. No firewall changes needed (Tailscale traffic already allowed)

## Failure Modes

| Failure | Impact | Recovery |
|---------|--------|----------|
| System disk failure | Single control plane unavailable | Diagnose the boot disk and mirror. If reimaging is necessary, provision with the original cluster PKI and recover etcd from a verified snapshot. |
| Data disk failure | ZFS handles it | Replace disk, resilver |
| Both disks fail | Full cluster loss | Reprovision the node and recover etcd from a verified encrypted snapshot. Dataset recovery requires an off-box copy made before the loss. Restore each covered filesystem claim from its verified B2 stream. [PV restore procedure](DISASTER_RECOVERY.md#pv-backup-and-restore) |
| Tailscale outage | Operators lose the tailnet path to the APIs | Check the device identity and diagnose the running node through the out-of-band console. [Tailnet recovery](OPERATIONS_RUNBOOK.md#tailscale-connection-lost-server-running) |
| Network partition | Workloads affected | Automatic recovery on reconnect |

## Related Documents

- [ADR Index](adr/README.md) - Architecture decisions
- [Testing Strategy](TESTING_STRATEGY.md) - Validation approach
- [OVH BYOI Guide](guides/OVH_BYOI_GUIDE.md) - Installation specifics

The implementation order, parallel work and release evidence for the module transition are recorded in the [module rollout guide](guides/MODULE_ROLLOUT.md).
