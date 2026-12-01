# Talos image signature policy evaluation

The draft in `docs/examples/image-verification.yaml` verifies selected
repositories against the Kubernetes release promotion identity. Talos matches
repository names across tags and digests, in rule order. Images without a
matching rule keep their current pull behavior. This allows bootstrap of
the digest-pinned CLI and ZFS utility image, for which the registry
returned no discoverable Cosign signature. The policy is opt-in. Repeat the rehearsal when image references or trusted
signers change. [Talos 1.13 policy reference](https://github.com/siderolabs/talos/blob/v1.13.5/website/content/v1.13/reference/configuration/security/imageverificationconfig.md)

## Inventory and registry checks

Source inventories were the Talos v1.13.5 Kubernetes bundle, inline manifests,
Cilium 1.20.5, Argo CD 10.20.0 and zfs-localpv 2.11.2 rendered charts,
the Git-managed guestbook, and the cluster-check pods. The probe used Cosign
3.1.6. A discoverable signature alone does not establish which signer should
be trusted. Recheck the deployed tfvars and actual node images at each rollout.

| Image and version | Registry evidence and policy |
|---|---|
| `registry.k8s.io/{kube-apiserver,kube-controller-manager,kube-scheduler}:v1.36.2`, `etcd:v3.6.12`, `coredns/coredns:v1.14.2`, `pause:3.10.1`, `networking/kube-network-policies:v1.0.0` | Kubernetes promotion signature verified. Covered by the draft when pulled. Cilium replaces the default Talos Flannel and kube-proxy on bare metal. |
| `registry.k8s.io/sig-storage/` csi-node-driver-registrar v2.13.0, csi-provisioner v5.2.0, csi-resizer v1.13.2, csi-snapshotter and snapshot-controller v8.2.0 | Kubernetes promotion signature verified. Exact repository rules in draft. |
| `ghcr.io/siderolabs/kubelet:v1.36.2` | Keyless signature discoverable. Defer Sidero identity policy until installer and kubelet have been tested together. |
| `factory.talos.dev/metal-installer/<schematic>:<talos-version>` | The reference depends on the configured extensions and OS version. Check the actual reference from rendered configuration before an upgrade. |
| `quay.io/cilium/` cilium, operator-generic and hubble-relay v1.20.5, cilium-envoy v1.39.6-1794557904-dee711ff0e84b106edd0abcdd71961af1b870359 | Keyless signatures discoverable. Confirm the upstream release signing identities before extending enforcement. |
| `quay.io/cilium/` cilium-cli-ci v0.18.2, hubble-ui and hubble-ui-backend v0.13.6 | No discoverable signatures. The install CLI and rendered chart references are digest-pinned. |
| `quay.io/argoproj/argocd:v3.6.3`, `ghcr.io/dexidp/dex:v2.46.1` | Keyless signatures discoverable. Confirm both upstream release identities before adding rules. |
| `ecr-public.aws.com/docker/library/redis:8.6.4-alpine`, `docker.io/openebs/zfs-driver:2.11.2`, `gcr.io/google-samples/gb-frontend:v5` | No discoverable signatures for the chart/guestbook references. |
| `docker.io/library/alpine:3.24`, `ghcr.io/siderolabs/talos-backup:v0.1.0-beta.3`, `docker.io/library/busybox:1.37` | Bootstrap and backup defaults use pinned digests. BusyBox is pulled by storage/config probes. No discoverable signatures for these tags. |

For a changed image, verify the release identity explicitly.

```bash
cosign verify --certificate-oidc-issuer=https://accounts.google.com \
  --certificate-identity=krel-trust@k8s-releng-prod.iam.gserviceaccount.com \
  registry.k8s.io/coredns/coredns:v1.14.2
```

## Node rehearsal and removal

1. Collect `talosctl image list --namespace system` and `talosctl image list --namespace cri` on the node. Compare them with current workload and CronJob specs, including init containers. Include the declared images in machine configuration inline manifests and the installer reference. Review newly introduced registries and images absent from the cache. Record image references only.
2. On the test node, run `talosctl patch mc --mode=try --timeout=10m --patch @docs/examples/image-verification.yaml`. Confirm the active controller rules with `talosctl get imageverificationrules`.
3. Exercise node pulls with `talosctl image pull --namespace cri <ref>` for the actual Cilium CLI, agent, ZFS image, CoreDNS, Argo CD and CSI images. Exercise etcd and kubelet with `--namespace system`. Talos can reuse a cached image during a pull. To test signature evaluation for cached references, call the authenticated Talos gRPC method `machine.ImageService/Verify` with `{"imageRef":"<ref>"}`. Read `verified` for the expected signer and check that a deliberately incorrect signer returns a verification error. Keep client keys private. Check pod events for failed pulls, Cilium rollout status, DNS, storage checks and Argo CD health. Check a mismatched signer against a non-bootstrap repository in an isolated fixture before broader enforcement.
4. Let try mode expire and confirm the rules disappear. To persist a validated policy, include the document in the module's machine configuration patches. Remove it there and reapply the complete desired config to disable. Record the pull outcomes and actual OS version in issue #303 before enabling it by default. Repeat inventory and signer checks for image upgrades.

## Node rehearsal on 2026-12-01

On the persistent test node running Talos v1.13.5 and Kubernetes v1.36.2,
the 12 repository rules were active for a four-minute try-mode window. A
temporary thirteenth rule targeted a signed, unused Kubernetes test image
with an intentionally incorrect identity.

| Talos check | Observed result |
|---|---|
| `ImageService/Verify` | Twelve references verified against the Kubernetes promotion signer. Seventeen references matched no rule, including the configured factory installer. The incorrect signer for `registry.k8s.io/e2e-test-images/agnhost:2.53` returned `PermissionDenied` because its certificate identified the Kubernetes promotion signer. |
| Node image pulls | All 28 workload, inline bootstrap, container runtime and system image references pulled successfully. These included the Cilium install CLI and runtime, ZFS setup and CSI driver, CoreDNS, Argo CD and backup images. The installer was evaluated separately through the verification API. |
| Cluster health | Kubernetes API readiness and Cilium, CoreDNS, Argo CD server and ZFS node-driver rollouts passed while the temporary rules were active. |

The live CoreDNS image was v1.13.2, and both pause 3.10 and 3.10.1 were
present. All three verified. The inline and scheduled jobs referenced both
Alpine 3.21 and 3.24. Both remained pullable. The rendered machine configuration referenced the v1.14.0 metal-installer.
The applied installer output, machine configuration generator input and
running server all reported v1.13.5. The rehearsal exercised only the
rendered installer reference through the verification API.

After the four-minute window, Talos automatically restored the original
empty ruleset. The same CoreDNS reference then reported `verified: false`
through the API. Kubernetes API and node readiness passed after rollback.
