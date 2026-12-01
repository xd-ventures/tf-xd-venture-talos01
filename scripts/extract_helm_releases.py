#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki
"""Extract helm_release resources from OpenTofu .tf files.

Outputs a JSON array of Helm chart references discovered in the codebase.
Handles version set inline or via variable reference (with default lookup).

Usage:
    python3 scripts/extract_helm_releases.py [tf_dir]
    python3 scripts/extract_helm_releases.py . | jq .
"""

import glob
import json
from pathlib import Path
import re
import sys


def extract_helm_releases(tf_dir: str = ".") -> tuple[list[dict], list[dict]]:
    """Parse all .tf files and extract helm_release metadata.

    Returns (releases, skipped): releases that could not be fully resolved
    (e.g. a version that is not a literal or a variable default) are reported
    in `skipped` instead of being silently dropped — a dropped release means
    silent SBOM under-reporting.
    """
    releases = []
    skipped = []

    for tf_file in sorted(glob.glob(f"{tf_dir}/**/*.tf", recursive=True)):
        variables = _extract_variable_defaults(Path(tf_file).parent)
        with open(tf_file) as f:
            content = f.read()

        for match in re.finditer(
            r'resource\s+"helm_release"\s+"(\w+)"\s*\{(.*?)\n\}',
            content,
            re.DOTALL,
        ):
            resource_name = match.group(1)
            body = match.group(2)

            name = _extract_string(body, "name")
            repository = _extract_string(body, "repository")
            chart = _extract_string(body, "chart")
            version = _extract_version(body, variables)

            if chart and repository and version:
                releases.append({
                    "resource": resource_name,
                    "name": name or resource_name,
                    "repository": repository,
                    "chart": chart,
                    "version": version,
                    "source_file": tf_file,
                })
            else:
                missing = [
                    field
                    for field, value in (
                        ("chart", chart),
                        ("repository", repository),
                        ("version", version),
                    )
                    if not value
                ]
                skipped.append({
                    "resource": resource_name,
                    "source_file": tf_file,
                    "unresolved_fields": missing,
                })

    return releases, skipped


def extract_inline_images(tf_dir: str = ".", *, rendered_modules=()) -> list[dict]:
    """Resolve image fields through the templatefile input map at each call site."""
    images = {}
    for filename in sorted(glob.glob(f"{tf_dir}/**/templates/*.tftpl", recursive=True)):
        template = Path(filename)
        module = template.parent.parent
        if module.relative_to(Path(tf_dir)).as_posix() in rendered_modules:
            continue
        fields = re.findall(r"^\s*image:\s*(\S+)", template.read_text(), re.MULTILINE)
        if not fields:
            continue
        defaults = _extract_variable_defaults(module)
        path = "${path.module}/" + template.relative_to(module).as_posix()
        call = re.compile(
            rf'templatefile\(\s*"{re.escape(path)}"\s*,\s*\{{(.*?)\}}\s*\)', re.DOTALL
        )
        calls = [
            body for tf in sorted(module.glob("*.tf"))
            for body in call.findall(tf.read_text())
        ]
        for field in fields:
            raw = field.strip("\"'")
            if "${" in raw and not calls:
                raise ValueError(f"{filename}: cannot locate templatefile inputs")
            for body in calls or [""]:
                bindings = {}
                for key, literal, variable in re.findall(
                    r'^\s*(\w+)\s*=\s*(?:"([^"\n]+)"|var\.(\w+))\s*,?\s*(?:#.*)?$',
                    body, re.MULTILINE,
                ):
                    if literal or variable in defaults:
                        bindings[key] = literal or defaults[variable]
                image = _resolve_interpolations(raw, bindings)
                if "${" in image:
                    raise ValueError(f"{filename}: unresolved image expression {raw}")
                images.setdefault(image, {"image": image, "source_file": filename})
    return list(images.values())


def _extract_string(body: str, key: str) -> str | None:
    """Extract a simple string assignment: key = "value"."""
    m = re.search(rf'{key}\s*=\s*"([^"]+)"', body)
    return m.group(1) if m else None


def _extract_version(body: str, variables: dict) -> str | None:
    """Extract version — either literal string or var.xxx reference."""
    # Try unquoted variable reference: version = var.argocd_chart_version
    m = re.search(r"version\s*=\s*var\.(\w+)", body)
    if m:
        return variables.get(m.group(1))

    # Try literal string: version = "9.4.11"
    return _extract_string(body, "version")


def _extract_variable_defaults(tf_dir: Path) -> dict:
    """Read string defaults in one module, excluding child modules."""
    defaults = {}
    for tf_file in sorted(tf_dir.glob("*.tf")):
        with open(tf_file) as f:
            content = f.read()

        for m in re.finditer(
            r'variable\s+"(\w+)"\s*\{(.*?)\n\}', content, re.DOTALL
        ):
            var_name = m.group(1)
            var_body = m.group(2)
            default = _extract_string(var_body, "default")
            if default:
                defaults[var_name] = default
    return defaults


def _resolve_interpolations(raw: str, variables: dict) -> str:
    """Replace ${var_name} with variable default values."""
    def replacer(m):
        var_name = m.group(1)
        return variables.get(var_name, m.group(0))

    return re.sub(r"\$\{(\w+)\}", replacer, raw)


if __name__ == "__main__":
    tf_dir = sys.argv[1] if len(sys.argv) > 1 else "."

    rendered, modules = [], set()
    if Path(tf_dir).resolve() == Path(__file__).resolve().parents[1]:
        from inline_inventory import rendered_inline_images

        rendered, modules = rendered_inline_images(tf_dir)
    helm_releases, skipped_helm_releases = extract_helm_releases(tf_dir)
    result = {
        "helm_releases": helm_releases,
        "skipped_helm_releases": skipped_helm_releases,
        "inline_images": rendered + extract_inline_images(tf_dir, rendered_modules=modules),
    }

    # Skipped releases mean the SBOM under-reports — make it loud, but on
    # stderr so stdout stays valid JSON for the SBOM workflow.
    for entry in skipped_helm_releases:
        print(
            f"WARNING: skipped helm_release \"{entry['resource']}\" in "
            f"{entry['source_file']} — could not resolve: "
            f"{', '.join(entry['unresolved_fields'])} "
            f"(not a literal or variable default); it will be MISSING from the SBOM",
            file=sys.stderr,
        )

    if skipped_helm_releases:
        raise SystemExit(1)

    json.dump(result, sys.stdout, indent=2)
    print()
