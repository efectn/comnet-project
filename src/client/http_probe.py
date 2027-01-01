"""Send sequential HTTP/1.1 requests and write one CSV row per measured request.

Connection policy: one keep-alive connection per run, opened by the warm-up
requests. A new connection is opened only after an error or a server close.
"""
import argparse
import csv
import http.client
import socket
import ssl
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

FIELDS = [
    "experiment_id", "profile", "repeat", "request_no", "timestamp",
    "status_code", "http_version", "response_time_ms", "success", "timeout",
    "app_instance", "new_connection", "error",
]


def request(connection, path):
    """Return the measured fields of a single request."""
    row = dict.fromkeys(("status_code", "http_version", "app_instance", "error"), "")
    row["new_connection"] = int(connection.sock is None)
    row["timeout"] = 0
    row["timestamp"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    start = time.perf_counter()
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        body = response.read().decode(errors="replace").strip()
        row["status_code"] = response.status
        row["http_version"] = f"HTTP/{response.version / 10:.1f}"
        if response.status == 200:
            row["app_instance"] = body
    except (OSError, http.client.HTTPException) as error:
        row["timeout"] = int(isinstance(error, socket.timeout))
        row["error"] = type(error).__name__
        connection.close()
    row["response_time_ms"] = f"{(time.perf_counter() - start) * 1000:.3f}"
    row["success"] = int(row["status_code"] == 200)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--experiment-id", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--repeat", type=int, required=True)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--interval", type=float, default=0.2)
    parser.add_argument("--fixed-rate", action="store_true",
                        help="start requests every --interval seconds instead of "
                             "waiting --interval after each response")
    parser.add_argument("--timeout", type=float, default=5.0)
    parser.add_argument("--cafile", help="CA certificate; system store by default")
    args = parser.parse_args()

    url = urlsplit(args.url)
    connection = http.client.HTTPSConnection(
        url.hostname, url.port or 443, timeout=args.timeout,
        context=ssl.create_default_context(cafile=args.cafile),
    )
    writer = csv.DictWriter(sys.stdout, FIELDS, lineterminator="\n")
    writer.writeheader()
    failed = 0
    next_start = time.monotonic()
    for number in range(1 - args.warmup, args.count + 1):
        row = request(connection, url.path or "/")
        if number > 0:  # Warm-up requests are not recorded.
            failed += not row["success"]
            writer.writerow(dict(
                row, experiment_id=args.experiment_id, profile=args.profile,
                repeat=args.repeat, request_no=number,
            ))
            sys.stdout.flush()
        if args.fixed_rate:
            next_start += args.interval
            time.sleep(max(0, next_start - time.monotonic()))
        else:
            time.sleep(args.interval)
    connection.close()
    print(f"{args.experiment_id}: {args.count} requests, {failed} failed", file=sys.stderr)


if __name__ == "__main__":
    main()
