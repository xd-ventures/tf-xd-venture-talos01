# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from summarize_site_probe import summarize


class TestSiteProbes(unittest.TestCase):
    def test_loss_duplicate_and_reordering(self):
        lines = [
            "icmp_seq=2 ttl=64 time=11.125 ms",
            "icmp_seq=1 ttl=64 time=10.125 ms",
            "icmp_seq=2 ttl=64 time=19.000 ms (DUP!)",
            "icmp_seq=4 ttl=64 time=60.000 ms",
            "5 packets transmitted, 3 received, +1 duplicates, 40% packet loss",
        ]
        self.assertEqual(summarize(lines), {
            "sent": 5, "received": 3, "loss_percent": 40.0,
            "rtt_p50_ms": 11.125, "rtt_p99_ms": 60.0, "jitter_samples": 1, "jitter_p99_ms": 1.0,
        })

    def test_total_loss_retains_failed_pair(self):
        report = summarize(["1000 packets transmitted, 0 received, 100% packet loss"])
        self.assertEqual(report["loss_percent"], 100)
        self.assertIsNone(report["rtt_p99_ms"])
        self.assertIsNone(report["jitter_p99_ms"])

    def test_missing_packets_in_capture_or_second_run_are_rejected(self):
        for lines in ([], ["5 packets transmitted, 2 received"], 2 * ["5 packets transmitted, 0 received"]):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                summarize(lines)

    def test_nearest_rank_p99_excludes_only_top_one_percent(self):
        lines = [f"icmp_seq={seq} ttl=64 time={seq} ms" for seq in range(1, 101)]
        report = summarize([*lines, "100 packets transmitted, 100 received"])
        self.assertEqual(report["rtt_p99_ms"], 99)
        self.assertEqual(report["rtt_p50_ms"], 50)
