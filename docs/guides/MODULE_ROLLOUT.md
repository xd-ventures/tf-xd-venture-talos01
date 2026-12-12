# Module rollout and issue dependencies

The persistent cluster and paid test fixtures have different state, credentials and lifetimes. Start with a healthy persistent node and a clean drift plan. Run independent module contract work and e2e account provisioning in parallel. The following issue numbers refer to the [consumer issue tracker](https://github.com/xd-ventures/tf-xd-venture-talos01/issues).

| Work | Prerequisites and evidence to advance |
|---|---|
| Repair the current consumer (#449, #363, #302) | Recover the existing Argo CD release binding, verify a no-change plan and run cluster checks. Retire the duplicate guestbook provider and validate optional disk reservation against the running Talos version. Neither change requires a reinstall. |
| Core and bare-metal adapter (#322, #323, #324, #325, #328) | Start from the module scaffold (#321). Split node provisioning from config generation, then exercise the node map, etcd and subnet tuning, firewall rule classes and topology labels. A mock proves the contract. Byte-for-byte render parity, installed firewall checks and labels on real nodes prove distinct requirements. |
| Consumer cutover ([#326](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/326), complete) | Eleven state addresses moved at `v0.1.0`. Apply, the follow-up plan, cluster health and [scheduled drift](https://github.com/xd-ventures/tf-xd-venture-talos01/actions/runs/47062165110) passed. The consumer then [adopted `v0.1.1`](https://github.com/xd-ventures/tf-xd-venture-talos01/pull/527). Trigger hashing (#282) remains deferred to a planned reinstall. |
| Support policy and disposable substrate (#327, #329, #336) | Support policy can land with the scaffold. Build isolated project, bucket, OpenStack user, route-scoped OVH key and e2e tailnet in parallel with the module. Exercise secret release behind the protected environment, fixture ACLs, ephemeral keys and cleanup. Production credentials stay in the consumer. |
| Public Cloud fixtures and cost controls (#330, #331, #337) | Use the #314 boot results, node contract, firewall and isolated credentials. Prove create, reachability and teardown on the single-node and three-control-plane examples. Exercise failure cleanup, TTL sweeping and billing limits. The hourly Metal trial tests Talos on physical hardware via OpenStack. Record the Glance boot, metadata, health and teardown. The dedicated reinstall adapter requires its own live acceptance on disposable dedicated hardware. |
| Upgrade and etcd gates (#334, #335, #211) | Live-test version-only and same-version schematic upgrades through #331. Verify stable node IDs, quorum, boot transitions and recovery. The persistent node can measure fsync independently. Multi-node health assertions run on fixtures. Persistent rolling-upgrade activation follows #341. |
| Fabric choice (#332, #333, #310) | Build and test the harness first. Run the shaped/unshaped comparison arms on #329/#330, including cross-provider connectivity with real NAT, direct peer paths and the specified load window. Record results in ADR-0017 before changing its status or selecting fabric defaults. |
| Geography and egress (#342, #343, #344) | Hourly provider accounts unlock pairwise RTT, jitter, MTU and billing measurements. Cherry and Latitude boot tests establish adapter feasibility separately. Calibrate the cost worksheet with the measured matrix before ranking sites. |
| Recovery, storage and image policies (#318, #361, #355, #356, #303) | Rehearse etcd recovery with a custody-held identity and isolated cloud credentials. Choose and rehearse a PV backup for the current storage backend. Publish and pin the verifier before testing the CronJob as non-root. Test the capability set on OVH VMs and image rules against real pulls. |
| Release and documentation (#338, #339, #340) | The signed 0.x cutover precedes the v1 registry release. Wait for #326, #327, #331 and #334 before publishing v1. Update operator docs as deployment changes land, with final registry instructions after #338. Apply ADR supersession notes at the events recorded in #340. |
| Persistent HA (#341) | Needs a workload, worker-count or renewal trigger, a passing fabric benchmark, a rehearsed restore and suitable dedicated-vCPU nodes. Build the new control plane in parallel, preserve trust continuity, and prove data recovery before recycling the old node. |
| Repository maintenance (#37, #190, #467) | Renovate owns its standing dashboard. Review and apply available dependency PRs against current state. Verify OpenSSF against its published result. The badge questionnaire needs the project owner's attestation. |

## Operating decisions

1. **Keep the current node through repairs and upgrades.** An interrupted apply can leave a healthy service outside state. Inspect both the live service and the ensuing plan, import the existing object where indicated, then re-plan outstanding PRs.
2. **Serialize cluster-changing applies.** GitHub concurrency allows only one pending job for a group. Check that the preceding apply reached a terminal state before merging the next infrastructure change. Keep read-only module tests and documentation work running in parallel.
3. **Keep benchmark evidence tied to its fixture.** A synthetic render can establish byte parity, and a local etcd quorum can test the benchmark harness. Provider boot, host capabilities, NAT and billing need measurements on the named providers.
4. **Keep the 0.x release and registry gates separate.** A signed early release makes a traceable zero-diff consumer cutover possible before HA e2e earns v1.0.0.

## Verify the published registry sources

The deployed `v0.1.1` consumer uses signed Git sources. When the registry publishes `v1.0.0` under #338, copy the following lookup into a new directory as `main.tf`. It checks the package root and the two submodules used by the persistent wrapper. [Release criteria](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/338) · [Deployed wrapper](../../modules/talos-cluster/main.tf)

```hcl
module "cluster" {
  source  = "xd-ventures/cluster/talos"
  version = "= 1.0.0"
}

module "core" {
  source  = "xd-ventures/cluster/talos//modules/talos-core"
  version = "= 1.0.0"
}

module "baremetal" {
  source  = "xd-ventures/cluster/talos//modules/node-ovh-baremetal"
  version = "= 1.0.0"
}
```

Run `tofu get` there. It downloads module source and requires no provider or backend credentials. Check that all three resolve at `1.0.0` and match the corresponding directories in the signed tag. Record the result in #338. If the consumer keeps its signed Git pins, record that decision and the deployed tag. If it switches, update both sources in one consumer PR and review its production plan. Finish #339 against the source actually deployed. [OpenTofu module sources](https://opentofu.org/docs/language/modules/sources/) · [OpenTofu get](https://opentofu.org/docs/cli/commands/get/)

## Enroll the OVH fixture project

The protected module environment uses the existing Public Cloud project
`talos-cluster-e2e`. Its GitHub preflight checks the required settings and
budget in each protected environment, then runs the inventory and usage
checks in read-only mode. Fixture creation, state writes and teardown
require separate live evidence. [Preflight workflow](https://github.com/xd-ventures/terraform-talos-cluster/blob/main/.github/workflows/e2e-preflight.yml) · [Module credential policy](https://github.com/xd-ventures/terraform-talos-cluster/blob/main/SECURITY.md)

1. In the OVHcloud Console, open **Public Cloud** and click the **Project**
   selector at the top left. Find `talos-cluster-e2e` and click the copy
   icon on its row. OVH displays the ID below the project name. If that
   project is missing, verify which account is signed in. [OVHcloud project selector](https://docs.ovhcloud.com/en/guides/public-cloud/cross-functional/public-cloud-interface-walk-me)
2. On the operator workstation, edit `~/.config/talos01/e2e.env` and place
   the copied ID after `OS_PROJECT_ID=`. Use a private directory (0700)
   and file (0600). The project ID identifies which project to authorize.
   The production credentials in the consumer checkout have a separate purpose.
3. In the selected project's **Project Management → Users** (also called
   **Users & Roles**), create a dedicated OpenStack user with the compute,
   image and network access required by the fixture. Save its password
   when displayed and download its OpenRC for the target region. Match the
   OpenRC project ID to the saved value from the console. Copy `OS_AUTH_URL`, `OS_USERNAME`,
   `OS_PASSWORD` and `OS_REGION_NAME` into the private file. With the
   OpenRC active in a private shell, compare the issued token's project
   (`openstack token issue -f value -c project_id`) to the saved console ID.
   [OpenStack user setup](https://docs.ovhcloud.com/en/guides/public-cloud/cross-functional/create-and-delete-a-user) · [Regional OpenRC download](https://docs.ovhcloud.com/en/guides/public-cloud/cross-functional/compute-set-openstack-environment-variables)
4. Register an e2e OVH API application using the token form for the account
   region. For the current fixture workflow select **GET** on
   `/cloud/project/<e2e-project-id>` and
   `/cloud/project/<e2e-project-id>/usage/current`, substituting the actual
   ID in both paths. OpenStack provisions the nodes. The OVH API client
   reads the project and its usage. Record `OVH_ENDPOINT`, `OVH_APPLICATION_KEY`,
   `OVH_APPLICATION_SECRET` and `OVH_CONSUMER_KEY` privately. Inspect the
   complete route list. Verify an allowed project read and a denied
   `GET /dedicated/server` as described in the module policy.
   [OVHcloud API keys and rights](https://docs.ovhcloud.com/en/guides/manage-and-operate/api/first-steps) · [Fixture usage call](https://github.com/xd-ventures/terraform-talos-cluster/blob/main/scripts/e2e/sweep.py)
5. Under the e2e project's **Storage → Object Storage**, configure a
   dedicated versioned state bucket and S3 user. Record `E2E_STATE_BUCKET`,
   `AWS_ENDPOINT_URL_S3`, `AWS_REGION`, `AWS_ACCESS_KEY_ID` and
   `AWS_SECRET_ACCESS_KEY`. Check the operator's grants for state and
   lock objects under `fixtures/<region>/`. The unattended cleanup
   identity has its own narrower grants and environment. OVH grants bucket
   owners full control through ACLs, so using the owner for a delete-limited
   cleanup identity would invalidate the permission test.
   [Object Storage users and ownership](https://docs.ovhcloud.com/en/guides/storage-and-backup/object-storage/s3-identity-and-access-management) · [Versioning](https://docs.ovhcloud.com/en/guides/storage-and-backup/object-storage/s3-versioning)

Once the isolated tailnet clients and all OVH fields are present, verify
that the file contains only the 19 names in the module preflight. The
following command replaces matching environment secrets. Review the
protected deployment for the exact main revision before approving it.
The preflight exercises read-only access. The protected fixture run supplies
the state-write and teardown evidence. [Protected preflight and fields](https://github.com/xd-ventures/terraform-talos-cluster/blob/main/.github/workflows/e2e-preflight.yml)

```sh
gh secret set --repo xd-ventures/terraform-talos-cluster --env e2e --env-file "$HOME/.config/talos01/e2e.env"
gh workflow run e2e-preflight.yml --repo xd-ventures/terraform-talos-cluster --ref main
```

[Module boundary and cutover](../adr/0016-module-extraction-and-two-repo-topology.md) · [Fabric gates](../adr/0017-multi-node-topology-fabric-and-endpoint.md) · [Recovery and storage](../adr/0018-backup-restore-and-disaster-recovery.md) · [Egress worksheet](CROSS_PROVIDER_NETWORK.md)
