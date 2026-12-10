# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Provision checksum-locked QNX archives for Bazel."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib import error, parse, request

ARCHITECTURES = ("x86_64", "aarch64")
EXTENSION = "@@score_bazel_cpp_toolchains+//extensions:gcc.bzl%gcc"
RPI5_EXTENSION = "//deploy/qnx/rpi5:dependencies.bzl%rpi5"
RULE = "@@bazel_tools//tools/build_defs/repo:http.bzl%http_archive"
PACKAGE = "ghcr.io/kitsnet/qnx-sdp"
MEDIA_TYPE = "application/vnd.kitsnet.qnx.sdp.archive.v1"
XZ_MAGIC = b"\xfd7zXZ\x00"
GZIP_MAGIC = b"\x1f\x8b"
PACKAGED_SDP = "qnx_sdp_8_0_5_pkg"
PACKAGED_SDP_PREFIX = "qnx_sdp_805"
PACKAGED_SDP_FILENAME = f"{PACKAGED_SDP_PREFIX}.tar.gz"
GHCR_BLOB = "https://ghcr.io/v2/kitsnet/qnx-sdp/blobs/sha256:"
SOFTWARE_CENTER_INSTALLER = "https://www.qnx.com/download/download/79441/qnx-setup-2.0.4-202501021438-linux.run"
SHA256 = re.compile(r"[0-9a-f]{64}")
DOWNLOAD = re.compile(r"https://www\.qnx\.com/download/download/[0-9]+/(installation_qnx_[A-Za-z0-9_.-]+\.tar\.xz)")
RPI5_DOWNLOAD = re.compile(
    r"https://www\.qnx\.com/download/download/83421/"
    r"(com\.qnx\.qnx800\.target\.pci\.hw\.bcm2712_[0-9.T]+L\.qpkg)"
)
HELPER = Path(__file__).resolve().parents[2] / "third_party/qnx_credential_helper.py"


class UnsupportedMetadata(ValueError):
    pass


class UnsupportedPackagedMetadata(UnsupportedMetadata):
    pass


class TransferError(RuntimeError):
    pass


class RegistryDenied(TransferError):
    pass


def archives_from_lockfile(lockfile, architectures=ARCHITECTURES):
    """Return one archive per hash and retain all trusted URLs and filenames."""
    archives = {}
    try:
        extensions = lockfile["moduleExtensions"]
        specs = extensions[EXTENSION]["general"]["generatedRepoSpecs"]
        if PACKAGED_SDP in specs:
            spec = specs[PACKAGED_SDP]
            try:
                attributes = spec["attributes"]
                digest = attributes["sha256"]
                valid = (
                    spec["repoRuleId"] == RULE
                    and isinstance(digest, str)
                    and SHA256.fullmatch(digest)
                    and attributes["urls"] == [GHCR_BLOB + digest]
                    and attributes["type"] == "tar.gz"
                    and attributes["strip_prefix"] == PACKAGED_SDP_PREFIX
                )
            except (KeyError, TypeError):
                valid = False
            if not valid:
                raise UnsupportedPackagedMetadata(
                    f"packaged QNX SDP must use its checksum-addressed GHCR blob, tar.gz and {PACKAGED_SDP_PREFIX} prefix"
                )
            archives[digest] = {"sha256": digest, "urls": attributes["urls"]}
            sources = []
        else:
            sources = [(specs[f"score_qcc_{arch}_toolchain_pkg"], DOWNLOAD, arch) for arch in architectures]
        if "aarch64" in architectures and RPI5_EXTENSION in extensions:
            pci = extensions[RPI5_EXTENSION]["general"]["generatedRepoSpecs"]["qnx_rpi5_pci"]
            sources.append((pci, RPI5_DOWNLOAD, "Raspberry Pi 5 PCI"))
        for spec, download, name in sources:
            if spec["repoRuleId"] != RULE:
                raise UnsupportedMetadata(f"{name} no longer uses the expected http_archive rule")
            attributes = spec["attributes"]
            sha256, urls = attributes["sha256"], attributes["urls"]
            if not isinstance(sha256, str) or not SHA256.fullmatch(sha256):
                raise UnsupportedMetadata(f"{name} has an invalid SHA-256")
            if (
                not isinstance(urls, list)
                or not urls
                or any(not isinstance(url, str) or not download.fullmatch(url) or len(url) > 240 for url in urls)
            ):
                raise UnsupportedMetadata(f"{name} has an unsupported QNX download URL or filename")
            archive = archives.setdefault(sha256, {"sha256": sha256, "urls": []})
            if packaged_sdk(archive):
                raise UnsupportedPackagedMetadata(
                    "one checksum cannot identify both a packaged SDK and a Download Center archive"
                )
            for url in urls:
                if url not in archive["urls"]:
                    archive["urls"].append(url)
    except (KeyError, TypeError) as exc:
        raise UnsupportedMetadata("missing or malformed QNX toolchain repository specification") from exc
    filenames = {}
    for sha256, archive in archives.items():
        for name in archive_names(archive):
            if filenames.setdefault(name, sha256) != sha256:
                raise UnsupportedMetadata("distinct QNX archives use the same distribution filename")
    return list(archives.values())


def archive_names(archive):
    return list(dict.fromkeys(url.rsplit("/", 1)[1] for url in archive["urls"]))


def packaged_sdk(archive):
    return archive["urls"] == [GHCR_BLOB + archive["sha256"]]


def verify(path, archive):
    magic = GZIP_MAGIC if packaged_sdk(archive) else XZ_MAGIC
    with path.open("rb") as stream:
        if stream.read(len(magic)) != magic:
            return False
        stream.seek(0)
        return hashlib.file_digest(stream, "sha256").hexdigest() == archive["sha256"]


def local_archive(archive, repository_cache, distdir):
    checksum = archive["sha256"]
    candidates = [distdir / name for name in archive_names(archive)]
    if packaged_sdk(archive):
        candidates.append(distdir / PACKAGED_SDP_FILENAME)
    candidates.append(repository_cache / "content_addressable/sha256" / checksum / "file")
    for path in candidates:
        if path.is_file():
            if verify(path, archive):
                print(f"Verified local SDK ({path.stat().st_size} bytes): {path.name}", flush=True)
                return path
            print(f"::warning::Ignoring a local SDK with the wrong checksum: {path.name}", flush=True)
    return None


def retry(label, operation, exceptions=(TransferError,)):
    start = time.monotonic()
    for attempt in range(1, 4):
        try:
            result = operation()
            print(f"{label}: {time.monotonic() - start:.1f}s", flush=True)
            return result
        except RegistryDenied:
            raise
        except exceptions as exc:
            if attempt == 3:
                raise TransferError(f"{label} failed after {attempt} attempts: {exc}") from exc
            print(f"::warning::{label}, attempt {attempt}: {exc}", flush=True)
            time.sleep(2**attempt)


class Registry:
    def __init__(self, config):
        self.config = config
        self.authenticated = False

    def _oras(self, args, *, cwd=None, token=None, timeout=600, missing_ok=False):
        # Copies here read a local OCI layout and authenticate only at the destination.
        config_flag = "--to-registry-config" if args[0] == "cp" else "--registry-config"
        try:
            result = subprocess.run(
                ["oras", *args, config_flag, str(self.config)],
                cwd=cwd,
                input=token,
                text=True,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise TransferError(f"ORAS {args[0]} timed out after {timeout}s") from exc
        if result.returncode:
            diagnostic = result.stderr.lower()
            status_match = re.search(
                r"\b(?:response status code|unexpected status(?: code)?)\s*:?\s*([45][0-9]{2})\b", diagnostic
            )
            status = status_match[1] if status_match else None
            auth_errors = (
                "unauthorized",
                "access denied",
                "denied:",
                "authentication required",
                "basic credential not found",
            )
            missing_codes = (
                "manifest unknown",
                "manifest_unknown",
                "name unknown",
                "name_unknown",
                f"{args[-1].lower()}: not found",
            )
            failure = f"ORAS {args[0]} failed (exit {result.returncode})"
            # Report diagnostic categories without forwarding URLs, headers or registry response bodies.
            if status in {"401", "403"} or (status is None and any(reason in diagnostic for reason in auth_errors)):
                detail = f" (HTTP {status})" if status else ""
                raise RegistryDenied(f"{failure}: registry access denied{detail}")
            if missing_ok and status in {None, "404"} and any(code in diagnostic for code in missing_codes):
                return None
            if status:
                raise TransferError(f"{failure}: HTTP {status}")
            if diagnostic.partition("\n")[0].strip() == f"error: unknown flag: {config_flag}":
                raise TransferError(f"{failure}: unknown flag: {config_flag}")
            for reason in (
                "connection refused",
                "connection reset",
                "no such host",
                "i/o timeout",
                "context deadline exceeded",
                "certificate signed by unknown authority",
                "no such file or directory",
                "invalid reference",
            ):
                if reason in diagnostic:
                    raise TransferError(f"{failure}: {reason}")
            raise TransferError(failure)
        return result.stdout

    def login(self):
        username, token = os.environ.get("GHCR_USERNAME"), os.environ.get("GHCR_TOKEN")
        if not username or not token:
            raise TransferError("registry credentials unavailable")
        retry(
            "GHCR login",
            lambda: self._oras(
                ["login", "ghcr.io", "--username", username, "--password-stdin"], token=token, timeout=30
            ),
            (TransferError, OSError),
        )
        self.authenticated = True

    def manifest(self, checksum):
        if not self.authenticated:
            self.login()

        def lookup():
            descriptor = self._oras(
                ["manifest", "fetch", "--descriptor", f"{PACKAGE}:sha256-{checksum}"], timeout=30, missing_ok=True
            )
            if descriptor is None:
                return None
            digest = json.loads(descriptor)["digest"]
            if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
                raise TransferError("invalid GHCR manifest digest")
            manifest = json.loads(self._oras(["manifest", "fetch", f"{PACKAGE}@{digest}"], timeout=30))
            layers = manifest["layers"]
            if len(layers) != 1 or layers[0]["digest"] != f"sha256:{checksum}" or layers[0]["mediaType"] != MEDIA_TYPE:
                raise TransferError("GHCR manifest does not describe the required SDK archive")
            return digest

        return retry(
            "GHCR manifest lookup",
            lookup,
            (TransferError, OSError, ValueError, KeyError, TypeError),
        )

    def pull(self, manifest, archive, destination):
        # The immutable manifest has already been checked. Fetch its one blob by
        # digest and choose the local filename from the lockfile, not the registry.
        checksum = archive["sha256"]

        def fetch():
            destination.unlink(missing_ok=True)
            self._oras(["blob", "fetch", f"{PACKAGE}@sha256:{checksum}", "--output", str(destination)])
            if not verify(destination, archive):
                raise TransferError("downloaded GHCR archive has the wrong checksum")

        retry(f"GHCR SDK transfer ({manifest})", fetch, (TransferError, OSError))

    def _upload_untagged(self, path, layer, annotation):
        # GHCR can deny a pull before the first package version exists. A
        # digest-only copy can initialize the package without changing any tag.
        with tempfile.TemporaryDirectory(dir=path.parent) as temp:
            layout = Path(temp) / "sdk"
            self._oras(
                [
                    "push",
                    "--oci-layout",
                    "--artifact-type",
                    MEDIA_TYPE,
                    "--annotation",
                    annotation,
                    f"{layout}:sdk",
                    layer,
                ],
                cwd=path.parent,
            )
            descriptor = json.loads(self._oras(["manifest", "fetch", "--oci-layout", "--descriptor", f"{layout}:sdk"]))
            digest = descriptor["digest"]
            self._oras(["cp", "--from-oci-layout", f"{layout}@{digest}", PACKAGE])
            return digest

    def push(self, archive, path):
        checksum = archive["sha256"]
        tag = f"sha256-{checksum}"
        layer = f"{path.name}:{MEDIA_TYPE}"
        annotation = "org.opencontainers.image.source=https://github.com/kitsnet/score-vision-demo"

        def publish():
            # Recheck on retries in case a previous request committed its manifest.
            try:
                current = self.manifest(checksum)
            except RegistryDenied:
                digest = self._upload_untagged(path, layer, annotation)
                if self.manifest(checksum) is None:
                    self._oras(["tag", f"{PACKAGE}@{digest}", tag])
            else:
                if current is None:
                    self._oras(
                        ["push", "--artifact-type", MEDIA_TYPE, "--annotation", annotation, f"{PACKAGE}:{tag}", layer],
                        cwd=path.parent,
                    )
            if self.manifest(checksum) is None:
                raise TransferError("published SDK manifest is not visible")

        retry("GHCR SDK publication", publish, (TransferError, OSError))


def qnx_download_url(url):
    return url == SOFTWARE_CENTER_INSTALLER or DOWNLOAD.fullmatch(url) or RPI5_DOWNLOAD.fullmatch(url)


class QnxRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        original = req.full_url.replace("https://support7.qnx.com/", "https://www.qnx.com/", 1)
        support = original.replace("https://www.qnx.com/", "https://support7.qnx.com/", 1)
        pci = RPI5_DOWNLOAD.fullmatch(original)
        if qnx_download_url(original) and newurl in {original, support}:
            return super().redirect_request(req, fp, code, msg, headers, newurl)
        if pci:
            redirected = parse.urlsplit(newurl)
            path = rf"/[0-9]+/83421/{re.escape(pci[1])}"
            if (
                redirected.scheme == "https"
                and redirected.netloc == "fusion.qnx.com"
                and re.fullmatch(path, redirected.path)
            ):
                return super().redirect_request(req, fp, code, msg, headers, newurl)
        raise TransferError("QNX SDK redirected outside the allowed download origins or archive path")


def fetch_qnx(url, destination):
    if not qnx_download_url(url):
        raise TransferError("QNX download URL is outside the allowlist")
    credentials_in_env = os.environ.get("SCORE_QNX_USER") and os.environ.get("SCORE_QNX_PASSWORD")
    if not credentials_in_env and not (Path.home() / ".netrc").is_file():
        raise TransferError("myQNX download credentials unavailable")

    helper = subprocess.run(
        [sys.executable, str(HELPER)],
        input=json.dumps({"uri": url}),
        text=True,
        capture_output=True,
        timeout=60,
        check=False,
    )
    if helper.returncode:
        raise TransferError("myQNX credential helper did not obtain a session cookie")
    try:
        cookie = json.loads(helper.stdout)["headers"]["Cookie"][0]
    except (ValueError, KeyError, TypeError, IndexError):
        raise TransferError("myQNX credential helper returned malformed session data") from None
    opener = request.build_opener(QnxRedirect())
    deadline = time.monotonic() + 600
    with opener.open(request.Request(url, headers={"Cookie": cookie}), timeout=45) as response:
        with destination.open("wb") as stream:
            while chunk := response.read(1024 * 1024):
                if time.monotonic() > deadline:
                    raise TransferError("QNX transfer exceeded 600 seconds")
                stream.write(chunk)


def download_qnx(archive, destination):
    def download(url):
        fetch_qnx(url, destination)
        if not verify(destination, archive):
            raise TransferError("myQNX download has the wrong checksum (check entitlement and Download Center terms)")

    for url in archive["urls"]:
        try:
            retry(
                "Authenticated QNX SDK transfer",
                lambda: download(url),
                (TransferError, OSError, error.HTTPError, subprocess.TimeoutExpired),
            )
            return
        except TransferError as exc:
            print(f"::warning::{exc}", flush=True)
    raise TransferError("all authenticated QNX SDK downloads failed")


def stage_archive(source, destination):
    if source == destination:
        return
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        staging = Path(temp) / destination.name
        try:
            os.link(source, staging)
        except OSError:
            shutil.copyfile(source, staging)
        staging.replace(destination)


def provision(archive, repository_cache, distdir, registry, *, publish=False):
    if publish and registry is None:
        raise TransferError("registry credentials unavailable")
    checksum = archive["sha256"]
    names = archive_names(archive)
    source = local_archive(archive, repository_cache, distdir)
    if source is not None and not publish:
        for name in names:
            stage_archive(source, distdir / name)
        return
    manifest = None
    if registry:
        try:
            manifest = registry.manifest(checksum)
            if manifest:
                print(f"GHCR SDK manifest: {manifest}", flush=True)
                if publish:
                    return
            else:
                print(f"GHCR SDK tag missing: sha256-{checksum}", flush=True)
        except RegistryDenied as exc:
            if publish:
                if not registry.authenticated:
                    raise
                print(f"{exc}. Attempting digest-only package initialization.", flush=True)
            else:
                print(f"::warning::{exc}", flush=True)
        except TransferError as exc:
            if publish:
                raise
            print(f"::warning::{exc}", flush=True)

    with tempfile.TemporaryDirectory(dir=distdir) as temp:
        incoming = Path(temp) / (PACKAGED_SDP_FILENAME if packaged_sdk(archive) else names[0])
        if source is None and manifest:
            try:
                registry.pull(manifest, archive, incoming)
                source = incoming
            except TransferError as exc:
                print(f"::warning::{exc}", flush=True)
        if source is None:
            if packaged_sdk(archive):
                raise TransferError(
                    f"packaged QNX SDP sha256-{checksum} is unavailable. "
                    f"Stage the verified {PACKAGED_SDP_FILENAME} locally or seed {PACKAGE} from main"
                )
            download_qnx(archive, incoming)
            source = incoming
        if not verify(source, archive):
            raise TransferError("SDK checksum verification failed before staging or publication")
        print(f"Verified SDK sha256-{checksum}: {source.stat().st_size} bytes", flush=True)
        if publish:
            stage_archive(source, incoming)
            registry.push(archive, incoming)
        else:
            for name in names:
                stage_archive(source, distdir / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["matrix", "publish", "stage", "checksums"])
    parser.add_argument("lockfile", type=Path)
    parser.add_argument("--architecture", choices=ARCHITECTURES, action="append")
    parser.add_argument("--checksum")
    parser.add_argument("--repository-cache", type=Path, default=Path.home() / ".cache/bazel/repository_cache")
    parser.add_argument("--distdir", type=Path)
    args = parser.parse_args()
    try:
        archives = archives_from_lockfile(json.loads(args.lockfile.read_text()), args.architecture or ARCHITECTURES)
    except (UnsupportedMetadata, OSError, ValueError) as exc:
        if args.command == "stage" and isinstance(exc, UnsupportedPackagedMetadata):
            print(f"::error::Packaged SDK metadata is unsupported ({exc}).", file=sys.stderr)
            return 1
        print(f"::warning::QNX SDK metadata unavailable ({exc}).", file=sys.stderr)
        archives = []

    if args.command == "matrix":
        print(json.dumps({"include": [{"sha256": item["sha256"]} for item in archives]}))
        return
    if args.command == "checksums":
        if not archives:
            sys.exit(1)
        for item in archives:
            print(item["sha256"])
        return

    publish = args.command == "publish"
    if publish:
        archives = [item for item in archives if item["sha256"] == args.checksum]
        if not archives:
            print("::error::No supported QNX SDK archive matches the requested checksum.", file=sys.stderr)
            return 1
    if not archives:
        return

    args.distdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        registry = Registry(Path(temp) / "registry.json") if os.environ.get("GHCR_TOKEN") else None
        for archive in archives:
            try:
                provision(archive, args.repository_cache, args.distdir, registry, publish=publish)
            except (OSError, TransferError) as exc:
                if publish:
                    print(f"::error::SDK publication failed ({exc}).", file=sys.stderr)
                    return 1
                if packaged_sdk(archive):
                    print(f"::error::Packaged SDK staging failed ({exc}).", file=sys.stderr)
                    return 1
                print(
                    f"::warning::SDK provisioning failed ({exc}). Bazel authenticated download remains available.",
                    flush=True,
                )


if __name__ == "__main__":
    sys.exit(main())
