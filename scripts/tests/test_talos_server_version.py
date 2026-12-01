# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checks import check_talos_version
from checks.tap import TAPProducer


class TestServerVersion(unittest.TestCase):
    def test_compare_only_the_complete_server_tag(self):
        client = "Client:\n\tTag: v1.13.5\n"
        for server, matches in [
            ("Server:\n\tNODE: test\n\tTag: v1.13.5\n", True),
            ("Server:\n\tTag: v1.13.4\n", False),
            ("Server:\n\tTag: v1.13.50\n", False),
            ("Server:\n", False),
            ("", False),
        ]:
            with self.subTest(server=server):
                tap = TAPProducer()
                check_talos_version(tap, "v1.13.5", client + server)
                self.assertEqual(tap.results[0].ok, matches)
