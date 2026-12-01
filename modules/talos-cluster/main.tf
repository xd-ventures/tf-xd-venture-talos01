# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

# Keep the deployed tfvars and output contract in this consumer. The external
# modules own the provider-independent core and the OVH provisioning adapter.
module "node" {
  source = "git::https://github.com/xd-ventures/terraform-talos-cluster.git//modules/node-ovh-baremetal?ref=912439ed06204f07a14797d3947d126e628196de"

  ovh_subsidiary            = var.ovh_subsidiary
  monitoring_enabled        = var.monitoring_enabled
  server_state              = var.server_state
  hostname                  = var.cluster_name
  use_raw_image             = var.use_raw_image
  upgrade_mode              = var.upgrade_mode
  disk_image                = module.core.image_urls["baremetal"]
  machine_configuration     = module.core.machine_configurations["seed"]
  identity_ready            = module.core.identity_ready["seed"]
  adopted_reinstall_trigger = local.legacy_trigger
}

module "core" {
  source = "git::https://github.com/xd-ventures/terraform-talos-cluster.git//modules/talos-core?ref=912439ed06204f07a14797d3947d126e628196de"

  cluster_name         = var.cluster_name
  cluster_endpoint     = local.actual_cluster_endpoint
  bootstrap_node       = "seed"
  talos_version        = var.talos_version
  kubernetes_version   = var.kubernetes_version
  upgrade_mode         = var.upgrade_mode
  tailscale_tailnet    = var.tailscale_tailnet
  tailscale_tags       = var.tailscale_tags
  tailscale_extra_args = var.tailscale_extra_args
  enable_firewall      = var.enable_firewall
  pod_network_cidr     = var.pod_network_cidr
  service_network_cidr = var.service_network_cidr
  tailscale_ipv4_cidr  = var.tailscale_ipv4_cidr
  tailscale_ipv6_cidr  = var.tailscale_ipv6_cidr
  cilium_cli_image     = var.cilium_cli_image
  cilium_version       = var.cilium_version

  node_classes = { baremetal = {
    extensions   = concat(["siderolabs/amd-ucode", "siderolabs/zfs"], local.tailscale_enabled ? ["siderolabs/tailscale"] : [], var.talos_extensions)
    kernel_args  = var.extra_kernel_args
    architecture = var.architecture
    platform     = "openstack"
  } }
  nodes = { seed = {
    hostname           = var.cluster_name
    role               = "controlplane"
    node_class         = "baremetal"
    tailscale_hostname = local.tailscale_enabled ? var.tailscale_hostname : ""
    lookup_tailnet_ip  = var.tailscale_device_lookup
    config_patches     = compact([local.zfs_config_patch, local.zfs_node_label_config_patch, local.ephemeral_volume_config_patch, local.talos_backup_config_patch])
  } }
  inline_manifests = concat(
    var.zfs_pool_enabled ? [{ name = "zfs-pool-setup", contents = local.zfs_pool_manifest }] : [],
    var.talos_backup_enabled ? [{ name = "talos-backup", contents = local.talos_backup_manifest }] : [],
  )

  public_ips          = { seed = local.cluster_ip }
  provisioned_handles = { seed = module.node.provisioned_handle }
  replace_trigger_ids = { seed = module.node.replace_trigger_id }
  api_addresses       = !var.enable_firewall ? { seed = local.cluster_ip } : !var.tailscale_device_lookup && var.tailscale_ip != "" ? { seed = var.tailscale_ip } : {}
  etcd_extra_args     = { "listen-metrics-urls" = "http://127.0.0.1:2381" }
  client_endpoints    = var.talos_endpoints
  verify_talos_health = !local.tailscale_enabled
  client_nodes        = var.talos_nodes
}
