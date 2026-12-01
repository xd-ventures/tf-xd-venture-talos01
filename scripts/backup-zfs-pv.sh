#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki
set -euo pipefail

# Export one ZFS-LocalPV as a full, independently restorable encrypted stream.
# The invoking host supplies kubectl, age, rclone, and the scoped B2 remote.
: "${OFFSITE_AGE_PUBKEY:?Supply the public offsite age recipient}"
: "${B2_BUCKET:?Supply the Object-Locked offsite bucket}"
if [[ $# != 1 || -z "$1" || "$1" == -* ]]; then
    echo "Usage: backup-zfs-pv.sh PV_NAME" >&2
    exit 2
fi
pv=$1
namespace=openebs
driver=$(kubectl get pv "$pv" -o jsonpath='{.spec.csi.driver}')
[[ "$driver" == "zfs.csi.openebs.io" ]] || { echo "Expected a ZFS-LocalPV" >&2; exit 1; }
handle=$(kubectl get pv "$pv" -o jsonpath='{.spec.csi.volumeHandle}')
volume=(kubectl -n "$namespace" get zfsvolume "$handle")
pool=$("${volume[@]}" -o jsonpath='{.spec.poolName}')
node=$("${volume[@]}" -o jsonpath='{.spec.ownerNodeID}')
[[ -n "$pool" && -n "$node" ]] || { echo "Incomplete ZFSVolume metadata" >&2; exit 1; }

# Select exactly the Ready CSI node pod that hosts this PV, including during
# DaemonSet rollouts. Abort on ambiguous ownership.
pods=$(kubectl -n "$namespace" get pods -l app=openebs-zfs-node \
    --field-selector "spec.nodeName=$node,status.phase=Running" -o json)
pod=$(python3 -c '
import json, sys
ready = [p["metadata"]["name"] for p in json.load(sys.stdin)["items"]
         if not p["metadata"].get("deletionTimestamp") and
         any(c["type"] == "Ready" and c["status"] == "True"
             for c in p["status"].get("conditions", []))]
if len(ready) != 1:
    sys.exit("Expected exactly one Ready ZFS node plugin")
print(ready[0])
' <<< "$pods")
zfs=(kubectl -n "$namespace" exec "$pod" -c openebs-zfs-plugin -- chroot /host /usr/local/sbin/zfs)
dataset="$pool/$handle"
type=$("${zfs[@]}" list -H -o type "$dataset")
[[ "$type" == "filesystem" ]] || { echo "Only ZFS filesystem PVs are supported" >&2; exit 1; }

stamp="$(date -u +%Y%m%dT%H%M%SZ)-$(cat /proc/sys/kernel/random/uuid)"
snapshot="$dataset@offsite-$stamp"
object="b2:$B2_BUCKET/pv/$handle/$stamp.zfs.age"
umask 077
work=$(mktemp -d)
snapshot_created=false
cleanup() {
    local rc=$?
    if [[ "$snapshot_created" == true ]]; then
        "${zfs[@]}" destroy "$snapshot" || rc=1
    fi
    rm -f -- "$work/stream.age"
    rmdir -- "$work"
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
"${zfs[@]}" snapshot "$snapshot"
snapshot_created=true
printf "Created temporary snapshot %s\n" "$snapshot" >&2
# Stage only ciphertext. A failed zfs send must never publish a partial object.
"${zfs[@]}" send -c "$snapshot" | age -r "$OFFSITE_AGE_PUBKEY" > "$work/stream.age"
# A prefix-restricted B2 key gets 403 on HEAD of a nonexistent key. This
# UUID is unique per export. Object Lock protects the uploaded version.
rclone copyto "$work/stream.age" "$object" --no-check-dest --s3-no-check-bucket --s3-upload-cutoff 0
printf 'Backup object: pv/%s/%s.zfs.age\n' "$handle" "$stamp"
