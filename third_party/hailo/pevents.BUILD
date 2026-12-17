# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

load("@rules_cc//cc:defs.bzl", "cc_library")

cc_library(
    name = "pevents",
    srcs = ["src/pevents.cpp"],
    hdrs = ["src/pevents.h"],
    includes = ["src"],
    local_defines = ["WFMO"],
    visibility = ["@hailo_runtime//:__pkg__"],
)
