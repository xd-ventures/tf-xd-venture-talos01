# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inline_inventory import CILIUM_JOBS, copy_source, manifest_images


ROOT_PIN = "example.invalid/caller:2"
CHILD_PIN = "example.invalid/child:1"
MODULE = {"address": "module.wrapper.module.core", "source": "git::https://example.invalid/module?ref=v1"}


def job(name, image):
    primary = "cilium-install" if name == "cilium-install" else "cleanup"
    return {"kind": "Job", "metadata": {"name": name}, "spec": {"template": {"spec": {
        "initContainers": [{"name": "init", "image": "example.invalid/init:1"}],
        "containers": [{"name": primary, "image": image}],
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
    return manifest_images(plan, "infra", MODULE["address"], MODULE, {"cilium-install": CILIUM_JOBS}, "cilium-install")


class RenderedInventory(unittest.TestCase):
    def test_scoped_root_pin_and_additional_containers(self):
        install = job("cilium-install", ROOT_PIN)
        install["spec"]["template"]["spec"]["containers"].append({"name": "sidecar", "image": CHILD_PIN})
        entries = images(plan_for(install, job("cilium-install-cleanup", ROOT_PIN)))
        self.assertEqual({row["image"] for row in entries}, {ROOT_PIN, CHILD_PIN, "example.invalid/init:1"})
        self.assertTrue(all(row["root"] == "infra" and row["machine_config_module"] == MODULE for row in entries))

    def test_child_default_does_not_silently_replace_root_override(self):
        for workloads in ((job("cilium-install", CHILD_PIN), job("cilium-install-cleanup", ROOT_PIN)),
                          (job("cilium-install", ROOT_PIN), job("cilium-install-cleanup", CHILD_PIN))):
            with self.subTest(workloads=workloads), self.assertRaisesRegex(ValueError, "caller's Cilium image"):
                images(plan_for(*workloads))

    def test_root_pin_on_sidecar_cannot_mask_wrong_primary(self):
        for index in (0, 1):
            jobs = [job("cilium-install", ROOT_PIN), job("cilium-install-cleanup", ROOT_PIN)]
            containers = jobs[index]["spec"]["template"]["spec"]["containers"]
            containers[0]["image"] = CHILD_PIN
            containers.append({"name": "sidecar", "image": ROOT_PIN})
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, "caller's Cilium image"):
                images(plan_for(*jobs))
            containers.pop(0)
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, "expected one"):
                images(plan_for(*jobs))

    def test_missing_caller_pin_fails(self):
        with self.assertRaisesRegex(ValueError, "missing caller"):
            images(plan_for(caller=None))

    def test_missing_cleanup_or_machine_config_fails(self):
        with self.assertRaisesRegex(ValueError, "Job/cilium-install-cleanup"):
            images(plan_for(job("cilium-install", ROOT_PIN)))
        with self.assertRaisesRegex(ValueError, "missing inline"):
            images({"variables": {"cilium_cli_image": {"value": ROOT_PIN}}, "resource_changes": []})

    def test_unknown_patches_fail(self):
        plan = plan_for()
        plan["resource_changes"][0]["change"]["after"]["config_patches"] = [None]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            images(plan)


class DiscoveryPaths(unittest.TestCase):
    scripts = Path(__file__).resolve().parents[1]

    def test_symbolic_sources_and_linked_parents_rejected_before_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp).resolve()
            repo = base / "repo"
            repo.mkdir()
            (base / "outside.tf").write_text("outside")
            (repo / "linked.tf").symlink_to(base / "outside.tf")
            (repo / "linked-dir").symlink_to(base, target_is_directory=True)
            for name in ("linked.tf", "linked-dir/outside.tf"):
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, "symbolic links"):
                    copy_source(repo, name, base / "staged.tf")
                self.assertFalse((base / "staged.tf").exists())

    def test_standalone_subtree_extracts_local_module_images(self):
        output = subprocess.check_output(
            [sys.executable, self.scripts / "extract_helm_releases.py", "./modules"],
            cwd=self.scripts.parent, text=True,
        )
        entries = json.loads(output)["inline_images"]
        self.assertTrue(entries)
        self.assertTrue(all(Path(entry["source_file"]).parts[0] == "modules" for entry in entries))

    def test_consumer_root_requires_both_entrypoints(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            scripts = repo / "scripts"
            scripts.mkdir()
            for filename in ("extract_helm_releases.py", "inline_inventory.py", "container_sbom.py"):
                shutil.copyfile(self.scripts / filename, scripts / filename)
            subprocess.run(["git", "init", "--quiet"], cwd=repo, check=True)
            for root in ("infra", "infra/clusters/vm-e2e"):
                result = subprocess.run(
                    [sys.executable, scripts / "extract_helm_releases.py", "."], cwd=repo,
                    text=True, capture_output=True,
                )
                with self.subTest(root=root):
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, "")
                    self.assertIn(f"{root}: missing required root", result.stderr)
                path = repo / root / "main.tf"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("")
                subprocess.run(["git", "add", path], cwd=repo, check=True)
