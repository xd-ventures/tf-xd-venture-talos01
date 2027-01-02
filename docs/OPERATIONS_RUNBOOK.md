# Operations Runbook

Step-by-step procedures for common operational tasks on the Talos Kubernetes cluster.

Run local commands from the repository root with the consumer backend initialized under `infra/`. Use the intended cluster's kubeconfig and talosconfig. Keep saved plans and credentials in an operator-private workspace.

## Running Host Commands (No Shell on Talos)

Talos has no shell and `talosctl` cannot execute arbitrary binaries on the host. The ZFS
tools (`zpool`, `zfs`) live at `/usr/local/sbin` on the host (installed by the
`siderolabs/zfs` extension). Run them from a privileged debug pod in the host mount
namespace — the same pattern the `zfs-pool-setup` Job uses:

```bash
NODE=$(kubectl get nodes -o jsonpath='{.items[0].metadata.name}')
kubectl debug node/$NODE -it --profile=sysadmin --image=alpine -- \
  nsenter -t 1 -m -- /usr/local/sbin/zpool status
```

Requires `kubectl` >= 1.27 for `--profile=sysadmin`. For kernel module checks use
`talosctl read /proc/modules` (no pod needed). The procedures below assume `NODE` is set.

## Talos Version Upgrade

The persistent server uses `upgrade_mode = "upgrade"`. Talos version and schematic changes run a staged in-place upgrade through the signed module. The single control plane is unavailable during its reboot. The consumer default for a fresh deployment is `"reinstall"`, which writes a new disk image. Check the effective production tfvars and the planned actions before proceeding. [Upgrade lifecycle](adr/0013-upgrade-lifecycle-architecture.md) · [Single-node trade-offs](adr/0012-single-node-destructive-upgrades.md)

### Pre-Checks

1. **Verify current cluster health**
   ```bash
   : "${TALOSCONFIG:?set to an absolute path for this cluster}"
   talosctl health --wait-timeout 2m
   kubectl get nodes -o wide
   kubectl get pods -A --field-selector status.phase!=Running,status.phase!=Succeeded
   ```

2. **Check ZFS pool status** (if enabled)
   ```bash
   kubectl debug node/$NODE -it --profile=sysadmin --image=alpine -- \
     nsenter -t 1 -m -- /usr/local/sbin/zpool status
   ```

3. **Verify backups.** Check the latest encrypted etcd snapshot, the offsite configuration bundle and a recent stream for each required bound filesystem PVC. A full reinstall can overwrite the ZFS mirror. [Recovery coverage](DISASTER_RECOVERY.md#what-is-and-isnt-backed-up)

4. **Verify Tailscale connectivity**
   ```bash
   tailscale ping "$(tofu -chdir=infra output -raw tailscale_fqdn)"
   ```

5. **Review the Talos release notes** for the target version and check its Kubernetes compatibility.

### Apply the upgrade

In the authorized operator environment, set `TALOSCONFIG` to an absolute path, verify tailnet connectivity, and use the Talos CLI version appropriate for the cluster and the OpenTofu release that `infra/versions.tf` pins (`make tofu-version` checks it). Update `talos_version` or `talos_extensions` in the protected `infra/terraform.tfvars` and keep the GitOps secret synchronized. The ordinary CI apply runner joins the tailnet but lacks the CLI and talosconfig needed by the upgrade provisioner. Coordinate one state writer for the maintenance window. [GitOps setup](guides/GITOPS_SETUP.md#caveats)

```bash
umask 077
: "${UPGRADE_DIR:?set to an absolute, operator-private directory}"
make tofu-version
tofu -chdir=infra validate
tflint --chdir=infra
tofu -chdir=infra plan -out="$UPGRADE_DIR/upgrade.tfplan"
tofu -chdir=infra show "$UPGRADE_DIR/upgrade.tfplan"
```

For an in-place image change, expect `module.talos.module.core.terraform_data.upgrade[0]` to be replaced. Check any accompanying schematic and configuration changes. **Stop if the plan replaces the OVH reinstall task, the adapter's reinstall trigger, machine secrets or the recorded bootstrap.** After reviewing the plan, apply that saved file:

```bash
tofu -chdir=infra apply "$UPGRADE_DIR/upgrade.tfplan"
```

### Post-Verification

1. **Verify the existing node rejoins the tailnet after reboot**
   ```bash
   tailscale ping "$(tofu -chdir=infra output -raw tailscale_fqdn)"
   ```

2. **Verify Talos version**
   ```bash
   talosctl version
   ```

3. **Check cluster health**
   ```bash
   talosctl health --wait-timeout 5m
   kubectl get nodes -o wide
   kubectl get pods -A
   ```

4. **Verify Cilium CNI**
   ```bash
   cilium status
   hubble status
   ```

5. **Verify ZFS pool** (if enabled) — confirm the expected mirror is online and the existing volumes are readable
   ```bash
   kubectl debug node/$NODE -it --profile=sysadmin --image=alpine -- \
     nsenter -t 1 -m -- /usr/local/sbin/zpool status
   ```

### Upgrade failure and changes of mode

If apply fails, check the installed version, schematic, node health and ZFS pool before retrying. An interrupted apply can leave a node running the desired image. The provisioner compares both the server version and Image Factory schematic before staging another upgrade. A return to a previous version requires its own compatible image and reviewed plan. Use the console and the [failure recovery procedure](#failure-recovery) for a node that cannot boot.

The module invokes `talosctl upgrade --stage --preserve --wait`. Staging avoids the active ZFS mounts during installation. Preserving EPHEMERAL retains the single member's etcd data. For an in-place upgrade, verify the existing cluster and volumes after the reboot. [Signed upgrade runner](https://github.com/xd-ventures/terraform-talos-cluster/blob/v0.1.0/modules/talos-core/scripts/rolling_upgrade.py)

Changing the adopted server's `upgrade_mode` alters the legacy reinstall tuple. It can replace the adapter trigger and the OVH installation even when the running image already matches. Handle a mode change as a separate maintenance operation with its own migration plan. The historical state migration in #268 applied to the pre-extraction addresses. Consult the current [adapter lifecycle](https://github.com/xd-ventures/terraform-talos-cluster/blob/v0.1.0/modules/node-ovh-baremetal/main.tf) and [consumer move map](../modules/talos-cluster/moved.tf) before planning any state migration.

---

## Failure Recovery

### Node Unresponsive (Tailscale + Public IP Both Down)

1. **Check server status via OVH API**
   ```bash
   ./scripts/ovh-server-status.sh
   ```

2. **Capture console screenshot via iKVM** (if [ovh-ikvm-mcp](https://github.com/xd-ventures/ovh-ikvm-mcp) is running)
   ```bash
   # Use the MCP get_screenshot tool with the server ID from list_servers
   # Or access the iKVM console directly via OVH Manager → IPMI → KVM
   ```

3. **Request IPMI console access**
   ```bash
   ./scripts/ovh-ipmi-access.sh
   ```

4. **If server is in a boot loop, boot to rescue mode**
   ```bash
   ./scripts/ovh-rescue-boot.sh
   # SSH to rescue (credentials in OVH manager)
   ssh root@<server-public-ip>
   ```

5. **Inspect disks in rescue mode** — identify partitions by label, not by number
   ```bash
   lsblk
   blkid   # STATE = Talos state partition; config-2 = OVH config drive

   # Inspect the machine config delivered by OVH (config drive)
   mount $(blkid -L config-2) /mnt
   cat /mnt/openstack/latest/user_data

   # Or inspect the config Talos persisted (STATE partition)
   umount /mnt && mount $(blkid -L STATE) /mnt
   cat /mnt/config.yaml
   ```

6. **Return to normal boot when ready**
   ```bash
   ./scripts/ovh-normal-boot.sh
   ```

7. **If the node requires reimaging**, follow the [planned reinstall and recovery procedure](DISASTER_RECOVERY.md#plan-an-intentional-reinstall).

### Tailscale Connection Lost (Server Running)

1. **Try the public IP** (only works if firewall is disabled)
   ```bash
   talosctl --endpoints <public-ip> version --insecure
   ```

2. **Check Tailscale device status**
   ```bash
   tailscale status
   ```

3. **Check the resident node identity.** A consumed join key is expected on a running node. Use console access to inspect the extension and the tailnet device before considering a new install. [Key recovery](DISASTER_RECOVERY.md#scenario-2-tailscale-key-expired-or-consumed)

4. **If the firewall is blocking and Tailscale is down** — you are locked out.
   Use iKVM/IPMI console or rescue mode to diagnose.
   See [ADR-0005](adr/0005-remote-access.md) for the access model.

### ZFS Pool Degraded

1. **Check pool status** (see [Running Host Commands](#running-host-commands-no-shell-on-talos))
   ```bash
   kubectl debug node/$NODE -it --profile=sysadmin --image=alpine -- \
     nsenter -t 1 -m -- /usr/local/sbin/zpool status tank
   ```

2. **If a disk has failed**, the mirror continues serving from the remaining disk.
   Check which disk is faulted:
   ```bash
   kubectl debug node/$NODE -it --profile=sysadmin --image=alpine -- \
     nsenter -t 1 -m -- /usr/local/sbin/zpool status -v tank
   ```

3. **Replace the failed disk** (requires physical intervention or OVH support ticket).
   After replacement, identify devices using `zpool status -v tank` output and `lsblk`:
   ```bash
   # Example: /dev/nvme0n1p3 failed, replaced disk appears as /dev/nvme1n1
   # Partition the new disk, then replace the faulted vdev
   kubectl debug node/$NODE -it --profile=sysadmin --image=alpine -- \
     nsenter -t 1 -m -- /usr/local/sbin/zpool replace tank /dev/nvme0n1p3 /dev/nvme1n1p3
   ```

4. **Monitor resilver progress**
   ```bash
   kubectl debug node/$NODE -it --profile=sysadmin --image=alpine -- \
     nsenter -t 1 -m -- /usr/local/sbin/zpool status tank
   ```

### ZFS Pool Not Mounting After Reinstall

1. **Check the setup job logs**
   ```bash
   ```

2. **Verify the ZFS kernel module is loaded**
   ```bash
   talosctl read /proc/modules | grep -i zfs
   ```

3. **Manually import the pool** (if it exists from a previous install)
   ```bash
   kubectl debug node/$NODE -it --profile=sysadmin --image=alpine -- \
     nsenter -t 1 -m -- /usr/local/sbin/zpool import tank
   ```

---

## Operational Cadence

### Daily Checks

| Check | Command | What to Look For |
|-------|---------|------------------|
| Node status | `kubectl get nodes` | `Ready` status |
| Pod health | `kubectl get pods -A --field-selector status.phase!=Running,status.phase!=Succeeded` | No stuck pods |
| Tailscale connectivity | `tailscale ping <hostname>` | Successful ping |

### Weekly Checks

| Check | Command | What to Look For |
|-------|---------|------------------|
| ZFS pool health | `make test-storage` (or the debug-pod `zpool status` from [Running Host Commands](#running-host-commands-no-shell-on-talos)) | `ONLINE`, no errors |
| Disk usage | `kubectl top nodes` | No resource pressure |
| Cilium status | `cilium status` | All components healthy |
| Hubble flows | `hubble status` | Relay connected |
| Talos services | `talosctl service` | All services running |
| OVH server status | `./scripts/ovh-server-status.sh` | State `ok` |
| Pending upgrades | Check [Talos releases](https://github.com/siderolabs/talos/releases) | Review changelogs |

### Monthly Checks

| Check | Action |
|-------|--------|
| Credential expiry | Review OVH API token expiry, Tailscale OAuth client status |
| Security advisories | Check Talos, Cilium, and Kubernetes CVEs |
| Backup verification | Confirm persistent data backups are current |
| Resource usage trends | Review node resource consumption over time |

---

## Common Operations Quick Reference

| Task | Command |
|------|---------|
| Get kubeconfig | `(umask 077 && tofu -chdir=infra output -raw kubeconfig > kubeconfig)` |
| Get talosconfig | `(umask 077 && tofu -chdir=infra output -raw talosconfig > talosconfig)` |
| Check server status | `./scripts/ovh-server-status.sh` |
| Boot to rescue mode | `./scripts/ovh-rescue-boot.sh` |
| Return to normal boot | `./scripts/ovh-normal-boot.sh` |
| Request IPMI access | `./scripts/ovh-ipmi-access.sh` |
| Plan an authorized reinstall | [Review the generation replacement and recovery steps](DISASTER_RECOVERY.md#plan-an-intentional-reinstall) |
| Validate config | `tofu -chdir=infra validate && tflint --chdir=infra` |
| Run all pre-commit checks | `pre-commit run --all-files` |

## Related Documents

- [Architecture Overview](ARCHITECTURE.md) — system design and component details
- [Testing Strategy](TESTING_STRATEGY.md) — validation phases and debugging procedures
- [OVH BYOI Guide](guides/OVH_BYOI_GUIDE.md) — installation specifics
- [ADR-0013: Upgrade Lifecycle](adr/0013-upgrade-lifecycle-architecture.md) — upgrade architecture
- [ADR-0012: Single-Node Upgrades](adr/0012-single-node-destructive-upgrades.md) — upgrade strategy rationale

## Recover a Cilium version mismatch

Run the config suite after changes to the Cilium chart pin. It compares the desired version in Talos's rendered `99-cilium-install` manifest with the version reported by each running agent. A clean OpenTofu plan verifies the machine config. The daemon query verifies the running network.

If the live release lags by multiple minors, stage the upgrade **before rebooting the node**. A reboot can rerun the bootstrap Job with the final pin. Use the existing cluster kubeconfig over the tailnet for these Helm operations.

1. Record the current revision with `helm history cilium -n kube-system` and save `helm get values cilium -n kube-system -o yaml` to an operator-private file. Check for Cilium policies, Gateway API resources and features affected by each minor's upgrade notes.
2. Select the latest patch of the installed minor and each intermediate minor, followed by the configured target. Preserve the existing IPAM, VXLAN, kube-proxy replacement, KubePrism endpoint, cgroup and Talos capability settings. Compare them to the inline installer and remove retired settings. Use `upgradeCompatibility` for the initially installed minor per the upstream guide.
3. For each chart version, install the upstream preflight release with agent and operator disabled, preflight enabled and the existing kube-proxy-free API endpoint. Wait for the preflight DaemonSet and Deployment, then uninstall the preflight release.
4. Upgrade the existing release with the reviewed values file. Use chart defaults for newly introduced values, e.g. `helm upgrade cilium cilium/cilium -n kube-system --version "$version" --reset-values -f reviewed-values.yaml --atomic --timeout 7m` (Helm 3). If a step fails, inspect the preflight pods and Helm history before retrying.
5. Verify the agent and operator rollouts, `cilium-dbg status --brief` and `cilium-dbg version` inside the agent, CoreDNS readiness and DNS from a newly created pod. Advance only after these checks pass. At the final version run the full cluster checks.

[Upstream Cilium upgrade procedure](https://docs.cilium.io/en/stable/operations/upgrade/) · [Recovery issue and evidence](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/470)

On December 1, 2026 the single-node cluster advanced from 1.17.0 through 1.17.18, 1.18.17, 1.19.11 and 1.20.5. Each chart passed preflight, agent and operator rollout, and a DNS lookup from a new pod. The final agent reported the version in the Talos manifest.
