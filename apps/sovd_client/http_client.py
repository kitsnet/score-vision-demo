# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Read a pipeline snapshot directly from a development target."""

from http.client import HTTPConnection
import json

RESOURCE = "/sovd/v1/apps/vision/data/pipeline.status"
MAX_BODY = 16384


def read_status(host, port):
    # Connect directly to the selected target, independent of host proxy settings.
    connection = HTTPConnection(host, port, timeout=3)
    try:
        connection.request("GET", RESOURCE, headers={"Accept": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"HTTP {response.status}")
        body = response.read(MAX_BODY + 1)
        if len(body) > MAX_BODY:
            raise ValueError("oversized response")
        return json.loads(body)
    finally:
        connection.close()
