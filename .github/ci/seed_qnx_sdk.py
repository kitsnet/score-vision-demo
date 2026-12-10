# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Reproduce and seed the one reviewed Software Center SDK archive."""

import argparse
import base64
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib import error

import qnx_sdk

SDK_SHA256 = "a5cbeb787306436900f94b04110cbcf25575a0d96a8e5cba7a17b47dd8a494fe"
SDK_ARCHIVE = {"sha256": SDK_SHA256, "urls": [qnx_sdk.GHCR_BLOB + SDK_SHA256]}
INSTALLER_SHA256 = "5695a0ec8a1fd91840753b2cba86a9325f6052d4f69c757166cc61b09bcbe507"
RECIPE = "https://raw.githubusercontent.com/eclipse-score/qnx_sdp/b134b60dac6c0e057a793d89c0b5b7c473e196bb"
PATCHSET = "patchsets/8.0.5/patchset_1.plist"
PATCHSET_SHA256 = "9404e93187417c8e3c85947ef953e57a79978b68a6cb76b2ccd733d3151caeb4"
BUILD_TEMPLATE = "templates/sdp/BUILD.template"
BUILD_SHA256 = "02d9114184976d0b4f0cf5baf9af69c3f45b1279a818ee2cf4c2a9aff4b00b63"
GIB = 1024**3


def require_space(directory, minimum_gib, phase):
    free = shutil.disk_usage(directory).free
    print(f"Runner storage before {phase}: {free / GIB:.1f} GiB free, {minimum_gib} GiB required", flush=True)
    if free < minimum_gib * GIB:
        raise qnx_sdk.TransferError(f"insufficient runner storage for {phase}")


def quiet_run(command, env, phase, timeout, *, cwd, stdout=subprocess.DEVNULL):
    # QSC can echo credentials or license details. Keep its process output and
    # exceptions containing command-line arguments out of Actions logs.
    try:
        result = subprocess.run(
            command,
            env=env,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise qnx_sdk.TransferError(f"{phase} timed out after {timeout}s") from None
    if result.returncode:
        raise qnx_sdk.TransferError(f"{phase} failed (exit {result.returncode})")


def verify_input(path, checksum, label):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != checksum:
            raise qnx_sdk.TransferError(f"{label} checksum mismatch")


def download_installer(path):
    try:
        qnx_sdk.fetch_qnx(qnx_sdk.SOFTWARE_CENTER_INSTALLER, path)
    except error.HTTPError as exc:
        raise qnx_sdk.TransferError(f"Software Center installer download returned HTTP {exc.code}") from None
    except (OSError, subprocess.TimeoutExpired):
        raise qnx_sdk.TransferError("Software Center installer download failed or timed out") from None


def generate(destination):
    username, password = os.environ.get("SCORE_QNX_USER"), os.environ.get("SCORE_QNX_PASSWORD")
    encoded_license = os.environ.pop("SCORE_QNX_LICENSE", None)
    if not all((username, password, encoded_license)):
        raise qnx_sdk.TransferError("configure SCORE_QNX_USER, SCORE_QNX_PASSWORD and SCORE_QNX_LICENSE in sdk-publish")
    try:
        license_bytes = base64.b64decode("".join(encoded_license.split()), validate=True)
    except ValueError:
        raise qnx_sdk.TransferError(
            "SCORE_QNX_LICENSE must contain the base64-encoded activated client license"
        ) from None
    if not license_bytes:
        raise qnx_sdk.TransferError("SCORE_QNX_LICENSE decoded to an empty file")

    destination.mkdir(mode=0o700)
    require_space(destination, 8, "Software Center installation")
    with tempfile.TemporaryDirectory(dir=destination) as temp:
        work = Path(temp)
        home, tmp = work / "home", work / "tmp"
        license_file = home / ".qnx/license/licenses"
        license_file.parent.mkdir(parents=True, mode=0o700)
        license_file.touch(mode=0o600)
        license_file.write_bytes(license_bytes)
        tmp.mkdir(mode=0o700)
        env = {"PATH": os.environ["PATH"], "HOME": str(home), "TMPDIR": str(tmp), "LANG": "C.UTF-8", "TZ": "UTC"}
        qsc_env = {**env, "JAVA_TOOL_OPTIONS": f'-Duser.home="{home}"'}
        pack_env = {**env, "LC_ALL": "C"}
        quiet_run(
            [
                "bash",
                "-o",
                "pipefail",
                "-c",
                """
                [[ $(tar --version) == $'tar (GNU tar) 1.35\n'* && $(gzip --version) == $'gzip 1.12\n'* ]]
            """,
            ],
            pack_env,
            "Archive tool version check (requires GNU tar 1.35 and gzip 1.12)",
            10,
            cwd=work,
        )

        installer = work / "qnx-software-center.run"
        qnx_sdk.retry(
            "Authenticated Software Center installer transfer",
            lambda: download_installer(installer),
        )
        verify_input(installer, INSTALLER_SHA256, "Software Center installer")
        installer.chmod(0o700)
        quiet_run(
            [installer, "--nox11", "force-override", "disable-auto-start", "agree-to-license-terms", str(work)],
            qsc_env,
            "Software Center setup",
            300,
            cwd=work,
        )
        installer.unlink()

        patchset, build = work / "patchset_1.plist", work / "BUILD.template"
        for path, relative, checksum in ((patchset, PATCHSET, PATCHSET_SHA256), (build, BUILD_TEMPLATE, BUILD_SHA256)):
            quiet_run(
                [
                    "curl",
                    "--disable",
                    "--fail",
                    "--silent",
                    "--proto",
                    "=https",
                    "--retry",
                    "2",
                    "--max-time",
                    "60",
                    "--output",
                    path,
                    f"{RECIPE}/{relative}",
                ],
                env,
                f"pinned recipe download ({path.name})",
                190,
                cwd=work,
            )
            verify_input(path, checksum, path.name)

        sdk = work / qnx_sdk.PACKAGED_SDP_PREFIX
        qsc = work / "qnxsoftwarecenter/qnxsoftwarecenter_clt"
        print("Installing the pinned SDP 8.0.5 patch set with Software Center", flush=True)
        try:
            quiet_run(
                [
                    qsc,
                    "-myqnx.user",
                    username,
                    "-myqnx.password",
                    password,
                    "-mirrorBaseline",
                    "qnx800",
                    "-destination",
                    sdk,
                    "-importAndInstall",
                    patchset,
                ],
                qsc_env,
                "Software Center patch set installation",
                1200,
                cwd=qsc.parent,
            )
        except qnx_sdk.TransferError as exc:
            raise qnx_sdk.TransferError(
                f"{exc}. Check myQNX access, patch set entitlement and license activation"
            ) from None

        require_space(destination, 3, "archive generation and possible OCI layout")
        shutil.copyfile(build, sdk / "BUILD.bazel").chmod(0o644)
        archive = work / qnx_sdk.PACKAGED_SDP_FILENAME
        with archive.open("wb") as stream:
            quiet_run(
                [
                    "bash",
                    "-o",
                    "pipefail",
                    "-c",
                    """
                    tar --sort=name --format=gnu --mtime=@0 --owner=0 --group=0 --numeric-owner \
                        -cf - "$1/BUILD.bazel" "$1/host" "$1/target" | gzip -n -1
                """,
                    "pack-sdk",
                    sdk.name,
                ],
                pack_env,
                "SDK archive generation",
                600,
                cwd=work,
                stdout=stream,
            )
        if not qnx_sdk.verify(archive, SDK_ARCHIVE):
            raise qnx_sdk.TransferError(f"SDK archive checksum mismatch (expected sha256-{SDK_SHA256})")
        archive = archive.replace(destination / archive.name)
        print(f"Generated and verified SDK sha256-{SDK_SHA256} ({archive.stat().st_size} bytes)", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "generate", "publish"))
    parser.add_argument("staging_dir", type=Path)
    args = parser.parse_args()
    directory = args.staging_dir.resolve()
    try:
        if args.command == "generate":
            os.umask(0o022)
            generate(directory)
            return 0
        with tempfile.TemporaryDirectory() as temp:
            registry = qnx_sdk.Registry(Path(temp) / "registry.json")
            if args.command == "check":
                try:
                    present = bool(registry.manifest(SDK_SHA256))
                except qnx_sdk.RegistryDenied:
                    if not registry.authenticated:
                        raise
                    present = False
                if present:
                    print(f"GHCR already contains the verified SDK manifest for sha256-{SDK_SHA256}")
                with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
                    print(f"present={str(present).lower()}", file=output)
            else:
                archive = directory / qnx_sdk.PACKAGED_SDP_FILENAME
                if not archive.is_file() or not qnx_sdk.verify(archive, SDK_ARCHIVE):
                    raise qnx_sdk.TransferError(f"publication requires the verified SDK archive sha256-{SDK_SHA256}")
                registry.push(SDK_ARCHIVE, archive)
        return 0
    except qnx_sdk.TransferError as exc:
        print(f"::error::{exc}", file=sys.stderr)
    except OSError as exc:
        print(f"::error::SDK {args.command} failed with an I/O error (errno {exc.errno})", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
