# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Verify the assembled Raspberry Pi 5 image before publishing it."""

import argparse
import csv
import json
import os
import posixpath
import shutil
import tempfile
from pathlib import Path

from deploy.qnx.rpi5.audit.image_audit import (
    PackedImage,
    check_authorization_probe,
    check_bootstrap_signature,
    check_hailo,
    check_multimedia,
    check_policy,
    check_sovd,
    run,
)
from deploy.qnx.rpi5.audit.verify_shell import check_shell


def audit(args, work):
    sdk_host = Path(os.environ["QNX_HOST"])
    sdk_target = Path(os.environ["QNX_TARGET"])
    readelf = sdk_host / "usr/bin/ntoaarch64-readelf"
    root = work / "root"
    root.mkdir()
    inventory = work / "inventory.csv"
    run(sdk_host / "usr/bin/dumpifs", "-V", inventory, "-x", "-r", "-d", root, args.image)
    with inventory.open() as file:
        entries = {"/" + posixpath.join(row[0], row[1]): row for row in csv.reader(file)}
    image = PackedImage(root, entries)
    check_bootstrap_signature(image.file("/proc/boot/procnto-smp-instr"))
    report = ["procnto-smp-instr bootstrap signature verified at the ELF entry point"]

    collection = args.collection_policy is not None
    check_policy(image, args.policy, args.collection_policy, args.collection_config)
    if args.sovd and (collection or not args.multimedia_inventory):
        raise ValueError("SOVD requires an enforced multimedia image")
    extra_elf = check_sovd(image, args.sovd)
    check_authorization_probe(image, args.authorization)
    if args.authorization:
        report.append("Test-only authorization probe verified")
    report.append(f"Packed secpol.bin verified against {args.policy.name}")
    if collection:
        report.append(
            f"Collection baseline verified against {args.collection_policy.name} and {args.collection_config.name}"
        )
    check_hailo(image, args.hailo, collection, args.movenet)
    report.append(f"Hailo variant verified: {args.hailo}")
    review = json.loads(args.review.read_text())
    for path in ("/proc/boot/trial-return.sh", "/bin/trial_button"):
        if (path in image.executables) != args.trial_return or (path in image.entries) != args.trial_return:
            raise ValueError(f"{path}: unexpected trial return configuration")
    if args.trial_return:
        review["scripts"]["/proc/boot/startup-script"] = review["trial_return_startup"]
        report.append("Diagnostic startup with local trial return")
    report.extend(check_shell(image, review, readelf, sdk_target, collection))
    if args.multimedia_inventory:
        multimedia = json.loads(args.multimedia_inventory.read_text())
        report.extend(check_multimedia(image, multimedia, readelf, args.movenet, extra_elf))
    return "\n".join(report) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("review", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--multimedia-inventory", type=Path)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--collection-policy", type=Path)
    parser.add_argument("--collection-config", type=Path)
    parser.add_argument("--hailo", choices=("none", "probe", "live"), required=True)
    parser.add_argument("--movenet", action="store_true")
    parser.add_argument("--trial-return", action="store_true")
    parser.add_argument("--sovd", action="store_true")
    parser.add_argument("--authorization", action="store_true")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory() as work_directory:
            report = audit(args, Path(work_directory))
        args.report.write_text(report)
        shutil.copy(args.image, args.output)
    except ValueError as error:
        parser.exit(1, f"Image audit failed for {args.image}\n{error}\n")


if __name__ == "__main__":
    main()
