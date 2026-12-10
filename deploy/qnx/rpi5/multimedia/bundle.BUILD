# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

load("@rules_cc//cc:cc_import.bzl", "cc_import")
load("@rules_cc//cc:cc_library.bzl", "cc_library")
load("@rules_pkg//pkg:mappings.bzl", "pkg_attributes", "pkg_filegroup", "pkg_files", "strip_prefix")

cc_import(
    name = "screen_shared",
    shared_library = "runtime/usr/lib/libscreen.so.1",
)

cc_library(
    name = "screen",
    hdrs = glob(["include/screen/*.h"]),
    includes = ["include"],
    visibility = ["//visibility:public"],
    deps = [":screen_shared"],
)

cc_import(
    name = "camera_shared",
    shared_library = "runtime/usr/lib/libcamapi.so.1",
)

cc_library(
    name = "camera",
    hdrs = glob(["include/camera/*.h"]),
    includes = ["include"],
    visibility = ["//visibility:public"],
    deps = [
        ":camera_shared",
        ":screen",
    ],
)

pkg_files(
    name = "programs",
    srcs = glob([
        "runtime/bin/**",
        "runtime/sbin/**",
        "runtime/usr/bin/**",
        "runtime/lib/**",
        "runtime/usr/lib/**",
    ]),
    attributes = pkg_attributes(mode = "0555"),
    prefix = "/",
    strip_prefix = strip_prefix.from_pkg("runtime"),
)

pkg_files(
    name = "configs",
    srcs = glob([
        "runtime/etc/**",
        "runtime/usr/share/**",
    ]),
    attributes = pkg_attributes(mode = "0444"),
    prefix = "/",
    strip_prefix = strip_prefix.from_pkg("runtime"),
)

pkg_filegroup(
    name = "runtime",
    srcs = [
        ":configs",
        ":programs",
    ],
    visibility = ["//visibility:public"],
)
