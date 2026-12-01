# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Read the control plane's loopback-only etcd metrics via Kubernetes."""
import http.client
import math
import re
import selectors
import subprocess
import time

from checks import CheckContext, run_kubectl
from checks.tap import TAPProducer

BUCKET = re.compile(r'^etcd_disk_wal_fsync_duration_seconds_bucket\{le="([^"]+)"\}\s+(\S+)$')


def buckets(text: str) -> dict[float, float]:
    result = {}
    for line in text.splitlines():
        if match := BUCKET.fullmatch(line):
            bound, count = map(float, match.groups())
            if bound in result or math.isnan(bound) or bound <= 0 or not math.isfinite(count) or count < 0:
                raise ValueError("invalid WAL histogram")
            result[bound] = count
    if math.inf not in result or len(result) < 2:
        raise ValueError("missing WAL histogram buckets")
    return result


def p99(before: dict, after: dict) -> float:
    """Prometheus classic histogram interpolation on the observation window."""
    if before.keys() != after.keys():
        raise ValueError("WAL histogram bucket layout changed")
    counts = {bound: after[bound] - before[bound] for bound in sorted(after)}
    if counts[math.inf] <= 0:
        raise ValueError("no WAL samples in window or counter reset")
    ordered = list(counts.values())
    if ordered[0] < 0 or ordered != sorted(ordered):
        raise ValueError("WAL histogram counters reset or became inconsistent")
    rank = 0.99 * counts[math.inf]
    prev_bound = prev_count = 0.0
    for bound, count in counts.items():
        if count >= rank:
            if math.isinf(bound):
                return prev_bound
            return prev_bound + (bound - prev_bound) * (rank - prev_count) / (count - prev_count)
        prev_bound, prev_count = bound, count
    raise ValueError("incomplete WAL histogram")


def scrape(port: int) -> dict[float, float]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request("GET", "/metrics", headers={"Connection": "close"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("etcd metrics listener returned an error")
        return buckets(response.read().decode("utf-8"))
    finally:
        conn.close()


def measure(ctx: CheckContext, pod: str) -> float:
    # kubectl selects a free local port. Forward via the host-networked
    # apiserver mirror Pod, so etcd and the runner both bind loopback only.
    command = [ctx.kubectl, "--kubeconfig", ctx.kubeconfig, "-n", "kube-system",
               "port-forward", "--address", "127.0.0.1", pod, ":2381"]
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as forward:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(forward.stdout, selectors.EVENT_READ)
                if not selector.select(timeout=20):
                    raise ValueError("timed out starting the etcd metrics tunnel")
                match = re.fullmatch(r"Forwarding from 127\.0\.0\.1:(\d+) -> 2381", forward.stdout.readline().strip())
                if not match:
                    raise ValueError("unable to open the etcd metrics tunnel")
            port = int(match.group(1))
            start = scrape(port)
            time.sleep(60)
            return p99(start, scrape(port))
        finally:
            forward.terminate()
            try:
                forward.wait(timeout=5)
            except subprocess.TimeoutExpired:
                forward.kill()


def run(ctx: CheckContext, tap: TAPProducer) -> None:
    description = "etcd WAL fsync p99 is below 10 ms"
    result = run_kubectl(ctx, "-n", "kube-system", "get", "pods", "-l", "component=kube-apiserver",
                         "--field-selector=status.phase=Running", "-o", "name")
    pods = result.stdout.splitlines()
    if result.returncode or len(pods) != 1:
        tap.not_ok(description, error="expected one running API server on the single-node cluster")
        return
    try:
        elapsed = measure(ctx, pods[0])
    except (OSError, ValueError, http.client.HTTPException) as exc:
        tap.not_ok(description, error=str(exc))
        return
    if elapsed >= 0.010:
        tap.not_ok(description, measured=f"{elapsed * 1000:.2f} ms over 60 seconds")
    else:
        tap.ok(description)
