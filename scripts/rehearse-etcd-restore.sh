#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

set -euo pipefail
umask 077
: "${RUNNER_TEMP:?Run on a disposable GitHub-hosted runner}"
[[ "${GITHUB_ACTIONS:-}" == true ]]
work="$RUNNER_TEMP/dr"
name=dr
talosctl="$work/talosctl"
state="$work/state"
export KUBECONFIG="$work/kubeconfig" TALOSCONFIG="$work/talosconfig"
# This demonstration uses only the local KVM network and a newly generated PKI.
node=10.5.0.2
talos=("$talosctl" --talosconfig "$TALOSCONFIG" -n "$node" -e "$node")
guestbook_revision=8088f4c0d970abb09e250248cc97e35623447cb5

wait_for_guestbook() {
    kubectl -n argocd wait application/guestbook \
        --for="jsonpath={.status.sync.revision}=$guestbook_revision" --timeout=8m
    kubectl -n argocd wait application/guestbook --for=jsonpath='{.status.sync.status}'=Synced --timeout=8m
    kubectl -n argocd wait application/guestbook --for=jsonpath='{.status.health.status}'=Healthy --timeout=8m
    kubectl -n guestbook rollout status deployment/guestbook-ui --timeout=5m
}

case "${1:-}" in
    create)
        cat > "$work/machine-patch.yaml" <<'PATCH'
cluster:
  allowSchedulingOnControlPlanes: true
PATCH
        sudo env KUBECONFIG="$KUBECONFIG" "$talosctl" cluster create qemu \
            --name "$name" --state "$state" --presets disk-image --talos-version v1.13.5 \
            --kubernetes-version 1.36.2 --controlplanes 1 --workers 0 --cidr 10.5.0.0/24 \
            --memory-controlplanes 5GiB --cpus-controlplanes 2 --disks virtio:14GiB \
            --talosconfig-destination "$TALOSCONFIG" --config-patch "@$work/machine-patch.yaml"
        sudo chown "$(id -u):$(id -g)" "$KUBECONFIG" "$TALOSCONFIG"
        kubectl wait --for=condition=Ready node --all --timeout=3m
        # The destructive step is limited to the single guest created here.
        kubectl get nodes -o json | jq -e --arg ip "$node" '
          .items | length == 1 and (.[0].status.addresses | any(.type == "InternalIP" and .address == $ip))' >/dev/null
        helm install argocd argo-cd --repo https://argoproj.github.io/argo-helm \
            --version 10.20.0 --namespace argocd --create-namespace --wait --timeout 7m \
            --set dex.enabled=false --set notifications.enabled=false --set applicationSet.enabled=false
        kubectl patch --local -f gitops/apps/guestbook.yaml --type=merge \
            -p "{\"spec\":{\"source\":{\"targetRevision\":\"$guestbook_revision\"}}}" -o yaml | kubectl apply -f -
        wait_for_guestbook
        ;;
    restore)
        sudo test -d "$state/$name"
        kubectl get nodes -o json | jq -e --arg ip "$node" '
          .items | length == 1 and (.[0].status.addresses | any(.type == "InternalIP" and .address == $ip))' >/dev/null
        original_boot=$("${talos[@]}" read /proc/sys/kernel/random/boot_id)
        [[ "$original_boot" =~ ^[0-9a-f-]{36}$ ]]
        expected_api=$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')
        cluster_uid=$(kubectl get namespace kube-system -o jsonpath='{.metadata.uid}')
        kubectl create configmap recovery-marker --from-literal=value=before-snapshot
        "${talos[@]}" etcd snapshot "$work/source.snap"
        original_hash=$(sha256sum "$work/source.snap" | cut -d' ' -f1)
        key_dir=$(mktemp -d /dev/shm/restore-key.XXXXXXXX)
        trap 'rm -rf -- "$key_dir"' EXIT
        age-keygen -o "$key_dir/key" 2>/dev/null
        recipient=$(age-keygen -y "$key_dir/key")
        zstd -q -c "$work/source.snap" | age -r "$recipient" > "$work/backup.age"
        rm "$work/source.snap"
        age -d -i "$key_dir/key" "$work/backup.age" | zstd -q -d -c > "$work/recovered.snap"
        printf '%s  %s\n' "$original_hash" "$work/recovered.snap" | sha256sum --check --status
        kubectl patch configmap recovery-marker --type=merge -p '{"data":{"value":"after-snapshot"}}'
        [[ "$(kubectl get configmap recovery-marker -o jsonpath='{.data.value}')" == after-snapshot ]]

        started=$SECONDS
        "${talos[@]}" reset --graceful=false --reboot --system-labels-to-wipe=EPHEMERAL --wait=false
        deadline=$((SECONDS + 480))
        while true; do
            boot=$(timeout 8 "${talos[@]}" read /proc/sys/kernel/random/boot_id 2>/dev/null || true)
            if [[ "$boot" =~ ^[0-9a-f-]{36}$ && "$boot" != "$original_boot" ]] &&
                timeout 8 "${talos[@]}" service etcd 2>/dev/null | grep -Ei 'STATE.*Preparing' >/dev/null; then
                break
            fi
            (( SECONDS < deadline )) || { echo "Guest did not reach etcd preparation after reset" >&2; exit 1; }
            sleep 3
        done
        "${talos[@]}" bootstrap --recover-from="$work/recovered.snap"
        "${talos[@]}" health --server=false --control-plane-nodes "$node" --wait-timeout=8m
        "${talos[@]}" kubeconfig --merge=false "$work/recovery.kubeconfig"
        export KUBECONFIG="$work/recovery.kubeconfig"
        [[ "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" == "$expected_api" ]]
        [[ "$(kubectl get namespace kube-system -o jsonpath='{.metadata.uid}')" == "$cluster_uid" ]]
        [[ "$(kubectl get configmap recovery-marker -o jsonpath='{.data.value}')" == before-snapshot ]]

        # A restored Deployment could merely be an etcd object. Force Argo CD
        # to create a different Deployment from the same Git commit.
        wait_for_guestbook
        previous_uid=$(kubectl -n guestbook get deployment guestbook-ui -o jsonpath='{.metadata.uid}')
        kubectl -n guestbook delete deployment guestbook-ui --wait=true --timeout=2m
        kubectl -n argocd annotate application guestbook argocd.argoproj.io/refresh=hard --overwrite
        deadline=$((SECONDS + 360))
        while true; do
            uid=$(kubectl -n guestbook get deployment guestbook-ui --ignore-not-found -o jsonpath='{.metadata.uid}')
            [[ -z "$uid" || "$uid" == "$previous_uid" ]] || break
            (( SECONDS < deadline )) || { echo "Git-managed Deployment was not recreated" >&2; exit 1; }
            sleep 3
        done
        wait_for_guestbook
        echo "Recovered snapshot marker, cluster identity and Git-synchronized guestbook in $((SECONDS - started))s."
        ;;
    destroy)
        if sudo test -d "$state/$name"; then
            sudo "$talosctl" cluster destroy --name "$name" --state "$state"
        fi
        if sudo test -d "$state/$name" || sudo pgrep -f "[q]emu-system-.*$state/$name/" >/dev/null ||
            ip -j address show | jq -e 'any(.[].addr_info[]; .local == "10.5.0.1")' >/dev/null; then
            echo "Guest, state or fixture bridge still exists" >&2
            exit 1
        fi
        if [[ -d "$work" ]]; then sudo find "$work" -depth -delete; fi
        echo "Verified removal of the local VM, fixture network and scratch files."
        ;;
    *) exit 2 ;;
esac
