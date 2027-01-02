# Disaster Recovery Runbook

Step-by-step recovery procedures for each failure mode in the Talos cluster.

Run local commands from the repository root with the production backend initialized under `infra/`. Use an operator-private shell for state, machine configuration, snapshots and plans. These files contain credentials.

## Scenario 1: OVH Reinstall Fails

The `ovh_dedicated_server_reinstall_task` resource may fail due to OVH API
transient errors, timeouts, or infrastructure issues on OVH's side.

### Symptoms

- `tofu apply` fails during the reinstall task with an OVH API error
- The OVH task shows status `error` or `cancelled` in the OVH Manager

### Recovery

1. **Check the OVH task status** — the reinstall may have partially completed:
   ```bash
   ./scripts/ovh-server-status.sh
   ```

2. Check the console and the OVH task history. A lost apply response can leave the server installed and healthy. If a task is running, wait for that task. If the machine boots, check Talos and Kubernetes before requesting another install.
3. For an incomplete install that requires writing the disks again, use the [planned reinstall procedure](#plan-an-intentional-reinstall). Reimaging a previously running production node also requires a recovery path for etcd and its persistent volumes.

### Plan an intentional reinstall

This procedure is for an authorized disk wipe of the existing single-node deployment. Confirm the target server, the maintenance window, and workable independent copies of etcd, configuration and each dataset to recover. Verify snapshot decryption before the wipe. Check for active OVH tasks and coordinate with the state writer. For recovery on replacement hardware with an unavailable backend, follow [Scenario 8](#scenario-8-full-loss-recovery-from-the-off-provider-copy-ovh-gone).

From the repository root, save the plan in a private directory on encrypted or memory-backed storage:

```bash
umask 077
: "${RECOVERY_DIR:?set to an absolute, operator-private directory}"
make tofu-version
tofu -chdir=infra plan \
  -replace='module.talos.module.node.terraform_data.reinstall' \
  -out="$RECOVERY_DIR/reinstall.tfplan"
tofu -chdir=infra show "$RECOVERY_DIR/reinstall.tfplan"
```

Check for replacement of the adapter trigger and `module.talos.module.node.ovh_dedicated_server_reinstall_task.this`. With Tailscale enabled, the same plan must also replace `module.talos.module.core.terraform_data.cleanup["seed"]` and `module.talos.module.core.tailscale_tailnet_key.node["seed"]`. The trigger gives the config drive a fresh instance ID. The core removes the old node identity and supplies a new single-use join key. Review every other planned action. Stop if the server registration, machine secrets or recorded bootstrap would be replaced. If the plan cannot refresh state, diagnose the failed read before proceeding.

Once the operator has approved that exact plan, apply it from the private shell:

```bash
tofu -chdir=infra apply "$RECOVERY_DIR/reinstall.tfplan"
```

The recorded bootstrap resource runs only once. An empty etcd on a reimaged seed needs the snapshot recovery in Scenario 7. A partially completed apply can leave a newly installed node waiting for recovery. Check the OVH task, console and Talos services before retrying. After recovering the cluster, review a full plan and verify the node, workloads and restored data.

## Scenario 2: Tailscale Key Expired or Consumed

Each node gets a single-use preauthorized join key with a one-hour lifetime. The key uses `recreate_if_invalid = "never"`. Expiry after registration is expected. The registered node keeps its own identity. [Signed core identity configuration](https://github.com/xd-ventures/terraform-talos-cluster/blob/v0.1.0/modules/talos-core/identity.tf)

For a running node that loses connectivity, inspect its device registration, ACLs and extension logs through a working console or Talos API path. Rotating a join key by itself cannot deliver it to an existing config drive. If an initial install failed to join and a disk rewrite is required, use the [planned reinstall procedure](#plan-an-intentional-reinstall). Replacing the complete generation refreshes the key and delivers it at first boot.

---

## Scenario 3: Server Unreachable (Public IP + Tailscale Both Down)

The server is unresponsive on both the public IP and Tailscale. This typically
indicates a boot failure, kernel panic, or misconfigured networking/firewall.

### Step 1: Check Server Status

```bash
./scripts/ovh-server-status.sh
```

If the server state is `ok`, it may be booted but network-isolated.

### Step 2: Capture Console Screenshot (iKVM)

If the [ovh-ikvm-mcp](https://github.com/xd-ventures/ovh-ikvm-mcp) server is running:

```bash
# Use the MCP get_screenshot tool with the server ID from list_servers
# Or access the iKVM console directly via OVH Manager → IPMI → KVM
```

### Step 3: Request IPMI Console Access

```bash
./scripts/ovh-ipmi-access.sh
```

This provides a temporary KVM-over-IP session to see the physical console.

### Step 4: Boot to Rescue Mode

If the server is stuck in a boot loop or has an unrecoverable OS issue:

```bash
./scripts/ovh-rescue-boot.sh
```

Wait for the rescue mode credentials (displayed in the OVH Manager), then SSH in:

```bash
ssh root@<server-public-ip>
```

### Step 5: Inspect in Rescue Mode

```bash
# Check disk layout — identify partitions BY LABEL, never by number
lsblk
blkid   # STATE = Talos state partition; config-2 = OVH config drive

# Inspect the machine config delivered by OVH (config drive, label config-2 —
# on this server it has typically been nvme0n1p5, but always verify with blkid)
mount $(blkid -L config-2) /mnt
cat /mnt/openstack/latest/user_data
umount /mnt

# Inspect the config Talos persisted (STATE partition)
mount $(blkid -L STATE) /mnt
cat /mnt/config.yaml

# Check for kernel panic logs
dmesg | tail -100
```

### Step 6: Return to Normal Boot

```bash
./scripts/ovh-normal-boot.sh
```

---

## Scenario 4: State Corruption (Missing Resources)

Terraform state may become inconsistent after a partial failure (e.g., the reinstall
task ran but Terraform crashed before recording it).

### Diagnose state and reconcile the provider operation

```bash
umask 077
: "${RECOVERY_DIR:?set to an absolute, operator-private directory}"
make tofu-version
tofu -chdir=infra state pull > "$RECOVERY_DIR/before-recovery.tfstate"
tofu -chdir=infra state list
tofu -chdir=infra state show 'module.talos.module.node.ovh_dedicated_server_reinstall_task.this'
./scripts/ovh-server-status.sh
tofu -chdir=infra plan
```

Compare the recorded task with the OVH task history and current machine health. The resource represents an installation operation. Removing it from state makes OpenTofu propose a **new disk wipe**. If state lost the record of a successful task, recover the matching record from the backend version history under an exclusive writer window. Check the state lineage, serial and intervening resource changes before any repair. If a new installation is necessary, follow the [planned reinstall procedure](#plan-an-intentional-reinstall). After a repair, run a full plan against the configured backend and verify service health.

---

## Scenario 5: Config Drive / Boot Failure

The server installs but fails to boot, often due to corrupted config drive content
or an incompatible image.

### Symptoms

- Server stuck at GRUB, kernel panic, or Talos fails to parse machine config
- Console shows YAML parse errors (see [RCA](incidents/2026-02-config-drive-yaml-parse.md))

### Diagnose via Console

1. Use iKVM or IPMI to view the physical console
2. Look for YAML parse errors, missing config drive, or kernel panics

### Fix Config Drive in Rescue Mode

```bash
# Boot to rescue
./scripts/ovh-rescue-boot.sh
ssh root@<server-public-ip>

# Find and mount the config drive
./scripts/inspect-config-drive.sh

# Or manually — find and mount the config drive partition by label:
blkid | grep -i config-2
mkdir -p /mnt/config
mount $(blkid -L config-2) /mnt/config
cat /mnt/config/openstack/latest/user_data
```

If the active machine configuration is healthy, a config-drive fault alone does not require wiping a running node. When the machine cannot boot and the drive needs to be regenerated, correct the source, return the server to normal boot with `./scripts/ovh-normal-boot.sh` from the operator checkout, and follow the [planned reinstall procedure](#plan-an-intentional-reinstall).

### Prevention

- Config drive user data is base64-encoded to prevent OVH escape processing
  (see [RCA](incidents/2026-02-config-drive-yaml-parse.md))
- Template validation runs in CI via `scripts/validate-templates.py`
- The adapter checks identity readiness and a nonempty rendered configuration before reinstall

---

## Scenario 6: Full Recovery (Bricked to Operational)

End-to-end procedure to recover from a completely non-functional state.

### Prerequisites

- OVH API credentials (environment variables set)
- Tailscale OAuth client credentials
- Access to the Terraform state backend (or local state)
- The current `terraform.tfvars` configuration
- The OpenTofu release pinned in the recovered repository's `infra/versions.tf` (`make tofu-version` checks it)

### Steps

1. **Assess the situation**
   ```bash
   ./scripts/ovh-server-status.sh
   ```

2. **Locate the recovery material.** Verify that the state and configuration bundle, etcd snapshot, decryption identities and required PV streams are available. For loss of the server or backend, use Scenario 8.
3. **Reimage only when required.** For the existing server and backend, review the [intentional reinstall plan](#plan-an-intentional-reinstall). Wait for the OVH task and the new Talos API endpoint on the tailnet.
4. **Recover etcd before checking Kubernetes health.** With the original cluster PKI and empty etcd on the replacement node, use Scenario 7 to bootstrap from the verified snapshot.
5. **Recover application data.** Check the ZFS mirror and bound claim inventory, then follow [PV backup and restore](#pv-backup-and-restore) for each required filesystem. Verify the restored bytes and workload access. A recreated pool starts empty.
6. **Verify the cluster.** Run the full cluster checks against the recovered node and review a full provider plan before resuming the ordinary state writer.

---

## What Is and Isn't Backed Up

Restore is only as good as the backup. Know the boundary before you need it.

| Asset | Backed up? | Where | Restore path |
|-------|-----------|-------|--------------|
| **etcd** (cluster state: workloads, secrets, RBAC, CRDs) | ✅ every 6 h | Primary: OVH bucket, `<cluster_name>/` prefix (age, raw or zstd payload). Offsite: B2 `etcd/` (daily copy) | Scenario 7 |
| **Talos machine secrets** (PKI, etcd/k8s CA) | ✅ (inside OpenTofu state) | OpenTofu state → offsite config bundle `config/<date>/config-bundle.tar.gz.age` | Scenario 8 |
| **OpenTofu state, `terraform.tfvars`, `backend.tfvars`** | ✅ daily | Offsite config bundle | Scenario 8 |
| **Repo / machine config source** | ✅ daily (git bundle) | Offsite config bundle (`repo.bundle`) | Scenario 8 |
| **Workloads / add-ons** | ⤴️ rebuilt from Git (not backed up as data) | Git (Argo CD app-of-apps) | GitOps re-sync |
| **ZFS-LocalPV filesystem data** | Daily for bound filesystem claims, or on demand | Encrypted full stream under B2 `pv/<volume-handle>/` | [PV restore](#pv-backup-and-restore) |

A recreated mirror starts empty. Path (c) has been rehearsed with a disposable claim. The Offsite Backup workflow
exports bound filesystem claims daily and reports successful/failed counts.
Check the timestamp under each volume handle before using a backup for recovery.

The keys that decrypt the backups live in operator custody (password manager +
offline media, ADR-0018 decision 4), **never** in state, CI, or this repo:
- `AGE_SECRET_KEY` — decrypts the **etcd** snapshots (pairs with
  `talos_backup_age_public_key`).
- The **offsite** config-bundle age identity — decrypts the config bundle
  (pairs with the `OFFSITE_AGE_PUBKEY` secret).

These may be two different age identities. A restore drill that cannot find
both keys has found a real gap — that is the point of drilling.

---

### Rolling out the backup verifier image

After changing the verifier image, including a Renovate digest update, wait
for the reviewed OpenTofu apply. Talos stores the verifier CronJob in an
inline bootstrap manifest. On an existing cluster the live CronJob can
retain its previous image and command after the machine configuration updates.

Use an initialized consumer backend and a kubeconfig for the same cluster.
Run this in a private operator shell with Python and PyYAML. Stream the
machine configuration directly into the selector because it contains cluster
credentials. The selected CronJob references its Kubernetes Secret by name.

```bash
set -euo pipefail
umask 077
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

tofu -chdir=infra output -raw talos_machine_config | base64 -d | python3 -c '
import json, sys, yaml
config = next(doc for doc in yaml.safe_load_all(sys.stdin) if doc and "cluster" in doc)
manifest = next(m for m in config["cluster"]["inlineManifests"] if m["name"] == "talos-backup")
job = next(o for o in yaml.safe_load_all(manifest["contents"]) if o and
           (o["kind"], o["metadata"].get("namespace"), o["metadata"]["name"]) ==
           ("CronJob", "talos-backup", "talos-backup-verify"))
json.dump(job, sys.stdout)
' > "$work/desired.json"

check_verifier() {
  python3 - "$work/desired.json" "$work/live.json" <<'PYVERIFY'
import json, sys

def container_fields(path):
    with open(path) as f:
        containers = json.load(f)["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"]
    c = next(c for c in containers if c["name"] == "verify")
    return [c.get(key) for key in ("image", "workingDir", "env", "command", "securityContext")]

sys.exit(container_fields(sys.argv[1]) != container_fields(sys.argv[2]))
PYVERIFY
}
kubectl -n talos-backup get cronjob talos-backup-verify -o json > "$work/live.json"
if ! check_verifier; then
  kubectl apply --dry-run=server -f "$work/desired.json"
  kubectl apply -f "$work/desired.json"
  kubectl -n talos-backup get cronjob talos-backup-verify -o json > "$work/live.json"
fi
check_verifier

job=verify-release-$(date -u +%s)
kubectl -n talos-backup create job "$job" --from=cronjob/talos-backup-verify
kubectl -n talos-backup wait --for=condition=complete "job/$job" --timeout=10m
kubectl -n talos-backup logs "job/$job" > "$work/verify.log"
grep -q '^verify OK:' "$work/verify.log"
kubectl -n talos-backup get pods -l "job-name=$job" -o json |
  python3 -c '
import json, sys
pods = json.load(sys.stdin)["items"]
assert len(pods) == 1 and pods[0]["status"]["phase"] == "Succeeded"
status = next(c for c in pods[0]["status"]["containerStatuses"] if c["name"] == "verify")
assert status["user"]["linux"]["uid"] == 1000'
kubectl -n talos-backup delete job "$job"
```

Record the successful Job, the verified digest, and the storage suite's
backup freshness assertion. Keep the Job and its private diagnostics when
a verification step fails. The one-off Job exercises the new image directly.
The scheduled CronJob maintains its own `lastSuccessfulTime`.

## Scenario 7: etcd Snapshot Restore (Recover the Control Plane)

Use this when etcd is corrupted or lost but you want the cluster back as
**itself** — same secrets, same workloads — rather than a fresh install. This
is the single most important recovery path; it is the first drilled procedure
(ADR-0018 decision 5a).

> Snapshots are taken through the Talos API (`talos-backup` → `EtcdSnapshot`),
> so they **carry the etcd integrity hash** — restore does **not** need
> `--recover-skip-hash-check`. That flag is only for snapshots copied raw out of
> `/var/lib/etcd` with `talosctl cp`.

### Step 1: Fetch keys and the node endpoint

```bash
set -euo pipefail
umask 077
: "${RECOVERY_DIR:?set to an existing private, absolute recovery directory}"
[[ "$RECOVERY_DIR" == /* && -d "$RECOVERY_DIR" ]]
# Read the private identity without echo or shell history.
read -rs -p "etcd snapshot age identity: " AGE_SECRET_KEY
printf '\n'
```

Set `RECOVERY_TARGET=drill` for a rehearsal and use the talosconfig and address
from provisioning the scratch cluster on its isolated network. For an in-place
production recovery, set `RECOVERY_TARGET=production` and start from the consumer
checkout. Match the selected address to the recovery inventory before resetting a node.

```bash
case "${RECOVERY_TARGET:?choose drill or production}" in
    drill)
        export TALOSCONFIG="${SCRATCH_TALOSCONFIG:?absolute path to the scratch talosconfig}"
        NODE_IP="${SCRATCH_CONTROL_PLANE_IP:?address of the scratch control plane}"
        ;;
    production)
        export TALOSCONFIG="$RECOVERY_DIR/persistent.talosconfig"
        tofu -chdir=infra output -raw talosconfig > "$TALOSCONFIG"
        NODE_IP=$(tofu -chdir=infra output -raw tailscale_device_ip)
        ;;
    *) echo "Unknown recovery target" >&2; exit 1 ;;
esac
cd -- "$RECOVERY_DIR"
[[ "$TALOSCONFIG" == /* && -s "$TALOSCONFIG" ]]
talosctl -e "$NODE_IP" -n "$NODE_IP" version
```

### Step 2: Download the latest snapshot

For a synthetic rehearsal, use the fixture's encrypted archive as
`snapshot.age` in step 3. For an archived OVH snapshot, read with the **talos-backup writer**
credential that owns the objects. Obtain the source bucket's region from
custody or the `region` field of `tofu -chdir=infra output -json talos_backup_info`
from the consumer checkout.

```bash
# talos-backup writer creds — the identity that OWNS the snapshot objects. They
# are embedded in this sensitive output (which also builds the in-cluster secret):
#   tofu -chdir=infra output -raw talos_backup_secret_command
export AWS_ACCESS_KEY_ID='<from talos_backup_secret_command>'
export AWS_SECRET_ACCESS_KEY='<from talos_backup_secret_command>'

: "${BACKUP_REGION:?set to the region of the source OVH bucket}"
OVH_S3="https://s3.${BACKUP_REGION}.io.cloud.ovh.net"
BUCKET='<talos_backup_s3_bucket, from terraform.tfvars>'        # not an output (identifier, #300)

# Newest object under the cluster prefix (<cluster_name>/, from terraform.tfvars):
LATEST=$(aws --endpoint-url "$OVH_S3" s3api list-objects-v2 --bucket "$BUCKET" \
  --prefix '<cluster_name>/' \
  --query 'sort_by(Contents,&LastModified)[-1].Key' --output json | jq -er '.')
aws --endpoint-url "$OVH_S3" s3 cp "s3://$BUCKET/$LATEST" snapshot.age
```

If OVH itself is gone, pull from the offsite B2 copy instead (`etcd/` prefix,
using the B2 read credentials from custody) — this is the Scenario 8 entry point.

### Step 3: Decrypt and verify before resetting a node

The pinned backup image can write raw etcd snapshots even with compression
enabled (#368). Check the decrypted payload's zstd magic. Verify its embedded
snapshot hash by restoring it with a compatible etcdutl into a new temporary
directory before touching a node. Use an empty, private recovery directory.

```bash
set -euo pipefail
umask 077
age -d -i <(printf '%s\n' "$AGE_SECRET_KEY") -o snapshot.payload snapshot.age
magic=$(od -An -tx1 -N4 snapshot.payload | tr -d '[:space:]')
if [[ "$magic" == 28b52ffd ]]; then
    zstd -d snapshot.payload -o db.snapshot
else
    mv snapshot.payload db.snapshot
fi
etcdutl snapshot restore db.snapshot --data-dir=etcd-restore-check
```

A decryption, decompression or etcdutl error stops recovery. Retain the source
backup and try another version. The verification directory contains live
cluster secrets and belongs in the same protected scratch space as the snapshot.

### Step 4: Wipe etcd on the node (only if recovering in place)

Skip this if the node was just freshly reinstalled (etcd is already empty).
Otherwise wipe the ephemeral data so etcd starts clean:

```bash
talosctl -e "$NODE_IP" -n "$NODE_IP" reset --graceful=false --reboot --system-labels-to-wipe=EPHEMERAL
```

> This wipes the **EPHEMERAL** partition (etcd + container state). The ZFS
> `tank` pool uses separate partitions and **survives** this EPHEMERAL-only reset; the persisted
> machine config on the STATE partition also survives. Wait until etcd reports
> `STATE: Preparing` before continuing:

```bash
talosctl -e "$NODE_IP" -n "$NODE_IP" service etcd     # STATE must read: Preparing
```

### Step 5: Bootstrap from the snapshot

```bash
talosctl -e "$NODE_IP" -n "$NODE_IP" bootstrap --recover-from=./db.snapshot
```

### Step 6: Verify

```bash
# Set RECOVERY_ENDPOINT to the exact Kubernetes API URL selected for recovery.
: "${RECOVERY_ENDPOINT:?expected Kubernetes API URL of the recovery target}"
talosctl -n "$NODE_IP" -e "$NODE_IP" health
export KUBECONFIG="$PWD/recovery.kubeconfig"
talosctl -n "$NODE_IP" -e "$NODE_IP" kubeconfig --merge=false "$KUBECONFIG"
test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = "$RECOVERY_ENDPOINT"
kubectl get nodes
kubectl get pods -A          # workloads should be present from the restored state
```

### Multi-node note (future topology)

The persistent cluster currently has one control plane. For a future three-member
cluster, first compare `talosctl etcd members` and `talosctl service etcd` on
each reachable control plane. Two healthy, communicating voters can maintain
quorum. If quorum can be recovered, repair connectivity or replace the failed
member while preserving the current database. Use the sequence below only when
quorum cannot be recovered. [Talos 1.13 disaster recovery](https://docs.siderolabs.com/talos/v1.13/build-and-extend-talos/cluster-operations-and-maintenance/disaster-recovery)

1. Verify the snapshot as in step 3. Record the three recovery nodes and the
   intended API endpoint in the private recovery workspace. Locate the original
   machine secrets and use them for replacement control planes. For a drill,
   select the isolated recovery environment's endpoints and talosconfig.
2. Isolate any retired control planes from the recovery network. Confirm each
   recovery node has machine type `controlplane`. Point the Kubernetes API endpoint
   at the recovery nodes if their addresses changed. Newly provisioned members
   start empty. On each reused member with the documented EPHEMERAL layout, use
   the targeted reset in step 4, including on the node chosen for bootstrap.
3. Check `service etcd` directly on all three nodes. Once every instance reports
   `Preparing`, set `NODE_IP` to one designated control plane and perform step 5
   **once**. The other two members join as the recovered API endpoint comes up.
4. On each recovery node, query `etcd status` with that node as both the
   endpoint (`-e`) and target (`-n`). Require three distinct voting members in
   `etcd members`, healthy responses from all three and one leader. Then perform
   step 6 with the recovery endpoint. Confirm all expected nodes are Ready and
   that Argo CD reconciles a workload from its expected Git revision before
   returning the cluster to service. [Recovery decision](adr/0018-backup-restore-and-disaster-recovery.md)

---

## Scenario 8: Full-Loss Recovery from the Off-Provider Copy (OVH Gone)

The "OVH account/region is gone, all we have is B2 + the custody keys" path —
RTO target ≤ 1 working day (ADR-0018 decision 9). Everything needed is in the
B2 bucket and the two age identities.

### Step 1: Retrieve from custody

- B2 **read** credentials (key id + application key).
- The **offsite** config-bundle age identity.
- The **etcd** `AGE_SECRET_KEY`.

### Step 2: Recover the config bundle (state, tfvars, repo)

```bash
# Configure an rclone 'b2' remote (see .github/workflows/offsite-backup.yml for
# the exact shape; upload_cutoff=0 only matters for writes, not reads).
LATEST_DAY=$(rclone lsf b2:<bucket>/config/ | sort | tail -1)   # newest date dir
rclone copyto "b2:<bucket>/config/${LATEST_DAY}config-bundle.tar.gz.age" bundle.age
age -d -i <(printf '%s\n' "$OFFSITE_AGE_IDENTITY") -o bundle.tar.gz bundle.age
mkdir recover && tar -xzf bundle.tar.gz -C recover
# recover/ now holds: terraform.tfstate  terraform.tfvars  backend.tfvars  repo.bundle
```

### Step 3: Provision replacement compute and recover the cluster PKI

Work from the recovered **copy** of the state in a private encrypted or
memory-backed workspace. The original OpenTofu root describes the lost OVH
server and account. Use a fresh infrastructure state for the replacement
compute. Running `init -backend=false` skips initialization of the configured
S3 backend and does not convert it to a local backend.

```bash
set -euo pipefail
umask 077
git clone recover/repo.bundle src
mkdir identity
# The consumer stores the rendered Talos config in a base64-encoded output.
jq -er '.outputs.talos_machine_config.value' recover/terraform.tfstate \
  | base64 -d > identity/original.yaml
talosctl gen secrets --from-controlplane-config identity/original.yaml \
  -o identity/machine-secrets.yaml
```

Generate a fresh machine configuration with the restored cluster CAs and
encryption secret. Supply a **new node hostname, reachable replacement API
endpoint and matching Talos/Kubernetes versions**. Keep the recovered file
private. It can contain the original network and single-use join settings.
Use a scratch network and identity for rehearsals. Restrict its egress so
restored CronJobs cannot write to production backup targets or other external
systems using credentials from the snapshot.

For the hourly compute recovery target, reserve a port/address on the new
provider network first. Restrict Talos (TCP 50000) and Kubernetes (TCP 6443)
ingress to the recovery operators. Use the same cluster name, pod CIDRs,
service CIDRs and DNS domain as the source, so restored Service and
Pod addressing remains consistent. This example handles the current Cilium
single-control-plane layout.

```bash
: "${RECOVERY_ENDPOINT:?full https URL for the new Kubernetes API}"
: "${RECOVERY_HOSTNAME:?new rescue node name}"
: "${TALOS_VERSION:?Talos version from the recovered deployment}"
: "${KUBERNETES_VERSION:?Kubernetes version from the recovered deployment}"
# Copy only the cluster network settings from the source config.
python3 - "$RECOVERY_HOSTNAME" <<'PYRECOVERY'
from pathlib import Path
import sys
import yaml

source = next(doc for doc in yaml.safe_load_all(Path("identity/original.yaml").read_text())
              if doc and "cluster" in doc)
cluster = source["cluster"]
network = dict(cluster["network"])
network["cni"] = {"name": "none"}
patch = {"cluster": {"network": network, "proxy": {"disabled": True},
                     "allowSchedulingOnControlPlanes": True, "discovery": {"enabled": False}}}
hostname = {"apiVersion": "v1alpha1", "kind": "HostnameConfig",
            "auto": "off", "hostname": sys.argv[1]}
Path("identity/network.yaml").write_text(yaml.safe_dump_all([patch, hostname]))
Path("identity/cluster-name").write_text(cluster["clusterName"])
PYRECOVERY
talosctl gen config "$(cat identity/cluster-name)" "$RECOVERY_ENDPOINT" \
  --with-secrets identity/machine-secrets.yaml \
  --talos-version "$TALOS_VERSION" --kubernetes-version "$KUBERNETES_VERSION" \
  --config-patch-control-plane @identity/network.yaml --output-dir identity/generated
talosctl validate -c identity/generated/controlplane.yaml -m cloud
```

Boot a single hourly VM from the version-matched Talos image for the replacement
provider. On OpenStack, pre-create the operator-restricted port and use it with
an uploaded Talos OpenStack Glance image and the generated config:

```bash
openstack server create "$RECOVERY_HOSTNAME" --flavor "$RECOVERY_FLAVOR" \
  --image "$TALOS_GLANCE_IMAGE" --port "$RECOVERY_PORT" \
  --user-data identity/generated/controlplane.yaml --wait
export TALOSCONFIG="$PWD/identity/generated/talosconfig"
# Set NODE_IP to the new VM's Talos management address. Verify its identity.
talosctl -n "$NODE_IP" -e "$NODE_IP" version
```

Leave this node waiting for etcd bootstrap. The snapshot bootstrap in Step 4
must be the **first** bootstrap on the fresh VM. The normal provisioning
modules create a new etcd cluster automatically, so use only a compute adapter
or provider-native VM operation during recovery.

### Step 4: Restore etcd, re-establish GitOps

1. Restore etcd on the new VM using the latest B2 `etcd/` snapshot and its
   `AGE_SECRET_KEY`. Use the decryption and hash verification from Scenario 7,
   then `talosctl -n "$NODE_IP" -e "$NODE_IP" bootstrap --recover-from=db.snapshot`.
   Follow Scenario 7 Step 6 to generate a dedicated kubeconfig and check that
   its selected API URL matches the replacement's `RECOVERY_ENDPOINT`.
2. Verify the recovered Argo CD root Application. If missing, seed it from
   `gitops/bootstrap/root-app.yaml` using the recovery kubeconfig. Verify
   child synchronization and health, starting with the stateless guestbook.
3. Restore each exported PV from B2 using the [PV restore procedure](#pv-backup-and-restore).

---

## PV backup and restore

For the single-node ZFS StorageClass, take a full ZFS stream per filesystem PV
using the current offsite age public key and delete-less, bucket-scoped B2
writer. Verify Object Lock and default retention on the destination bucket
with its administrator before first use. Follow the existing `[b2]` S3
remote configuration in the offsite backup workflow. Keep the private age
identity in the two custody locations. The scheduled export is crash-consistent. For application-consistent recovery,
use a workload backup hook or quiesce writers before an on-demand export.

```bash
# From an authorized Linux operator/backup host with kubectl, Python, age
# and rclone. TMPDIR needs enough free space for the encrypted full stream.
# The PV name is visible in kubectl get pvc -A, column VOLUME.
export B2_BUCKET OFFSITE_AGE_PUBKEY
scripts/backup-zfs-pv.sh "$PV"
```

Record the returned object key alongside the claim namespace, name and
snapshot time in the operator's recovery inventory. If the process is killed
before cleanup, inspect `zfs list -t snapshot` for the exact snapshot name
and remove only the abandoned `@offsite-<time>-<uuid>` snapshot.

### Path (c) rehearsal

1. On a disposable claim, write and sync a known file. Record its sha256 and
   the source claim/PV mapping. Export the PV with the command above.
2. On the isolated recovery ZFS host, select a new dataset under a scratch
   pool. Use a matching OpenZFS version or later with compatible features.
   Supply the offsite age identity from custody via a private memory-backed
   file. The stream can contain the full application's private data.
3. Restore the selected full stream, keeping plaintext off the operator disk:

```bash
set -euo pipefail
: "${OBJECT_KEY:?Use the recorded pv/...zfs.age object key}"
: "${SCRATCH_DATASET:?Use a new child in the isolated recovery pool}"
: "${SCRATCH_MOUNT:?Use an empty mount directory on that host}"
: "${AGE_IDENTITY_FILE:?Use a private memory-backed identity file}"
rclone cat "b2:$B2_BUCKET/$OBJECT_KEY" \
  | age -d -i "$AGE_IDENTITY_FILE" \
  | zfs receive -u -o canmount=noauto -o "mountpoint=$SCRATCH_MOUNT" "$SCRATCH_DATASET"
zfs mount "$SCRATCH_DATASET"
sha256sum "$SCRATCH_MOUNT/drill-sentinel"
```

4. Compare the digest with the recorded value. For application recovery, use
   a replacement ZFS PVC and copy the recovered filesystem into that offline
   PVC preserving modes, ownership and extended attributes. Verify the app's
   own integrity check before restarting writers. Restoring an etcd PV object
   alone does not populate its replacement dataset.
5. Record export duration, bytes, restore time and integrity result in #361.
   Release the scratch resources under the isolated drill teardown procedure.

## Restore Drills

> *A backup that has not restored is a hypothesis.* Drilling is what turns it
> into a recovery capability (ADR-0018 decision 5).

**Cadence**
- **Quarterly** — rotate through single-node etcd, three-member recovery, PV
  data, and full-loss paths on isolated scratch infrastructure.
- **At least annually** — Scenario 8 (full-loss recovery from the off-provider
  copy alone).

**Drill prerequisites** — a full cloud drill is **operator-in-the-loop**: the CI
automation deliberately cannot self-serve these (surfaced by drill #1). Gather
them before starting:
- The **age identity** that decrypts the snapshots — from custody, held **in
  memory only** (ADR-0018 decisions 4 & 5).
- **OpenStack / OVH Public Cloud credentials** (`OS_*`) to stand up the ephemeral
  scratch VM.
- The **machine secrets** (from OpenTofu state / the config bundle) if the drill
  must reproduce cluster *identity* — a bare `bootstrap --recover-from` on a node
  with *different* secrets restores the **data** but not the same cluster
  identity.

**Drill safety rules** (ADR-0018 decision 5):
- Run in an **isolated scratch environment** (e.g. an ephemeral OVH Public Cloud
  VM), **never** the live cluster or the e2e project.
- Keep the age identity **in memory only** for the duration of the drill.
- **Crypto-shred** the scratch environment on teardown (destroy the VM; do not
  leave decrypted snapshots or keys on disk).
- Record timing and any gaps found — a drill that finds nothing usually means it
  wasn't exercised hard enough.

For a credential-free rehearsal, run **Disposable Talos restore** from the
Actions tab. It boots a single Talos QEMU guest with fresh machine secrets and
Argo CD, encrypts and decrypts a real etcd snapshot with a temporary age key,
then wipes the guest's EPHEMERAL partition. After Talos bootstraps from the
snapshot, the workflow checks the original namespace UID and marker value,
deletes the restored guestbook Deployment, and requires Argo CD to recreate it
from the pinned Git commit with a new UID and healthy Pods. The runner destroys
the VM and verifies cleanup. The full quarterly test also requires an archived
production snapshot, its recovery identity from custody, and the isolated OVH
scratch environment described above.

**Drill log**

| Date | Scenario | Environment | Result | Time to restore | Gaps found |
|------|----------|-------------|--------|-----------------|------------|
| 2026-07-11 | 7 (etcd) — mechanism | Local etcd container | Snapshot restored and data verified. | About 3 min overall | Tested the database restore in isolation. [Report](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/318#issuecomment-4948945642) |
| 2026-12-01 | 7 (etcd) — node bootstrap and GitOps | Disposable single-node Talos v1.13.5 QEMU guest, fresh PKI and in-run snapshot | Restored the namespace UID and marker. Argo CD recreated the guestbook from its pinned Git revision. The fixture verified teardown. | 245 s from reset to healthy guestbook | Covered a single control plane with a temporary age key. [Hosted drill](https://github.com/xd-ventures/tf-xd-venture-talos01/actions/runs/46639670742/job/142615213358) |
| 2026-12-01 | (c) filesystem PV | disposable claim and distinct recovery dataset on the live test pool, locked B2 copy | Source writer synced a sentinel. Exported a 47,704-byte encrypted full stream and restored it from B2. The restored file matched byte for byte. | Export 14 s. | Prefix-scoped B2 keys return HTTP 403 for HEAD on an absent object. Skip the destination probe on UUID object names. A delete-less one-hour key was revoked after readback. The ciphertext remains under seven-day governance lock until 2026-12-08 UTC. The drill used a temporary age key and tested data restoration on the same host. |
| 2026-12-12 | 7 (etcd) — repeat node restore | Fresh single-node Talos v1.13.5 QEMU guest and encrypted fixture snapshot | Verified the pre-snapshot marker and namespace UID. Argo CD recreated the deleted guestbook at the pinned revision. Guest and network teardown passed. | 386 s from reset to healthy guestbook | Repeated the single-node rehearsal. The archived OVH backup remains the next operational test. [Run and cleanup](https://github.com/xd-ventures/tf-xd-venture-talos01/actions/runs/48979437463/job/150648464476) |
| Pending | 7 (etcd) — operational drill | Isolated hourly OVH Public Cloud VM | Awaiting the latest talos-backup production archive and the custodian-held recovery identity. | — | Verify bootstrap, workload reconciliation and teardown on the recovery VM. [Drill acceptance](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/318) |

---

## IPMI/SOL Access Reference

OVH provides IPMI-based access for out-of-band management:

| Method | Command | Use When |
|--------|---------|----------|
| iKVM console | `./scripts/ovh-ipmi-access.sh` | Visual console needed |
| iKVM screenshot | MCP `get_screenshot` tool | Quick visual check |
| Rescue mode SSH | `./scripts/ovh-rescue-boot.sh` | Disk inspection needed |
| Normal boot restore | `./scripts/ovh-normal-boot.sh` | After rescue diagnosis |

## Diagnostic Commands

| Command | Purpose |
|---------|---------|
| `talosctl version` | Verify Talos API is responsive |
| `talosctl health` | Full cluster health check |
| `talosctl service` | List Talos system services |
| `talosctl dmesg` | Kernel messages |
| `talosctl logs kubelet` | Kubelet logs |
| `talosctl logs etcd` | etcd logs |
| `talosctl read /proc/modules` | Loaded kernel modules (ZFS extension check) |
| `kubectl debug node/$NODE -it --profile=sysadmin --image=alpine -- nsenter -t 1 -m -- /usr/local/sbin/zpool status` | ZFS pool health (Talos has no shell — `talosctl` cannot run host binaries) |

## Related Documents

- [ADR-0018: Backup, Restore & Disaster Recovery](adr/0018-backup-restore-and-disaster-recovery.md) — the decisions behind Scenarios 7–8 and the drill cadence
- [Operations Runbook](OPERATIONS_RUNBOOK.md) — routine operational procedures
- [Testing Strategy](TESTING_STRATEGY.md) — validation phases and debugging
- [Architecture Overview](ARCHITECTURE.md) — failure modes table
- [RCA: Config Drive YAML Parse](incidents/2026-02-config-drive-yaml-parse.md) — root cause analysis of the config drive outage
