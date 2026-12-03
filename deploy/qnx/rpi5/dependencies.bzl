"""Pinned public and licensed inputs to the Pi 5 IFS."""

load("@bazel_tools//tools/build_defs/repo:http.bzl", "http_archive")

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
    return _ctx.extension_metadata(reproducible = False)

rpi5 = module_extension(implementation = _rpi5_impl)
