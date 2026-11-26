#!/usr/bin/env python3
"""
Experiment 4: TCP Flow Control, RTT Latency, Throughput, and Receive Window Measurement.

Compares two test conditions against a local TCP echo/sink server:
  Condition A (Baseline): TCP_NODELAY enabled, unconstrained consumer drain.
  Condition B (Backpressure / Constrained): Small SO_RCVBUF (4096 B) + slow consumer
  drain (2 ms per read) to trigger TCP flow-control window reduction and measure
  latency/throughput impact.
"""

from __future__ import annotations

import json
import socket
import statistics
import threading
import time


def run_condition(label: str, rcvbuf: int | None, consumer_delay_s: float, count: int = 120, payload_bytes: int = 512) -> dict:
    ready = threading.Event()
    port_holder: list[int] = []
    server_stats = {"bytes_read": 0, "reads": 0, "effective_rcvbuf": 0}

    def server_thread() -> None:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if rcvbuf is not None:
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, rcvbuf)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port_holder.append(int(srv.getsockname()[1]))
        ready.set()

        conn, _ = srv.accept()
        if rcvbuf is not None:
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, rcvbuf)
        server_stats["effective_rcvbuf"] = conn.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)

        buf = bytearray()
        while True:
            chunk = conn.recv(2048)
            if not chunk:
                break
            server_stats["reads"] += 1
            server_stats["bytes_read"] += len(chunk)
            buf.extend(chunk)
            while b"\n" in buf:
                idx = buf.index(b"\n")
                line = bytes(buf[: idx + 1])
                del buf[: idx + 1]
                if consumer_delay_s > 0:
                    time.sleep(consumer_delay_s)
                # Echo minimal ACK frame back for RTT measurement
                conn.sendall(b'{"ack":1}\n')
        conn.close()
        srv.close()

    t = threading.Thread(target=server_thread, daemon=True)
    t.start()
    ready.wait()
    port = port_holder[0]

    cli = socket.create_connection(("127.0.0.1", port))
    cli.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    client_rcvbuf = cli.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)

    pad = "A" * max(0, payload_bytes - 32)
    rtts_ms: list[float] = []
    cbuf = bytearray()

    t_start = time.perf_counter()
    for seq in range(1, count + 1):
        frame = (json.dumps({"seq": seq, "pad": pad}) + "\n").encode("utf-8")
        t0 = time.perf_counter()
        cli.sendall(frame)
        while b"\n" not in cbuf:
            cbuf.extend(cli.recv(1024))
        idx = cbuf.index(b"\n")
        del cbuf[: idx + 1]
        rtts_ms.append((time.perf_counter() - t0) * 1000.0)
    total_s = time.perf_counter() - t_start

    cli.shutdown(socket.SHUT_RDWR)
    cli.close()
    t.join(timeout=5.0)

    total_bytes = server_stats["bytes_read"]
    throughput_kbps = (total_bytes / 1024.0) / total_s if total_s > 0 else 0.0

    return {
        "label": label,
        "messages": count,
        "total_bytes": total_bytes,
        "server_rcvbuf_bytes": server_stats["effective_rcvbuf"],
        "client_rcvbuf_bytes": client_rcvbuf,
        "avg_rtt_ms": statistics.mean(rtts_ms),
        "p95_rtt_ms": sorted(rtts_ms)[int(0.95 * len(rtts_ms)) - 1],
        "max_rtt_ms": max(rtts_ms),
        "elapsed_ms": total_s * 1000.0,
        "throughput_kbps": throughput_kbps,
    }


def main() -> None:
    cond_a = run_condition("Condition A: Baseline (Unconstrained)", rcvbuf=None, consumer_delay_s=0.0)
    cond_b = run_condition("Condition B: Constrained (4KB RCVBUF + 2ms Drain)", rcvbuf=4096, consumer_delay_s=0.002)

    print("\nExperiment 4: TCP Flow Control & Performance Measurements")
    print("=" * 94)
    print(f"{'Condition':<46} {'AvgRTT(ms)':>10} {'P95(ms)':>9} {'SrvRCVBUF':>11} {'Throughput(KB/s)':>16}")
    print("-" * 94)
    for r in (cond_a, cond_b):
        print(
            f"{r['label']:<46} {r['avg_rtt_ms']:>10.3f} {r['p95_rtt_ms']:>9.3f} "
            f"{r['server_rcvbuf_bytes']:>11} {r['throughput_kbps']:>16.2f}"
        )
    print("=" * 94)


if __name__ == "__main__":
    main()
