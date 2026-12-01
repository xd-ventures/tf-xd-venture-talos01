# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inline_inventory import CILIUM_JOBS, manifest_images


ROOT_PIN = "example.invalid/caller:2"
CHILD_PIN = "example.invalid/child:1"
MODULE = {"address": "module.wrapper.module.core", "source": "git::https://example.invalid/module?ref=v1"}


def job(name, image):
    return {"kind": "Job", "metadata": {"name": name}, "spec": {"template": {"spec": {
        "initContainers": [{"name": "init", "image": "example.invalid/init:1"}],
        "containers": [{"name": "main", "image": image}],
    }}}}


def plan_for(*jobs, caller=ROOT_PIN):
    manifest = {"name": "cilium-install", "contents": "\n---\n".join(map(json.dumps, jobs))}
    return {
        "variables": {"cilium_cli_image": {"value": caller}},
        "resource_changes": [{
            "mode": "data", "type": "talos_machine_configuration", "module_address": MODULE["address"],
            "change": {"after": {"config_patches": [json.dumps({"cluster": {"inlineManifests": [manifest]}})]}},
        }],
    }


def images(plan):
    return manifest_images(plan, "infra", MODULE["address"], MODULE, {"cilium-install": CILIUM_JOBS})


class RenderedInventory(unittest.TestCase):
    def test_scoped_root_pin_and_init_containers(self):
        plan = plan_for(job("cilium-install", ROOT_PIN), job("cilium-install-cleanup", ROOT_PIN))
        entries = images(plan)
        self.assertEqual({row["image"] for row in entries}, {ROOT_PIN, "example.invalid/init:1"})
        self.assertTrue(all(row["root"] == "infra" and row["machine_config_module"] == MODULE for row in entries))

    def test_child_default_does_not_silently_replace_root_override(self):
        for workloads in ((job("cilium-install", CHILD_PIN), job("cilium-install-cleanup", ROOT_PIN)),
                          (job("cilium-install", ROOT_PIN), job("cilium-install-cleanup", CHILD_PIN))):
            with self.subTest(workloads=workloads), self.assertRaisesRegex(ValueError, "caller's Cilium image"):
                images(plan_for(*workloads))

    def test_missing_cleanup_or_machine_config_fails(self):
        with self.assertRaisesRegex(ValueError, "Job/cilium-install-cleanup"):
            images(plan_for(job("cilium-install", ROOT_PIN)))
        with self.assertRaisesRegex(ValueError, "missing inline"):
            images({"variables": {}, "resource_changes": []})

    def test_unknown_patches_fail(self):
        plan = plan_for()
        plan["resource_changes"][0]["change"]["after"]["config_patches"] = [None]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            images(plan)
