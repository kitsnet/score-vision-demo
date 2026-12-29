# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Build local OpenSOVD requests for the QNX SDK curl client."""

import shlex


def curl_command(socket, path, method="GET"):
    args = [
        "curl",
        "--silent",
        "--show-error",
        "--max-time",
        "3",
        "--unix-socket",
        str(socket),
        "--write-out",
        r"\n%{http_code}",
        "--request",
        method,
    ]
    if method == "PUT":
        args.extend(["--header", "Content-Type: application/json", "--data", '{"data":{}}'])
    return [*args, "http://localhost" + path]


def request(guest, socket, path, method, *, identity=None):
    command = curl_command(socket, path, method)
    if identity:
        command = guest.identity_command(command, identity)
    output = guest.command(shlex.join(command)).rstrip()
    body, code = output.rsplit("\n", 1)
    return int(code), body
