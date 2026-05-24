#!/usr/bin/env python3
"""Coletor de telemetria do Trabalho 2.

Escuta pacotes Ethernet com EtherType 0x6666 e decodifica o cabecalho
telemetry_t gerado pelo programa P4.

Uso no Mininet:
    h3 python3 collector.py --iface h3-eth0
"""
import argparse
import struct
from datetime import datetime

from scapy.all import sniff, Ether

TYPE_TELEMETRY = 0x6666
TELEMETRY_LEN = 18


def parse_telemetry(payload: bytes):
    if len(payload) < TELEMETRY_LEN:
        return None

    # Formato P4: bit<8>, bit<32>, bit<32>, bit<32>, bit<8>, bit<32>
    switch_id = payload[0]
    window_id = struct.unpack("!I", payload[1:5])[0]
    packet_count = struct.unpack("!I", payload[5:9])[0]
    byte_count = struct.unpack("!I", payload[9:13])[0]
    min_ttl = payload[13]
    udp_count = struct.unpack("!I", payload[14:18])[0]
    avg_pkt_size = byte_count / packet_count if packet_count else 0

    return {
        "switch_id": switch_id,
        "window_id": window_id,
        "packet_count": packet_count,
        "byte_count": byte_count,
        "min_ttl": min_ttl,
        "udp_count": udp_count,
        "avg_pkt_size": avg_pkt_size,
    }


def handle_packet(pkt):
    if not pkt.haslayer(Ether) or pkt[Ether].type != TYPE_TELEMETRY:
        return

    data = parse_telemetry(bytes(pkt[Ether].payload))
    if data is None:
        print("Pacote de telemetria recebido, mas payload muito curto")
        return

    now = datetime.now().strftime("%H:%M:%S")
    print(
        f"[{now}] sw={data['switch_id']} janela={data['window_id']} "
        f"pacotes={data['packet_count']} bytes={data['byte_count']} "
        f"ttl_min={data['min_ttl']} udp={data['udp_count']} "
        f"tam_medio={data['avg_pkt_size']:.2f}B",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description="Coletor de telemetria P4/BMv2")
    parser.add_argument("--iface", default="h3-eth0", help="interface do coletor")
    args = parser.parse_args()

    print(f"Coletor escutando em {args.iface} por EtherType 0x{TYPE_TELEMETRY:04x}...")
    sniff(iface=args.iface, prn=handle_packet, store=False)


if __name__ == "__main__":
    main()
