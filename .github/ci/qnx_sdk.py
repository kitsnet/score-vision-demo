"""Provision original QNX archives for Bazel from checksum-addressed GHCR packages."""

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
from urllib import error, request

ARCHITECTURES = ("x86_64", "aarch64")
EXTENSION = "@@score_bazel_cpp_toolchains+//extensions:gcc.bzl%gcc"
RULE = "@@bazel_tools//tools/build_defs/repo:http.bzl%http_archive"
PACKAGE = "ghcr.io/kitsnet/qnx-sdp"
MEDIA_TYPE = "application/vnd.kitsnet.qnx.sdp.archive.v1"
XZ_MAGIC = b"\xfd7zXZ\x00"
SHA256 = re.compile(r"[0-9a-f]{64}")
DOWNLOAD = re.compile(r"https://www\.qnx\.com/download/download/[0-9]+/(installation_qnx_[A-Za-z0-9_.-]+\.tar\.xz)")
HELPER = Path(__file__).resolve().parents[2] / "third_party/qnx_credential_helper.py"


class UnsupportedMetadata(ValueError):
    pass


class TransferError(RuntimeError):
    pass


class RegistryDenied(TransferError):
    pass


def archives_from_lockfile(lockfile, architectures=ARCHITECTURES):
    """Return one archive per hash and retain all trusted URLs and filenames."""
    archives = {}
    try:
        specs = lockfile["moduleExtensions"][EXTENSION]["general"]["generatedRepoSpecs"]
        for architecture in architectures:
            spec = specs[f"score_qcc_{architecture}_toolchain_pkg"]
            if spec["repoRuleId"] != RULE:
                raise UnsupportedMetadata(f"{architecture} no longer uses the expected http_archive rule")
            attributes = spec["attributes"]
            sha256, urls = attributes["sha256"], attributes["urls"]
            if not isinstance(sha256, str) or not SHA256.fullmatch(sha256):
                raise UnsupportedMetadata(f"{architecture} has an invalid SHA-256")
            if (
                not isinstance(urls, list)
                or not urls
                or any(not isinstance(url, str) or not DOWNLOAD.fullmatch(url) or len(url) > 240 for url in urls)
            ):
                raise UnsupportedMetadata(f"{architecture} has an unsupported QNX download URL or filename")
            archive = archives.setdefault(sha256, {"sha256": sha256, "urls": []})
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


def verify(path, checksum):
    with path.open("rb") as stream:
        if stream.read(len(XZ_MAGIC)) != XZ_MAGIC:
            return False
        stream.seek(0)
        return hashlib.file_digest(stream, "sha256").hexdigest() == checksum


def local_archive(archive, repository_cache, distdir):
    checksum = archive["sha256"]
    candidates = [distdir / name for name in archive_names(archive)]
    candidates.append(repository_cache / "content_addressable/sha256" / checksum / "file")
    for path in candidates:
        if path.is_file():
            if verify(path, checksum):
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
        result = subprocess.run(
            ["oras", *args, "--registry-config", str(self.config)],
            cwd=cwd,
            input=token,
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        if result.returncode:
            diagnostic = result.stderr.lower()
            if "unauthorized" in diagnostic or "denied" in diagnostic or "403" in diagnostic:
                raise RegistryDenied("registry access denied")
            missing_codes = ("manifest unknown", "manifest_unknown", "name unknown", "name_unknown", ": not found")
            if missing_ok and any(code in diagnostic for code in missing_codes):
                return None
            raise TransferError(f"ORAS {args[0]} failed (exit {result.returncode})")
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
            (TransferError, OSError, subprocess.TimeoutExpired),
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
            (TransferError, OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError),
        )

    def pull(self, manifest, checksum, destination):
        # The immutable manifest has already been checked. Fetch its one blob by
        # digest and choose the local filename from the lockfile, not the registry.
        def fetch():
            destination.unlink(missing_ok=True)
            self._oras(["blob", "fetch", f"{PACKAGE}@sha256:{checksum}", "--output", str(destination)])
            if not verify(destination, checksum):
                raise TransferError("downloaded GHCR archive has the wrong checksum")

        retry(f"GHCR SDK transfer ({manifest})", fetch, (TransferError, OSError, subprocess.TimeoutExpired))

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

        retry("GHCR SDK publication", publish, (TransferError, OSError, subprocess.TimeoutExpired))


class QnxRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        original = req.full_url.replace("https://support7.qnx.com/", "https://www.qnx.com/", 1)
        support = original.replace("https://www.qnx.com/", "https://support7.qnx.com/", 1)
        if not DOWNLOAD.fullmatch(original) or newurl not in {original, support}:
            raise TransferError("QNX SDK redirected outside the allowed download origins or archive path")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_qnx(archive, destination):
    credentials_in_env = os.environ.get("SCORE_QNX_USER") and os.environ.get("SCORE_QNX_PASSWORD")
    if not credentials_in_env and not (Path.home() / ".netrc").is_file():
        raise TransferError("myQNX download credentials unavailable")

    def download(url):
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
        cookie = json.loads(helper.stdout)["headers"]["Cookie"][0]
        opener = request.build_opener(QnxRedirect())
        deadline = time.monotonic() + 600
        with opener.open(request.Request(url, headers={"Cookie": cookie}), timeout=45) as response:
            with destination.open("wb") as stream:
                while chunk := response.read(1024 * 1024):
                    if time.monotonic() > deadline:
                        raise TransferError("QNX transfer exceeded 600 seconds")
                    stream.write(chunk)
        if not verify(destination, archive["sha256"]):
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
    checksum = archive["sha256"]
    names = archive_names(archive)
    source = local_archive(archive, repository_cache, distdir)
    if source is not None and not publish:
        for name in names:
            stage_archive(source, distdir / name)
        return
    manifest = None
    registry_missing = False
    if registry:
        try:
            manifest = registry.manifest(checksum)
            registry_missing = manifest is None
            if manifest:
                print(f"GHCR SDK manifest: {manifest}", flush=True)
                if publish:
                    return
            else:
                print(f"GHCR SDK tag missing: sha256-{checksum}", flush=True)
        except RegistryDenied as exc:
            if publish and registry.authenticated:
                registry_missing = True
                print("GHCR lookup denied; will attempt digest-only package initialization.", flush=True)
            else:
                print(f"::warning::{exc}", flush=True)
        except TransferError as exc:
            print(f"::warning::{exc}", flush=True)
    if publish and not registry_missing:
        return

    with tempfile.TemporaryDirectory(dir=distdir) as temp:
        incoming = Path(temp) / names[0]
        if source is None and manifest:
            try:
                registry.pull(manifest, checksum, incoming)
                source = incoming
            except TransferError as exc:
                print(f"::warning::{exc}", flush=True)
        if source is None:
            download_qnx(archive, incoming)
            source = incoming
        if not verify(source, checksum):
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
        print(
            f"::warning::QNX SDK metadata unavailable ({exc}). Bazel authenticated download remains available.",
            file=sys.stderr,
        )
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

    if args.command == "publish":
        archives = [item for item in archives if item["sha256"] == args.checksum]
    if not archives:
        return

    args.distdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        registry = Registry(Path(temp) / "registry.json") if os.environ.get("GHCR_TOKEN") else None
        for archive in archives:
            try:
                provision(archive, args.repository_cache, args.distdir, registry, publish=args.command == "publish")
            except (OSError, TransferError) as exc:
                print(
                    f"::warning::SDK provisioning failed ({exc}). Bazel authenticated download remains available.",
                    flush=True,
                )


if __name__ == "__main__":
    main()
