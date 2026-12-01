# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki
"""Inventory inline containers reachable from the consumer roots' machine configurations."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import yaml

from container_sbom import pod_images


CILIUM_JOBS = {"Job/cilium-install", "Job/cilium-install-cleanup"}
PERSISTENT_WORKLOADS = {
    "cilium-install": CILIUM_JOBS,
    "zfs-pool-setup": {"Job/zfs-pool-setup"},
    "talos-backup": {"CronJob/talos-backup", "CronJob/talos-backup-verify"},
}
VM_WORKLOADS = {"cilium-install": CILIUM_JOBS}


def machine_manifests(plan, root, module_address):
    """Read the real machine-config inputs independently of provider mock outputs."""
    for resource in plan["resource_changes"]:
        if (resource["mode"], resource["type"], resource.get("module_address")) != (
            "data", "talos_machine_configuration", module_address
        ):
            continue
        patches = resource["change"]["after"].get("config_patches")
        if not isinstance(patches, list) or not all(isinstance(patch, str) for patch in patches):
            raise ValueError(f"{root}: incomplete machine configuration patches")
        for patch in patches:
            for doc in yaml.safe_load_all(patch):
                yield from (doc or {}).get("cluster", {}).get("inlineManifests", [])


def manifest_images(plan, root, module_address, module, required, installer_name):
    entries = []
    observed = {}
    expected_cilium = plan["variables"].get("cilium_cli_image", {}).get("value")
    if root == "infra" and not expected_cilium:
        raise ValueError(f"{root}: missing caller Cilium image")
    for manifest in machine_manifests(plan, root, module_address):
        name = manifest["name"]
        for workload in yaml.safe_load_all(manifest["contents"]):
            if not workload:
                continue
            ref = f'{workload["kind"]}/{workload["metadata"]["name"]}'
            if name == "cilium-install" and ref in CILIUM_JOBS:
                containers = workload["spec"]["template"]["spec"]["containers"]
                primary = installer_name if ref == "Job/cilium-install" else "cleanup"
                images = [c.get("image") for c in containers if c["name"] == primary]
                if len(images) != 1 or not images[0]:
                    raise ValueError(f"{root}: expected one {primary} container with an image in {ref}")
                if expected_cilium and images[0] != expected_cilium:
                    raise ValueError(f"{root}: {ref} does not use the caller's Cilium image")
            for image in sorted(set(pod_images(workload))):
                if not isinstance(image, str) or not image or "${" in image:
                    raise ValueError(f"{root}: unresolved image in {name}/{ref}")
                observed.setdefault(name, set()).add(ref)
                entries.append({"image": image, "root": root, "manifest": name,
                                "workload": ref, "machine_config_module": module})
    for name, workloads in required.items():
        missing = workloads - observed.get(name, set())
        if missing:
            raise ValueError(f"{root}: missing inline container images for {name}: {sorted(missing)}")
    return entries


def render(root, fixture, key, required, workspace, repository, env):
    cwd = workspace / root
    test_dir = cwd / "sbom-tests"
    test_dir.mkdir()
    copy_source(repository, Path("scripts/sbom") / f"{fixture}.tftest.hcl", test_dir / "images.tftest.hcl")
    data_dir = workspace.parent / f"data-{fixture}"
    env = {**env, "TF_DATA_DIR": str(data_dir)}
    init = ["tofu", "init", "-backend=false", "-input=false", "-test-directory=sbom-tests"]
    if (cwd / ".terraform.lock.hcl").is_file():
        init.append("-lockfile=readonly")
    subprocess.run(init, cwd=cwd, env=env, stdout=subprocess.DEVNULL, check=True)
    modules = json.loads((data_dir / "modules/modules.json").read_text())["Modules"]
    actual = next(m for m in modules if m["Key"] == key)
    source = actual["Source"]
    module = {"address": ".".join(f"module.{part}" for part in key.split(".")), "source": source}
    if source.startswith("git::"):
        if "?ref=" not in source:
            raise ValueError(f"{root}: Git module has no explicit ref")
        checkout = (cwd / actual["Dir"]).resolve()
        sha = subprocess.check_output(["git", "-C", checkout, "rev-parse", "HEAD"], env=env, text=True).strip()
        module["commit"] = sha
    result = subprocess.run(
        ["tofu", "test", "-test-directory=sbom-tests", "-filter=sbom-tests/images.tftest.hcl", "-json", "-verbose"],
        cwd=cwd, env=env, stdout=subprocess.PIPE, text=True,
    )
    events = [json.loads(line) for line in result.stdout.splitlines()]
    if result.returncode:
        errors = [e["diagnostic"]["summary"] for e in events if e.get("diagnostic", {}).get("severity") == "error"]
        raise ValueError(f"{root}: mock render failed: {errors}")
    plans = {e["@testrun"]: e["test_plan"] for e in events if e["type"] == "test_plan"}
    installer_name = "cilium-install" if fixture == "persistent" else "cilium"
    images = manifest_images(plans["render"], root, module["address"], module, required, installer_name)
    if fixture == "persistent":
        override = plans["root_override"]
        if override["variables"]["cilium_cli_image"] == plans["render"]["variables"]["cilium_cli_image"]:
            raise ValueError("The root override test requires a different Cilium pin")
        manifest_images(override, root, module["address"], module, required, installer_name)
    local_modules = {
        directory.relative_to(workspace).as_posix() for m in modules
        if (directory := (cwd / m["Dir"]).resolve()).is_relative_to(workspace)
    }
    return images, local_modules


def copy_source(repository, name, destination):
    source = repository / name
    if source.resolve(strict=True) != source or not source.is_file():
        raise ValueError(f"{name}: expected an ordinary repository file without symbolic links")
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def rendered_inline_images(repository):
    """Stage tracked configuration only, omit operator state/tfvars, and mock every provider."""
    repository = Path(repository).resolve()
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "infra", "modules"], cwd=repository)
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        workspace = base / "checkout"
        for name in os.fsdecode(tracked).split("\0"):
            if not name or not (name.endswith((".tf", ".tf.json", ".tftpl")) or Path(name).name == ".terraform.lock.hcl"):
                continue
            copy_source(repository, name, workspace / name)
        for root in ("infra", "infra/clusters/vm-e2e"):
            entry = workspace / root
            if not any(entry.glob("*.tf")) and not any(entry.glob("*.tf.json")):
                raise ValueError(f"{root}: missing required root configuration")
        home = base / "home"
        home.mkdir()
        cache = Path(os.environ.get("TF_PLUGIN_CACHE_DIR", base / "provider-cache")).resolve()
        cache.mkdir(exist_ok=True, parents=True)
        env = {"HOME": str(home), "PATH": os.environ["PATH"], "TF_PLUGIN_CACHE_DIR": str(cache)}
        images, modules = render("infra", "persistent", "talos.core", PERSISTENT_WORKLOADS, workspace, repository, env)
        vm, vm_modules = render("infra/clusters/vm-e2e", "vm", "cluster", VM_WORKLOADS, workspace, repository, env)
        return images + vm, modules | vm_modules
