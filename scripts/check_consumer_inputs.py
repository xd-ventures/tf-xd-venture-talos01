#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Validate materialized consumer inputs without fetching providers or printing values."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    root = Path(__file__).resolve().parents[1] / "infra"
    with tempfile.TemporaryDirectory() as work:
        shutil.copyfile(root / "variables.tf", Path(work) / "variables.tf")
        plan = subprocess.run(
            ["tofu", f"-chdir={work}", "plan", "-input=false", "-json",
             f"-var-file={root / 'terraform.tfvars'}"], capture_output=True,
        )
        diagnostics = [event["diagnostic"] for line in plan.stdout.splitlines()
                       if (event := json.loads(line)).get("type") == "diagnostic"]
        if plan.returncode or any("undeclared variable" in d["summary"].lower() for d in diagnostics):
            raise SystemExit("Consumer inputs failed validation. Check required, renamed and invalid variables.")
    print("Consumer tfvars match the declared inputs.")


if __name__ == "__main__":
    main()
