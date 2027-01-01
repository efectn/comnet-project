#!/usr/bin/env python3
"""Build the failover summary and timeline figure from the raw files of one run."""
import argparse
import csv
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from analyze_http import write_csv

RECOVERY_STREAK = 5
NO_OUTAGE = "no outage observed at the measurement resolution"
# Row, color and marker of every request outcome on the timeline.
OUTCOMES = {
    "app1": (2, "#257de0", "o"),
    "app2": (1, "#f47230", "s"),
    "failed": (0, "#dc3c3d", "X"),
}


def load(path):
    """Return requests and the last time of each app1 event, in seconds from the first request."""
    with path.open(newline="") as file:
        rows = list(csv.DictReader(file))
    with path.with_name(f"{path.stem}_events.csv").open(newline="") as file:
        events = {r["event"]: int(r["timestamp"]) / 1e9 for r in csv.DictReader(file)}
    times = [datetime.fromisoformat(r["timestamp"]).timestamp() for r in rows]
    requests = [
        {"time": time - times[0], "timeout": row["timeout"] == "1",
         "outcome": row["app_instance"] if row["success"] == "1" else "failed"}
        for time, row in zip(times, rows)
    ]
    return requests, {name: time - times[0] for name, time in events.items()}


def recovery_ms(requests, stopped):
    """Time from the stop to the first of five consecutive successful requests."""
    after = [r for r in requests if r["time"] >= stopped]
    for start in range(len(after) - RECOVERY_STREAK + 1):
        if all(r["outcome"] != "failed" for r in after[start:start + RECOVERY_STREAK]):
            return (after[start]["time"] - stopped) * 1000
    return None


def summarize(path, requests, events):
    failed = [r for r in requests if r["outcome"] == "failed"]
    outage = [r["outcome"] for r in requests if events["die"] <= r["time"] < events["start"]]
    returned = [r["time"] for r in requests
                if r["time"] >= events["start"] and r["outcome"] == "app1"]
    if failed:
        recovery = recovery_ms(requests, events["die"])
        recovery = "not recovered" if recovery is None else recovery
    else:
        recovery = NO_OUTAGE
    return {
        "repeat": path.stem.removeprefix("r"),
        "attempts": len(requests),
        "success_rate": 100 * (len(requests) - len(failed)) / len(requests),
        "failed_count": len(failed),
        "timeout_count": sum(r["timeout"] for r in requests),
        "stop_signal_s": events["kill"],
        "stopped_s": events["die"],
        "started_s": events["start"],
        "recovery_ms": recovery,
        "app1_replies_while_stopped": outage.count("app1"),
        "app2_replies_while_stopped": outage.count("app2"),
        "app1_return_ms": (returned[0] - events["start"]) * 1000 if returned else "not returned",
    }


def plot(runs, path):
    figure, axes = plt.subplots(len(runs), sharex=True, squeeze=False,
                                figsize=(10, 1 + 1.7 * len(runs)))
    for axis, (name, requests, events) in zip(axes[:, 0], runs):
        axis.axvspan(events["die"], events["start"], color="#efefef", label="app1 stopped")
        for outcome, (row, color, marker) in OUTCOMES.items():
            times = [r["time"] for r in requests if r["outcome"] == outcome]
            axis.scatter(times, [row] * len(times), color=color, marker=marker, s=28,
                         label="failed request" if outcome == "failed" else f"success ({outcome})")
        axis.set_yticks([row for row, _, _ in OUTCOMES.values()],
                        ["success: app1", "success: app2", "failed"])
        axis.set_ylim(-0.6, 2.6)
        axis.set_title(f"Repeat {name}", loc="left", fontsize=10)
        axis.spines[["top", "right"]].set_visible(False)
    axes[-1, 0].set_xlabel("Seconds since the first request")
    axes[-1, 0].set_xticks(range(0, 91, 10))
    figure.suptitle("HTTP request outcome per second while app1 is stopped")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    figure.legend(handles, labels, loc="lower center", ncols=4, frameon=False)
    figure.tight_layout(rect=(0, 0.06, 1, 1))
    figure.savefig(path, dpi=150)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_dir", type=Path, help="results/raw/failover_<timestamp>")
    args = parser.parse_args()
    files = sorted(p for p in args.raw_dir.glob("r*.csv") if not p.stem.endswith("_events"))
    if not files:
        raise SystemExit(f"No raw CSV files in {args.raw_dir}")

    runs = [(path, *load(path)) for path in files]
    repeats = [summarize(*run) for run in runs]
    out = Path("results/figures") / args.raw_dir.name
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "summary_repeats.csv", repeats)

    # The mean and range cover repeats that had an outage and recovered from it.
    metrics = []
    for metric in ("success_rate", "failed_count", "timeout_count", "recovery_ms", "app1_return_ms"):
        values = [r[metric] for r in repeats if not isinstance(r[metric], str)]
        metrics.append({
            "metric": metric, "repeats": len(values),
            "mean": sum(values) / len(values) if values else "",
            "min": min(values, default=""), "max": max(values, default=""),
        })
    write_csv(out / "summary_metrics.csv", metrics)
    plot([(path.stem.removeprefix("r"), *data) for path, *data in runs],
         out / "failover_timeline.png")

    for row in repeats:
        print(", ".join(f"{k}={v:.1f}" if isinstance(v, float) else f"{k}={v}"
                        for k, v in row.items()))
    print(f"Summary and figures: {out}")


if __name__ == "__main__":
    main()
