#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Check a private consumer plan before printing or applying address moves."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


def tofu(*args, check=True):
    return subprocess.run(
        ["tofu", "-chdir=infra", *args], capture_output=True, check=check,
    )


def changed_fields(change):
    before = change.get("before")
    after = change.get("after")
    if not isinstance(before, dict) or not isinstance(after, dict):
        return []
    return sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))


def declared_moves():
    path = Path(__file__).resolve().parents[1] / "modules/talos-cluster/moved.tf"
    # This one-time gate reads the same simple static addresses as OpenTofu.
    pairs = re.findall(r"moved\s*\{\s*from\s*=\s*(\S+)\s+to\s*=\s*(\S+)\s*\}", path.read_text())
    if len(pairs) != 11:
        raise ValueError("The migration must declare the 11 reviewed production resource moves")
    return {(f"module.talos.{previous}", f"module.talos.{new}") for previous, new in pairs}


def check_moves(plan):
    moves = []
    errors = []
    for item in plan["resource_changes"]:
        if item["mode"] == "data":
            continue
        change = item["change"]
        address = item["address"]
        if change["actions"] != ["no-op"] or change.get("importing"):
            errors.append(f"{address} {change['actions']} {changed_fields(change)}")
        if "previous_address" in item:
            moves.append((item["previous_address"], address))
    for name, change in plan.get("output_changes", {}).items():
        if change["actions"] != ["no-op"]:
            errors.append(f"output.{name} {change['actions']}")
    if errors:
        raise ValueError("Move gate rejected planned changes:\n" + "\n".join(errors))
    if set(moves) != declared_moves():
        raise ValueError("Plan must contain exactly the 11 reviewed source and destination address pairs")
    for previous, address in sorted(moves):
        print(f"{previous} -> {address}")
    print(f"Verified {len(moves)} moves. 0 to add, 0 to change, 0 to destroy.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    tofu("init", "-input=false", "-lockfile=readonly", "-backend-config=backend.tfvars")
    with tempfile.TemporaryDirectory() as work:
        path = str(Path(work) / "moves.tfplan")
        result = tofu("plan", "-input=false", "-json", "-out", path, check=False)
        diagnostics = [event["diagnostic"] for line in result.stdout.splitlines()
                       if (event := json.loads(line)).get("type") == "diagnostic"]
        if result.returncode or any(d["summary"] == "Value for undeclared variable" for d in diagnostics):
            # Summaries/addresses, never diagnostic details or tfvars values.
            for d in diagnostics:
                summary = d["summary"] if d["summary"] in {
                    "Value for undeclared variable", "Unsupported argument", "Missing required argument",
                    "Resource precondition failed", "Invalid index", "Unsupported attribute",
                    "Invalid value for input variable", "Invalid provider configuration",
                } else "Provider or configuration diagnostic"
                print(f"{d.get('address', '')} {d['severity']} {summary}")
            raise ValueError("OpenTofu rejected the materialized consumer configuration")
        check_moves(json.loads(tofu("show", "-json", path).stdout))
        if args.apply:
            tofu("apply", "-input=false", path)
            clean = tofu("plan", "-input=false", "-detailed-exitcode", check=False)
            if clean.returncode:
                raise ValueError(f"First post-apply plan returned {clean.returncode}. Inspect state before retrying.")
            print("State moves applied. First post-apply plan reports No changes.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error))
