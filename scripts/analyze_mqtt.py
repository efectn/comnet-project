#!/usr/bin/env python3
"""Build MQTT summary tables and figures from the raw CSV files of one run."""
import argparse
import csv
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

from analyze_http import LATENCY, format_chart_value, latency_stats, write_csv

METRICS = ["delivery_rate", "missing_count", "duplicate_count", *LATENCY]
COLORS = {"0": "#257de0", "1": "#f47230"}


def read_csv(path):
    with path.open(newline="") as file:
        return list(csv.DictReader(file))


def summarize(raw_dir, sensors):
    """Summarize one experiment; sensors are its rows in produced.csv."""
    run = sensors[0]
    rows = read_csv(raw_dir / f"{run['profile']}_q{run['qos']}_r{run['repeat']}.csv")
    first_arrivals = {}
    for row in rows:
        if row["experiment_id"] != run["experiment_id"] or row["success"] != "true":
            raise SystemExit(f"Unexpected row in {run['experiment_id']}: {row}")
        key = (row["experiment_id"], row["sensor_id"], row["seq"])
        first_arrivals.setdefault(key, float(row["latency_ms"]))
    produced = sum(int(s["produced"]) for s in sensors)
    return {
        "profile": run["profile"],
        "qos": run["qos"],
        "repeat": run["repeat"],
        "produced": produced,
        "unique": len(first_arrivals),
        "delivery_rate": 100 * len(first_arrivals) / produced,
        "missing_count": produced - len(first_arrivals),
        "duplicate_count": len(rows) - len(first_arrivals),
        # Duplicates do not count twice: latency uses the first arrival of a message.
        **latency_stats(list(first_arrivals.values())),
    }


def plot(groups, metric, label, path):
    """Bar = mean of the repeats, whisker = min-max of the repeats."""
    profiles = sorted({g["profile"] for g in groups})
    levels = sorted({g["qos"] for g in groups})
    width = 0.3
    decimals = 2 if metric == "delivery_rate" else 3
    figure, axis = plt.subplots(figsize=(7, 4.2))
    for level_no, qos in enumerate(levels):
        bars = [g for g in groups if g["qos"] == qos]
        offset = (level_no - (len(levels) - 1) / 2) * (width + 0.02)
        positions = [profiles.index(g["profile"]) + offset for g in bars]
        means = [g[f"{metric}_mean"] for g in bars]
        highs = [g[f"{metric}_max"] for g in bars]
        errors = [
            [max(0, m - g[f"{metric}_min"]) for m, g in zip(means, bars)],
            [max(0, high - m) for m, high in zip(means, highs)],
        ]
        axis.bar(positions, means, width, yerr=errors, capsize=4, label=f"QoS {qos}",
                 color=COLORS[qos], error_kw={"ecolor": "#666666", "elinewidth": 1})
        for x, mean, high in zip(positions, means, highs):
            axis.annotate(format_chart_value(mean, decimals), (x, high), xytext=(0, 4),
                          textcoords="offset points", ha="center", fontsize=9)
    axis.set_xticks(range(len(profiles)), profiles)
    axis.margins(y=0.12)
    axis.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}".replace(".", ",")))
    axis.set_xlabel("Ağ profili")
    axis.set_ylabel(label)
    axis.set_title("MQTT - Tekrarların ortalaması ve aralığı", fontsize=11, pad=28)
    axis.spines[["top", "right"]].set_visible(False)
    axis.yaxis.grid(True, color="#e7e7e7")
    axis.set_axisbelow(True)
    axis.legend(loc="lower center", bbox_to_anchor=(0.5, 1), ncols=2, frameon=False)
    figure.tight_layout()
    figure.savefig(path, dpi=150)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_dir", type=Path, help="results/raw/mqtt_<timestamp>")
    args = parser.parse_args()

    runs = {}
    for row in read_csv(args.raw_dir / "produced.csv"):
        runs.setdefault(row["experiment_id"], []).append(row)
    if not runs:
        raise SystemExit(f"No finished experiments in {args.raw_dir}")

    repeats = [summarize(args.raw_dir, sensors) for sensors in runs.values()]
    repeats.sort(key=lambda r: (r["profile"], r["qos"], r["repeat"]))
    groups = []
    for profile, qos in sorted({(r["profile"], r["qos"]) for r in repeats}):
        group = [r for r in repeats if (r["profile"], r["qos"]) == (profile, qos)]
        row = {"profile": profile, "qos": qos, "repeats": len(group)}
        for metric in METRICS:
            values = [r[metric] for r in group]
            row[f"{metric}_mean"] = statistics.fmean(values)
            row[f"{metric}_min"] = min(values)
            row[f"{metric}_max"] = max(values)
        groups.append(row)

    out = Path("results/figures") / args.raw_dir.name
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "summary_repeats.csv", repeats)
    write_csv(out / "summary_profiles.csv", groups)
    plot(groups, "delivery_rate", "Benzersiz teslim oranı (%)", out / "mqtt_delivery_rate.png")
    plot(groups, "median_ms", "Medyan gecikme (ms)", out / "mqtt_median.png")
    plot(groups, "p95_ms", "p95 gecikmesi (ms)", out / "mqtt_p95.png")

    for r in repeats:
        print(f"{r['profile']} QoS{r['qos']} r{r['repeat']}: {r['unique']}/{r['produced']} "
              f"delivered, duplicates={r['duplicate_count']} median={r['median_ms']:.2f} "
              f"p95={r['p95_ms']:.2f}")
    print(f"Experiments: {len(repeats)}, produced messages: {sum(r['produced'] for r in repeats)}")
    print(f"Summary and figures: {out}")


if __name__ == "__main__":
    main()
