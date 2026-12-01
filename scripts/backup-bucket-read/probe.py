#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki
"""Read only the two OVH v2 data sources, discarding provider diagnostics after classification."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def classify(result, data_type):
    if result.returncode == 0:
        return "verified"
    failures = []
    for line in result.stdout.splitlines():
        diagnostic = json.loads(line).get("diagnostic", {})
        if diagnostic.get("severity") == "error":
            failures.append(diagnostic)
    if len(failures) != 1:
        return "unclassified error"
    error = failures[0]
    detail = error.get("detail", "")
    if detail in {"BUCKET_METADATA_MISMATCH", "BUCKET_LIFECYCLE_MISMATCH"}:
        return "returned metadata differs from the consumer configuration"
    route = r"Error calling Get /v2/publicCloud/project/[^/]+/storage/object/bucket/[^/]+"
    if data_type.endswith("_lifecycle"):
        route += "/lifecycle"
    if not re.fullmatch(route, error["summary"]):
        return "target GET unverified"
    if re.search(r"\b403\b|Client::Forbidden", detail):
        return "HTTP 403 on target GET"
    if re.search(r"\b404\b|Client::NotFound", detail):
        return "HTTP 404 on target GET"
    return "unclassified GET error"


def main():
    source = Path(__file__).resolve().parent
    infra = source.parents[1] / "infra"
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as working:
        local = Path(working)
        locks = (infra / ".terraform.lock.hcl").read_text()
        block = re.search(r'^provider "registry\.opentofu\.org/ovh/ovh" \{.*?^}', locks, re.MULTILINE | re.DOTALL)
        if not block:
            raise SystemExit("OVH provider missing from the consumer lockfile")
        (local / ".terraform.lock.hcl").write_text(block.group() + "\n")
        shutil.copyfile(infra / "variables.tf", local / "variables.tf")
        shutil.copyfile(source / "probe.tf.in", local / "probe.tf")
        tfvars = os.environ.pop("BUCKET_PROBE_TFVARS")
        (local / "terraform.tfvars").write_text(tfvars)
        env = {k: os.environ[k] for k in ("PATH", "HOME", "TF_PLUGIN_CACHE_DIR") if k in os.environ}
        init = subprocess.run(["tofu", "init", "-backend=false", "-lockfile=readonly", "-input=false"],
                              cwd=local, env=env, capture_output=True)
        if init.returncode:
            raise SystemExit("Provider initialization failed before any bucket reads")
        env.update({k: os.environ[k] for k in ("OVH_APPLICATION_KEY", "OVH_APPLICATION_SECRET", "OVH_CONSUMER_KEY")})
        for form, regional in (("name", "false"), ("region/name", "true")):
            outcomes = []
            for label, data_type in (("bucket", "ovh_cloud_storage_object_bucket"),
                                     ("lifecycle", "ovh_cloud_storage_object_bucket_lifecycle")):
                args = ["tofu", "plan", "-input=false", "-lock=false", "-json", "-var=use_regional_id=" + regional,
                        "-target=data." + data_type + ".backup"]
                result = subprocess.run(args, cwd=local, env=env, capture_output=True, text=True)
                outcome = classify(result, data_type)
                print(f"{form} {label}: {outcome}", flush=True)
                outcomes.append(outcome)
            if outcomes == ["verified", "verified"]:
                return
        raise SystemExit("No bucket ID form verified both production reads")


if __name__ == "__main__":
    main()
