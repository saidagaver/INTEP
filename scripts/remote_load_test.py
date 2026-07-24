#!/usr/bin/env python3
"""
scripts/remote_load_test.py — staging-readiness pass (Phase 12): the
REMOTE counterpart to `tests/performance/load_test.py`.

`tests/performance/load_test.py` is an IN-PROCESS harness — it builds its
own `Container`, seeds its own admin/radars by calling services directly,
and drives traffic through an in-process ASGI transport. That is correct
and valuable for what it does (see that file's own docstring), but it
CANNOT be pointed at a real, already-running server over the network —
there is no direct container/DB access to a remote process.

This script is the real-HTTP counterpart: it speaks to a **configurable,
explicitly-provided base URL** over genuine TCP/HTTP (via `httpx`), using
credentials the operator supplies (never hardcoded), against seed data the
operator confirms already exists on the target (this script does NOT seed
data — it has no way to reach into a remote server's database, and does not
assume one).

SAFETY (read before running against anything but your own local/staging
box):
  - `--base-url` is REQUIRED and has NO default — this script will never
    silently target localhost or any other URL you did not type yourself.
  - `--confirm-target` is REQUIRED and must exactly echo the host you passed
    in `--base-url`, as a deliberate "did you mean to point this at a real
    server" guardrail before any traffic is sent.
  - `--max-requests` defaults to a conservative cap (2000) and is always
    enforced, regardless of --requests/--duration, to bound the worst case
    of a typo'd concurrency/duration value.
  - This script refuses to run scenarios that mutate state (`passes`) unless
    `--radar-code` is explicitly provided — it will not guess or invent
    identifiers that might not exist on your target.

Usage:
    # 1. Smoke test: health checks + login only, no state mutation.
    export RADAR_LOAD_TEST_USERNAME=... RADAR_LOAD_TEST_PASSWORD=...
    python3 scripts/remote_load_test.py --base-url https://staging.example.internal \\
        --confirm-target staging.example.internal --scenario smoke

    # 2. Low-concurrency authenticated read/write traffic against a known radar.
    python3 scripts/remote_load_test.py --base-url https://staging.example.internal \\
        --confirm-target staging.example.internal --scenario low --radar-code RADAR-01

    # 3. Medium/high presets — same shape, higher concurrency/request count.
    python3 scripts/remote_load_test.py --base-url ... --confirm-target ... \\
        --scenario medium --radar-code RADAR-01
    python3 scripts/remote_load_test.py --base-url ... --confirm-target ... \\
        --scenario high --radar-code RADAR-01 --max-requests 5000
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

try:
    import httpx
except ImportError:
    print("httpx is required (already a runtime dependency — see requirements.txt).", file=sys.stderr)
    sys.exit(1)

# Presets are shapes, not guarantees — always bounded by --max-requests.
PRESETS = {
    "smoke": {"requests": 5, "concurrency": 1},
    "low": {"requests": 100, "concurrency": 5},
    "medium": {"requests": 500, "concurrency": 20},
    "high": {"requests": 2000, "concurrency": 50},
}


def _percentile(sorted_values, pct):
    if not sorted_values:
        return 0.0
    k = (len(sorted_values) - 1) * pct
    f, c = int(k), min(int(k) + 1, len(sorted_values) - 1)
    if f == c:
        return sorted_values[f]
    return sorted_values[f] + (sorted_values[c] - sorted_values[f]) * (k - f)


def _get_credentials(args):
    username = args.username or os.environ.get("RADAR_LOAD_TEST_USERNAME")
    password = args.password or os.environ.get("RADAR_LOAD_TEST_PASSWORD")
    token = args.token or os.environ.get("RADAR_LOAD_TEST_TOKEN")
    return username, password, token


def _login(client, username, password):
    t0 = time.perf_counter()
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    latency_ms = (time.perf_counter() - t0) * 1000.0
    if resp.status_code != 200:
        raise SystemExit(f"Login failed against target ({resp.status_code}): {resp.text[:500]}")
    return resp.json()["access_token"], latency_ms


def run_smoke(client, headers):
    """Health checks + (if authenticated) one read-only authenticated call.
    Never mutates state — safe to run against any environment without a
    known --radar-code."""
    results = []
    for path in ("/health/live", "/health/ready", "/metrics"):
        t0 = time.perf_counter()
        resp = client.get(path)
        results.append((path, resp.status_code, (time.perf_counter() - t0) * 1000.0))
    if headers:
        t0 = time.perf_counter()
        resp = client.get("/api/v1/violations", headers=headers, params={"limit": 1})
        results.append(("/api/v1/violations", resp.status_code, (time.perf_counter() - t0) * 1000.0))
    return results


def submit_pass(client, headers, radar_code, idx):
    t0 = time.perf_counter()
    try:
        resp = client.post(
            "/api/v1/passes",
            json={
                "plate": f"{idx % 90 + 10:02d} RM {idx % 999:03d}",
                "radar_code": radar_code,
                "instant_speed": 60 + (idx % 40),
            },
            headers=headers,
        )
        return (time.perf_counter() - t0) * 1000.0, resp.status_code
    except Exception as exc:  # network errors against a real remote target are expected/reportable
        return (time.perf_counter() - t0) * 1000.0, f"EXC:{type(exc).__name__}:{exc}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", required=True,
                         help="Target server base URL, e.g. https://staging.example.internal — REQUIRED, no default.")
    parser.add_argument("--confirm-target", required=True,
                         help="Must exactly match the hostname in --base-url — a deliberate typo-guard before "
                              "sending any traffic to a real server.")
    parser.add_argument("--scenario", choices=list(PRESETS) + ["custom"], default="smoke",
                         help="smoke (health+read-only, safe with no --radar-code) / low / medium / high "
                              "(authenticated pass submission, needs --radar-code) / custom (use --requests/--concurrency).")
    parser.add_argument("--radar-code", default=None,
                         help="An existing, real radar_code on the target server. Required for any scenario "
                              "other than 'smoke'.")
    parser.add_argument("--requests", type=int, default=None, help="Override preset request count (custom scenario).")
    parser.add_argument("--concurrency", type=int, default=None, help="Override preset concurrency (custom scenario).")
    parser.add_argument("--max-requests", type=int, default=2000,
                         help="Hard cap enforced regardless of --requests/preset (default 2000, safety bound).")
    parser.add_argument("--username", default=None, help="Prefer RADAR_LOAD_TEST_USERNAME env var instead.")
    parser.add_argument("--password", default=None, help="Prefer RADAR_LOAD_TEST_PASSWORD env var instead.")
    parser.add_argument("--token", default=None,
                         help="Pre-obtained bearer access token — skips login. Prefer RADAR_LOAD_TEST_TOKEN env var.")
    parser.add_argument("--timeout", type=float, default=15.0, help="Per-request HTTP timeout, seconds.")
    parser.add_argument("--json-out", default=None, help="Write the report as JSON to this path.")
    args = parser.parse_args()

    target_host = urlparse(args.base_url).hostname or ""
    if args.confirm_target != target_host:
        raise SystemExit(
            f"--confirm-target ({args.confirm_target!r}) does not match the host in --base-url "
            f"({target_host!r}) — refusing to run. This check exists specifically to stop a copy-pasted "
            f"command from silently hitting the wrong server."
        )

    if args.scenario != "custom" and (args.requests or args.concurrency):
        print("Note: --requests/--concurrency only apply to --scenario custom; ignoring for a named preset.")

    if args.scenario == "custom":
        num_requests = args.requests or 100
        concurrency = args.concurrency or 5
    else:
        preset = PRESETS[args.scenario]
        num_requests = preset["requests"]
        concurrency = preset["concurrency"]

    if num_requests > args.max_requests:
        print(f"Requested {num_requests} requests exceeds --max-requests={args.max_requests}; capping.")
        num_requests = args.max_requests

    if args.scenario != "smoke" and not args.radar_code:
        raise SystemExit(
            f"--scenario {args.scenario} submits real /passes traffic and needs a real, existing "
            f"--radar-code on the target server — refusing to guess one. Use --scenario smoke if you "
            f"only want a safe, read-only connectivity check."
        )

    username, password, token = _get_credentials(args)

    print(f"Target        : {args.base_url}")
    print(f"Scenario      : {args.scenario} (requests={num_requests}, concurrency={concurrency})")
    print(f"Radar code    : {args.radar_code or '(none — smoke test only)'}")

    with httpx.Client(base_url=args.base_url, timeout=args.timeout) as client:
        headers = {}
        login_latency_ms = None
        if token:
            headers = {"Authorization": f"Bearer {token}"}
        elif username and password:
            access_token, login_latency_ms = _login(client, username, password)
            headers = {"Authorization": f"Bearer {access_token}"}
            print(f"Login         : OK ({login_latency_ms:.1f}ms)")
        elif args.scenario != "smoke":
            raise SystemExit(
                "No credentials supplied (RADAR_LOAD_TEST_USERNAME/PASSWORD or RADAR_LOAD_TEST_TOKEN, "
                "or --username/--password/--token) — required for any scenario beyond 'smoke'."
            )

        t0 = time.perf_counter()
        if args.scenario == "smoke":
            results = run_smoke(client, headers)
            wall_clock = time.perf_counter() - t0
            print(f"\nSmoke test results ({wall_clock:.2f}s):")
            all_ok = True
            for path, status, latency_ms in results:
                ok = 200 <= status < 300
                all_ok = all_ok and ok
                print(f"  {'OK ' if ok else 'FAIL'} {path:30s} status={status} latency={latency_ms:.1f}ms")
            report = {"scenario": "smoke", "results": results, "all_ok": all_ok}
            if args.json_out:
                json.dump(report, open(args.json_out, "w", encoding="utf-8"), indent=2)
            sys.exit(0 if all_ok else 1)

        with ThreadPoolExecutor(max_workers=concurrency) as ex:
            outcomes = list(ex.map(lambda i: submit_pass(client, headers, args.radar_code, i), range(num_requests)))
        wall_clock = time.perf_counter() - t0

        latencies = sorted(latency for latency, _status in outcomes)
        statuses = [status for _latency, status in outcomes]
        ok_count = sum(1 for s in statuses if isinstance(s, int) and 200 <= s < 300)
        non_ok = [s for s in statuses if not (isinstance(s, int) and 200 <= s < 300)]

        print(f"\n--- {args.scenario} vs {args.base_url} ---")
        print(f"  requests            : {num_requests}")
        print(f"  wall clock          : {wall_clock:.3f}s")
        print(f"  throughput          : {num_requests / wall_clock:.1f} req/s" if wall_clock > 0 else "  throughput: n/a")
        print(f"  2xx / non-2xx       : {ok_count} / {len(non_ok)}")
        print(f"  latency p50/p95/p99/max (ms): "
              f"{_percentile(latencies, 0.50):.1f} / {_percentile(latencies, 0.95):.1f} / "
              f"{_percentile(latencies, 0.99):.1f} / {(latencies[-1] if latencies else 0):.1f}")
        if non_ok:
            from collections import Counter
            print(f"  non-2xx breakdown   : {dict(Counter(str(s) for s in non_ok))}")

        report = {
            "scenario": args.scenario, "base_url": args.base_url, "requests": num_requests,
            "concurrency": concurrency, "wall_clock_seconds": wall_clock,
            "http_2xx": ok_count, "http_non_2xx": len(non_ok),
            "p50_ms": _percentile(latencies, 0.50), "p95_ms": _percentile(latencies, 0.95),
            "p99_ms": _percentile(latencies, 0.99), "max_ms": latencies[-1] if latencies else 0,
            "login_latency_ms": login_latency_ms,
        }
        if args.json_out:
            json.dump(report, open(args.json_out, "w", encoding="utf-8"), indent=2)
            print(f"\nJSON report written: {args.json_out}")

        sys.exit(0 if not non_ok else 1)


if __name__ == "__main__":
    main()
