# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Opt-in QNX Hailo-8 builds and the runtime port's private dependencies."""

load("@bazel_tools//tools/build_defs/repo:http.bzl", "http_archive", "http_file")

def _source(name, project, revision, sha256, **kwargs):
    http_archive(
        name = "hailo_" + name,
        urls = ["https://codeload.github.com/" + project + "/tar.gz/" + revision],
        strip_prefix = project.split("/")[1] + "-" + revision,
        type = "tar.gz",
        sha256 = sha256,
        build_file = "//third_party/hailo:" + name + ".BUILD",
        **kwargs
    )

def _hailo_impl(ctx):
    _source(
        "driver",
        "qnx/hailo8-qnx-pcie-driver",
        "bab8c63a8cc1da58b23b4f166825ce56812d4692",
        "2f3abf76a8f1af2b0eb0028dbae1bed2ed592af98e9af17cde429b16283dd087",
    )
    _source(
        "runtime",
        "qnx-ports/hailort",
        "50d78d2c8d5b5a8a8895bd41b76d05f3986e10f2",
        "05394b5e000b1935ccfce21fd6a2f2267eac6c9f85156cec61b0d1a6df2b28da",
        patches = ["//third_party/hailo:conv71-padding.patch"],
    )
    _source(
        "spdlog",
        "gabime/spdlog",
        "e2789531912a5c6ab28a90387f97c52963eec08a",
        "714196bb8df1a4aa11299ab6d02740f136bfd102116ec2993b4f6b22e6c60a41",
    )
    _source(
        "protobuf",
        "protocolbuffers/protobuf",
        "22d0e265de7d2b3d2e9a00d071313502e7d4cccf",
        "bab1685f92cc4ea5b6420026eef6c7973ae96fc21f4f1a3ee626dc6ca6d77c12",
    )
    _source(
        "readerwriterqueue",
        "cameron314/readerwriterqueue",
        "435e36540e306cac40fcfeab8cc0a22d48464509",
        "0a15f844f129ac585d751534e4eb1498fcbb890ed9cd08f5041573495b46a4b1",
    )
    _source(
        "pevents",
        "neosmart/pevents",
        "1209b1fd1bd2e75daab4380cf43d280b90b45366",
        "f86e3e5dbc714ef9a60b67023c1cf5ea235808b6e1a51e1f28e2b0321730be13",
    )
    http_archive(
        name = "hailo_protoc",
        urls = ["https://github.com/protocolbuffers/protobuf/releases/download/v3.19.4/protoc-3.19.4-linux-x86_64.zip"],
        sha256 = "058d29255a08f8661c8096c92961f3676218704cbd516d3916ec468e139cbd87",
        build_file_content = 'exports_files(["bin/protoc"])',
    )
    http_archive(
        name = "hailo_pci",
        urls = ["https://www.qnx.com/download/download/90311/com.qnx.qnx800.target.pci.hw.bcm2712_3.2.0.03100T202609100457L.qpkg"],
        sha256 = "d2cf106f7ae0b1ded52ea12bc91be401576fd83d4b5c2048498ed9ff70079bf1",
        type = "tar.xz",
        build_file_content = 'exports_files(["target/qnx/aarch64le/lib/dll/pci/pci_hw-bcm2712-rpi5.so.3.2"])',
    )
    http_file(
        name = "hailo_firmware",
        urls = ["https://hailo-hailort.s3.eu-west-2.amazonaws.com/Hailo8/4.14.0/FW/hailo8_fw.4.14.0.bin"],
        downloaded_file_path = "hailo8_fw.bin",
        sha256 = "7806e36dadc314f5420232a5551ea68a509eb7a0f5a80b2d2d70034b195f07cf",
    )
    http_file(
        name = "hailo_model",
        urls = ["https://hailo-model-zoo.s3.eu-west-2.amazonaws.com/ModelZoo/Compiled/v2.11.0/hailo8l/yolov8s_pose.hef"],
        sha256 = "822b23156945120a14dd8f21ddc89cb0f01ef869d619d3a88ee706cdf1c13f6b",
    )
    return ctx.extension_metadata(reproducible = False)

hailo = module_extension(implementation = _hailo_impl)
