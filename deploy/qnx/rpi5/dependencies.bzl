# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Pinned public and licensed inputs to the Pi 5 IFS."""

load("@bazel_tools//tools/build_defs/repo:http.bzl", "http_archive", "http_file")

def _rpi5_impl(_ctx):
    revision = "573dda1a1ca387551e5413eeb84db5a4721e5ce3"
    http_archive(
        name = "qnx_rpi5_bsp",
        urls = ["https://codeload.github.com/qnx/bsp_raspberrypi-bcm2712-rpi5/tar.gz/" + revision],
        sha256 = "f4c6e27ac9e83c167c123744609d834d0c48d0e44e044685d40bec1f8574105c",
        strip_prefix = "bsp_raspberrypi-bcm2712-rpi5-" + revision,
        type = "tar.gz",
        build_file_content = """
exports_files(["Makefile"])
filegroup(name = "sources", srcs = glob(["src/**"]), visibility = ["//visibility:public"])
""",
    )
    http_archive(
        name = "qnx_rpi5_pci",
        urls = ["https://www.qnx.com/download/download/83421/com.qnx.qnx800.target.pci.hw.bcm2712_3.0.0.03044T202509231229L.qpkg"],
        sha256 = "117144f88203a332766283a0698f4fdd4af63cc847802ea73a7f111dc7327323",
        type = "tar.xz",
        build_file_content = """
exports_files(["target/qnx/aarch64le/lib/dll/pci/pci_hw-bcm2712-rpi5.so.3.0"])
""",
    )
    http_file(
        name = "qnx_rpi5_msix_patch",
        urls = ["https://gitlab.com/qnx/custom-target-image-builds/repo/-/raw/68c32f6909a14ea79b2593bf0ec016f13641362e/targets/rpi5/msix-rp1-rework.patch"],
        sha256 = "4fdab7d7e5281e94ea37ad090c39a1480fe845ec05ebce1b1b6c519a48ca1a02",
    )
    return _ctx.extension_metadata(reproducible = False)

rpi5 = module_extension(implementation = _rpi5_impl)

def _multimedia_impl(ctx):
    digest = json.decode(ctx.read(Label("//deploy/qnx/rpi5/multimedia:packages.json")))["bundle_sha256"]
    http_archive(
        name = "qnx_rpi5_multimedia",
        urls = ["https://ghcr.io/v2/kitsnet/qnx-sdp/blobs/sha256:" + digest],
        sha256 = digest,
        type = "tar.gz",
        build_file = "//deploy/qnx/rpi5/multimedia:bundle.BUILD",
    )
    return ctx.extension_metadata(reproducible = False)

multimedia = module_extension(implementation = _multimedia_impl)
