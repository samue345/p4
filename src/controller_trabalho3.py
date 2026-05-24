#!/usr/bin/env python3
"""Controlador e interface em tempo real do Trabalho 3.

O controlador recebe telemetria exportada pelos switches P4, decodifica o
payload de 18 bytes do Trabalho 2 e publica as amostras para a interface web.
Por compatibilidade com o Trabalho 2 deste repositorio, tambem existe captura
opcional de quadros Ethernet com EtherType 0x6666 via Scapy.
"""
import argparse
import logging
import socket
import struct
import threading
from collections import defaultdict, deque
from datetime import datetime
from typing import Any, Deque, Dict, List

from flask import Flask, jsonify, render_template
from flask_socketio import SocketIO

TELEMETRY_LEN = 18
TYPE_TELEMETRY = 0x6666
DEFAULT_UDP_PORT = 5000
DEFAULT_HISTORY_LIMIT = 200

app = Flask(__name__)
app.config["SECRET_KEY"] = "trabalho3-telemetria"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

history: Dict[int, Deque[Dict[str, Any]]] = defaultdict(
    lambda: deque(maxlen=DEFAULT_HISTORY_LIMIT)
)
history_lock = threading.Lock()


def decode_telemetry(payload: bytes) -> Dict[str, Any]:
    """Decodifica o payload de telemetria do Trabalho 2.

    Formato:
      switch_id    1 byte
      window_id    4 bytes
      packet_count 4 bytes
      byte_count   4 bytes
      min_ttl      1 byte
      udp_count    4 bytes
    """
    if len(payload) < TELEMETRY_LEN:
        raise ValueError(
            f"payload invalido: esperado ao menos {TELEMETRY_LEN} bytes, recebido {len(payload)}"
        )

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
        "avg_pkt_size": round(avg_pkt_size, 2),
    }


def store_and_emit(sample: Dict[str, Any]) -> None:
    sample["timestamp"] = datetime.now().isoformat(timespec="seconds")
    switch_id = int(sample["switch_id"])

    with history_lock:
        history[switch_id].append(sample)

    logging.info(
        "telemetria sw=%s janela=%s pacotes=%s bytes=%s ttl_min=%s udp=%s media=%.2fB",
        sample["switch_id"],
        sample["window_id"],
        sample["packet_count"],
        sample["byte_count"],
        sample["min_ttl"],
        sample["udp_count"],
        sample["avg_pkt_size"],
    )
    socketio.emit("telemetry", sample)


def handle_payload(payload: bytes, source: str) -> None:
    try:
        sample = decode_telemetry(payload)
    except ValueError as exc:
        logging.warning("amostra ignorada de %s: %s", source, exc)
        return
    except Exception:
        logging.exception("falha inesperada ao decodificar amostra de %s", source)
        return

    sample["source"] = source
    store_and_emit(sample)


def udp_listener(host: str, port: int) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    logging.info("escutando telemetria UDP em %s:%s", host, port)

    while True:
        try:
            data, addr = sock.recvfrom(4096)
            handle_payload(data[:TELEMETRY_LEN], f"udp:{addr[0]}:{addr[1]}")
        except Exception:
            logging.exception("erro ao receber datagrama UDP")


def raw_ethernet_listener(iface: str) -> None:
    try:
        from scapy.all import Ether, sniff
    except ImportError:
        logging.error("Scapy nao instalado; instale com 'pip install scapy' para usar --raw-iface")
        return

    logging.info("escutando quadros EtherType 0x%04x em %s", TYPE_TELEMETRY, iface)

    def handle_packet(pkt: Any) -> None:
        try:
            if not pkt.haslayer(Ether) or pkt[Ether].type != TYPE_TELEMETRY:
                return
            handle_payload(bytes(pkt[Ether].payload)[:TELEMETRY_LEN], f"ethernet:{iface}")
        except Exception:
            logging.exception("erro ao processar quadro Ethernet")

    try:
        sniff(iface=iface, prn=handle_packet, store=False)
    except PermissionError:
        logging.error(
            "sem permissao para capturar em %s. Execute com sudo ou conceda CAP_NET_RAW/CAP_NET_ADMIN "
            "ao Python usado no ambiente virtual.",
            iface,
        )
    except OSError as exc:
        logging.error("nao foi possivel capturar em %s: %s", iface, exc)


def history_snapshot() -> Dict[str, List[Dict[str, Any]]]:
    with history_lock:
        return {str(switch_id): list(samples) for switch_id, samples in history.items()}


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/history")
def api_history():
    return jsonify(history_snapshot())


@socketio.on("connect")
def on_connect():
    socketio.emit("history", history_snapshot())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Controlador do Trabalho 3 com Flask, Socket.IO e Chart.js"
    )
    parser.add_argument("--host", default="0.0.0.0", help="host HTTP e UDP")
    parser.add_argument("--web-port", type=int, default=8080, help="porta da interface web")
    parser.add_argument("--udp-port", type=int, default=DEFAULT_UDP_PORT, help="porta UDP de telemetria")
    parser.add_argument(
        "--raw-iface",
        default=None,
        help="interface para capturar EtherType 0x6666 do Trabalho 2, ex.: eth0 ou h3-eth0",
    )
    parser.add_argument(
        "--history-limit",
        type=int,
        default=DEFAULT_HISTORY_LIMIT,
        help="numero maximo de amostras mantidas por switch",
    )
    parser.add_argument("--debug", action="store_true", help="habilita logs detalhados")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="[%(asctime)s] %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )

    global history
    history = defaultdict(lambda: deque(maxlen=args.history_limit))

    threading.Thread(target=udp_listener, args=(args.host, args.udp_port), daemon=True).start()
    if args.raw_iface:
        threading.Thread(target=raw_ethernet_listener, args=(args.raw_iface,), daemon=True).start()

    logging.info("interface disponivel em http://%s:%s", args.host, args.web_port)
    socketio.run(app, host=args.host, port=args.web_port, allow_unsafe_werkzeug=True)


if __name__ == "__main__":
    main()
