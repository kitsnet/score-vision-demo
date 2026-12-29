# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Write the build-time manifests for an isolated vision deployment."""

import argparse
import json
from pathlib import Path

from deploy.lifecycle.manifests import lifecycle_manifests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vision_template", type=Path)
    parser.add_argument("control_template", type=Path)
    parser.add_argument("identities", type=Path)
    parser.add_argument("output_directory", type=Path)
    parser.add_argument("--diagnostics", action="store_true")
    args = parser.parse_args()
    args.output_directory.mkdir(parents=True, exist_ok=True)
    identities = json.loads(args.identities.read_text())
    for role, content in lifecycle_manifests(
        args.vision_template, args.control_template, identities, deterministic=True, diagnostics=args.diagnostics
    ):
        (args.output_directory / f"{role}.json").write_text(content)


if __name__ == "__main__":
    main()
