#!/usr/bin/env python3
"""Build HTTP summary tables and figures from the raw CSV files of one run."""
import argparse
import csv
import math
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

LATENCY = ["median_ms", "p95_ms", "average_ms", "min_ms", "max_ms"]
METRICS = ["success_rate", "failed_count", "timeout_count", *LATENCY]


def latency_stats(times):
    """Return the latency metrics of a list of milliseconds, NaN when it is empty."""
    if not times:
        return dict.fromkeys(LATENCY, math.nan)
    times = sorted(times)
    return {
        "median_ms": statistics.median(times),
        "p95_ms": times[math.ceil(0.95 * len(times)) - 1],
        "average_ms": statistics.fmean(times),
        "min_ms": times[0],
        "max_ms": times[-1],
    }


def summarize(path):
    with path.open(newline="") as file:
        rows = list(csv.DictReader(file))
    if not rows:
        raise SystemExit(f"{path} has no measurements")
    # Latency uses successful requests only; every attempt counts for success rate.
    times = [float(r["response_time_ms"]) for r in rows if r["success"] == "1"]
    return {
        "profile": rows[0]["profile"],
        "repeat": rows[0]["repeat"],
        "attempts": len(rows),
        "success_rate": 100 * len(times) / len(rows),
        "failed_count": len(rows) - len(times),
        "timeout_count": sum(r["timeout"] == "1" for r in rows),
        **latency_stats(times),
    }


def write_csv(path, rows):
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(v, 3) if isinstance(v, float) else v for k, v in row.items()})


def format_chart_value(value, decimals):
    """Keep the requested chart precision and use a Turkish decimal separator."""
    return f"{value:.{decimals}f}".replace(".", ",")


def plot(profiles, metric, label, path):
    """Bar = mean of the repeats, whisker = min-max of the repeats."""
    names = [p["profile"] for p in profiles]
    means = [p[f"{metric}_mean"] for p in profiles]
    errors = [
        [p[f"{metric}_mean"] - p[f"{metric}_min"] for p in profiles],
        [p[f"{metric}_max"] - p[f"{metric}_mean"] for p in profiles],
    ]
    figure, axis = plt.subplots(figsize=(6, 4))
    bars = axis.bar(names, means, yerr=[[max(0, e) for e in side] for side in errors], capsize=6)
    decimals = 2 if metric == "success_rate" else 3
    axis.bar_label(bars, labels=[format_chart_value(mean, decimals) for mean in means], padding=4)
    axis.margins(y=0.16)
    axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}".replace(".", ",")))
    axis.set_xlabel("Ağ profili")
    axis.set_ylabel(label)
    axis.set_title("HTTP/1.1 - Tekrarların ortalaması ve aralığı")
    figure.tight_layout()
    figure.savefig(path, dpi=150)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_dir", type=Path, help="results/raw/http_<timestamp>")
    args = parser.parse_args()
    files = sorted(args.raw_dir.glob("P*_r*.csv"))
    if not files:
        raise SystemExit(f"No raw CSV files in {args.raw_dir}")

    repeats = [summarize(path) for path in files]
    profiles = []
    for name in sorted({r["profile"] for r in repeats}):
        group = [r for r in repeats if r["profile"] == name]
        row = {"profile": name, "repeats": len(group)}
        for metric in METRICS:
            values = [r[metric] for r in group]
            row[f"{metric}_mean"] = statistics.fmean(values)
            row[f"{metric}_min"] = min(values)
            row[f"{metric}_max"] = max(values)
        profiles.append(row)

    out = Path("results/figures") / args.raw_dir.name
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "summary_repeats.csv", repeats)
    write_csv(out / "summary_profiles.csv", profiles)
    plot(profiles, "p95_ms", "p95 yanıt süresi (ms)", out / "http_p95.png")
    plot(profiles, "success_rate", "Başarı oranı (%)", out / "http_success_rate.png")

    for r in repeats:
        print(f"{r['profile']} r{r['repeat']}: success={r['success_rate']:.1f}% "
              f"median={r['median_ms']:.2f} p95={r['p95_ms']:.2f} timeouts={r['timeout_count']}")
    print(f"Summary and figures: {out}")


if __name__ == "__main__":
    main()
