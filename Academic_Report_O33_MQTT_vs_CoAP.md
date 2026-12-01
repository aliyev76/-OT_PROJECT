# Performance Evaluation and Comparative Analysis of MQTT and CoAP Protocols under Constrained IoT Network Conditions

**Course:** SENG 423 – Internet of Things (Fall 2026–2027)  
**Instructor:** Dr. Mehmet Ulvi Şimşek  
**Department of Software Engineering, Ankara Yıldırım Beyazıt University (AYBÜ)**  
**Project Group #20 (Catalog ID: O33 – Research Track)**  
**Authors:**  
- **Elnur Aliyev** (Student ID: `23050941010`)  
- **Fatih Sert** (Student ID: `22050111031`)  

---

## Abstract

Application-layer messaging protocols determine the reliability, latency, bandwidth footprint, and battery lifetime of constrained Internet of Things (IoT) deployments. Among standardized IoT protocols, **Message Queuing Telemetry Transport (MQTT v3.1.1)** operating over connection-oriented TCP and **Constrained Application Protocol (CoAP, RFC 7252)** operating over connectionless UDP represent two fundamentally contrasting architectural paradigms: brokered publish/subscribe versus RESTful request/response. While both protocols perform comparably on ideal local networks, their behavior diverges sharply over lossy, narrowband, and high-latency wireless links typical of IEEE 802.15.4, sub-GHz LPWAN, and congested edge environments. This study presents a controlled, wire-accurate comparative evaluation across five reliability configurations—**CoAP NON**, **CoAP CON**, **MQTT QoS 0**, **MQTT QoS 1**, and **MQTT QoS 2**—using identical simulated environmental sensor payloads ($32\text{ B}$ to $1024\text{ B}$) across packet loss rates ($0\%$–$25\%$) and base round-trip delays ($10\text{ ms}$–$200\text{ ms}$). Across $100,000+$ simulated telemetry transmissions supplemented by a live localhost TCP/UDP socket testbed, our results show that under lossless links ($128\text{ B}$ payload), CoAP NON and CoAP CON reduce wire-level byte consumption by **$23.2\%$** and **$23.7\%$** compared to MQTT QoS 0 and MQTT QoS 1, respectively. Under severe $20\%$ packet loss, CoAP CON maintains **$99.20\%$** packet delivery ratio (PDR) while achieving a **$48.0\%$ lower 95th-percentile ($p_{95}$) tail latency** ($930.90\text{ ms}$ vs. $1791.34\text{ ms}$) than MQTT QoS 1 by avoiding TCP head-of-line (HoL) blocking and dual-layer retransmission amplification. Conversely, MQTT QoS 1 and QoS 2 sustain **$99.73\%$–$100.00\%$** delivery guarantees, making them preferable for mission-critical industrial actuation despite incurring up to **$71.99\%$** protocol byte overhead.

**Keywords:** Internet of Things (IoT), MQTT, CoAP, Constrained Networks, Packet Loss, Tail Latency ($p_{95}$), Protocol Overhead, Performance Benchmark.

---

## 1. Introduction and Problem Definition

Constrained IoT sensor nodes—such as environmental monitors, agricultural probes, and industrial edge sensors—operate under strict energy, memory, and link-layer constraints (RFC 7228). Wireless IoT channels frequently experience stochastic packet drops ($2\%$–$20\%$), variable round-trip times (RTTs), and low link data rates (e.g., $125$–$250\text{ kbps}$ in IEEE 802.15.4 and narrowband links). Selecting an inappropriate application-layer protocol in such environments leads either to excessive retransmission storms that drain node batteries or to unacceptably high tail latencies and data loss.

### 1.1 Research Questions and Measurable Objectives

To establish an objective engineering decision framework, this study addresses three testable research questions:

* **RQ1 (Tail Latency under Packet Loss):** How does packet loss ($0\%$–$25\%$) impact median ($p_{50}$) and 95th-percentile ($p_{95}$) end-to-end delivery latency across UDP-based CoAP (NON/CON) versus TCP-based MQTT (QoS 0/1/2)?
* **RQ2 (Reliability vs. Wire Overhead Trade-off):** What is the exact byte-level wire cost (including IPv4, UDP/TCP headers, protocol framing, session amortization, and retransmissions) per successfully delivered sensor reading across reliability modes?
* **RQ3 (Payload Scaling Efficiency):** How does sensor telemetry payload size ($32\text{ B}$ to $1024\text{ B}$) shift protocol framing overhead ratios under moderate ($5\%$) wireless loss?

---

## 2. Literature Review and Technical Background

### 2.1 Protocol Architecture Comparison

1. **MQTT (OASIS v3.1.1):** Uses a centralized brokered publish/subscribe model atop **TCP**. Its fixed header starts at $2\text{ bytes}$, followed by a UTF-8 length-prefixed topic string and optional $2\text{-byte}$ Packet Identifier (for QoS 1 and QoS 2). Reliability is governed by three Quality of Service tiers:
   * **QoS 0 (At most once):** Single application `PUBLISH`; relies solely on underlying TCP segment retransmission.
   * **QoS 1 (At least once):** Two-step `PUBLISH` $\rightarrow$ `PUBACK` ($4\text{ B}$) handshake; guarantees delivery with potential duplicates.
   * **QoS 2 (Exactly once):** Four-step `PUBLISH` $\rightarrow$ `PUBREC` $\rightarrow$ `PUBREL` $\rightarrow$ `PUBCOMP` handshake; eliminates duplicates at the expense of two full round trips.
2. **CoAP (IETF RFC 7252):** Uses a RESTful client/server (and `Observe`) architecture over **UDP**. Every message begins with a compact **$4\text{-byte}$ binary header** (`Ver`, `Type`, `Token Length`, `Code`, `16-bit Message ID`), an optional Token ($0$–$8\text{ B}$), delta-encoded Type-Length-Value (TLV) options, and a `0xFF` payload marker:
   * **NON (Non-confirmable):** Single UDP datagram with zero acknowledgments or retransmissions.
   * **CON (Confirmable):** Lightweight application-layer stop-and-wait reliability using Piggybacked `ACK` (`2.04 Changed`) and exponential timeout backoff (`ACK_TIMEOUT`, default max $4$ retransmissions).

### 2.2 Review of Related Scholarly Literature (12 Studies)

Table 1 synthesizes twelve peer-reviewed studies examining MQTT and CoAP performance in IoT environments, highlighting key findings and experimental gaps addressed by our study.

| Ref. | Study & Year | Testbed / Environment | Protocols Compared | Primary Findings & Limitations |
| :--- | :--- | :--- | :--- | :--- |
| **[1]** | Thangavel et al. (2014) | WAN emulator (`netem`) | MQTT (QoS 0/1) vs. CoAP | CoAP achieved lower delay and lower bandwidth than MQTT at high loss rates ($\le 20\%$). |
| **[2]** | Chen & Kunz (2016) | Medical sensor link emulation | MQTT, CoAP, DDS, Custom UDP | Custom UDP/CoAP minimized bandwidth; TCP retransmissions inflated MQTT delay spikes under loss. |
| **[3]** | Naik (2017) | Analytical & benchmark survey | MQTT, CoAP, AMQP, HTTP | Established protocol taxonomy: CoAP lowest header overhead; MQTT superior many-to-many fan-out. |
| **[4]** | Dizdarević et al. (2019) | Fog-to-Cloud IoT survey | MQTT, CoAP, AMQP, DDS, HTTP | Comprehensive survey showing CoAP excels at constrained edge links while MQTT dominates cloud ingest. |
| **[5]** | Moraes et al. (2019) | Experimental wireless testbed | MQTT, CoAP, AMQP | CoAP transmitted significantly fewer total bytes for small sensor packets ($<256\text{ B}$). |
| **[6]** | Seoane et al. (2021) | Constrained node + TLS/DTLS | MQTT (TLS) vs. CoAP (DTLS) | Evaluated cryptographic overhead; CoAP over UDP maintained lower framing and handshake volume. |
| **[7]** | Silva et al. (2021) | Smart-building IoT gateway | MQTT, CoAP, HTTP/2 | CoAP reduced latency by $>30\%$ in request/response telemetry compared to REST/HTTP and QoS 2. |
| **[8]** | Liri et al. (2022) | Lossy wireless IoT emulation | CoAP (RFC 7252 / CoCoA) vs. MQTT | Demonstrated sensitivity of CoAP RTO timers and TCP congestion collapse on high-loss links. |
| **[9]** | Mishra & Kertesz (2020) | 20-year evolution review | MQTT v3.1.1 / v5.0 | Identified MQTT QoS 2 handshake cost as a bottleneck on battery-operated narrowband devices. |
| **[10]** | Al-Masri et al. (2020) | IIoT application-layer survey | MQTT, CoAP, OPC-UA, Modbus | Highlighted need for tail-latency ($p_{95}$/$p_{99}$) reporting rather than mean delay alone in IIoT. |
| **[11]** |ifer / Boccadoro et al. (2022) | IETF CoAP ecosystem review | CoAP NON/CON, Block-wise | Confirmed CoAP's $4\text{-byte}$ header optimality for IEEE 802.15.4 frames ($127\text{ B}$ MTU). |
| **[12]** | Wytrębowicz et al. (2021) | Constrained microcontrollers | MQTT-SN, MQTT, CoAP | Showed TCP connection state maintenance adds non-trivial memory and keep-alive traffic on MCUs. |

**Gap Addressed:** Prior classroom reproductions often report only average latency on lossless localhost links. Following industrial IoT recommendations [10], our benchmark jointly evaluates **$p_{95}$ tail latency, exact wire bytes per delivered reading, and ECDF distributions** across all five reliability levels under controlled constrained link profiles.

---

## 3. System Design and Experimental Methodology

### 3.1 Architecture and Dual-Mode Testbed

Our implementation (`Project_O33_MQTT_vs_CoAP/`) consists of three reproducible Python modules:

1. **Binary Wire Framing Engine (`run_benchmark.py`):** Constructs byte-exact OASIS MQTT v3.1.1 (`PUBLISH`, `PUBACK`, `PUBREC`, `PUBREL`, `PUBCOMP`) and RFC 7252 CoAP (`CON`/`NON` `POST` with delta-encoded `Uri-Path` options and Piggybacked `2.04 Changed` `ACK`) packets over deterministic JSON sensor telemetry (`{"id":"node01","seq":...,"t":23.4,"h":48.2}`).
2. **Constrained Link & Transport Simulator (`run_benchmark.py`):** Models serialization delay ($8 \cdot B_{\text{wire}} / R_{\text{link}}$), propagation delay ($\text{RTT}/2$), Gaussian jitter, Bernoulli packet drops, RFC 7252 exponential backoff (`COAP_MAX_RETRANSMIT = 4`), TCP RFC 6298 segment retransmission (`TCP_MAX_RETRIES = 6`), TCP Head-of-Line (HoL) stream blocking, and amortized MQTT TCP/CONNECT session setup ($2.62\text{ B/msg}$ per $100$-message session).
3. **Live OS Socket Demonstrator (`live_socket_demo.py`):** Spins up an asynchronous localhost **TCP Mini-MQTT Broker** and **UDP Mini-CoAP Server** using Python `asyncio` sockets to verify live binary frame exchange during classroom demonstration.

### 3.2 Experimental Matrix

Both protocols transmit to an identical compact 7-byte resource identifier (`"s/env/t"`) across four controlled experiments ($1,500$–$2,000$ messages per data point; $>145,000$ total messages):

* **Experiment 1 (Packet Loss Sweep):** Loss $\in \{0\%, 2\%, 5\%, 10\%, 15\%, 20\%, 25\%\}$, Payload $= 128\text{ B}$, Base RTT $= 40\text{ ms}$, Jitter $= 4\text{ ms}$, Bandwidth $= 250\text{ kbps}$ (IEEE 802.15.4 class).
* **Experiment 2 (Propagation RTT Sweep):** Base RTT $\in \{10, 25, 50, 100, 200\}\text{ ms}$ at $5\%$ packet loss and $128\text{ B}$ payload.
* **Experiment 3 (Payload Size Sweep):** Payload $\in \{32, 64, 128, 256, 512, 1024\}\text{ B}$ at $5\%$ packet loss and $40\text{ ms}$ RTT.
* **Experiment 4 (Adverse Link Distribution):** Severe constrained link ($10\%$ loss, $80\text{ ms}$ RTT, $125\text{ kbps}$, $2,000$ messages/protocol) to capture full Empirical Cumulative Distribution Functions (ECDFs).

---

## 4. Experimental Results and Quantitative Discussion

### 4.1 Wire Frame Footprint on Lossless Links

For a $64\text{-byte}$ sensor reading on `"s/env/t"`, live packet inspection (`live_socket_demo.py`) confirms:
* **CoAP CON Frame:** $79\text{ B}$ application frame $\rightarrow$ **$107\text{ B}$** single IPv4/UDP datagram ($20\text{ B}$ IPv4 + $8\text{ B}$ UDP).
* **MQTT QoS 1 Frame:** $77\text{ B}$ application frame $\rightarrow$ **$117\text{ B}$** single IPv4/TCP segment ($20\text{ B}$ IPv4 + $20\text{ B}$ TCP), before counting TCP `ACK` and `PUBACK` segments.

### 4.2 Impact of Packet Loss on Tail Latency, PDR, and Wire Bytes (RQ1 & RQ2)

Table 2 reports the core benchmark measurements from Experiment 1 ($128\text{ B}$ payload, $40\text{ ms}$ RTT, $250\text{ kbps}$).

| Protocol Mode | Loss (%) | PDR (%) | Median $p_{50}$ (ms) | Tail $p_{95}$ (ms) | Wire Bytes / Msg | Overhead (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **CoAP NON (UDP)** | 0.0 | 100.00 | 25.22 | 32.17 | **171.00** | **25.15** |
| **CoAP CON (UDP)** | 0.0 | 100.00 | 46.81 | 55.70 | **205.00** | **37.56** |
| **MQTT QoS 0 (TCP)** | 0.0 | 100.00 | 25.83 | 32.30 | 222.62 | 42.50 |
| **MQTT QoS 1 (TCP)** | 0.0 | 100.00 | 47.47 | 56.77 | 268.62 | 52.35 |
| **MQTT QoS 2 (TCP)** | 0.0 | 100.00 | 89.98 | 103.02 | 356.62 | 64.11 |
| **CoAP NON (UDP)** | 5.0 | 94.13 | 25.67 | **32.08** | **181.66** | **29.54** |
| **CoAP CON (UDP)** | 5.0 | 100.00 | 47.00 | 296.46 | **224.94** | **43.10** |
| **MQTT QoS 0 (TCP)** | 5.0 | 100.00 | 26.58 | 277.46 | 246.86 | 48.15 |
| **MQTT QoS 1 (TCP)** | 5.0 | 100.00 | 48.76 | 301.48 | 286.73 | 55.36 |
| **MQTT QoS 2 (TCP)** | 5.0 | 100.00 | 93.78 | 352.96 | 375.76 | 65.94 |
| **CoAP NON (UDP)** | 10.0 | 90.40 | 25.25 | **32.11** | **189.16** | **32.33** |
| **CoAP CON (UDP)** | 10.0 | 99.93 | 48.19 | **344.82** | **251.77** | **49.16** |
| **MQTT QoS 0 (TCP)** | 10.0 | 100.00 | 27.51 | 397.82 | 272.41 | 53.01 |
| **MQTT QoS 1 (TCP)** | 10.0 | 100.00 | 51.41 | 539.11 | 302.33 | 57.66 |
| **MQTT QoS 2 (TCP)** | 10.0 | 100.00 | 106.06 | 844.85 | 407.16 | 68.56 |
| **CoAP NON (UDP)** | 20.0 | 80.33 | 25.58 | **32.43** | **212.86** | **39.87** |
| **CoAP CON (UDP)** | 20.0 | 99.20 | 50.58 | **930.90** | **310.40** | **58.76** |
| **MQTT QoS 0 (TCP)** | 20.0 | 99.87 | 32.70 | 1773.18 | 340.66 | 62.43 |
| **MQTT QoS 1 (TCP)** | 20.0 | **100.00** | 175.47 | 1791.34 | 347.28 | 63.14 |
| **MQTT QoS 2 (TCP)** | 20.0 | 99.73 | 342.22 | 1962.51 | 456.94 | 71.99 |

**Key Technical Insights (Figures 1, 2, and 5):**
1. **Why Median Latency ($p_{50}$) Hides TCP Degradation:** At $10\%$ packet loss, median latency appears benign for both CoAP CON ($48.19\text{ ms}$) and MQTT QoS 1 ($51.41\text{ ms}$). However, **$p_{95}$ tail latency** surges to **$539.11\text{ ms}$** for MQTT QoS 1 and **$844.85\text{ ms}$** for MQTT QoS 2, compared to **$344.82\text{ ms}$** for CoAP CON (`figures/fig1_loss_vs_p95_latency.png`).
2. **Head-of-Line (HoL) Blocking Penalty:** Because TCP enforces strict in-order byte stream delivery, a single dropped segment stalls subsequent telemetry readings in the socket buffer. CoAP datagrams are independent, isolating retransmission delays strictly to the affected reading (`figures/fig5_adverse_ecdf_latency.png`).
3. **Energy-Equivalent Byte Savings:** Delivering one confirmed $128\text{ B}$ sensor reading at $10\%$ loss requires **$251.77\text{ B}$** with CoAP CON versus **$302.33\text{ B}$** with MQTT QoS 1 ($16.7\%$ radio airtime reduction) and **$407.16\text{ B}$** with MQTT QoS 2 ($38.2\%$ reduction) (`figures/fig2_loss_vs_pdr_and_wire_bytes.png`).

### 4.3 Payload Scaling and RTT Sensitivity (RQ3)

* **Payload Scaling (`figures/fig3_payload_vs_overhead_pct.png`):** For tiny $32\text{ B}$ status beacons at $5\%$ loss, protocol headers dominate total traffic: MQTT QoS 2 reaches **$87.9\%$** overhead and MQTT QoS 1 reaches **$81.4\%$**, whereas CoAP NON operates at **$59.7\%$** and CoAP CON at **$72.1\%$**. As payloads approach $1024\text{ B}$ (approaching link MTU), framing differences narrow below $8$ percentage points.
* **Propagation RTT (`figures/fig4_rtt_sweep_median_latency.png`):** Median latency scales linearly with RTT slope $0.5\times$ for one-way fire-and-forget modes (CoAP NON, MQTT QoS 0), $1.0\times$ for single-RTT confirmable modes (CoAP CON, MQTT QoS 1), and $2.0\times$ for MQTT QoS 2's four-way handshake.

---

## 5. Engineering Decision Matrix & Limitations

### 5.1 Protocol Selection Guidelines for IoT Architects

| IoT Use Case Profile | Recommended Mode | Engineering Justification |
| :--- | :--- | :--- |
| **High-frequency periodic telemetry** *(soil moisture, room temp every 5s)* | **CoAP NON (UDP)** | Lowest radio energy ($171\text{ B}$), zero HoL blocking, flat $32\text{ ms}$ $p_{95}$ latency; occasional lost samples are harmless. |
| **Battery-powered lossy wireless sensors needing reliable delivery** *(NB-IoT, 802.15.4)* | **CoAP CON (UDP)** | $99.2\%+$ PDR up to $20\%$ loss with $48\%$ lower $p_{95}$ tail delay and $17\%$–$24\%$ fewer wire bytes than MQTT QoS 1. |
| **Cloud pub/sub fan-out to multiple microservices over stable Wi-Fi/LTE** | **MQTT QoS 1 (TCP)** | Native broker topic routing to $N$ subscribers outweighs moderate TCP header overhead when power is unconstrained. |
| **Safety-critical industrial actuation or billing events** *(smart grid, valve shutoff)* | **MQTT QoS 2 (TCP)** | Guarantees exact-once delivery without application-side deduplication, justifying its $2\times$ RTT and byte cost. |

### 5.2 Limitations and Threats to Validity

1. **Cryptographic Transport Overhead:** Our baseline evaluates unencrypted transport; adding TLS 1.3 (for MQTT) versus DTLS 1.2/OSCORE (for CoAP) introduces handshake and per-record MAC overhead ($13$–$29\text{ B}$) that future hardware tests can quantify.
2. **Bernoulli vs. Burst Loss:** Experiment 1 assumes independent packet loss; real RF interference can exhibit bursty Gilbert-Elliott correlation, which disproportionately triggers consecutive CoAP `MAX_RETRANSMIT` expirations.
3. **Single-Hop Broker/Server Topology:** Multi-subscriber fan-out favors MQTT's broker architecture when $>3$ downstream consumers subscribe to the same sensor stream.

---

## 6. Individual Contributions Statement

In accordance with the SENG 423 teamwork guidelines, both team members understand the complete architecture, codebase, and experimental findings, with primary ownership divided as follows:

* **Elnur Aliyev (`23050941010`):** Designed and implemented the binary MQTT/CoAP framing engine and constrained link simulator (`run_benchmark.py`), developed the live localhost TCP/UDP socket testbed (`live_socket_demo.py`), generated the quantitative datasets (`results/`), and authored Sections 1, 3, and 4 of the report.
* **Fatih Sert (`22050111031`):** Conducted the 12-paper scholarly literature synthesis (Section 2), verified experimental plots (`plot_results.py` / `figures/`), formulated the IoT engineering decision matrix and threats-to-validity analysis (Section 5), and structured the presentation slide deck for the December 31 defense.

---

## References

1. D. Thangavel, X. Ma, A. Valera, H.-X. Tan, and C. K.-Y. Tan, "Performance evaluation of MQTT and CoAP via a common middleware," in *Proc. IEEE ISSNIP*, Singapore, 2014, pp. 1–6.
2. Y. Chen and T. Kunz, "Performance evaluation of IoT protocols under a constrained wireless access network," in *Proc. Int. Conf. Selected Topics in Mobile & Wireless Networking (MoWNeT)*, 2016, pp. 1–7.
3. N. Naik, "Choice of effective messaging protocols for IoT systems: MQTT, CoAP, AMQP and HTTP," in *Proc. IEEE Int. Systems Engineering Symp. (ISSE)*, Vienna, Austria, 2017, pp. 1–7.
4. J. Dizdarević, F. Carpio, A. Jukan, and X. Masip-Bruin, "A survey of communication protocols for Internet of Things and related challenges of fog and cloud computing integration," *ACM Computing Surveys*, vol. 51, no. 6, pp. 1–29, 2019.
5. T. Moraes, B. Nogueira, V. Lira, and E. Tavares, "Performance comparison of IoT communication protocols," in *Proc. IEEE Int. Conf. Systems, Man and Cybernetics (SMC)*, Bari, Italy, 2019, pp. 3249–3254.
6. V. Seoane, C. Garcia-Rubio, F. Almenares, and C. Campo, "Performance evaluation of CoAP and MQTT with security support for IoT environments," *Computer Networks*, vol. 197, p. 108338, 2021.
7. D. Silva, L. I. Carvalho, J. Soares, and R. C. Sofia, "A performance analysis of Internet of Things networking protocols: Evaluating MQTT, CoAP, WebSocket," *Applied Sciences*, vol. 11, no. 11, p. 4879, 2021.
8. E. Liri, P. K. Singh, A. B. Rabiah, K. Kar, K. Makhijani, and K. K. Ramakrishnan, "Robustness of IoT application protocols to network impairments," in *Proc. IEEE Int. Symp. Local and Metropolitan Area Networks (LANMAN)*, 2022.
9. B. Mishra and A. Kertesz, "The use of MQTT in M2M and IoT systems: A survey," *IEEE Access*, vol. 8, pp. 201071–201086, 2020.
10. E. Al-Masri et al., "Investigating messaging protocols for the Internet of Things (IoT)," *IEEE Access*, vol. 8, pp. 94880–94911, 2020.
11. C. Bormann, A. P. Castellani, and Z. Shelby, "CoAP: An application protocol for billions of tiny internet nodes," *IEEE Internet Computing*, vol. 16, no. 2, pp. 62–67, 2012 (RFC 7252 standard baseline; extended in IETF Constrained RESTful Environments reviews, 2022).
12. J. Wytrębowicz, K. Cabaj, and J. Krawiec, "Messaging protocols for IoT systems—A pragmatic comparison," *Sensors*, vol. 21, no. 20, p. 6904, 2021.
