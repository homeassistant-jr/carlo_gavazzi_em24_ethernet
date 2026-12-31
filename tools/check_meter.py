#!/usr/bin/env python3
"""Standalone readout of a Carlo Gavazzi EM24 Ethernet meter (Modbus TCP).

Use this to check connectivity and register values without Home Assistant:

    python3 tools/check_meter.py 192.168.1.100
"""

from __future__ import annotations

import socket
import struct
import sys

HOST = sys.argv[1] if len(sys.argv) > 1 else "192.168.1.100"
PORT = 502
UNIT_ID = 1


def read_input_registers(address: int, count: int) -> list[int]:
    """Read Modbus input registers (FC04) using only the standard library."""
    request = struct.pack(">HHHBBHH", 1, 0, 6, UNIT_ID, 4, address, count)
    with socket.create_connection((HOST, PORT), timeout=5) as sock:
        sock.sendall(request)
        header = sock.recv(7)
        _, _, length, _ = struct.unpack(">HHHB", header)
        body = b""
        while len(body) < length - 1:
            chunk = sock.recv(length - 1 - len(body))
            if not chunk:
                raise ConnectionError("Connection closed before full response")
            body += chunk
    if body[0] & 0x80:
        raise RuntimeError(f"Modbus exception code {body[1]}")
    return list(struct.unpack(">" + "H" * (body[1] // 2), body[2 : 2 + body[1]]))


def int32_cdab(words: list[int], address: int, scale: float) -> float | None:
    """Decode an INT32 with low word first (CDAB)."""
    low, high = words[address], words[address + 1]
    if high == 0x7FFF:
        return None
    value = (high << 16) | low
    if value & 0x80000000:
        value -= 0x100000000
    return value * scale


def main() -> None:
    words = read_input_registers(0, 92)
    model = read_input_registers(11, 1)[0]
    fw = read_input_registers(770, 1)[0]
    serial_words = read_input_registers(20480, 7)
    serial = "".join(
        chr(byte)
        for word in serial_words
        for byte in (word >> 8, word & 0xFF)
        if 32 <= byte < 127
    )
    fw_major = (fw >> 8) >> 4
    fw_minor = (fw >> 8) & 0x0F

    print(f"Host: {HOST}:{PORT}  Unit ID: {UNIT_ID}")
    print(f"Model code: {model}  Serial: {serial}  Firmware: {fw_major}.{fw_minor}.{fw & 0xFF}")
    print()
    print(f"{'Measurement':<28} {'Value':>12}  Unit")
    print("-" * 48)
    rows = [
        ("Voltage L1-N", int32_cdab(words, 0, 0.1), "V"),
        ("Voltage L2-N", int32_cdab(words, 2, 0.1), "V"),
        ("Voltage L3-N", int32_cdab(words, 4, 0.1), "V"),
        ("Current L1", int32_cdab(words, 12, 0.001), "A"),
        ("Current L2", int32_cdab(words, 14, 0.001), "A"),
        ("Current L3", int32_cdab(words, 16, 0.001), "A"),
        ("Power L1", int32_cdab(words, 18, 0.1), "W"),
        ("Power L2", int32_cdab(words, 20, 0.1), "W"),
        ("Power L3", int32_cdab(words, 22, 0.1), "W"),
        ("Net grid power", int32_cdab(words, 40, 0.1), "W"),
        ("Frequency", words[51] * 0.1, "Hz"),
        ("Energy from grid", int32_cdab(words, 52, 0.1), "kWh"),
        ("Energy to grid", int32_cdab(words, 78, 0.1), "kWh"),
        ("L1 Energy from grid", int32_cdab(words, 64, 0.1), "kWh"),
        ("L2 Energy from grid", int32_cdab(words, 66, 0.1), "kWh"),
        ("L3 Energy from grid", int32_cdab(words, 68, 0.1), "kWh"),
        ("Operating hours", int32_cdab(words, 90, 0.01), "h"),
    ]
    for label, value, unit in rows:
        display = "unknown" if value is None else f"{value:.2f}"
        print(f"{label:<28} {display:>12}  {unit}")


if __name__ == "__main__":
    main()
