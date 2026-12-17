# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

load("@rules_cc//cc:defs.bzl", "cc_library")

cc_library(
    name = "spdlog",
    srcs = glob(["src/*.cpp"]),
    hdrs = glob(["include/**/*.h"]),
    defines = ["SPDLOG_COMPILED_LIB"],
    includes = ["include"],
    visibility = ["@hailo_runtime//:__pkg__"],
)
