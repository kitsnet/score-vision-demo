# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

import copy
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from urllib.request import Request
from unittest.mock import Mock, patch

import qnx_sdk


DATA = qnx_sdk.XZ_MAGIC + b"original sdk archive"
CHECKSUM = hashlib.sha256(DATA).hexdigest()
FILENAME = "installation_qnx_example.tar.xz"
URL = f"https://www.qnx.com/download/download/42/{FILENAME}"
ARCHIVE = {"sha256": CHECKSUM, "urls": [URL]}
PACKAGED_DATA = qnx_sdk.GZIP_MAGIC + b"packaged sdk archive"
PACKAGED_CHECKSUM = hashlib.sha256(PACKAGED_DATA).hexdigest()
PACKAGED_URL = qnx_sdk.GHCR_BLOB + PACKAGED_CHECKSUM
PACKAGED_ARCHIVE = {"sha256": PACKAGED_CHECKSUM, "urls": [PACKAGED_URL]}
PCI_FILENAME = "com.qnx.qnx800.target.pci.hw.bcm2712_3.0.0.03044T202509231229L.qpkg"
PCI_URL = f"https://www.qnx.com/download/download/83421/{PCI_FILENAME}"


def lockfile():
    spec = {"repoRuleId": qnx_sdk.RULE, "attributes": {"urls": [URL], "sha256": CHECKSUM}}
    repos = {f"score_qcc_{arch}_toolchain_pkg": copy.deepcopy(spec) for arch in qnx_sdk.ARCHITECTURES}
    return {"moduleExtensions": {qnx_sdk.EXTENSION: {"general": {"generatedRepoSpecs": repos}}}}, repos


def packaged_lockfile():
    data, repos = lockfile()
    repos.clear()
    attributes = {"urls": [PACKAGED_URL], "sha256": PACKAGED_CHECKSUM, "type": "tar.gz", "strip_prefix": "qnx_sdp_805"}
    repos[qnx_sdk.PACKAGED_SDP] = {"repoRuleId": qnx_sdk.RULE, "attributes": attributes}
    return data, attributes


class MetadataTest(unittest.TestCase):
    def test_shared_sdk_uses_only_the_pinned_private_blob(self):
        data, attributes = packaged_lockfile()
        for arch in (None, ["x86_64"], ["aarch64"]):
            self.assertEqual(qnx_sdk.archives_from_lockfile(data, arch or qnx_sdk.ARCHITECTURES), [PACKAGED_ARCHIVE])
        for invalid_url in (
            PACKAGED_URL[:-64] + CHECKSUM,
            PACKAGED_URL.replace("/kitsnet/", "/eclipse-score/"),
            PACKAGED_URL + "?extra=true",
        ):
            attributes["urls"] = [invalid_url]
            with self.assertRaises(qnx_sdk.UnsupportedMetadata):
                qnx_sdk.archives_from_lockfile(data)

    def test_shared_sdk_cannot_share_a_checksum_with_an_official_archive(self):
        data, _ = packaged_lockfile()
        pci = {"sha256": PACKAGED_CHECKSUM, "urls": [PCI_URL]}
        data["moduleExtensions"][qnx_sdk.RPI5_EXTENSION] = {
            "general": {"generatedRepoSpecs": {"qnx_rpi5_pci": {"repoRuleId": qnx_sdk.RULE, "attributes": pci}}}
        }
        with self.assertRaises(qnx_sdk.UnsupportedPackagedMetadata):
            qnx_sdk.archives_from_lockfile(data)

    def test_extract_deduplicate_and_preserve_aliases(self):
        data, repos = lockfile()
        alias = URL.replace("example", "alternate")
        repos["score_qcc_aarch64_toolchain_pkg"]["attributes"]["urls"] = [alias]
        self.assertEqual(qnx_sdk.archives_from_lockfile(data), [{"sha256": CHECKSUM, "urls": [URL, alias]}])
        self.assertEqual(qnx_sdk.archives_from_lockfile(data, ["aarch64"])[0]["urls"], [alias])

    def test_distinct_archives(self):
        data, repos = lockfile()
        repos["score_qcc_aarch64_toolchain_pkg"]["attributes"] = {
            "urls": [URL.replace("example", "different")],
            "sha256": "a" * 64,
        }
        self.assertEqual([x["sha256"] for x in qnx_sdk.archives_from_lockfile(data)], [CHECKSUM, "a" * 64])

    def test_only_aarch64_stages_the_licensed_pci_archive(self):
        data, _ = lockfile()
        pci = {"urls": [PCI_URL], "sha256": "a" * 64}
        data["moduleExtensions"][qnx_sdk.RPI5_EXTENSION] = {
            "general": {"generatedRepoSpecs": {"qnx_rpi5_pci": {"repoRuleId": qnx_sdk.RULE, "attributes": pci}}}
        }
        self.assertEqual(qnx_sdk.archives_from_lockfile(data, ["aarch64"]), [ARCHIVE, pci])
        self.assertEqual(qnx_sdk.archives_from_lockfile(data, ["x86_64"]), [ARCHIVE])
        pci["urls"] = [PCI_URL.replace("83421", "42")]
        with self.assertRaises(qnx_sdk.UnsupportedMetadata):
            qnx_sdk.archives_from_lockfile(data, ["aarch64"])

    def test_unsupported_layout(self):
        for data in ({}, {"moduleExtensions": None}, None):
            with self.subTest(data=data), self.assertRaises(qnx_sdk.UnsupportedMetadata):
                qnx_sdk.archives_from_lockfile(data)
        data, repos = lockfile()
        repos["score_qcc_aarch64_toolchain_pkg"]["repoRuleId"] = "custom_rule"
        with self.assertRaises(qnx_sdk.UnsupportedMetadata):
            qnx_sdk.archives_from_lockfile(data)

    def test_malformed_or_unsafe_metadata(self):
        for replacement in (
            {"sha256": "bad"},
            {"sha256": None},
            {"urls": []},
            {"urls": URL},
            {"urls": [URL.replace("www.qnx.com", "www.qnx.com.attacker.invalid")]},
            {"urls": [URL.replace("www.qnx.com", "user@www.qnx.com")]},
            {"urls": [URL.replace(FILENAME, f"../{FILENAME}")]},
            {"urls": [URL + "?cookie=bad"]},
            {"sha256": "a" * 64},  # Different archive, same distdir filename.
        ):
            with self.subTest(replacement=replacement), self.assertRaises(qnx_sdk.UnsupportedMetadata):
                data, repos = lockfile()
                repos["score_qcc_aarch64_toolchain_pkg"]["attributes"].update(replacement)
                qnx_sdk.archives_from_lockfile(data)


class RegistryTest(unittest.TestCase):
    def test_digest_copy_uses_destination_registry_config(self):
        config = Path("isolated-registry.json")
        registry = qnx_sdk.Registry(config)
        digest = "sha256:" + "a" * 64
        results = [
            subprocess.CompletedProcess([], 0, stdout=""),
            subprocess.CompletedProcess([], 0, stdout=json.dumps({"digest": digest})),
            subprocess.CompletedProcess([], 0, stdout=""),
        ]
        with tempfile.TemporaryDirectory() as temp, patch.object(subprocess, "run", side_effect=results) as run:
            path = Path(temp) / FILENAME
            self.assertEqual(registry._upload_untagged(path, path.name, "annotation"), digest)

        push, fetch, copy = (call.args[0] for call in run.call_args_list)
        self.assertEqual(push[-2:], ["--registry-config", str(config)])
        self.assertEqual(fetch[-2:], ["--registry-config", str(config)])
        layout = push[-4].removesuffix(":sdk")
        self.assertEqual(
            copy,
            [
                "oras",
                "cp",
                "--from-oci-layout",
                f"{layout}@{digest}",
                qnx_sdk.PACKAGE,
                "--to-registry-config",
                str(config),
            ],
        )

    def test_oras_diagnostics_omit_credentials_and_response_text(self):
        registry = qnx_sdk.Registry(Path("unused"))
        target = f"{qnx_sdk.PACKAGE}:sha256-{CHECKSUM}"
        cases = (
            ("Error: unknown flag: --registry-config\n", qnx_sdk.TransferError, "unknown flag: --registry-config"),
            (
                f'Error response from registry: HEAD "https://user:test-secret@{target}?token=test-secret"'
                ": response status code 403: test-secret\nAuthorization: Bearer test-secret",
                qnx_sdk.RegistryDenied,
                "registry access denied (HTTP 403)",
            ),
            ("Error: connection refused on https://test-secret.example/", qnx_sdk.TransferError, "connection refused"),
            ("Error: response status code 503: access denied for test-secret", qnx_sdk.TransferError, "HTTP 503"),
        )
        for stderr, error_type, diagnostic in cases:
            result = subprocess.CompletedProcess([], 1, stderr=stderr)
            with self.subTest(diagnostic=diagnostic), patch.object(subprocess, "run", return_value=result):
                with self.assertRaises(error_type) as caught:
                    registry._oras(["manifest", "fetch", "--descriptor", target], missing_ok=True)
                self.assertEqual(str(caught.exception), f"ORAS manifest failed (exit 1): {diagnostic}")

    def test_oras_definitive_missing_tag(self):
        registry = qnx_sdk.Registry(Path("unused"))
        # A checksum can contain 403 without the registry having returned HTTP 403.
        checksum = "403" + "0" * 61
        target = f"{qnx_sdk.PACKAGE}:sha256-{checksum}"
        result = subprocess.CompletedProcess([], 1, stderr=f'Error: failed to find "{target}": {target}: not found\n')
        with patch.object(subprocess, "run", return_value=result):
            self.assertIsNone(registry._oras(["manifest", "fetch", "--descriptor", target], missing_ok=True))

    def test_denied_lookup_initializes_by_digest_then_tags_after_confirming_absence(self):
        registry = qnx_sdk.Registry(Path("unused"))
        digest = "sha256:" + "a" * 64
        with (
            patch.object(registry, "manifest", side_effect=[qnx_sdk.RegistryDenied("denied"), None, digest]),
            patch.object(registry, "_upload_untagged", return_value=digest) as upload,
            patch.object(registry, "_oras") as oras,
        ):
            registry.push(ARCHIVE, Path(FILENAME))
        upload.assert_called_once()
        oras.assert_called_once_with(["tag", f"{qnx_sdk.PACKAGE}@{digest}", f"sha256-{CHECKSUM}"])

    def test_denied_lookup_never_overwrites_existing_tag(self):
        registry = qnx_sdk.Registry(Path("unused"))
        digest = "sha256:" + "a" * 64
        with (
            patch.object(registry, "manifest", side_effect=[qnx_sdk.RegistryDenied("denied"), digest, digest]),
            patch.object(registry, "_upload_untagged", return_value=digest),
            patch.object(registry, "_oras") as oras,
        ):
            registry.push(ARCHIVE, Path(FILENAME))
        oras.assert_not_called()


class RedirectTest(unittest.TestCase):
    def test_qnx_download_host_redirect_is_allowed(self):
        support_url = URL.replace("www.qnx.com", "support7.qnx.com")
        handler = qnx_sdk.QnxRedirect()
        redirected = handler.redirect_request(Request(URL), None, 302, "", {}, support_url)
        self.assertEqual(redirected.full_url, support_url)

    def test_software_center_accepts_only_the_pinned_installer(self):
        installer = qnx_sdk.SOFTWARE_CENTER_INSTALLER
        support = installer.replace("www.qnx.com", "support7.qnx.com")
        handler = qnx_sdk.QnxRedirect()
        self.assertEqual(handler.redirect_request(Request(installer), None, 302, "", {}, support).full_url, support)
        with patch.object(subprocess, "run") as helper:
            with self.assertRaisesRegex(qnx_sdk.TransferError, "outside the allowlist"):
                qnx_sdk.fetch_qnx(PACKAGED_URL, Path("unused"))
            helper.assert_not_called()

    def test_redirect_to_different_archive_or_origin_is_rejected(self):
        handler = qnx_sdk.QnxRedirect()
        for redirect in (URL.replace("42", "43"), URL.replace("www.qnx.com", "bad.example")):
            with self.subTest(redirect=redirect), self.assertRaises(qnx_sdk.TransferError):
                handler.redirect_request(Request(URL), None, 302, "", {}, redirect)

    def test_only_the_requested_pci_archive_can_redirect_to_fusion(self):
        handler = qnx_sdk.QnxRedirect()
        fusion_url = f"https://fusion.qnx.com/1/83421/{PCI_FILENAME}?tid=transaction&ending=.qpkg"
        support_url = PCI_URL.replace("www.qnx.com", "support7.qnx.com")
        redirected = handler.redirect_request(Request(support_url), None, 302, "", {}, fusion_url)
        self.assertEqual(redirected.full_url, fusion_url)
        for redirect in (
            fusion_url.replace("83421", "42"),
            fusion_url.replace("fusion.qnx.com", "fusion.qnx.com.invalid"),
            fusion_url.replace(PCI_FILENAME, FILENAME),
        ):
            with self.subTest(redirect=redirect), self.assertRaises(qnx_sdk.TransferError):
                handler.redirect_request(Request(PCI_URL), None, 302, "", {}, redirect)
        with self.assertRaises(qnx_sdk.TransferError):
            handler.redirect_request(Request(URL), None, 302, "", {}, fusion_url)


class ProvisionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repository = self.root / "repository"
        self.distdir = self.root / "distdir"
        self.distdir.mkdir()
        self.distfile = self.distdir / FILENAME
        self.registry = Mock()
        self.registry.manifest.return_value = None

    def provision(self, *, publish=False):
        qnx_sdk.provision(ARCHIVE, self.repository, self.distdir, self.registry, publish=publish)

    @staticmethod
    def write_direct(_archive, path):
        path.write_bytes(DATA)

    def test_verify_archive(self):
        self.distfile.write_bytes(DATA)
        self.assertTrue(qnx_sdk.verify(self.distfile, ARCHIVE))
        self.distfile.write_bytes(b"bad")
        self.assertFalse(qnx_sdk.verify(self.distfile, ARCHIVE))

    def test_packaged_sdk_can_be_seeded_and_staged_from_private_registry(self):
        source = self.distdir / qnx_sdk.PACKAGED_SDP_FILENAME
        source.write_bytes(PACKAGED_DATA)
        qnx_sdk.provision(PACKAGED_ARCHIVE, self.repository, self.distdir, self.registry, publish=True)
        _, incoming = self.registry.push.call_args.args
        self.assertEqual(incoming.name, source.name)
        source.unlink()
        self.registry.manifest.return_value = "sha256:manifest"
        self.registry.pull.side_effect = lambda _manifest, _archive, path: path.write_bytes(PACKAGED_DATA)
        qnx_sdk.provision(PACKAGED_ARCHIVE, self.repository, self.distdir, self.registry)
        self.assertEqual((self.distdir / f"sha256:{PACKAGED_CHECKSUM}").read_bytes(), PACKAGED_DATA)

    def test_packaged_sdk_miss_does_not_invoke_download_center_helper(self):
        with patch.object(qnx_sdk, "download_qnx") as download:
            with self.assertRaisesRegex(qnx_sdk.TransferError, "Stage the verified qnx_sdp_805.tar.gz"):
                qnx_sdk.provision(PACKAGED_ARCHIVE, self.repository, self.distdir, self.registry)
        download.assert_not_called()

    def test_verified_repository_archive_avoids_registry_read(self):
        source = self.repository / "content_addressable/sha256" / CHECKSUM / "file"
        source.parent.mkdir(parents=True)
        source.write_bytes(DATA)
        self.provision()
        self.registry.manifest.assert_not_called()
        self.assertEqual(self.distfile.read_bytes(), DATA)

    def test_publish_from_local_cache_on_registry_miss(self):
        self.distfile.write_bytes(DATA)
        with patch.object(qnx_sdk, "download_qnx") as download:
            self.provision(publish=True)
        download.assert_not_called()
        self.registry.push.assert_called_once()

    def test_authenticated_denial_still_attempts_publication(self):
        self.distfile.write_bytes(DATA)
        self.registry.manifest.side_effect = qnx_sdk.RegistryDenied("access denied")
        self.registry.authenticated = True
        self.provision(publish=True)
        self.registry.push.assert_called_once()

    def test_registry_hit_avoids_qnx(self):
        self.registry.manifest.return_value = "sha256:manifest"
        self.registry.pull.side_effect = lambda _manifest, _checksum, path: path.write_bytes(DATA)
        with patch.object(qnx_sdk, "download_qnx") as download:
            self.provision()
        download.assert_not_called()
        self.assertEqual(self.distfile.read_bytes(), DATA)

    def test_miss_auth_error_and_interrupted_pull_fall_back_to_qnx(self):
        scenarios = [None, qnx_sdk.TransferError("unauthorized"), "sha256:manifest"]
        for result in scenarios:
            with self.subTest(result=result), patch.object(qnx_sdk, "download_qnx", side_effect=self.write_direct):
                self.distfile.unlink(missing_ok=True)
                self.registry.manifest.side_effect = result if isinstance(result, Exception) else None
                self.registry.manifest.return_value = result
                self.registry.pull.side_effect = qnx_sdk.TransferError("interrupted")
                self.provision()
                self.assertEqual(self.distfile.read_bytes(), DATA)

    def test_invalid_archive_is_neither_published_nor_staged(self):
        for publish in (True, False):
            with patch.object(qnx_sdk, "download_qnx", side_effect=lambda _, path: path.write_bytes(b"invalid")):
                with self.assertRaises(qnx_sdk.TransferError):
                    self.provision(publish=publish)
        self.registry.push.assert_not_called()
        self.assertFalse(self.distfile.exists())

    def test_failed_publication_followed_by_successful_direct_download(self):
        self.registry.push.side_effect = qnx_sdk.TransferError("upload failed")
        with patch.object(qnx_sdk, "download_qnx", side_effect=self.write_direct):
            with self.assertRaises(qnx_sdk.TransferError):
                self.provision(publish=True)
            self.provision()
        self.assertEqual(self.distfile.read_bytes(), DATA)

    def test_publisher_reports_failed_lookup_without_downloading(self):
        for failure, authenticated in (
            (qnx_sdk.TransferError("registry unavailable"), True),
            (qnx_sdk.RegistryDenied("login denied"), False),
        ):
            with self.subTest(failure=failure), patch.object(qnx_sdk, "download_qnx") as download:
                self.registry.manifest.side_effect = failure
                self.registry.authenticated = authenticated
                with self.assertRaises(type(failure)):
                    self.provision(publish=True)
                download.assert_not_called()
        self.registry.push.assert_not_called()

    def test_second_serialized_publisher_rechecks_registry(self):
        self.registry.push.side_effect = lambda *_: setattr(self.registry.manifest, "return_value", "sha256:manifest")
        with patch.object(qnx_sdk, "download_qnx", side_effect=self.write_direct) as download:
            self.provision(publish=True)
            self.provision(publish=True)
        download.assert_called_once()
        self.registry.push.assert_called_once()


class CommandTest(unittest.TestCase):
    def test_stage_rejects_an_invalid_shared_sdk_spec(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "MODULE.bazel.lock"
            data, attributes = packaged_lockfile()
            attributes["strip_prefix"] = "wrong-prefix"
            path.write_text(json.dumps(data))
            argv = ["qnx_sdk.py", "stage", str(path), "--distdir", temp]
            with patch("sys.argv", argv), redirect_stderr(StringIO()) as stderr:
                self.assertEqual(qnx_sdk.main(), 1)
                self.assertIn("Packaged SDK metadata is unsupported", stderr.getvalue())

    def test_stage_fails_on_shared_sdk_miss_with_an_actionable_error(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "MODULE.bazel.lock"
            path.write_text(json.dumps(packaged_lockfile()[0]))
            argv = ["qnx_sdk.py", "stage", str(path), "--repository-cache", temp, "--distdir", temp]
            with (
                patch("sys.argv", argv),
                patch.dict(os.environ, {"GHCR_TOKEN": ""}),
                patch.object(qnx_sdk, "download_qnx") as download,
                redirect_stderr(StringIO()) as stderr,
            ):
                self.assertEqual(qnx_sdk.main(), 1)
                self.assertIn(f"packaged QNX SDP sha256-{PACKAGED_CHECKSUM} is unavailable", stderr.getvalue())
                self.assertIn("from main", stderr.getvalue())
                download.assert_not_called()

    def test_publish_failure_is_fatal_and_stage_failure_is_nonfatal(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "MODULE.bazel.lock"
            path.write_text(json.dumps(lockfile()[0]))
            for command, expected in (("publish", 1), ("stage", None)):
                argv = ["qnx_sdk.py", command, str(path), "--checksum", CHECKSUM, "--distdir", temp]
                with (
                    self.subTest(command=command),
                    patch("sys.argv", argv),
                    patch.object(qnx_sdk, "provision", side_effect=qnx_sdk.TransferError("transfer failed")),
                    redirect_stderr(StringIO()) as stderr,
                    redirect_stdout(StringIO()) as stdout,
                ):
                    self.assertEqual(qnx_sdk.main(), expected)
                    if command == "publish":
                        self.assertIn("::error::SDK publication failed (transfer failed)", stderr.getvalue())
                    else:
                        self.assertIn("Bazel authenticated download remains available", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
