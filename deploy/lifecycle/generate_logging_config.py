# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Generate per-process mw::log configuration for a deployment."""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identities", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("profile", choices=("console", "diagnostic", "remote", "remote-diagnostic"))
    args = parser.parse_args()
    identities = json.loads(args.identities.read_text())
    app_ids = {role: identity["log_app_id"] for role, identity in identities.items()}
    app_ids["launch_manager"] = "LCLM"
    if len(set(app_ids.values())) != len(app_ids) or any(not 1 <= len(app_id) <= 4 for app_id in app_ids.values()):
        raise ValueError("Expected distinct DLT application identifiers of one to four characters")

    diagnostic = args.profile.endswith("diagnostic")
    remote = args.profile.startswith("remote")
    args.directory.mkdir(parents=True, exist_ok=True)
    for role, app_id in app_ids.items():
        managed = identities.get(role, {}).get("managed", False)
        config = {
            "appId": app_id,
            "appDesc": role.replace("_", " "),
            "logLevel": "kWarn",
            "logMode": "kConsole",
        }
        if role == "vision_control":
            config["contextConfigs"] = [{"name": "CTRL", "logLevel": "kInfo"}]
        if role in ("vision_diagnostics", "sovd_gateway"):
            config["contextConfigs"] = [{"name": "DIAG", "logLevel": "kInfo"}]
        if managed:
            config["contextConfigs"] = [
                {"name": "DIAG", "logLevel": "kDebug" if diagnostic or remote else "kInfo"},
                {"name": "INFR", "logLevel": "kDebug" if diagnostic or remote else "kInfo"},
            ]
            if remote:
                config.update(
                    logMode="kConsole|kRemote",
                    logLevelThresholdConsole="kDebug" if diagnostic else "kInfo",
                    datarouterUid=identities["datarouter"]["uid"],
                    dynamicDatarouterIdentifiers=False,
                    ringBufferSize=131072,
                )
        (args.directory / f"{role}.json").write_text(json.dumps(config, indent=2) + "\n")


if __name__ == "__main__":
    main()
