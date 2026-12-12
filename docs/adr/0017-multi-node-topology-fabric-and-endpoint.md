# ADR-0017: Multi-Node Topology, Node Fabric, and HA Endpoint

> **Egress monitoring (2026-12-12).** For cross-provider placement, sum billable outbound bytes by source pool. Warn at 80% of the allowance or when the trailing seven-day rate projects exhaustion before reset. At 95%, review replica placement, image caching and telemetry. The worksheet shows how a rebuild affects the projected invoice and when it consumes the node-price saving. Actual site measurements and the fabric decision remain open. [Worked forecast](../guides/CROSS_PROVIDER_NETWORK.md#worked-forecast-and-break-even) · [Site measurements](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/342) · [Fabric benchmark](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/333)

## Status
Proposed

The design decisions below are made, but acceptance is gated on the fabric validation
benchmark (#333). **Flip procedure**: when #333 completes, one PR (referencing #340)
fills the pre-named "Benchmark record (#333)" section under Consequences with the
measured results per arm and the verdict (including whether the decision-3 fallback
activates), changes this Status to Accepted, and updates the README index row — that
status-flip edit is the sanctioned exception to the append-only ADR rule, mirroring
the amendment-note precedent.

### Cilium MTU clarification, 2026-12-01

The 1,230-byte target in decision 1 is the IPv4 **Pod route MTU**. The
Tailscale TUN interface defaults to 1,280 bytes. For the proposed fabric,
pass `MTU=1280` to Cilium's Helm chart. Cilium then subtracts the 50 bytes
for IPv4 VXLAN. Passing `MTU=1230` subtracts the encapsulation overhead
a second time and calculates a 1,180-byte route. A different underlay or
address family needs its own measured packet budget. [Tailscale TUN default](https://github.com/tailscale/tailscale/blob/3ec5be3f510f74738179c1023468343a62a7e00f/net/tstun/mtu.go#L76-L80) · [Cilium Helm setting](https://docs.cilium.io/en/stable/helm-reference/) · [Cilium v1.20.5 route calculation](https://github.com/cilium/cilium/blob/v1.20.5/pkg/mtu/mtu.go) · [Module correction and guest test](https://github.com/xd-ventures/terraform-talos-cluster/pull/67)

### Provider boot evidence, 2026-12-01

The July check established that both providers offer an iPXE path to Talos Image Factory. Booting an hourly node, applying its machine configuration, reaching it over Tailscale, rebooting from disk and verifying teardown are still pending for both providers.

Try Latitude.sh first because its provider accepts a Factory URL directly and publishes a Talos example. Select hourly billing explicitly because its default is monthly. Cherry Servers expects a base64-encoded iPXE program and supports custom iPXE on a subset of plans. The two hardware trials will determine which adapter to implement first. [Latitude.sh server schema](https://github.com/latitudesh/terraform-provider-latitudesh/blob/v4.8.1/docs/resources/server.md) · [Cherry Servers server schema](https://github.com/cherryservers/terraform-provider-cherryservers/blob/v1.6.1/docs/resources/server.md) · [Adapter contract and trial record](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/343#issuecomment-7296682446)

### Tailscale extension mode clarification, 2026-12-01

For Talos v1.13.5, the packaged Tailscale 1.98.3 extension invokes
containerboot with `TS_USERSPACE=false`, selecting a host TUN interface.
The `true` default attributed to the extension in the July text belongs to
upstream containerboot when that variable is unset. Decision 1 keeps the
explicit `false` setting so the fabric states its host-network requirement.
[Factory extension version and digest](https://factory.talos.dev/version/v1.13.5/extensions/official) · [Talos service environment](https://github.com/siderolabs/extensions/blob/78d1a7618c880f2471ae2f32b597da26baa2202b/network/tailscale/tailscale.yaml#L10-L15) · [Containerboot default](https://github.com/tailscale/tailscale/blob/8f2c8d6a14419e95fb9d02d6bf6113893daef5c3/cmd/containerboot/settings.go#L107)

With the packaged daemon and private test peers, ordinary sockets could
bind the advertised overlay address and exchange TCP in both directions
in TUN mode. In netstack mode both peers passed direct Tailscale pings
and exchanged TCP through the daemon, but binding the same addresses in
host processes returned `EADDRNOTAVAIL`. This matters when etcd selects
its advertised and listen addresses and kubelet selects its node IP from
the tailnet CIDR. The three-node performance and cross-provider path
criteria remain open. [Host socket measurements](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/333#issuecomment-7313035497)

## Date
2026-07-09

## Context

The module (ADR-0016) must express multi-node clusters even while production stays single-node, and a persistent multi-node cluster is a **gated** future step (enter on real HA need, ≥ 2 workers, benchmark pass, and non-shared-vCPU control-plane hardware — #341). The long-term vision is **single-region, multi-provider**: control plane in one metro, workers on whichever bare-metal provider is best per workload. Candidates verified 2026-07-08: Cherry Servers and Latitude.sh (verified end-to-end: official Terraform providers plus productized iPXE→Image Factory boot paths), Vultr (official provider and iPXE too, BIOS-only images), Hetzner (official provider for cloud; Robot dedicated is community-provider territory), servers.com (official provider, no productized iPXE).

Verified constraints that shape every choice below (fact-check record, 2026-07-08/09):

- **etcd latency envelope** (etcd Tuning/FAQ; OpenShift practices): heartbeat ≈ RTT, election ≥ 10× RTT, same values on all members; working budgets WAL-fsync p99 < 10 ms, backend-commit p99 < 25 ms, peer-RTT metric p99 < 50 ms (100 ms is the hard ceiling); every write costs ≥ 1 RTT to quorum + fsync — etcd latency *is* control-plane latency.
- **Provider private networks are intra-provider (mostly intra-facility)** — Cherry VLANs, Latitude private networks, servers.com L2 segments, Hetzner vSwitch. A multi-provider control plane, even at 2 ms in one metro, must ride public-internet WireGuard. The fabric choice therefore decides whether a multi-provider CP is possible at all.
- **Tailscale is always userspace WireGuard** (wireguard-go; kernel dataplane was never implemented), and the Talos extension additionally defaults to netstack (`TS_USERSPACE=true`) — the slowest path. TUN mode reaches ~7–13 Gbps with GSO/GRO on modern CPUs; etcd's small writes are latency/jitter-sensitive, not throughput-bound. Direct P2P is effectively assured between publicly-addressed bare metal once UDP 41641 is open; DERP relay fallback is disqualifying for etcd.
- **KubeSpan** is Talos-native kernel WireGuard full mesh (UDP 51820, MTU = underlay − 80, default 1420) — but peer discovery depends on `discovery.talos.dev`, and self-hosting the discovery service **requires a commercial license**.
- **Cilium interactions**: VXLAN tunnel mode (ADR-0015 pin) works over WireGuard fabrics provided **eBPF host routing is disabled** (`bpf.hostLegacyRouting: true` — the component that breaks TCP over WG interfaces per siderolabs/talos#11235; `bpf.masquerade` could then even stay on, though it stays off here per ADR-0015). MTU must be pinned explicitly (Cilium auto-detects from the 1500-MTU NIC, not the tunnel path) — 1230 over Tailscale (1280 − 50), underlay − 130 over KubeSpan.
- **Talos mechanics**: `cluster.etcd.advertisedSubnets` takes effect only after a node reboot (siderolabs/talos#9605); etcd `extraArgs` behave the same (etcd restarts only on reboot) — so subnet pinning must precede the first multi-node join. The shared VIP requires L2 adjacency and must never front the Talos API :50000 (recovery-path loss); kubeconfig carries a single server URL while `talosconfig` fans out across endpoints; KubePrism (localhost:7445) serves in-cluster API load-balancing; **CP→worker in-place demotion is unsupported** — demotion means wipe and rejoin.
- **Remote workers are latency-tolerant by design**: kubelet lease renewal every 10 s against a 40–50 s grace period makes steady-state RTT a non-issue; the real failure mode is **eviction churn on flaky links** (`unreachable` taint → pod eviction after `tolerationSeconds` = 300 s).
- Lessons standing from this repo: identifiers never in public logs as variables (#300); trigger identity never changes outside a planned reinstall window (#268); Tailscale ACLs gate reachability per tag (PR #299); hostname pinning is mandatory per node (#304).

## Considered Options

| Node fabric (first-class) | Works across providers w/o L2 | Dataplane | External dependency | Verdict |
|---|---|---|---|---|
| **Tailscale (opinionated default)** | Yes | Userspace wireguard-go (TUN mode required; netstack default must be disabled) | Tailscale coordination plane — with **Headscale as an OSS self-host escape hatch** | **Selected** — one fabric for every provider, existing integration and ACL investment, no L2 assumptions; viability on the CP tier to be *proven, not assumed* (decision 3) |
| KubeSpan | Yes | Kernel WireGuard | `discovery.talos.dev`; self-hosting requires a **commercial license** — no OSS escape hatch | Second-class (flag-gated benchmark arm); never first-class on the licensing lock-in alone |
| Provider private network / vRack | **No** — intra-provider only; contradicts the multi-provider vision as a default | Native kernel | None | Second-class; the documented CP-tier fallback, promotable to first-class only on user demand |
| Public-internet plaintext + firewall | Yes | Native | None | Rejected — unencrypted etcd/kubelet traffic across providers is not a real option |

The support-tier policy (ADR-0016 decision 7) is the enforcement mechanism: exactly one fabric is Tier 1; the others are flag-gated Tier 2.

## Decision

**One opinionated, provider-agnostic fabric — Tailscale — with its known weaknesses engineered out as first-class requirements; alternatives kept as measured, flag-gated arms; every latency-sensitive claim settled by benchmark before this ADR is accepted.**

1. **First-class fabric: Tailscale, with mandatory mitigations** (module inputs, #324/#325):
   the extension runs in **TUN mode** (`TS_USERSPACE=false` — the netstack default is the slowest path and never carries cluster traffic); `cluster.etcd.advertisedSubnets`/`listenSubnets` and `machine.kubelet.nodeIP.validSubnets` are pinned to the tailnet range (`100.64.0.0/10`) **before the first multi-node join** (changing them later costs a rolling CP reboot, talos#9605); Cilium MTU is **pinned to 1230** (never auto-detected); **eBPF host routing is disabled and `bpf.masquerade` pinned off** (Cilium must not auto-enable either over the WireGuard fabric — this amends ADR-0015 decision 5's "leave `hostLegacyRouting` unset" stance for multi-node, recorded via #340); etcd `heartbeat-interval`/`election-timeout` are tuned to measured RTT (same values on all members); UDP **41641 ingress** is part of the node firewall matrix so direct paths are guaranteed (DERP fallback on any CP pair is a deployment-blocking finding, not a tuning input).
   **Boot sequencing is retry-converged, not ordered**: etcd and kubelet are pinned to a subnet that exists only once tailscaled is up, authenticated, and addressed — they crashloop-retry until then, at genesis bootstrap and at every join. The sharp failure mode: a consumed-but-unpersisted single-use auth key leaves the node permanently without a tailnet identity — etcd/kubelet never converge, and recovery is out-of-band (iKVM/config-drive rewrite, cf. the device-cleanup machinery #312). The runbook documents the convergence timeout and this failure signature.

2. **Second-class arms** (Tier 2, flag-gated): **KubeSpan** (adds the UDP 51820 rule-class; excluded from first-class because node-to-node connectivity must not depend on a service that cannot be self-hosted without a commercial license) and **provider private networks** (vRack/vSwitch-class; promotable to first-class on user demand — they can never be the portable default since they end at the provider boundary).
   **Guidance while this ADR is Proposed**: fabric-agnostic module inputs (node_cidrs, pod/service CIDRs, cluster IDs, the firewall-matrix shape) land now in #324/#325; the fabric *selection* and its Tailscale-specific defaults ship un-defaulted/opt-in until #333 clears the gate, so acceptance sets the opinionated default rather than a later PR walking one back.

3. **Acceptance benchmark — this ADR's gate** (#332/#333): Tailscale-TUN, KubeSpan, and provider-private-net arms run on identical ephemeral 3-node fixtures against: WAL-fsync p99 < 10 ms, backend-commit p99 < 25 ms, peer-RTT p99 < 50 ms, **zero leader changes under load**, `etcd_server_proposals_failed_total` = 0 (peer RTT measured as `etcd_network_peer_round_trip_time_seconds` p99), plus a tc-netem RTT/jitter degradation matrix and a **Cilium-VXLAN-over-WireGuard encapsulation arm** (MTU verification, iperf3 throughput, fragmentation counters). Netstack mode is measured once, for the record.
   **Fixture topology must cover the thesis, not just the cheap case**: a same-provider 3-VM fixture exercises near-LAN direct P2P and validates only the mechanics; before flip-to-Accepted the Tailscale arm must also run **cross-provider/cross-region with real NAT in front of at least one member**, and every run asserts **no CP pair is DERP-relayed** (a relayed pair fails the run). **Benchmark discipline**: a pinned load profile (kube-churn/write-rate generator) and soak duration for every p99; pass = **all criteria** on the deployment-shaped arm — marginal results activate the fallback rather than a judgment call. These thresholds are *disqualifiers*, not targets: the deployment design band for a permanent CP tier remains < 10 ms metro RTT (decision 7).
   **Documented fallback**: if Tailscale-TUN fails the CP-tier criteria, the control plane moves to a same-provider private network (etcd pinned there via `advertisedSubnets`) while workers stay on Tailscale — recorded here so the failure path is a configuration change, not a redesign. If the VXLAN arm fails over the fabric, ADR-0015's pin gets a formal supersede note (#340) rather than silent divergence.

4. **HA cluster endpoint**: a DNS name resolving to all control-plane Tailscale IPs is the `cluster_endpoint` (kubeconfig's single server URL). The name is served by a resolver **outside cluster state** — the operator's external DNS zone or tailnet custom records (multi-A behavior to be verified during #333; if custom records cannot serve multiple A records, the external zone is the answer) — never in-cluster DNS, which is circular exactly when recovery needs it. Role division: the multi-A name serves operators, CI, and joining workers; `extraHostEntries → 127.0.0.1` (control-plane-role-only — it is wrong on workers) short-circuits CP-local resolution; KubePrism:7445 load-balances in-cluster clients. `talosconfig` lists every CP endpoint (native fan-out). The endpoint name plus every CP's tailnet FQDN and IP go into certSANs — and the SAN set is re-managed (config re-apply per CP) on every node add/replace, including the decision-6 migration. A cloud LB is rejected (public 6443 violates ADR-0005's zero-trust posture). The Talos **VIP** is only a conditional refinement inside a single-provider shared-L2 branch, and **never** fronts the Talos API :50000. Known accepted limitation: kubectl does not fail over gracefully across A records — a dead CP causes operator-side retries, not an outage.

5. **Worker join path** (resolved by the fabric choice): nodes receive their tailnet identity at provision time — per-node single-use auth key delivered through the **adapter's** config-injection path (this extends ADR-0016's adapter contract with a per-node-identity element alongside node IPs/provisioned handle/trigger), while TUN mode, subnet pins, MTU, etcd tuning, and the firewall matrix live in **talos-core**. A worker's *first* contact with `cluster_endpoint` therefore already rides the tailnet — no public 6443 exposure, no bootstrap exception in the firewall — subject to the same retry-convergence and key-failure mode as decision 1. Cross-provider workers are exactly as reachable as same-provider ones. The tailnet ACL must grant node↔node for the mesh matrix ports (ACL-as-code, #336).

6. **Migration to persistent multi-node** (executed under #341, gated) — honestly characterized: this is a **new-CP build plus restore**, not an in-place scale-up, because demotion is unsupported. Sequence: stand up the new control plane from the module and verify etcd health there first — **reusing the existing machine secrets** (PKI/CA continuity keeps kubeconfig/talosconfig trust, GitOps credentials, and CI secrets stable; accepted implication: two clusters transiently share PKI during the window); redeploy workloads via GitOps (ADR-0018's machinery); take a verified off-box ZFS backup; wipe the current server, rejoin it as a **worker** with a **fresh Tailscale hostname** (stale-device suffix trap, #312); then **restore the data pool** (`zfs send` back, per ADR-0018 decision 5(c)) — stateful workloads are down for that restore window, bounded by ADR-0018's node-loss RTO tier. `talosctl bootstrap` never runs a second time. The post-gate control-plane topology is **3 nodes, one metro, < 10 ms RTT, non-shared-vCPU hardware**, default etcd timeouts.

7. **Multi-cluster threshold rule — a hard rule, not a norm**: if per-region HA or region isolation is ever required, the answer is **independent clusters** joined by Cilium ClusterMesh (non-overlapping pod CIDRs and unique 1–255 cluster IDs are reserved as module inputs now, #324; cross-cluster WireGuard is all-or-nothing and needs UDP 51871) or a federation layer. **Measured CP peer-RTT p99 > 30 ms, or failure of any decision-3 etcd criterion on the candidate fabric, means independent clusters — no exceptions**; the #333 benchmark harness is re-run as a mandatory pre-flight before any CP member is added on a new fabric, region, or provider (the #342 RTT/egress matrix feeds the candidate data). RTT design bands: < 10 ms comfortable; 10–30 ms workable with tuned heartbeat/election and slower writes; above the line, a second cluster.

8. **Remote-worker semantics**: adapters label nodes with provider/site topology (`topology.kubernetes.io/zone`-style, #328); guidance ships for `topologySpreadConstraints`, topology-aware routing, and `tolerationSeconds` tuning — because the failure mode of far workers is eviction churn on flaky links, not RTT. Cross-provider east-west traffic is metered egress (cost model, #344).

9. **Firewall/mesh matrix as module API** (#325): role-aware rule sets parameterized by `node_cidrs` — etcd 2379-2380 (CP-only), VXLAN 8472, kubelet 10250, apid/trustd 50000/50001, Hubble 4244/4245, Tailscale 41641 ingress (first-class), KubeSpan 51820 (flag-gated). Talos NetworkRuleConfig is the portable enforcement layer; per-provider security groups mirror it as defense-in-depth.

10. **Supersessions on acceptance** (executed via #340): ADR-0005 receives a scope-extension note (Tailscale grows from operator access to node fabric); ADR-0015 decision 5 receives the host-routing amendment from decision 1 (and a VXLAN supersede note only if the benchmark forces it); ADR-0012's remaining single-node half is superseded only when #341 actually ships.

## Consequences

### Benchmark record (#333)

#### Single-host controls, 2026-12-01

Each run used a single hosted Linux runner with three Talos v1.13.5 QEMU
control planes running Kubernetes v1.36.2. The bridge comparison carried the
normal etcd peer TLS traffic directly over the runner's private bridge. The
KubeSpan comparison carried the same peer TLS traffic through kernel WireGuard
between guests, with a discovery service bound to that bridge. Each etcd
load used 30,000 one-KiB values at a target of 100 puts/s. The profiles below
report the worst member or peer histogram p99 across each completed window.

| Fabric and delay profile | Clients | Window (s) | WAL fsync p99 (ms) | Backend commit p99 (ms) | Peer RTT p99 (ms) | Criteria verdict |
|---|---:|---:|---:|---:|---:|---|
| Bridge, baseline | 32 | 300.36 | 3.965 | 7.479 | 6.336 | Pass |
| Bridge, metro | 32 | 300.66 | 3.305 | 6.438 | 50.631 | Peer RTT exceeded 50 ms |
| Bridge, degraded | 32 | 301.75 | 3.521 | 5.276 | 202.524 | Peer RTT exceeded 50 ms |
| KubeSpan, baseline | 32 | 302.07 | 32.746 | 211.140 | 25.173 | WAL and backend exceeded budgets, failed-proposal counter nonzero |

The bridge profiles each achieved approximately 100 writes/s. All three kept
the same leader, recorded zero failed proposals and passed the small etcd
performance check. Metro added 5 ms ±1 ms per sender. Degraded added 20 ms
±5 ms and 0.1% packet loss per sender. [Three-profile data and teardown](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/333#issuecomment-7311836397)

The KubeSpan run achieved 99.539 writes/s. Ten observation rounds matched
outgoing TCP/2380 packets on the KubeSpan interface to all six advertised
etcd peer directions, with recent handshakes and advancing WireGuard peer
counters at both ends. Leadership stayed stable and the small performance
check passed. One member’s cumulative failed-proposal counter read 11 at the
end of the window. An earlier four-client run also missed the storage budgets
and took 414.27 seconds. The table uses the matched 32-client count.
[32-client KubeSpan run](https://github.com/xd-ventures/terraform-talos-cluster/actions/runs/46651065796/job/142655073101) · [Four-client run](https://github.com/xd-ventures/terraform-talos-cluster/actions/runs/46647056440/job/142640971159)

For the KubeSpan pod test, each source Cilium agent's BPF IP cache identified
the remote VXLAN endpoint. The runner checked that the corresponding
WireGuard peer owned that address and observed the matching inner IPv4 Pod
echo on the source's KubeSpan interface. All six sender/receiver pairs had
current handshakes and advancing transfer counters. The IPv4 underlay MTU
was 1,500 bytes. KubeSpan's configured 1,420-byte interface and the 50-byte
VXLAN overhead left 1,370 bytes for the Pod IP packet. Each directed path
accepted a 1,370-byte DF probe.

One fixture recorded zero host fragmentation/reassembly deltas on every
member. A repeat measurement found 1,420-byte effective WireGuard endpoint
routes on two senders whose physical links both reported 1,500 bytes. Both
used the independently verified destination address. These two paths measured
807 and 814 Mbit/s, generated over 1.8 million fragments each and recorded
over 915,000 reassemblies at the destination during each directed test.
The other four directions measured 1,551–1,605 Mbit/s on 1,500-byte endpoint
routes, with zero reassemblies at their targets. Counters are host-wide
snapshots bracketing each test. [Run with zero deltas](https://github.com/xd-ventures/terraform-talos-cluster/actions/runs/46643290675/job/142627795593) · [Per-direction measurements](https://github.com/xd-ventures/terraform-talos-cluster/issues/60#issuecomment-7312186387)

A separate two-namespace control set the IPv4 transport MTU to 1,420.
With a 1,420-byte WireGuard interface, 200 full-size inner DF packets per
direction produced 400 outer fragments. Reducing the WireGuard MTU to 1,340
and the VXLAN MTU to 1,290 yielded zero fragments and all 200 packets in each
direction. [Controlled MTU experiment](https://github.com/xd-ventures/terraform-talos-cluster/issues/60#issuecomment-7312019095)

A three-guest Talos v1.13.5 diagnostic traced a 1,420-byte endpoint MTU to
a per-destination IPv4 path MTU exception. During KubeSpan discovery, two
members generated local ICMP Fragmentation Needed messages advertising 1,420
bytes for their outgoing etcd peer traffic. The next sample showed 598
seconds left on the exception in both the ordinary and WireGuard outer-socket
route lookups. Their physical links stayed at 1,500 bytes. An ordinary
1,450-byte DF echo reproduced the transition in both directions on a second
pair. The third pair stayed at 1,500 bytes. Earlier throughput runs did not
capture the packets that triggered their exceptions. [Route and packet evidence](https://github.com/xd-ventures/terraform-talos-cluster/issues/60#issuecomment-7313006675)

The final 32-client fixture also ran a separate 10-second TCP throughput
interval in each direction. The receiver measured 499 Mbit/s on path 1→2
with a 1,420-byte effective endpoint route. The remaining five paths measured
945–989 Mbit/s with 1,500-byte endpoint routes. The runner destroyed all
three guests, the discovery service and the registry. [Final pod report and teardown](https://github.com/xd-ventures/terraform-talos-cluster/actions/runs/46651065796/job/142655073101)

#### Tailscale TUN with one member behind NAT, 2026-12-12

Three etcd v3.6.7 processes ran in separate Linux network namespaces on one
host, sharing a kernel and an ext4 disk. Each member advertised its TUN IPv4
address for peer TLS. A fourth namespace performed stateful IPv4 masquerading
for one member. The peers ran the Talos extension's Tailscale 1.98.3 daemon
and used a private Headscale v0.29.8 coordinator. Each profile issued 30,000
one-KiB puts from 32 clients at a target of 100 puts/s. Metro added 5 ± 1 ms
per sender. Degraded added 20 ± 5 ms and 0.1% packet loss per sender.
Each latency column shows the worst p99 across members or peers.

| Profile | Window (s) | Puts/s | WAL fsync p99 (ms) | Backend commit p99 (ms) | Peer RTT p99 (ms) | Direct probes | Result |
|---|---:|---:|---:|---:|---:|---:|---|
| Baseline | 300.16 | 100.00 | 3.857 | 7.859 | 25.316 | 186 | Pass |
| Metro | 300.15 | 99.99 | 3.676 | 9.796 | 50.688 | 186 | Peer RTT exceeded 50 ms |
| Degraded | 300.18 | 99.99 | 3.744 | 7.472 | 202.524 | 186 | Peer RTT exceeded 50 ms |

In each completed run, all six directions returned direct replies in 31
rounds before, during and after the write window. Both peers saw the NAT
router's translated address when probing the private member. Leadership
stayed stable, every failed-proposal counter read zero and the small etcdctl
performance check passed. The first degraded attempt ended on a curl timeout.
The table uses its repeat on a fresh cluster with the same host, disk and
settings. [Per-member results, NAT counters and teardown](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/333#issuecomment-7653709776)

The deployment-shaped Tailscale TUN, Tailscale netstack, KubeSpan and
provider-private network measurements remain outstanding. Decision 3 requires the
Tailscale control-plane arm to span providers or regions with real NAT in
front of a member, sample direct paths throughout the load, and meet every
budget. The deployment-shaped verdict and potential fallback remain pending.

**Positive:**

- One fabric configuration works identically on every current and future provider — no L2 assumptions, no per-provider network modules — which is what makes the adapter model (ADR-0016) portable in practice.
- The coordination-plane dependency has an OSS self-host escape hatch (Headscale), unlike the rejected alternative's discovery service; the existing tailnet ACL investment and operational familiarity carry over.
- The endpoint, join-path, and migration designs contain no public API exposure at any step, preserving ADR-0005's posture through the topology change.
- The stretched-etcd trap is closed in writing — with a hard threshold and a mandatory pre-flight — before anyone is tempted.

**Negative / accepted risks:**

- **Userspace dataplane on the control-plane path** (pending benchmark): per-packet userspace processing adds jitter under CPU contention — exactly what etcd heartbeats dislike. This is the risk the benchmark exists to quantify; the fallback in decision 3 is the pre-agreed exit.
- **Two distinct Tailscale-side dependencies**: (a) the **coordination plane** — established WireGuard sessions survive an outage, but key expiry, new joins, and ACL changes do not; node key expiry is disabled for cluster nodes, and a coordination outage during a node join is an accepted (rare) failure mode, with Headscale as the documented exit. (b) **DERP relays during the join/handshake window** — every new pairing transits DERP until direct P2P is negotiated, so joins and migrations depend on DERP reachability at boot even though steady-state relaying is disqualifying; publicly-addressed bare metal with 41641 open leaves DERP within seconds, and self-hosted DERP is the escape hatch if that tier ever matters.
- **The tailnet ACL is a single-config blast radius for the whole node mesh** (distinct from any Tailscale outage): one bad ACL-as-code push can drop etcd/VXLAN/kubelet across all N nodes at once — and can cut the operator's own tailnet reach with it (the reachability-gating lesson of PR #299). Mitigations: ACL changes go through CI validation/preview and staged application (#336), and the out-of-band recovery path (iKVM/console, ADR-0005's emergency access) is documented for a self-inflicted mesh partition.
- **tailscaled version is coupled to the Talos schematic**: the fabric's transport cannot be patched independently of a Talos image change — security patches ride the upgrade lifecycle, and rolling upgrades leave transient version skew across the mesh. Mitigation: the extension pin is managed like every other image pin, upgraded via the existing upgrade-mode machinery.
- **MTU tax**: 1230-byte pod MTU costs measurable throughput on cross-node traffic versus native 1450+; accepted for the portability, quantified by the benchmark's iperf arm.
- **Per-node tailnet identity multiplies key/ACL surface**: per-node auth keys, device cleanup at N nodes (#312), and ACL-as-code (#336) are prerequisites, not niceties.
- Benchmark-gated acceptance means fabric-specific defaults stay un-shipped until #333 lands (decision 2's guidance) — deliberate sequencing, not indecision.

Cross-provider placement must also cover the cost of replication, image distribution and telemetry. Price each direction at its source, compare total monthly cost, and use the measured #342 site matrix for routing and overhead inputs. [Egress worksheet and measurement protocol](../guides/CROSS_PROVIDER_NETWORK.md)

## References

- Fact-check records, 2026-07-08/09: etcd Tuning/FAQ/Performance and OpenShift etcd practices (latency envelope, tuning rules, metric thresholds); Tailscale userspace/wireguard-go and Talos-extension netstack default; KubeSpan mechanics and discovery-service licensing; Cilium×WireGuard-fabric compatibility (siderolabs/talos#9043, #11235 — host routing is the breaking component); talos#9605 (advertisedSubnets needs reboot); Sidero discussions #7187/#9942 (no in-place demotion); provider footprints and private-network scoping (Cherry, Latitude.sh, Vultr, Hetzner, servers.com)
- Talos docs: VIP (L2 requirement; never for :50000), KubePrism, Multihoming (`advertisedSubnets`, stable etcd addresses), disaster recovery
- Related ADRs: ADR-0005 (access model; scope-extension note on acceptance), ADR-0012 (single-node half; superseded when #341 ships), ADR-0015 (VXLAN pin + host-routing stance; amended per decisions 1/10), ADR-0016 (module boundary, adapter contract extension per decision 5, support tiers), [ADR-0018](0018-backup-restore-and-disaster-recovery.md) (DR substrate the migration relies on; accepted alongside this draft)
- Tickets: #310 (this ADR), #324/#325/#328 (module API), #332/#333 (benchmark — the acceptance gate), #336 (ACL-as-code), #341 (gated multi-node epic), #342 (provider RTT/egress matrix — feeds decision 7), #344 (egress cost model), #340 (reconciliation sweep)
