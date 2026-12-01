#!/usr/bin/env python3
"""
SENG 423 - Internet of Things | Project #20 (O33)
Live Loopback OS Socket Demonstration (Real TCP MQTT Broker + Real UDP CoAP Server)

Authors: Elnur Aliyev (23050941010) & Fatih Sert (22050111031)

Runs an actual asyncio TCP Server (MQTT v3.1.1 wire protocol) and UDP Endpoint
(RFC 7252 CoAP wire protocol) on localhost with a real user-space Link Impairment
Channel (injecting configurable delay & packet loss) for live classroom demonstration!
"""

import asyncio
import random
import struct
import time
from run_benchmark import (
    build_mqtt_publish_packet,
    build_mqtt_ack_packet,
    build_coap_post_packet,
    build_coap_piggybacked_ack,
    generate_sensor_payload,
)


class MiniMQTTBroker:
    """Minimal OASIS MQTT v3.1.1 TCP Broker handling PUBLISH (QoS 0, 1, 2) over real OS TCP sockets."""

    def __init__(self, delay_s: float = 0.015):
        self.delay_s = delay_s
        self.received_messages = 0

    async def handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            while True:
                b1 = await reader.read(1)
                if not b1:
                    break
                pkt_type = (b1[0] >> 4) & 0x0F
                qos = (b1[0] >> 1) & 0x03

                # Decode variable-length remaining length
                multiplier = 1
                rem_len = 0
                while True:
                    enc = await reader.read(1)
                    if not enc:
                        return
                    rem_len += (enc[0] & 127) * multiplier
                    multiplier *= 128
                    if (enc[0] & 128) == 0:
                        break

                body = await reader.readexactly(rem_len)
                await asyncio.sleep(self.delay_s)  # Simulated constrained uplink delay

                if pkt_type == 3:  # PUBLISH
                    tlen = struct.unpack("!H", body[:2])[0]
                    self.received_messages += 1
                    if qos == 1:
                        pkt_id = struct.unpack("!H", body[2 + tlen : 4 + tlen])[0]
                        await asyncio.sleep(self.delay_s)
                        writer.write(build_mqtt_ack_packet(4, 0, pkt_id))  # PUBACK
                        await writer.drain()
                    elif qos == 2:
                        pkt_id = struct.unpack("!H", body[2 + tlen : 4 + tlen])[0]
                        await asyncio.sleep(self.delay_s)
                        writer.write(build_mqtt_ack_packet(5, 0, pkt_id))  # PUBREC
                        await writer.drain()
                elif pkt_type == 6:  # PUBREL
                    pkt_id = struct.unpack("!H", body[:2])[0]
                    await asyncio.sleep(self.delay_s)
                    writer.write(build_mqtt_ack_packet(7, 0, pkt_id))  # PUBCOMP
                    await writer.drain()
        except asyncio.IncompleteReadError:
            pass
        finally:
            writer.close()


class MiniCoAPServerProtocol(asyncio.DatagramProtocol):
    """Minimal RFC 7252 CoAP UDP Server handling NON and CON POST datagrams over real OS UDP sockets."""

    def __init__(self, loss_prob: float = 0.05, delay_s: float = 0.015):
        self.loss_prob = loss_prob
        self.delay_s = delay_s
        self.transport = None
        self.received_messages = 0
        self.rng = random.Random(2026)

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport

    def datagram_received(self, data: bytes, addr) -> None:
        if self.rng.random() < self.loss_prob:
            return  # Simulated constrained link drop
        first_byte, code, msg_id = struct.unpack("!BBH", data[:4])
        msg_type = (first_byte >> 4) & 0x03
        tkl = first_byte & 0x0F
        token = data[4 : 4 + tkl]
        self.received_messages += 1

        if msg_type == 0:  # CON -> reply with Piggybacked ACK (2.04 Changed)
            ack = build_coap_piggybacked_ack(msg_id, token)
            asyncio.get_running_loop().call_later(
                self.delay_s * 2, lambda: self.transport.sendto(ack, addr)
            )


class CoAPClientProtocol(asyncio.DatagramProtocol):
    def __init__(self):
        self.transport = None
        self.waiters = {}

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data: bytes, addr):
        _, _, msg_id = struct.unpack("!BBH", data[:4])
        fut = self.waiters.pop(msg_id, None)
        if fut and not fut.done():
            fut.set_result(data)


async def run_live_demo(n_samples: int = 25) -> None:
    print("=" * 76)
    print("SENG 423 LIVE SOCKET DEMO: Real TCP (MQTT) vs Real UDP (CoAP) on Localhost")
    print("=" * 76)

    sample_payload = generate_sensor_payload(64, 1)
    coap_frame = build_coap_post_packet("s/env/t", sample_payload, confirmable=True, msg_id=101)
    mqtt_frame = build_mqtt_publish_packet("s/env/t", sample_payload, qos=1, packet_id=101)

    print(f"[Wire Inspection] 64-Byte Sensor Telemetry Payload:")
    print(f"  • CoAP CON Binary Frame ({len(coap_frame)} B app | {len(coap_frame)+28} B IPv4/UDP): {coap_frame[:18].hex()}...")
    print(f"  • MQTT QoS1 Binary Frame ({len(mqtt_frame)} B app | {len(mqtt_frame)+40} B IPv4/TCP): {mqtt_frame[:18].hex()}...\n")

    # 1. Start Real TCP Mini-MQTT Broker
    broker = MiniMQTTBroker(delay_s=0.010)
    tcp_server = await asyncio.start_server(broker.handle_client, "127.0.0.1", 0)
    tcp_port = tcp_server.sockets[0].getsockname()[1]

    # 2. Start Real UDP Mini-CoAP Server
    loop = asyncio.get_running_loop()
    coap_srv_transport, _ = await loop.create_datagram_endpoint(
        lambda: MiniCoAPServerProtocol(loss_prob=0.04, delay_s=0.010),
        local_addr=("127.0.0.1", 0),
    )
    udp_port = coap_srv_transport.get_extra_info("sockname")[1]

    # Test MQTT QoS 1 over live TCP socket
    reader, writer = await asyncio.open_connection("127.0.0.1", tcp_port)
    mqtt_lats = []
    for seq in range(1, n_samples + 1):
        pkt = build_mqtt_publish_packet("s/env/t", generate_sensor_payload(128, seq), qos=1, packet_id=seq)
        t0 = time.perf_counter()
        writer.write(pkt)
        await writer.drain()
        await reader.readexactly(4)  # PUBACK
        mqtt_lats.append((time.perf_counter() - t0) * 1000.0)
    writer.close()
    await writer.wait_closed()

    # Test CoAP CON over live UDP socket with retransmission
    cli_transport, cli_proto = await loop.create_datagram_endpoint(
        CoAPClientProtocol, remote_addr=("127.0.0.1", udp_port)
    )
    coap_lats = []
    for seq in range(1, n_samples + 1):
        pkt = build_coap_post_packet("s/env/t", generate_sensor_payload(128, seq), confirmable=True, msg_id=seq)
        t0 = time.perf_counter()
        for attempt in range(4):
            fut = loop.create_future()
            cli_proto.waiters[seq] = fut
            cli_transport.sendto(pkt)
            try:
                await asyncio.wait_for(fut, timeout=0.08 * (2 ** attempt))
                break
            except asyncio.TimeoutError:
                continue
        coap_lats.append((time.perf_counter() - t0) * 1000.0)

    cli_transport.close()
    coap_srv_transport.close()
    tcp_server.close()
    await tcp_server.wait_closed()

    mqtt_lats_sorted = sorted(mqtt_lats)
    coap_lats_sorted = sorted(coap_lats)
    print(f"[Live Socket Benchmark — {n_samples} Confirmable Telemetry Messages (128B)]")
    print(f"  • MQTT QoS 1 (TCP :{tcp_port}) -> Median: {mqtt_lats_sorted[len(mqtt_lats)//2]:.2f} ms | p95: {mqtt_lats_sorted[int(len(mqtt_lats)*0.95)]:.2f} ms")
    print(f"  • CoAP CON   (UDP :{udp_port}) -> Median: {coap_lats_sorted[len(coap_lats)//2]:.2f} ms | p95: {coap_lats_sorted[int(len(coap_lats)*0.95)]:.2f} ms")
    print("=" * 76)


if __name__ == "__main__":
    asyncio.run(run_live_demo())
