# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

mock_provider "ovh" {}
mock_provider "talos" {}
mock_provider "tailscale" {}
mock_provider "shodan" {}
mock_provider "kubernetes" {}
mock_provider "helm" {}
override_module {
  target  = module.talos.module.node
  outputs = { public_ip = "192.0.2.1" }
}
variables {
  ovh_subsidiary              = "FR"
  talos_version               = "v1.13.5"
  cluster_name                = "sbom"
  cluster_endpoint            = "https://192.0.2.1:6443"
  shodan_api_key              = "placeholder"
  enable_firewall             = false
  tailscale_hostname          = ""
  tailscale_tailnet           = ""
  zfs_pool_enabled            = true
  zfs_pool_disks              = [{ device = "/dev/vdb", partition = 1 }, { device = "/dev/vdc", partition = 1 }]
  talos_backup_enabled        = true
  talos_backup_age_public_key = "age1qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq"
  talos_backup_s3_bucket      = "sbom-test"
  ovh_cloud_project_id        = "0123456789abcdef0123456789abcdef"
}
run "render" {
  command = plan
  plan_options { target = [module.talos.module.core.data.talos_machine_configuration.node] }
}

# A separate plan verifies that caller inputs cross both module boundaries.
# This synthetic image is an assertion value and never enters the inventory.
run "root_override" {
  command = plan
  variables {
    cilium_cli_image = "example.invalid/fixture:1@sha256:0000000000000000000000000000000000000000000000000000000000000000"
  }
  plan_options { target = [module.talos.module.core.data.talos_machine_configuration.node] }
}
