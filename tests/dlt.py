# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Decode the DLTv1 verbose log records used by the vision scenarios."""

import socket
import struct

from tests.support.diagnostics import LOG_APP_IDS


def arguments(payload, byte_order, count):
    """Decode the plain strings and integers used by DIAG records."""
    offset = 0

    def take(size):
        nonlocal offset
        if offset + size > len(payload):
            raise ValueError("truncated DLT argument")
        offset += size
        return payload[offset - size : offset]

    values = []
    for _ in range(count):
        kind = int.from_bytes(take(4), byte_order)
        width = kind & 0xF
        if kind in (0x0200, 0x8200):  # ASCII or UTF-8 string.
            size = int.from_bytes(take(2), byte_order)
            value = take(size)
            if not value.endswith(b"\0"):
                raise ValueError("unterminated DLT string")
            values.append(value[:-1].decode("utf-8"))
        elif (kind & ~0xF) in (0x20, 0x40) and 1 <= width <= 4:
            size = 1 << (width - 1)
            values.append(str(int.from_bytes(take(size), byte_order, signed=(kind & 0x20) != 0)))
        else:
            raise ValueError(f"unsupported DLT argument type {kind:#x}")
    if offset != len(payload):
        raise ValueError("unexpected data after DLT arguments")
    return " ".join(values)


def diagnostic_records(datagram):
    """Yield (App ID, payload) from the diagnostic context of a UDP datagram."""
    while datagram:
        if len(datagram) < 4:
            raise ValueError("truncated DLT standard header")
        flags, _, length = struct.unpack_from("!BBH", datagram)
        extended = 4 + 4 * (flags & 0x1C).bit_count()
        if (flags & 0xE0) != 0x20 or not extended <= length <= len(datagram):
            raise ValueError("invalid DLTv1 header")
        frame, datagram = datagram[:length], datagram[length:]
        if not flags & 1:
            continue
        if length < extended + 10:
            raise ValueError("truncated DLT extended header")
        info, count, app, context = struct.unpack_from("!BB4s4s", frame, extended)
        if (info & 0x0F) != 1 or context != b"DIAG":
            continue
        app_id = app.rstrip(b"\0").decode("ascii")
        if app_id in LOG_APP_IDS.values():
            byte_order = "big" if flags & 2 else "little"
            yield app_id, arguments(frame[extended + 10 :], byte_order, count)


class MulticastDiagnostics:
    """Join the same route-selected interface as DataRouter and keep representative records."""

    def __init__(self, group, port, interface="0.0.0.0"):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind(("", port))
        self.socket.setsockopt(
            socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(group) + socket.inet_aton(interface)
        )
        self.socket.setblocking(False)
        self.observed = set()
        self.ready = set()

    def drain(self):
        for _ in range(256):
            try:
                datagram = self.socket.recv(65535)
            except BlockingIOError:
                return
            for app_id, payload in diagnostic_records(datagram):
                event = payload.split(maxsplit=1)[0]
                self.observed.add((app_id, event))
                if event == "READY":
                    self.ready.add((app_id, int(payload.split()[2])))
