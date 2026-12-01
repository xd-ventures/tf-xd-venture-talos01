# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

# Consumer-owned storage, backup and legacy output configuration.
locals {
  tailscale_enabled         = var.tailscale_hostname != "" && var.tailscale_tailnet != ""
  tailscale_ts_net_hostname = local.tailscale_enabled ? "${var.tailscale_hostname}.${var.tailscale_tailnet}.ts.net" : ""
  public_cluster_endpoint   = replace(var.cluster_endpoint, "<server-ip>", module.node.public_ip)
  actual_cluster_endpoint   = local.tailscale_enabled ? "https://${local.tailscale_ts_net_hostname}:6443" : local.public_cluster_endpoint
  cluster_ip                = trimsuffix(trimprefix(local.public_cluster_endpoint, "https://"), ":6443")
  image_type                = var.use_raw_image ? "raw" : "qcow2"
  image_url                 = module.node.installation_image
  efi_bootloader_path_grub  = "\\EFI\\BOOT\\BOOTX64.EFI"
  talos_installer_image     = "factory.talos.dev/installer/${module.core.schematic_ids["baremetal"]}:${var.talos_version}"
  certsans_config_patch = local.tailscale_ts_net_hostname != "" ? yamlencode({
    machine = {
      certSANs = [local.tailscale_ts_net_hostname]
    }
    cluster = {
      apiServer = {
        certSANs = [local.tailscale_ts_net_hostname]
      }
    }
  }) : ""

  extra_host_entries_config_patch = local.tailscale_enabled ? yamlencode({
    machine = {
      network = {
        extraHostEntries = [
          {
            ip      = "127.0.0.1"
            aliases = [local.tailscale_ts_net_hostname]
          }
        ]
      }
    }
  }) : ""

  zfs_config_patch = yamlencode({
    machine = {
      kernel = {
        modules = [
          { name = "zfs" }
        ]
      }
    }
  })

  # Limit EPHEMERAL partition to leave space for ZFS on the OS disk.
  # VolumeConfig is a separate Talos document (not machine/cluster config).
  # Only applied on fresh installs — cannot shrink an existing EPHEMERAL.
  # See: https://www.talos.dev/v1.9/reference/configuration/block/volumeconfig/
  ephemeral_volume_config_patch = var.zfs_pool_enabled ? yamlencode({
    apiVersion = "v1alpha1"
    kind       = "VolumeConfig"
    name       = "EPHEMERAL"
    provisioning = {
      diskSelector = {
        match = "system_disk"
      }
      maxSize = var.ephemeral_max_size
      grow    = false
    }
  }) : ""

  # Talos API access for etcd backups (ADR-0018 decision 1, #316).
  # Grants ONLY the os:etcd:backup role, only to the talos-backup namespace.
  # Live-appliable machine config — deliberately NOT in the reinstall trigger
  # (main.tf tracks specific patch hashes; adding this patch must never
  # cascade a reinstall, cf. #268/#205).
  talos_backup_config_patch = var.talos_backup_enabled ? yamlencode({
    machine = {
      features = {
        kubernetesTalosAPIAccess = {
          enabled                     = true
          allowedRoles                = ["os:etcd:backup"]
          allowedKubernetesNamespaces = ["talos-backup"]
        }
      }
    }
  }) : ""

  # Explicit storage-node label (#320): the zfs-pool Job's nodeAffinity and the
  # zfs-localpv StorageClass allowedTopologies key on this label instead of the
  # control-plane role — prep for the future CP/worker split. Talos applies
  # machine.nodeLabels itself (survives reinstall, no kubelet self-label
  # restriction). Live-appliable machine config — deliberately NOT in the
  # reinstall trigger (adding this patch must never cascade a reinstall,
  # cf. #268/#205).
  # The consumer owns this key together with the StorageClass and pool Job.
  zfs_node_label_config_patch = var.zfs_pool_enabled ? yamlencode({
    machine = {
      nodeLabels = {
        "xd-ventures.dev/zfs-pool" = var.zfs_pool_name
      }
    }
  }) : ""

  # ZFS pool setup manifest (only when enabled)
  # Uses a privileged Job with nsenter to run host ZFS/sfdisk binaries
  # See templates/zfs-pool-job.yaml.tftpl for the full manifest
  zfs_pool_manifest = var.zfs_pool_enabled ? templatefile("${path.module}/templates/zfs-pool-job.yaml.tftpl", {
    pool_name          = var.zfs_pool_name
    mount_point        = var.zfs_pool_mount_point
    disk_args          = join(" ", [for d in var.zfs_pool_disks : "${d.device}:${d.partition}"])
    zfs_pool_job_image = var.zfs_pool_job_image
  }) : ""

  # etcd backup CronJobs (talos-backup + daily decrypt-and-verify).
  # Non-secret manifests only — the S3/age Secret is created out-of-band
  # from the sensitive `talos_backup_secret_command` output, so no secret
  # material enters machine config, state-rendered manifests, or plan diffs.
  # See templates/talos-backup.yaml.tftpl and ADR-0018 decision 1.
  talos_backup_manifest = var.talos_backup_enabled ? templatefile("${path.module}/templates/talos-backup.yaml.tftpl", {
    backup_image   = var.talos_backup_image
    verify_image   = var.talos_backup_verify_image
    schedule       = var.talos_backup_schedule
    bucket         = var.talos_backup_s3_bucket
    s3_region      = var.talos_backup_s3_region
    s3_endpoint    = "https://s3.${var.talos_backup_s3_region}.io.cloud.ovh.net"
    cluster_name   = var.cluster_name
    age_public_key = var.talos_backup_age_public_key
  }) : ""

  legacy_trigger = [
    var.upgrade_mode == "reinstall" ? local.image_url : "in-place-upgrade",
    local.image_type,
    var.cluster_name,
    var.upgrade_mode == "reinstall" ? var.talos_version : "in-place-upgrade",
    local.actual_cluster_endpoint,
    var.upgrade_mode == "reinstall" ? sha256(jsonencode(var.talos_extensions)) : "in-place-upgrade",
    sha256(local.certsans_config_patch),
    var.tailscale_hostname,
    var.tailscale_tailnet,
    sha256(jsonencode(var.tailscale_extra_args)),
    var.enable_firewall,
    var.pod_network_cidr,
    var.service_network_cidr,
    var.tailscale_ipv4_cidr,
    var.tailscale_ipv6_cidr,
    sha256(local.zfs_config_patch),
    sha256(local.ephemeral_volume_config_patch),
    sha256(local.extra_host_entries_config_patch),
    var.zfs_pool_enabled,
  ]
}
