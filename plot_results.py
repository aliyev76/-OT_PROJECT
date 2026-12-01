#!/usr/bin/env python3
"""
Generate 5 publication-grade (300 DPI) evaluation figures for SENG 423 Project #20 (O33).
"""

import json
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.size": 11,
    "axes.titlesize": 12.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 11,
    "axes.grid": True,
    "grid.alpha": 0.3,
    "grid.linestyle": "--",
    "legend.fontsize": 9.5,
    "figure.dpi": 300,
})

STYLE = {
    "CoAP_NON":  {"label": "CoAP NON (UDP)",   "color": "#009E73", "marker": "o", "ls": "--"},
    "CoAP_CON":  {"label": "CoAP CON (UDP)",   "color": "#0072B2", "marker": "s", "ls": "-"},
    "MQTT_QoS0": {"label": "MQTT QoS 0 (TCP)", "color": "#E69F00", "marker": "^", "ls": "-."},
    "MQTT_QoS1": {"label": "MQTT QoS 1 (TCP)", "color": "#D55E00", "marker": "D", "ls": "-"},
    "MQTT_QoS2": {"label": "MQTT QoS 2 (TCP)", "color": "#CC79A7", "marker": "v", "ls": ":"},
}
ORDER = ["CoAP_NON", "CoAP_CON", "MQTT_QoS0", "MQTT_QoS1", "MQTT_QoS2"]


def main() -> None:
    base = Path(__file__).resolve().parent
    df = pd.read_csv(base / "results" / "mqtt_vs_coap_benchmark_summary.csv")
    with open(base / "results" / "adverse_latency_distributions.json", encoding="utf-8") as f:
        dist = json.load(f)

    fig_dir = base / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)

    # 1. Figure 1: Packet Loss vs p95 Tail Latency
    e1 = df[df["experiment"] == "exp1_loss_sweep"]
    fig, ax = plt.subplots(figsize=(8.2, 5.0))
    for k in ORDER:
        sub = e1[e1["protocol_key"] == k].sort_values("loss_rate_pct")
        st = STYLE[k]
        ax.plot(sub["loss_rate_pct"], sub["p95_latency_ms"], label=st["label"],
                color=st["color"], marker=st["marker"], linestyle=st["ls"], linewidth=2.2, markersize=6.5)
    ax.set_title("Effect of Packet Loss on Tail Latency (p95) — 128 B Payload, 40 ms RTT")
    ax.set_xlabel("Network Packet Loss Rate (%)")
    ax.set_ylabel("95th Percentile (p95) End-to-End Latency (ms)")
    ax.legend(frameon=True, facecolor="white", framealpha=0.9)
    fig.tight_layout()
    fig.savefig(fig_dir / "fig1_loss_vs_p95_latency.png")
    plt.close(fig)

    # 2. Figure 2: Dual Panel — PDR (%) and Total Wire Bytes per Delivered Message vs Packet Loss
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.8))
    for k in ORDER:
        sub = e1[e1["protocol_key"] == k].sort_values("loss_rate_pct")
        st = STYLE[k]
        ax1.plot(sub["loss_rate_pct"], sub["pdr_pct"], label=st["label"],
                 color=st["color"], marker=st["marker"], linestyle=st["ls"], linewidth=2.1)
        ax2.plot(sub["loss_rate_pct"], sub["wire_bytes_per_delivered"], label=st["label"],
                 color=st["color"], marker=st["marker"], linestyle=st["ls"], linewidth=2.1)
    ax1.set_title("(a) Application Packet Delivery Ratio (PDR)")
    ax1.set_xlabel("Packet Loss Rate (%)")
    ax1.set_ylabel("Packet Delivery Ratio (%)")
    ax1.set_ylim(70, 101.5)
    ax1.legend(loc="lower left", frameon=True)

    ax2.set_title("(b) Total Wire Bytes per Delivered Reading")
    ax2.set_xlabel("Packet Loss Rate (%)")
    ax2.set_ylabel("Wire Bytes / Delivered Message (Bytes)")
    ax2.axhline(128, color="gray", linestyle=":", linewidth=1.2, label="Raw Sensor Payload (128 B)")
    ax2.legend(loc="upper left", frameon=True, fontsize=8.8)
    fig.tight_layout()
    fig.savefig(fig_dir / "fig2_loss_vs_pdr_and_wire_bytes.png")
    plt.close(fig)

    # 3. Figure 3: Payload Size vs Protocol Overhead (%)
    e3 = df[df["experiment"] == "exp3_payload_sweep"]
    fig, ax = plt.subplots(figsize=(8.2, 5.0))
    for k in ORDER:
        sub = e3[e3["protocol_key"] == k].sort_values("payload_bytes")
        st = STYLE[k]
        ax.plot(sub["payload_bytes"], sub["overhead_pct"], label=st["label"],
                color=st["color"], marker=st["marker"], linestyle=st["ls"], linewidth=2.2, markersize=6.5)
    ax.set_xscale("log", base=2)
    ax.set_xticks([32, 64, 128, 256, 512, 1024])
    ax.get_xaxis().set_major_formatter(plt.ScalarFormatter())
    ax.set_title("Protocol Wire Overhead Ratio Across Sensor Payload Sizes (5% Loss)")
    ax.set_xlabel("Sensor Telemetry Payload Size (Bytes, log2 scale)")
    ax.set_ylabel("Total Protocol & Retransmission Overhead (%)")
    ax.legend(frameon=True)
    fig.tight_layout()
    fig.savefig(fig_dir / "fig3_payload_vs_overhead_pct.png")
    plt.close(fig)

    # 4. Figure 4: Base RTT Sweep vs Median & p95 Latency (Grouped Comparison at 100 ms & across RTT)
    e2 = df[df["experiment"] == "exp2_rtt_sweep"]
    fig, ax = plt.subplots(figsize=(8.2, 5.0))
    for k in ORDER:
        sub = e2[e2["protocol_key"] == k].sort_values("base_rtt_ms")
        st = STYLE[k]
        ax.plot(sub["base_rtt_ms"], sub["p50_latency_ms"], label=st["label"],
                color=st["color"], marker=st["marker"], linestyle=st["ls"], linewidth=2.2, markersize=6.5)
    ax.set_title("Effect of Base Propagation RTT on Median Latency (5% Loss, 128 B)")
    ax.set_xlabel("Base Network Round-Trip Time — RTT (ms)")
    ax.set_ylabel("Median (p50) End-to-End Latency (ms)")
    ax.legend(frameon=True)
    fig.tight_layout()
    fig.savefig(fig_dir / "fig4_rtt_sweep_median_latency.png")
    plt.close(fig)

    # 5. Figure 5: ECDF of Latency under Adverse Constrained Link (10% Loss, 80 ms RTT, 125 kbps)
    fig, ax = plt.subplots(figsize=(8.4, 5.0))
    for k in ORDER:
        vals = np.sort(np.array(dist[k]))
        y = np.arange(1, len(vals) + 1) / len(vals)
        st = STYLE[k]
        ax.plot(vals, y, label=st["label"], color=st["color"], linestyle=st["ls"], linewidth=2.2)
    ax.set_xscale("log")
    ax.set_title("Latency ECDF Under Adverse IoT Link (10% Loss, 80 ms RTT, 125 kbps)")
    ax.set_xlabel("End-to-End Latency (ms, log scale)")
    ax.set_ylabel("Empirical Cumulative Probability F(x)")
    ax.axhline(0.95, color="black", linestyle="--", linewidth=1.0, alpha=0.6, label="95th Percentile (p95)")
    ax.legend(loc="lower right", frameon=True)
    fig.tight_layout()
    fig.savefig(fig_dir / "fig5_adverse_ecdf_latency.png")
    plt.close(fig)

    print("Successfully generated all 5 figures in:", fig_dir)


if __name__ == "__main__":
    main()
