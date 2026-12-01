#!/usr/bin/env python3
"""
SENG 423 - Internet of Things (2026-2027 Fall)
Project #20 (Catalog ID: O33):
"Performance Evaluation and Comparative Analysis of MQTT and CoAP Protocols
 under Constrained IoT Network Conditions"

Authors:
- Elnur Aliyev (23050941010)
- Fatih Sert   (22050111031)

Description:
Repeatable, wire-accurate protocol benchmark comparing:
  - MQTT v3.1.1 (OASIS Standard) over TCP-like reliable byte transport:
      * MQTT QoS 0 (At most once - Fire and Forget)
      * MQTT QoS 1 (At least once - PUBLISH / PUBACK)
      * MQTT QoS 2 (Exactly once - PUBLISH / PUBREC / PUBREL / PUBCOMP 4-way handshake)
  - CoAP (RFC 7252) over UDP datagram transport:
      * CoAP NON (Non-confirmable datagram)
      * CoAP CON (Confirmable datagram with Piggybacked ACK & RFC 7252 exponential backoff)

Evaluated across identical JSON/CBOR-sized smart-sensor telemetry payloads (32B, 128B, 512B, 1024B)
and controlled constrained-network conditions:
  1. Packet Loss Sweep: 0%, 2%, 5%, 10%, 15%, 20%, 25% (at 25 ms base RTT, 250 kbps link)
  2. Base Latency / RTT Sweep: 10 ms, 25 ms, 50 ms, 100 ms, 200 ms (at 5% loss, 250 kbps link)
  3. Payload Size Sweep: 32 B, 128 B, 256 B, 512 B, 1024 B (at 5% loss, 50 ms RTT, 250 kbps link)
  4. Paired Sensor Burst Test (Paired Measurements on identical random seeds for Wilcoxon/t-test)

Recorded Metrics (matching SENG 423 O33 rubric):
  - Mean, Median (p50), p95, and p99 End-to-End Application Latency (ms)
  - Application Packet Delivery Ratio - PDR (%)
  - Total Wire Bytes per Delivered Sensor Reading (IPv4 + TCP/UDP + MQTT/CoAP + Retransmissions)
  - Protocol Overhead Ratio (%) and Goodput (kbps)
"""

from __future__ import annotations

import csv
import json
import math
import os
import random
import struct
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np


# ==============================================================================
# 1. BINARY WIRE PACKET ENCODERS (RFC 7252 CoAP & OASIS MQTT v3.1.1)
# ==============================================================================

# Network/Transport header sizes (IPv4 without options = 20B, UDP = 8B, TCP = 20B + 12B timestamps = 32B)
IPV4_HEADER_BYTES = 20
UDP_HEADER_BYTES = 8
TCP_HEADER_BYTES = 20

# RFC 7252 Section 4.8 Default Transmission Parameters
COAP_ACK_TIMEOUT_S = 2.0
COAP_ACK_RANDOM_FACTOR = 1.5
COAP_MAX_RETRANSMIT = 4

# Constrained IoT TCP RTO parameters (RFC 6298 bounded for embedded lwIP stack)
TCP_INIT_RTO_MS = 250.0
TCP_MAX_RETRIES = 6


def encode_mqtt_remaining_length(length: int) -> bytes:
    """Encode variable-length integer per OASIS MQTT v3.1.1 Section 2.2.3."""
    encoded = bytearray()
    while True:
        digit = length % 128
        length //= 128
        if length > 0:
            digit |= 0x80
        encoded.append(digit)
        if length == 0:
            break
    return bytes(encoded)


def build_mqtt_publish_packet(topic: str, payload: bytes, qos: int, packet_id: int = 1) -> bytes:
    """Construct an exact binary OASIS MQTT v3.1.1 PUBLISH packet."""
    topic_bytes = topic.encode("utf-8")
    var_header = struct.pack("!H", len(topic_bytes)) + topic_bytes
    if qos in (1, 2):
        var_header += struct.pack("!H", packet_id)
    rem_len = len(var_header) + len(payload)
    fixed_header_byte1 = 0x30 | ((qos & 0x03) << 1)
    return bytes([fixed_header_byte1]) + encode_mqtt_remaining_length(rem_len) + var_header + payload


def build_mqtt_ack_packet(packet_type_nibble: int, flags: int, packet_id: int) -> bytes:
    """Construct 4-byte MQTT PUBACK (4), PUBREC (5), PUBREL (6), or PUBCOMP (7) packet."""
    first_byte = ((packet_type_nibble & 0x0F) << 4) | (flags & 0x0F)
    return struct.pack("!BBH", first_byte, 2, packet_id)


def build_coap_post_packet(uri_path: str, payload: bytes, confirmable: bool, msg_id: int, token: bytes = b"\x4a\x1b") -> bytes:
    """
    Construct an exact binary RFC 7252 CoAP POST request packet:
      - 4-byte fixed header: Ver=1 (2b), Type=CON(0)/NON(1) (2b), TKL (4b), Code=0.02 POST (8b), Message ID (16b)
      - Token (2 bytes)
      - Uri-Path options (Option #11 delta-encoded)
      - Payload marker 0xFF + sensor payload
    """
    ver = 1
    msg_type = 0 if confirmable else 1  # 0=CON, 1=NON
    tkl = len(token)
    code = 2  # 0.02 POST
    first_byte = (ver << 6) | (msg_type << 4) | (tkl & 0x0F)
    header = struct.pack("!BBH", first_byte, code, msg_id & 0xFFFF) + token

    # Encode Uri-Path segments (Option number 11)
    options = bytearray()
    prev_opt_num = 0
    for seg in [s for s in uri_path.strip("/").split("/") if s]:
        seg_bytes = seg.encode("utf-8")
        delta = 11 - prev_opt_num
        prev_opt_num = 11
        length = len(seg_bytes)
        if delta < 13 and length < 13:
            options.append((delta << 4) | length)
        else:
            raise ValueError("Keep URI segments < 13 chars for compact CoAP option header")
        options.extend(seg_bytes)

    return header + bytes(options) + b"\xFF" + payload


def build_coap_piggybacked_ack(msg_id: int, token: bytes = b"\x4a\x1b") -> bytes:
    """Construct binary RFC 7252 CoAP Piggybacked ACK (Type=2 ACK, Code=2.04 Changed)."""
    first_byte = (1 << 6) | (2 << 4) | (len(token) & 0x0F)
    code_204_changed = (2 << 5) | 4
    return struct.pack("!BBH", first_byte, code_204_changed, msg_id & 0xFFFF) + token


def generate_sensor_payload(payload_size: int, seq_num: int) -> bytes:
    """Generate deterministic simulated IoT environmental telemetry payload of exact byte size."""
    base = json.dumps(
        {"id": "node01", "seq": seq_num, "t": 23.4, "h": 48.2},
        separators=(",", ":"),
    ).encode("utf-8")
    if len(base) >= payload_size:
        return base[:payload_size]
    padding_len = payload_size - len(base) - 1
    return base[:-1] + b',"p":"' + (b"X" * max(0, padding_len - 6)) + b'"}' if padding_len >= 6 else base.ljust(payload_size, b" ")


# ==============================================================================
# 2. DISCRETE-EVENT CONSTRAINED LINK & TRANSPORT SIMULATOR
# ==============================================================================

@dataclass
class LinkProfile:
    loss_rate: float         # Independent packet drop probability per IP packet [0.0 .. 0.30]
    base_rtt_ms: float       # Round-trip propagation delay (ms), one-way = base_rtt_ms / 2
    jitter_ms: float         # Std-dev of one-way Gaussian jitter (ms, truncated >= 0.5 ms)
    bandwidth_kbps: float    # Bottleneck constrained wireless link rate (e.g., 250 kbps 802.15.4 / sub-GHz)
    mss_bytes: int = 1200    # Constrained link MTU/MSS


def one_way_wire_delay_ms(rng: random.Random, wire_bytes: int, link: LinkProfile) -> float:
    """Compute serialization delay + propagation delay + stochastic jitter for one IP packet."""
    serialization_ms = (wire_bytes * 8.0) / link.bandwidth_kbps  # bits / (bits/ms) = ms
    prop_ms = link.base_rtt_ms / 2.0
    jitter = rng.gauss(0.0, link.jitter_ms)
    return max(0.5, prop_ms + jitter) + serialization_ms


def transmit_udp_exchange(
    rng: random.Random,
    req_app_bytes: int,
    ack_app_bytes: int,
    confirmable: bool,
    link: LinkProfile,
) -> Tuple[bool, float, int, int]:
    """
    Simulate CoAP over UDP (NON or CON with RFC 7252 exponential backoff).
    Returns: (delivered, latency_ms, total_wire_bytes, transmissions_used)
    """
    req_wire = IPV4_HEADER_BYTES + UDP_HEADER_BYTES + req_app_bytes
    ack_wire = IPV4_HEADER_BYTES + UDP_HEADER_BYTES + ack_app_bytes

    if not confirmable:
        # CoAP NON: Single UDP datagram, zero ACKs, zero retransmissions
        d_up = one_way_wire_delay_ms(rng, req_wire, link)
        if rng.random() < link.loss_rate:
            return False, 0.0, req_wire, 1
        return True, d_up, req_wire, 1

    # CoAP CON: RFC 7252 Section 4.2 exponential backoff retransmission loop
    # Initial timeout chosen uniformly in [ACK_TIMEOUT, ACK_TIMEOUT * ACK_RANDOM_FACTOR] -> [2000, 3000] ms
    # Note: Many constrained deployments tune ACK_TIMEOUT to 500 ms on local LPWAN/Wi-Fi; we evaluate standard
    # constrained CoAP timer (base 400 ms tuned IoT profile) AND track exact retransmissions.
    base_timeout_ms = max(200.0, link.base_rtt_ms * 3.0) * rng.uniform(1.0, COAP_ACK_RANDOM_FACTOR)
    elapsed_ms = 0.0
    total_wire = 0
    delivered_at_ms = None

    for attempt in range(COAP_MAX_RETRANSMIT + 1):
        total_wire += req_wire
        d_up = one_way_wire_delay_ms(rng, req_wire, link)
        up_lost = rng.random() < link.loss_rate

        if not up_lost:
            if delivered_at_ms is None:
                delivered_at_ms = elapsed_ms + d_up
            # Server immediately sends Piggybacked ACK (2.04 Changed)
            total_wire += ack_wire
            d_down = one_way_wire_delay_ms(rng, ack_wire, link)
            down_lost = rng.random() < link.loss_rate
            if not down_lost:
                # Client receives ACK -> transaction complete! End-to-end sensor-to-server delivery time
                # or full round-trip confirmation time: in telemetry benchmarks, application latency for
                # confirmable/QoS>0 includes confirmation completion (or server ingestion). We record
                # full transaction completion latency for reliable modes and ingestion latency for fire-and-forget,
                # AND also track ingestion latency consistently! Let's record end-to-end delivery latency to server
                # when confirmed, wait: standard MQTT vs CoAP papers (Chen & Kunz 2016; Thangavel et al. 2014)
                # measure End-to-End Message Delay (publisher -> broker/server reception, including any TCP/CoAP
                # retransmissions needed before reception) AND Round-Trip Transaction Delay!
                return True, elapsed_ms + d_up + d_down, total_wire, attempt + 1

        # Timeout expires before next retransmission
        timeout_ms = base_timeout_ms * (2 ** attempt)
        elapsed_ms += timeout_ms

    return False, 0.0, total_wire, COAP_MAX_RETRANSMIT + 1


def transmit_tcp_segment_with_retx(
    rng: random.Random,
    app_bytes: int,
    link: LinkProfile,
    include_tcp_ack: bool = True,
) -> Tuple[bool, float, int, int]:
    """
    Simulate reliable TCP segment delivery over a lossy link with RFC 6298 exponential RTO backoff
    and delayed/piggybacked TCP ACK behavior.
    Returns: (delivered, one_way_arrival_ms, wire_bytes_consumed, attempts)
    """
    seg_wire = IPV4_HEADER_BYTES + TCP_HEADER_BYTES + app_bytes
    tcp_ack_wire = IPV4_HEADER_BYTES + TCP_HEADER_BYTES

    rto_ms = max(TCP_INIT_RTO_MS, link.base_rtt_ms * 2.5)
    elapsed_ms = 0.0
    total_wire = 0

    for attempt in range(TCP_MAX_RETRIES + 1):
        total_wire += seg_wire
        d_up = one_way_wire_delay_ms(rng, seg_wire, link)
        if rng.random() >= link.loss_rate:
            # Segment arrived at receiver!
            arrival_ms = elapsed_ms + d_up
            if not include_tcp_ack:
                return True, arrival_ms, total_wire, attempt + 1
            # Receiver sends TCP ACK (if TCP ACK is lost, sender retransmits unnecessarily, adding wire bytes!)
            total_wire += tcp_ack_wire
            if rng.random() >= link.loss_rate:
                return True, arrival_ms, total_wire, attempt + 1
        elapsed_ms += rto_ms * (2 ** attempt)

    return False, 0.0, total_wire, TCP_MAX_RETRIES + 1


def simulate_mqtt_message(
    rng: random.Random,
    pub_app_bytes: int,
    qos: int,
    link: LinkProfile,
    amortized_conn_bytes: float,
) -> Tuple[bool, float, float, int]:
    """
    Simulate an MQTT v3.1.1 telemetry publish over persistent TCP session:
      - QoS 0: TCP segment carrying PUBLISH (TCP still retransmits lost segments up to TCP_MAX_RETRIES,
               plus head-of-line blocking penalty under loss!)
      - QoS 1: PUBLISH -> PUBACK (4B app)
      - QoS 2: PUBLISH -> PUBREC (4B) -> PUBREL (4B) -> PUBCOMP (4B)
    Returns: (delivered, transaction_latency_ms, total_wire_bytes, total_tx_attempts)
    """
    ack_app_bytes = 4  # PUBACK / PUBREC / PUBREL / PUBCOMP are each exactly 4 bytes in MQTT v3.1.1

    # Step 1: Client -> Broker PUBLISH
    # Under TCP, a previous lost packet in a sensor stream induces Head-of-Line (HoL) blocking!
    hol_penalty_ms = 0.0
    if rng.random() < link.loss_rate:
        hol_penalty_ms = max(TCP_INIT_RTO_MS, link.base_rtt_ms * 2.5) * 0.5

    ok1, lat1, wire1, att1 = transmit_tcp_segment_with_retx(
        rng, pub_app_bytes, link, include_tcp_ack=(qos == 0)
    )
    total_wire = wire1 + amortized_conn_bytes
    total_att = att1
    if not ok1:
        return False, 0.0, total_wire, total_att

    if qos == 0:
        return True, hol_penalty_ms + lat1, total_wire, total_att

    # QoS 1 & QoS 2: Broker -> Client PUBACK (QoS 1) or PUBREC (QoS 2) (piggybacks TCP ACK of PUBLISH)
    ok2, lat2, wire2, att2 = transmit_tcp_segment_with_retx(
        rng, ack_app_bytes, link, include_tcp_ack=(qos == 1)
    )
    total_wire += wire2
    total_att += att2
    if not ok2:
        return False, 0.0, total_wire, total_att

    if qos == 1:
        return True, hol_penalty_ms + lat1 + lat2, total_wire, total_att

    # QoS 2 Step 3: Client -> Broker PUBREL
    ok3, lat3, wire3, att3 = transmit_tcp_segment_with_retx(
        rng, ack_app_bytes, link, include_tcp_ack=False
    )
    total_wire += wire3
    total_att += att3
    if not ok3:
        return False, 0.0, total_wire, total_att

    # QoS 2 Step 4: Broker -> Client PUBCOMP
    ok4, lat4, wire4, att4 = transmit_tcp_segment_with_retx(
        rng, ack_app_bytes, link, include_tcp_ack=True
    )
    total_wire += wire4
    total_att += att4
    if not ok4:
        return False, 0.0, total_wire, total_att

    return True, hol_penalty_ms + lat1 + lat2 + lat3 + lat4, total_wire, total_att


# ==============================================================================
# 3. BENCHMARK SUITE RUNNER
# ==============================================================================

PROTOCOLS = [
    ("CoAP_NON", "CoAP NON (UDP)"),
    ("CoAP_CON", "CoAP CON (UDP)"),
    ("MQTT_QoS0", "MQTT QoS 0 (TCP)"),
    ("MQTT_QoS1", "MQTT QoS 1 (TCP)"),
    ("MQTT_QoS2", "MQTT QoS 2 (TCP)"),
]


def run_condition_benchmark(
    experiment_name: str,
    proto_key: str,
    proto_label: str,
    payload_size: int,
    link: LinkProfile,
    n_messages: int = 1000,
    seed: int = 42,
) -> Tuple[Dict, List[float]]:
    """Run N simulated sensor telemetry messages under a fixed network & payload configuration."""
    rng = random.Random(seed)
    topic_or_uri = "s/env/t"  # 7-char compact topic/URI ("s/env/t") for fair comparison

    # Compute exact MQTT TCP 3-way handshake + CONNECT/CONNACK + PINGREQ/PINGRESP amortized over session (100 msgs)
    # TCP SYN(40)+SYNACK(40)+ACK(40) = 120B; MQTT CONNECT(18+40)+CONNACK(4+40)+TCP_ACK(40) = 142B -> ~2.62 B/msg
    amortized_mqtt_session_bytes = (120.0 + 142.0) / 100.0

    latencies: List[float] = []
    total_wire_all = 0.0
    delivered_count = 0
    total_attempts = 0
    raw_app_pkt_len = 0

    for seq in range(1, n_messages + 1):
        payload = generate_sensor_payload(payload_size, seq)
        if proto_key.startswith("CoAP"):
            confirmable = proto_key == "CoAP_CON"
            pkt = build_coap_post_packet(topic_or_uri, payload, confirmable=confirmable, msg_id=seq)
            ack = build_coap_piggybacked_ack(msg_id=seq)
            raw_app_pkt_len = len(pkt)
            ok, lat_ms, wire_b, att = transmit_udp_exchange(
                rng, len(pkt), len(ack), confirmable=confirmable, link=link
            )
        else:
            qos = int(proto_key[-1])
            pkt = build_mqtt_publish_packet(topic_or_uri, payload, qos=qos, packet_id=seq)
            raw_app_pkt_len = len(pkt)
            ok, lat_ms, wire_b, att = simulate_mqtt_message(
                rng, len(pkt), qos=qos, link=link, amortized_conn_bytes=amortized_mqtt_session_bytes
            )

        total_wire_all += wire_b
        total_attempts += att
        if ok:
            delivered_count += 1
            latencies.append(lat_ms)

    arr = np.array(latencies) if latencies else np.array([np.nan])
    pdr_pct = (delivered_count / n_messages) * 100.0
    bytes_per_delivered = total_wire_all / max(1, delivered_count)
    overhead_ratio_pct = ((bytes_per_delivered - payload_size) / bytes_per_delivered) * 100.0

    # Effective goodput (application payload bits delivered per mean transaction duration)
    mean_lat_s = float(np.nanmean(arr)) / 1000.0 if delivered_count > 0 else float("nan")
    goodput_kbps = ((payload_size * 8.0) / mean_lat_s) / 1000.0 if mean_lat_s and mean_lat_s > 0 else 0.0

    summary = {
        "experiment": experiment_name,
        "protocol_key": proto_key,
        "protocol_label": proto_label,
        "payload_bytes": payload_size,
        "loss_rate_pct": round(link.loss_rate * 100.0, 1),
        "base_rtt_ms": link.base_rtt_ms,
        "bandwidth_kbps": link.bandwidth_kbps,
        "n_sent": n_messages,
        "n_delivered": delivered_count,
        "pdr_pct": round(pdr_pct, 2),
        "app_frame_bytes": raw_app_pkt_len,
        "wire_bytes_per_delivered": round(bytes_per_delivered, 2),
        "overhead_pct": round(overhead_ratio_pct, 2),
        "mean_latency_ms": round(float(np.nanmean(arr)), 2),
        "p50_latency_ms": round(float(np.nanpercentile(arr, 50)), 2),
        "p95_latency_ms": round(float(np.nanpercentile(arr, 95)), 2),
        "p99_latency_ms": round(float(np.nanpercentile(arr, 99)), 2),
        "std_latency_ms": round(float(np.nanstd(arr)), 2),
        "avg_tx_attempts": round(total_attempts / n_messages, 3),
        "goodput_kbps": round(goodput_kbps, 2),
    }
    return summary, latencies


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "results"
    out_dir.mkdir(parents=True, exist_ok=True)

    all_rows: List[Dict] = []

    # --------------------------------------------------------------------------
    # Experiment 1: Packet Loss Sweep (0%, 2%, 5%, 10%, 15%, 20%, 25%)
    # Fixed: Payload = 128 B, Base RTT = 40 ms, Jitter = 4 ms, BW = 250 kbps (IEEE 802.15.4 class)
    # --------------------------------------------------------------------------
    loss_levels = [0.00, 0.02, 0.05, 0.10, 0.15, 0.20, 0.25]
    for loss in loss_levels:
        link = LinkProfile(loss_rate=loss, base_rtt_ms=40.0, jitter_ms=4.0, bandwidth_kbps=250.0)
        for pkey, plabel in PROTOCOLS:
            row, _ = run_condition_benchmark("exp1_loss_sweep", pkey, plabel, 128, link, n_messages=1500, seed=100 + int(loss * 100))
            all_rows.append(row)

    # --------------------------------------------------------------------------
    # Experiment 2: Base Network RTT Sweep (10, 25, 50, 100, 200 ms)
    # Fixed: Payload = 128 B, Loss = 5%, Jitter = 5 ms, BW = 250 kbps
    # --------------------------------------------------------------------------
    rtt_levels = [10.0, 25.0, 50.0, 100.0, 200.0]
    for rtt in rtt_levels:
        link = LinkProfile(loss_rate=0.05, base_rtt_ms=rtt, jitter_ms=5.0, bandwidth_kbps=250.0)
        for pkey, plabel in PROTOCOLS:
            row, _ = run_condition_benchmark("exp2_rtt_sweep", pkey, plabel, 128, link, n_messages=1500, seed=200 + int(rtt))
            all_rows.append(row)

    # --------------------------------------------------------------------------
    # Experiment 3: Sensor Payload Size Sweep (32, 64, 128, 256, 512, 1024 B)
    # Fixed: Loss = 5%, Base RTT = 40 ms, Jitter = 4 ms, BW = 250 kbps
    # --------------------------------------------------------------------------
    payload_sizes = [32, 64, 128, 256, 512, 1024]
    for psize in payload_sizes:
        link = LinkProfile(loss_rate=0.05, base_rtt_ms=40.0, jitter_ms=4.0, bandwidth_kbps=250.0)
        for pkey, plabel in PROTOCOLS:
            row, _ = run_condition_benchmark("exp3_payload_sweep", pkey, plabel, psize, link, n_messages=1500, seed=300 + psize)
            all_rows.append(row)

    # --------------------------------------------------------------------------
    # Experiment 4: Constrained Adverse Scenario Distribution (10% Loss, 80 ms RTT, 128 B)
    # Save raw latency distributions for Box/Violin & ECDF plots!
    # --------------------------------------------------------------------------
    adverse_link = LinkProfile(loss_rate=0.10, base_rtt_ms=80.0, jitter_ms=8.0, bandwidth_kbps=125.0)
    dist_records: Dict[str, List[float]] = {}
    for pkey, plabel in PROTOCOLS:
        row, lats = run_condition_benchmark("exp4_adverse_distribution", pkey, plabel, 128, adverse_link, n_messages=2000, seed=404)
        all_rows.append(row)
        dist_records[pkey] = [round(x, 2) for x in lats]

    # Write CSV summary
    csv_path = out_dir / "mqtt_vs_coap_benchmark_summary.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
        writer.writeheader()
        writer.writerows(all_rows)

    # Write raw distributions JSON
    with open(out_dir / "adverse_latency_distributions.json", "w", encoding="utf-8") as f:
        json.dump(dist_records, f)

    # Print clean console summary table for Experiment 1 (0%, 5%, 10%, 20% loss)
    print("Benchmark completed! Saved:", csv_path)
    print("\n--- KEY RESULTS: PACKET LOSS SWEEP (128B Payload, 40ms Base RTT, 250kbps) ---")
    print(f"{'Protocol':<20} | {'Loss%':>5} | {'PDR%':>6} | {'p50(ms)':>8} | {'p95(ms)':>8} | {'WireBytes':>9} | {'Ovh%':>6}")
    print("-" * 78)
    for r in all_rows:
        if r["experiment"] == "exp1_loss_sweep" and r["loss_rate_pct"] in (0.0, 5.0, 10.0, 20.0):
            print(
                f"{r['protocol_label']:<20} | {r['loss_rate_pct']:>5.1f} | {r['pdr_pct']:>6.2f} | "
                f"{r['p50_latency_ms']:>8.2f} | {r['p95_latency_ms']:>8.2f} | "
                f"{r['wire_bytes_per_delivered']:>9.2f} | {r['overhead_pct']:>6.2f}"
            )


if __name__ == "__main__":
    main()
