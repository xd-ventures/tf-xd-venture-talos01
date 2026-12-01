# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import container_sbom
from extract_helm_releases import extract_inline_images


class ImageInventory(unittest.TestCase):
    def test_scoped_bindings_and_failure_for_unresolved_image(self):
        with tempfile.TemporaryDirectory() as work:
            for name in ("left", "right"):
                module = Path(work) / name
                templates = module / "templates"
                templates.mkdir(parents=True)
                (templates / "job.tftpl").write_text("  image: ${alias}\n  image: ${literal}\n")
                (module / "main.tf").write_text(
                    'variable "input" {\n default = "' + name + ':1"\n}\n'
                    'locals {\n job = templatefile("${path.module}/templates/job.tftpl", {\n'
                    ' alias = var.input\n literal = "helper:2"\n })\n}\n'
                )
            images = {item["image"] for item in extract_inline_images(work)}
            self.assertEqual(images, {"left:1", "right:1", "helper:2"})
            (templates / "job.tftpl").write_text(" image: ${unresolved}\n")
            with self.assertRaisesRegex(ValueError, "unresolved"):
                extract_inline_images(work)

    @patch("container_sbom.download")
    @patch("container_sbom.subprocess.check_output")
    def test_oci_chart_uses_the_configured_registry_and_exact_version(self, render, download):
        release = {"name": "fixture", "chart": "some-chart", "version": "1.2.3", "repository": "oci://registry.example/repo/"}
        render.return_value = "spec: {containers: [{image: example/app:1}]}"
        with tempfile.TemporaryDirectory() as work:
            images = container_sbom.chart_images(release, Path(work) / "chart.tgz")
        self.assertEqual(images, ["example/app:1"])
        render.assert_called_once_with(["helm", "template", "fixture", "oci://registry.example/repo/some-chart",
                                        "--version", "1.2.3"], text=True)
        download.assert_not_called()

    def test_init_and_regular_images(self):
        pod = {"spec": {"initContainers": [{"image": "init:1"}], "containers": [{"image": "app:2"}]}}
        self.assertCountEqual(container_sbom.pod_images([pod, {"data": {"script": "image: ignored"}}]),
                              ["init:1", "app:2"])


class ScanCompleteness(unittest.TestCase):
    @patch("container_sbom.time.sleep")
    @patch("container_sbom.subprocess.run")
    def test_failed_or_invalid_scans_do_not_produce_an_artifact(self, run, sleep):
        with tempfile.TemporaryDirectory() as work:
            dest = Path(work) / "image.cdx.json"

            def scanner(command, **kwargs):
                dest.with_suffix(".tmp").write_text('{"components": []}')

            run.side_effect = scanner
            with self.assertRaisesRegex(ValueError, "Invalid CycloneDX"):
                container_sbom.scan_image("image:1", dest)
            self.assertEqual(run.call_count, 3)
            self.assertEqual(list(Path(work).iterdir()), [])

            run.side_effect = subprocess.CalledProcessError(1, ["trivy"])
            with self.assertRaises(subprocess.CalledProcessError):
                container_sbom.scan_image("image:1", dest)
            self.assertFalse(dest.exists())

    @patch("container_sbom.chart_images", side_effect=ValueError("chart failed"))
    @patch("container_sbom.scan_image")
    def test_chart_failure_blocks_all_scans(self, scan, chart):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "inventory.json").write_text(json.dumps({
                "skipped_helm_releases": [], "helm_releases": [{"name": "argo"}], "inline_images": [],
            }))
            with self.assertRaisesRegex(ValueError, "chart failed"):
                container_sbom.generate(root)
            scan.assert_not_called()
            self.assertFalse((root / "helm-images.json").exists())
