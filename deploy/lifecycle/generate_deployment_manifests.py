"""Write the build-time manifests for an isolated vision deployment."""

import argparse
from pathlib import Path

from deploy.lifecycle.prepare import lifecycle_manifests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("vision_template", type=Path)
    parser.add_argument("control_template", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    args.output_directory.mkdir(parents=True, exist_ok=True)
    for role, content in lifecycle_manifests(args.vision_template, args.control_template, 0, deterministic=True):
        (args.output_directory / f"{role}.json").write_text(content)


if __name__ == "__main__":
    main()
