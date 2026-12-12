# Architecture Decision Records

This directory contains Architecture Decision Records (ADRs) documenting key technical decisions made for this project.

## Index

| ADR | Title | Status | Summary |
|-----|-------|--------|---------|
| [0001](0001-platform-selection.md) | Platform Selection | Accepted | Use `openstack` platform for OVH BYOI |
| [0002](0002-bootloader-selection.md) | Bootloader Selection | Accepted | Use GRUB (not UKI) for OVH compatibility |
| [0003](0003-cni-selection.md) | CNI Selection | Accepted | Cilium with Hubble. [ADR-0015](0015-cilium-datapath-alignment.md) defers Gateway API. |
| [0004](0004-storage-strategy.md) | Storage Strategy | Accepted (storage interface superseded in part by ADR-0018) | ZFS mirror for data, single disk for system, consumer-managed storage provisioning |
| [0005](0005-remote-access.md) | Remote Access | Accepted | Tailscale for admin, Cloudflare Tunnel for public |
| [0006](0006-remote-state-backend.md) | Remote State Backend | Accepted | OVH Object Storage (S3-compatible) |
| [0007](0007-health-check-strategy.md) | Health Check Strategy | Accepted | Single-node checks run separately. The module resolves addresses for multi-node health checks. |
| [0008](0008-tailscale-authentication-strategy.md) | Tailscale Authentication | Accepted | OAuth client with node-scoped single-use keys in the extracted core |
| [0009](0009-tailscale-ip-resolution-strategy.md) | Tailscale IP Resolution | Accepted | Dynamic per-node lookup after adapter provisioning |
| [0010](0010-terraform-state-migration-to-ovh-object-storage.md) | State Migration to OVH | Accepted | OVH Object Storage with versioning enabled |
| [0011](0011-ovh-config-drive-format.md) | OVH Config Drive Format | Accepted | Use `platform=openstack` for OVH config drive |
| [0012](0012-single-node-destructive-upgrades.md) | Single-Node Deployment | Accepted (upgrade path superseded by ADR-0013) | One persistent node with in-place upgrades under ADR-0013 |
| [0013](0013-upgrade-lifecycle-architecture.md) | Upgrade Lifecycle Architecture | Accepted | The single node uses in-place upgrades. Six hosted guests passed with the corrected driver on module `main`. Deployed `v0.1.1` still uses the original worker-drain endpoint. |
| [0014](0014-tacos-selection.md) | TACOS Selection | Accepted | GitHub-Actions-native GitOps (dflook) + native S3 state locking; OpenTaco abandoned |
| [0015](0015-cilium-datapath-alignment.md) | Cilium Datapath Alignment | Accepted | VXLAN pinned (not native routing), kube-proxy removal, Gateway API deferred |
| [0016](0016-module-extraction-and-two-repo-topology.md) | Module Extraction and Two-Repo Topology | Accepted | The persistent consumer uses a signed module release. The moves-only cutover passed its scheduled drift check. The v1 registry release is pending. |
| [0017](0017-multi-node-topology-fabric-and-endpoint.md) | Multi-Node Topology, Node Fabric, and HA Endpoint | Proposed | Tailscale-first opinionated node fabric (TUN mode, pinned subnets/MTU, host-routing off), DNS-over-tailnet HA endpoint, build-new-CP+restore migration; acceptance gated on the #333 benchmark |
| [0018](0018-backup-restore-and-disaster-recovery.md) | Backup, Restore, and Disaster Recovery | Accepted | talos-backup to S3 + off-provider replicas + rehearsed restore drills incl. full provider loss; zfs-localpv interim storage; Longhorn gated on low-RTT multi-worker fabric |

## ADR Format

Each ADR follows this structure:

```markdown
# ADR-NNNN: Title

## Status
[Proposed | Accepted | Deprecated | Superseded]

## Date
YYYY-MM-DD

## Context
What is the issue that we're seeing that is motivating this decision?

## Considered Options
What options did we consider?

## Decision
What is the change that we're proposing and/or doing?

## Consequences
What becomes easier or more difficult to do because of this change?
```

## Creating a New ADR

1. Copy the template from any existing ADR
2. Number it sequentially (0008, 0009, etc.)
3. Update this README index
4. Link related ADRs if applicable
