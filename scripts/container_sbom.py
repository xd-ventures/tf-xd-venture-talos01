#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki
"""Render pinned charts and generate one verified CycloneDX document per image."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import urlopen


def download(url):
    """Retry transient failures, refreshing expired GitHub release redirects."""
    attempt = 0
    while True:
        target = url
        parts = urlsplit(url)
        if attempt and parts.hostname == "github.com" and "/releases/download/" in parts.path:
            separator = "&" if parts.query else "?"
            target += f"{separator}sbom_retry={time.time_ns()}"
        try:
            with urlopen(target, timeout=60) as response:
                return response.read()
        except (URLError, TimeoutError) as error:
            if isinstance(error, HTTPError) and error.code not in (408, 429, 500, 502, 503, 504, 618):
                raise
            if attempt == 2:
                raise
            print(f"Retrying chart download from {parts.hostname}", file=sys.stderr)
            time.sleep(2 ** attempt)
            attempt += 1


def chart_images(release, chart_path):
    import yaml

    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    base = release["repository"].rstrip("/") + "/"
    chart, version = release["chart"], release["version"]
    if urlsplit(base).scheme == "oci":
        # Helm verifies the OCI manifest and chart layer digests while fetching the exact version.
        chart_args = [base + chart, "--version", version]
    else:
        index = yaml.load(download(urljoin(base, "index.yaml")), Loader=loader)
        entry = next((e for e in index["entries"][chart] if str(e["version"]) == version), None)
        if entry is None:
            raise ValueError(f"{chart} {version} missing from configured repository")
        archive = download(urljoin(base, entry["urls"][0]))
        if hashlib.sha256(archive).hexdigest() != entry["digest"]:
            raise ValueError(f"{chart} {version} archive differs from repository index digest")
        chart_path.write_bytes(archive)
        chart_args = [str(chart_path)]
    rendered = subprocess.check_output(["helm", "template", release["name"], *chart_args], text=True)
    # Inspect Pod specs including hooks. Embedded ConfigMap scripts can contain
    # arbitrary strings that look like image declarations.
    images = set()
    for doc in yaml.load_all(rendered, Loader=loader):
        images.update(pod_images(doc))
    if not images:
        raise ValueError(f"{chart} {version} rendered no container images")
    return sorted(images)


def pod_images(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("containers", "initContainers", "ephemeralContainers") and isinstance(value, list):
                for container in value:
                    yield container["image"]
            else:
                yield from pod_images(value)
    elif isinstance(node, list):
        for item in node:
            yield from pod_images(item)


def scan_image(image, destination):
    print(f"Scanning {image}", flush=True)
    # Keep partial output out of the bundle, including across retries.
    temporary = destination.with_suffix(".tmp")
    for attempt in range(3):
        temporary.unlink(missing_ok=True)
        try:
            subprocess.run(
                ["trivy", "image", "--format", "cyclonedx", "--output", str(temporary),
                 "--list-all-pkgs", "--quiet", image], check=True,
            )
            document = json.loads(temporary.read_bytes())
            if (document.get("bomFormat") != "CycloneDX"
                    or not document.get("metadata", {}).get("component", {}).get("name")
                    or not isinstance(document.get("components", []), list)):
                raise ValueError(f"Invalid CycloneDX image inventory for {image}")
            temporary.replace(destination)
            return
        except (subprocess.CalledProcessError, ValueError, FileNotFoundError):
            temporary.unlink(missing_ok=True)
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def generate(directory):
    inventory = json.loads((directory / "inventory.json").read_text())
    if inventory["skipped_helm_releases"]:
        raise ValueError("Inventory contains unresolved Helm releases")
    with tempfile.TemporaryDirectory() as work:
        helm = [
            {"release": release["name"], "image": image}
            for release in inventory["helm_releases"]
            for image in chart_images(release, Path(work) / "chart.tgz")
        ]
    (directory / "helm-images.json").write_text(json.dumps(helm, indent=2) + "\n")
    for group, entries in (("helm", helm), ("inline", inventory["inline_images"])):
        for image in sorted({entry["image"] for entry in entries}):
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_./:@-]*", image):
                raise ValueError(f"Invalid {group} image reference")
            safe_name = image.translate(str.maketrans("/:@", "___"))
            scan_image(image, directory / f"{group}-{safe_name}.cdx.json")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
