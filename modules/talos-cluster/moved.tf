# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

moved {
  from = ovh_dedicated_server.talos01
  to   = module.node.ovh_dedicated_server.this
}

moved {
  from = ovh_dedicated_server_reinstall_task.talos
  to   = module.node.ovh_dedicated_server_reinstall_task.this
}

moved {
  from = terraform_data.reinstall_trigger
  to   = module.node.terraform_data.reinstall
}

moved {
  from = talos_machine_secrets.this
  to   = module.core.talos_machine_secrets.this
}

moved {
  from = talos_image_factory_schematic.this
  to   = module.core.talos_image_factory_schematic.class["baremetal"]
}

moved {
  from = talos_machine_configuration_apply.controlplane
  to   = module.core.talos_machine_configuration_apply.node["seed"]
}

moved {
  from = talos_machine_bootstrap.this
  to   = module.core.talos_machine_bootstrap.seed
}

moved {
  from = talos_cluster_kubeconfig.this
  to   = module.core.talos_cluster_kubeconfig.this
}

moved {
  from = terraform_data.talos_upgrade[0]
  to   = module.core.terraform_data.upgrade[0]
}

moved {
  from = tailscale_tailnet_key.talos[0]
  to   = module.core.tailscale_tailnet_key.node["seed"]
}

moved {
  from = terraform_data.tailscale_device_cleanup[0]
  to   = module.core.terraform_data.cleanup["seed"]
}
