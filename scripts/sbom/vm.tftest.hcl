# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

mock_provider "openstack" {}
mock_provider "talos" {}
override_resource {
  target = module.cluster.openstack_compute_instance_v2.cp
  values = { access_ip_v4 = "192.0.2.2" }
}
variables {
  image_id            = "00000000-0000-4000-8000-000000000001"
  control_plane_count = 1
}
run "render" {
  command = plan
  plan_options { target = [module.cluster.data.talos_machine_configuration.cp] }
}
