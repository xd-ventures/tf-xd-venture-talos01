#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki
"""Reduce one directed iputils ping trace to the RTT fields of the site matrix."""

import argparse
import json
import math
import re
import sys


def percentile(values, percent):
    """The nearest rank is one-based. An empty sample has no percentile."""
    if not values:
        return None
    rank = math.ceil(len(values) * percent / 100)
    return sorted(values)[rank - 1]


def summarize(lines):
    replies = {}
    counts = None
    for line in lines:
        summary = re.match(r"^(\d+) packets transmitted, (\d+) received\b", line)
        if summary:
            if counts is not None:
                raise ValueError("expected a single directed measurement")
            counts = tuple(map(int, summary.groups()))
        reply = re.search(r"\bicmp_seq=(\d+)\b.*?\btime=([0-9]+(?:\.[0-9]+)?) ms\b", line)
        if reply and "(DUP!)" not in line:
            seq, rtt = reply.groups()
            if int(seq) in replies:
                raise ValueError("sequence repeated without a duplicate marker")
            replies[int(seq)] = float(rtt)

    if counts is None:
        raise ValueError("missing iputils summary; use a complete LC_ALL=C trace")
    sent, received = counts
    if not 0 < sent < 65536 or received != len(replies) or any(seq < 1 or seq > sent for seq in replies):
        raise ValueError("reply sequences or sample count disagree with the transmitted window")

    # A missing packet breaks the jitter series. Reordering does not change
    # which two probes were sent consecutively.
    deltas = [abs(rtt - replies[seq - 1]) for seq, rtt in replies.items() if seq - 1 in replies]
    return {
        "sent": sent,
        "received": received,
        "loss_percent": round(100 * (sent - received) / sent, 6),
        "rtt_p50_ms": percentile(replies.values(), 50),
        "rtt_p99_ms": percentile(replies.values(), 99),
        "jitter_samples": len(deltas),
        "jitter_p99_ms": round(percentile(deltas, 99), 6) if deltas else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="published source site label")
    parser.add_argument("--destination", required=True, help="published destination site label")
    args = parser.parse_args()
    try:
        metrics = summarize(sys.stdin)
    except ValueError as error:
        parser.exit(1, f"Invalid probe trace: {error}\n")
    print(json.dumps({"source": args.source, "destination": args.destination, **metrics}))


if __name__ == "__main__":
    main()
