#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Print the OpenTofu version that infra/versions.tf pins (#547).

The production root pins one exact release in `required_version`. dflook's
plan, apply and drift actions read that constraint themselves, and every
workflow that installs OpenTofu directly gets its version from this script
through .github/actions/setup-pinned-opentofu. Exits non-zero when the
constraint is missing or is not an exact X.Y.Z version, because a range would
let dflook move to the newest matching release without a pull request.
"""
from pathlib import Path
import re
import sys

VERSIONS_TF = Path(__file__).resolve().parents[1] / "infra" / "versions.tf"
# Matches an uncommented `required_version = "..."` attribute.
REQUIRED_VERSION = re.compile(r'^[ \t]*required_version[ \t]*=[ \t]*"([^"]*)"', re.MULTILINE)
EXACT_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")


def pinned_version(text):
    """Return the exact version from versions.tf text, or raise ValueError."""
    values = REQUIRED_VERSION.findall(text)
    if len(values) != 1:
        raise ValueError(f"expected one required_version attribute, found {len(values)}")
    value = values[0].strip()
    if not EXACT_VERSION.fullmatch(value):
        raise ValueError(
            f'required_version must be one exact version such as "1.13.14", not "{value}"'
        )
    return value


def main(argv):
    path = Path(argv[0]) if argv else VERSIONS_TF
    try:
        print(pinned_version(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as err:
        print(f"{path}: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
