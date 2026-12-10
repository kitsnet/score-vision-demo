# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Pack the reviewed QNX Raspberry Pi multimedia files for a Bazel distdir."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
from urllib.request import urlretrieve

PACKAGES = Path(__file__).with_name("packages.json")
BUNDLE = "qnx_rpi5_multimedia_805.tar.gz"


def verify(path, expected):
    with path.open("rb") as stream:
        actual = hashlib.file_digest(stream, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"{path.name}: expected SHA-256 {expected}, found {actual}")
    return actual


def acquire(package, sources, downloads):
    name = package["archive"]
    archive = next((source / name for source in sources if (source / name).is_file()), downloads / name)
    if not archive.is_file():
        if "url" not in package:
            raise ValueError(f"Download {package['software_center']} with the entitled QNX Software Center account")
        print(f"Downloading {name}", flush=True)
        urlretrieve(package["url"], archive)
    verify(archive, package["sha256"])
    return archive


def extract(archive, mapping, work):
    # APK v2 has separate gzip members for signature, control and data. GNU
    # tar's --ignore-zeros reaches the data member. Only listed files are read.
    if archive.suffix == ".apk":
        args = ["tar", "--warning=no-unknown-keyword", "-xOizf"]
        for source, destination in mapping.items():
            output = work / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("wb") as stream:
                subprocess.run([*args, str(archive), source], stdout=stream, check=True)
        return
    with tarfile.open(archive, "r:xz") as files:
        for source, destination in mapping.items():
            member = files.getmember(source)
            if not member.isfile():
                raise ValueError(f"{archive.name}: expected a regular file at {source}")
            output = work / destination
            output.parent.mkdir(parents=True, exist_ok=True)
            with files.extractfile(member) as stream:
                output.write_bytes(stream.read())


def pack(work, output):
    # Normalize ordering, owner, modes and timestamps. Pin the compressed
    # bytes with the same GNU gzip convention as the shared SDK.
    with tempfile.TemporaryFile() as raw:
        with tarfile.open(fileobj=raw, mode="w", format=tarfile.GNU_FORMAT) as archive:
            for path in sorted(work.rglob("*")):
                if path.is_file():
                    info = tarfile.TarInfo(path.relative_to(work).as_posix())
                    info.mode = 0o644
                    info.size = path.stat().st_size
                    with path.open("rb") as stream:
                        archive.addfile(info, stream)
        raw.seek(0)
        with output.open("wb") as stream:
            subprocess.run(["gzip", "-n", "-1"], stdin=raw, stdout=stream, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distdir", type=Path, required=True)
    parser.add_argument("--archives", type=Path, help="Local package directory, including pre-downloaded APKs")
    parser.add_argument("--qsc-cache", type=Path, default=Path.home() / ".qnx/swupdate/cache/binary")
    args = parser.parse_args()
    args.distdir.mkdir(parents=True, exist_ok=True)
    sources = [directory for directory in (args.archives, args.qsc_cache) if directory is not None]
    os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(dir=args.distdir) as directory:
            work = Path(directory)
            payload = work / "payload"
            downloads = work / "downloads"
            downloads.mkdir()
            inventory = json.loads(PACKAGES.read_text())
            for package in inventory["packages"]:
                archive = acquire(package, sources, downloads)
                extract(archive, package["files"], payload)
            output = work / BUNDLE
            pack(payload, output)
            digest = verify(output, inventory["bundle_sha256"])
            blob = work / f"sha256:{digest}"
            os.link(output, blob)
            output.replace(args.distdir / BUNDLE)
            blob.replace(args.distdir / blob.name)
            print(f"{digest}  {args.distdir / BUNDLE}")
    except (OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Multimedia staging failed: {error}\n")


if __name__ == "__main__":
    main()
