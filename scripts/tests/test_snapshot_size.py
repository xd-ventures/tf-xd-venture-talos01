# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

from pathlib import Path
import shutil
import subprocess
import tempfile
import textwrap
import unittest


@unittest.skipUnless(shutil.which("zstd"), "snapshot fixture requires zstd")
class SnapshotSize(unittest.TestCase):
    def test_verifier_counts_recovered_bytes_and_rejects_bad_frames(self):
        template = Path(__file__).resolve().parents[2] / "modules/talos-cluster/templates/talos-backup.yaml.tftpl"
        body = template.read_text()
        start = body.index("                  MAGIC=")
        end = body.index('                  echo "verify OK:', start)
        script = textwrap.dedent(body[start:end]).replace("/tmp/snap", '"$1"')
        with tempfile.TemporaryDirectory() as work:
            snapshot = Path(work) / "snapshot"
            raw = b"fixture-data" * 100000
            packed = subprocess.check_output(["zstd", "-qc"], input=raw)
            self.assertLess(len(packed), 1048576)
            small = subprocess.check_output(["zstd", "-qc"], input=b"short")
            for name, data, valid in (
                ("raw", raw, True), ("compressed", packed, True), ("truncated", packed[:-2], False),
                ("small compressed", small, False), ("small raw", b"short", False),
            ):
                with self.subTest(name=name):
                    snapshot.write_bytes(data)
                    result = subprocess.run(
                        ["bash", "-ec", script, "--", str(snapshot)], capture_output=True,
                    )
                    self.assertEqual(result.returncode == 0, valid)
