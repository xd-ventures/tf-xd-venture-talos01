# Pricing and measuring a cross-provider cluster

Use this worksheet when choosing control-plane or worker placement. A nearby datacenter can have cheap compute and expensive outbound replication. Compare **node plus network cost at the expected workload** for each placement that passes the latency and direct-connectivity tests in ADR-0017.

## Monthly egress worksheet

Build one row per **source billing pool** (instance, project or region as stated in the contract). Record the SKU, location, currency, billing period, unit, included traffic, overage price, rounding and any bandwidth commitment. Convert GB and GiB explicitly. Pro-rate allowance where required. For each traffic class estimate bytes sent in **each direction** and assign each direction to its sender.

| Flow | How to estimate billable traffic |
|---|---|
| Pod calls and responses | Request rate × average bytes in each direction × seconds. Include only placements that cross the billing boundary. |
| etcd and storage replication | Count each off-provider peer or replica that receives a copy. Model resync and snapshot transfer separately from steady writes. |
| Image pulls | Charge the registry or mirror sending the layers. Estimate pulls after caching, node replacement and deployment. |
| Backup and recovery | Account for compressed incremental uploads, full seeds and downloads during restore. Check object-store retrieval and egress separately. |
| Metrics, logs and Hubble | Measure exported bytes from each agent to its collector and include queries or remote-write traffic crossing providers. |

For forecasts based on application bytes, multiply by the measured ratio of outer wire bytes to payload bytes for that traffic class. VXLAN, WireGuard, small packets and retransmits all affect the ratio. When metering the physical uplink directly, its counters already include encapsulation.

For a volume-priced pool, sum billable wire traffic over the period, subtract the shared allowance once, clamp at zero, round excess to the billing increment and multiply by the overage price. Add any fixed bandwidth package charge. For rate-committed or percentile billing, price the sampled rate under the contract instead. Compare the resulting incremental cost against node savings in a common currency.

**Example using hypothetical prices.** Two remote replicas each receive 5 TB/month of payload from one writer. At 1.08 wire bytes per payload byte, the writer sends 10.8 TB. With 8 TB left in its outbound allowance and a rate of EUR 2/TB, incremental spend is EUR 5.60. Add reverse traffic and background load in their respective source pools. A full rebuild can use the allowance early in the billing cycle.

## Provider inputs

Public offer references checked 2026-11-30. Confirm the selected SKU's terms and meter against the provider account when recording the #342 matrix.

| Candidate locations | Input to the worksheet |
|---|---|
| OVH WAW, RBX, GRA | European Public Cloud instance traffic is included. Check the selected instance bandwidth limit and price object storage separately. [OVHcloud FAQ](https://www.ovhcloud.com/pl/public-cloud/faq/) |
| Hetzner FSN, NBG, HEL | Outgoing external traffic draws down the plan allowance. Same-zone cloud traffic has exemptions. Excess rounds up in 100 MB blocks. [Hetzner billing](https://docs.hetzner.com/cloud/billing/faq/) |
| Cherry Frankfurt, Šiauliai | Standard dedicated servers advertise 100 TB/month, with exceptions for outlet and other SKUs. Confirm the project's pool and add-on price. [Dedicated bandwidth](https://www.cherryservers.com/bare-metal-dedicated-servers/high-bandwidth-servers) |
| Latitude.sh Frankfurt | 20 TB/month per server pools within a region. Use the region's quoted overage rate. [Latitude.sh network](https://www.latitude.sh/network) |
| Vultr Frankfurt | Plan-specific quota. Published overage is USD 0.01/GB. [Vultr billing](https://docs.vultr.com/support/platform/billing/what-is-the-bandwidth-overage-rate) |
| servers.com Amsterdam | Public outgoing traffic is metered under the selected bandwidth plan. Private-network and incoming traffic are free. [Network management](https://www.servers.com/docs/ebm/network-management/) |

## Measurement record for #342

Run the paired tests from hourly instances at the listed sites during overlapping windows. Record UTC time, provider, datacenter, SKU, underlay address family and fabric mode using site labels in published results. For every directed pair collect:

- At least 1,000 timed probes at one-second intervals. Report received sample count, loss, p50/p99 RTT, and p99 absolute difference between consecutive successful probes in an uninterrupted sequence (jitter). Use nearest-rank percentiles. Repeat under representative write traffic and at a different time of day.
- Check direct versus relayed Tailscale connectivity throughout the window. Keep relay periods and outages visible. Record the largest non-fragmenting payload in each direction, including IP family and headers, and verify pod-to-pod traffic at the selected MTU.
- Record source uplink bytes over the window and compare to provider usage deltas after their metering delay. Capture the number of copies, volume, packet size and workload behind each overhead ratio.
- Publish one row per direction and run, including failed pairs, price source and measured workload. Remove hourly instances and verify billing stops. A control-plane candidate then needs the real-NAT multi-node etcd benchmark in #333.

### Reduce a directed probe trace

On each hourly source VM, record the UTC start, load, address family and
fabric mode alongside the site labels. Run one iputils capture per destination
and direction. Keep the raw trace private because it contains addresses.

```bash
set -euo pipefail
umask 077
ping_status=0
LC_ALL=C ping -n -4 -i 1 -c 1000 -W 2 "$DESTINATION_IP" > "$PRIVATE_TRACE" || ping_status=$?
test "$ping_status" -le 1
python3 scripts/summarize_site_probe.py --source "$SOURCE_SITE" --destination "$DESTINATION_SITE" < "$PRIVATE_TRACE"
```

Use `-6` for IPv6. The JSON row reports received samples, loss, RTT
percentiles and p99 jitter in milliseconds. It counts only adjacent probe
sequence numbers for jitter, including replies delivered out of order.
A complete run with zero replies produces 100% loss and null percentiles.
Keep the row for that failed direction. Record direct/relay observations,
MTU, wire counters and billing evidence in the same worksheet.

## Monitoring

Collect `node_network_transmit_bytes_total` on each physical public uplink and aggregate counter increases by billing pool. Select the billable interface once (on bonded hosts use the bond or its members). Attribute flows with Hubble or socket metrics. Reconcile against provider usage, filtering free private and same-provider routes where they share a NIC.

Warn when usage reaches 80% of the allowance or when trailing seven-day daily usage projects depletion before the billing reset. For uncapped plans, alert when projected network spend exceeds the placement's monthly node-price saving. Use actual elapsed days, carry month-to-date usage into the forecast and include known rebuilds. At 95% review replica placement, image caching and telemetry volume before increasing the allowance.

### Worked forecast and break-even

Suppose a Vultr source would save USD 5 per billing cycle in compute and the alternative placement incurs no incremental transfer charge. Assume an effective allowance of 1,000 GB for the source pool, 700 GB of billable outbound traffic so far, 280 GB in the last seven days and ten days to reset. All inputs are illustrative decimal GB from the outer uplink after excluding exempt traffic. Substitute the allowance shown in the account. Vultr publishes an overage price of USD 0.01/GB. [Vultr overage rate and outbound meter](https://docs.vultr.com/support/platform/billing/what-is-the-bandwidth-overage-rate)

| Forecast for the source | Cycle total | Overage | Compute saving after transfer |
|---|---:|---:|---:|
| Current traffic continues | 700 + (280 ÷ 7) × 10 = 1,100 GB | 100 GB × USD 0.01 = USD 1 | USD 4 |
| One additional 200 GB rebuild | 1,100 + 200 = 1,300 GB | 300 GB × USD 0.01 = USD 3 | USD 2 |
| Rebuild traffic reaches 400 GB | 1,100 + 400 = 1,500 GB | 500 GB × USD 0.01 = USD 5 | USD 0 |

At 70% used, the recent rate already predicts exhaustion in 7.5 days, before reset. That triggers the forecast alert ahead of the 80% usage threshold. Above 1,500 GB the transfer overage exceeds the compute saving. Add any charges from the opposite direction or other billing pools before deciding on placement. Record provider-meter deltas and actual rebuild traffic from [the site measurements](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/342) when available.
