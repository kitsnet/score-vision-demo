# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

load("@rules_cc//cc:defs.bzl", "cc_binary")

cc_binary(
    name = "hailo8-qnx-pcie-driver",
    srcs = glob([
        "src/**/*.c",
        "src/**/*.h",
    ]),
    # The DMA alignment helper uses GNU typeof.
    copts = [
        "-std=gnu11",
        "-fno-strict-aliasing",
    ],
    includes = ["src"],
    linkopts = [
        "-lpci",
        "-lsmmu",
        "-lslog2",
    ],
    visibility = ["//visibility:public"],
)
