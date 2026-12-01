# Performance Evaluation and Comparative Analysis of MQTT and CoAP Protocols under Constrained IoT Network Conditions

**Course:** SENG 423 – Internet of Things (Fall 2026–2027, AYBÜ)  
**Instructor:** Dr. Mehmet Ulvi Şimşek  
**Project Group #20 (Catalog ID: O33 – Research Track)**  
**Presentation Date:** December 31, 2026  

| Team Member | Student ID | Role / Focus |
| :--- | :---: | :--- |
| **Elnur Aliyev** | `23050941010` | Protocol Framing Engine, Constrained Link Benchmark, Live Socket Testbed |
| **Fatih Sert** | `22050111031` | Literature Synthesis, Visualization Verification, Decision Matrix & Presentation |

---

## Overview

This repository provides a reproducible, wire-accurate benchmark comparing **OASIS MQTT v3.1.1** (`QoS 0`, `QoS 1`, `QoS 2` over TCP) and **IETF CoAP RFC 7252** (`NON`, `CON` over UDP) across identical simulated sensor payloads (`32 B` – `1024 B`), packet loss rates (`0%` – `25%`), and base round-trip times (`10 ms` – `200 ms`).

### Key Findings Summary (`128 B` Payload, `40 ms` Base RTT, `250 kbps`)

| Protocol Mode | `0%` Loss Wire Bytes | `0%` Loss `p95` (ms) | `20%` Loss PDR (%) | `20%` Loss `p95` (ms) | `20%` Loss Overhead (%) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **CoAP NON (UDP)** | **171.00 B** | 32.17 | 80.33% | **32.43** | **39.87%** |
| **CoAP CON (UDP)** | **205.00 B** | 55.70 | 99.20% | **930.90** | **58.76%** |
| **MQTT QoS 0 (TCP)** | 222.62 B | 32.30 | 99.87% | 1773.18 | 62.43% |
| **MQTT QoS 1 (TCP)** | 268.62 B | 56.77 | **100.00%** | 1791.34 | 63.14% |
| **MQTT QoS 2 (TCP)** | 356.62 B | 103.02 | 99.73% | 1962.51 | 71.99% |

---

## Evaluation Plots

### 1. Packet Loss vs. 95th-Percentile (`p95`) Tail Latency
![Packet Loss vs p95 Latency](figures/fig1_loss_vs_p95_latency.png)

### 2. Application Packet Delivery Ratio (PDR) & Wire Bytes per Reading
![PDR and Wire Bytes](figures/fig2_loss_vs_pdr_and_wire_bytes.png)

### 3. Protocol Wire Overhead Across Sensor Payload Sizes
![Payload vs Overhead](figures/fig3_payload_vs_overhead_pct.png)

### 4. Latency ECDF Under Adverse Constrained Link (`10%` Loss, `80 ms` RTT, `125 kbps`)
![Adverse Link ECDF](figures/fig5_adverse_ecdf_latency.png)

---

## Repository Structure

* `run_benchmark.py` — 4-experiment constrained link & binary framing simulator (`>145,000` sensor messages)
* `live_socket_demo.py` — Live localhost OS `TCP` (Mini-MQTT Broker) & `UDP` (Mini-CoAP Server) socket demo for classroom defense
* `plot_results.py` — Generates all 5 publication-grade (`300 DPI`) figures in `figures/`
* `Academic_Report_O33_MQTT_vs_CoAP.md` — Full academic report with 12 peer-reviewed references
* `results/` — Raw CSV benchmark summary and JSON latency distributions

---

## Quick Start

```bash
pip install -r requirements.txt

# 1. Run full constrained network benchmark suite
python3 run_benchmark.py

# 2. Run live localhost TCP/UDP socket exchange demo
python3 live_socket_demo.py

# 3. Regenerate all evaluation plots
python3 plot_results.py
```
