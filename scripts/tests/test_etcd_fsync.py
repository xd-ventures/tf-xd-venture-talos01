# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checks.etcd import buckets, p99


class TestFsyncHistogram(unittest.TestCase):
    def test_interpolate_recent_samples(self):
        before = {0.008: 500, 0.016: 500, math.inf: 500}
        self.assertAlmostEqual(p99(before, {0.008: 598, 0.016: 600, math.inf: 600}), 0.012)

    def test_missing_reset_and_empty_windows_fail(self):
        with self.assertRaises(ValueError):
            buckets("")
        before = {0.008: 500, math.inf: 500}
        for after in (before, {0.008: 0, math.inf: 50}, {0.008: 510, math.inf: 505}):
            with self.assertRaises(ValueError):
                p99(before, after)
