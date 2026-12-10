#!/usr/bin/env python3
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Start the optional Linux logging service with its deployment credentials."""

import json
import os
from pathlib import Path


def main():
    directory = Path(__file__).resolve().parent
    identity = json.loads((directory / "identities.json").read_text())["datarouter"]
    logging_config = directory / "etc/logging/datarouter.json"
    channels = directory / "etc/log-channels.json"
    os.setgroups([])
    os.setgid(identity["gid"])
    os.setuid(identity["uid"])
    for path in (logging_config, channels):
        if not path.is_file() or not os.access(path, os.R_OK):
            raise SystemExit(f"Cannot read DataRouter configuration {path}")
    os.environ["MW_LOG_CONFIG_FILE"] = str(logging_config)
    executable = str(directory / "bin/datarouter")
    os.execv(executable, [executable, "--no_adaptive_runtime", "--config", str(channels)])


if __name__ == "__main__":
    main()
