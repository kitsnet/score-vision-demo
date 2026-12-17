# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

load("@rules_cc//cc:defs.bzl", "cc_binary", "cc_library")

genrule(
    name = "messages",
    srcs = [
        "hailort/libhailort/hef.proto",
        "hailort/libhailort/scheduler_mon.proto",
    ],
    outs = [
        "hef.pb.cc",
        "hef.pb.h",
        "scheduler_mon.pb.cc",
        "scheduler_mon.pb.h",
    ],
    cmd = "$(execpath @hailo_protoc//:bin/protoc) -I$$(dirname $(location hailort/libhailort/hef.proto)) --cpp_out=$(@D) $(SRCS)",
    exec_compatible_with = [
        "@platforms//cpu:x86_64",
        "@platforms//os:linux",
    ],
    tools = ["@hailo_protoc//:bin/protoc"],
)

cc_binary(
    name = "libhailort.so",
    srcs = [":messages"] + glob(
        [
            "common/include/**/*.h",
            "common/src/*.c",
            "hailort/common/**/*.cpp",
            "hailort/common/**/*.hpp",
            "hailort/drivers/common/*.h",
            "hailort/libhailort/include/**/*.h",
            "hailort/libhailort/include/**/*.hpp",
            "hailort/libhailort/src/**/*.cpp",
            "hailort/libhailort/src/**/*.hpp",
        ],
        exclude = [
            "**/os/windows/**",
            "**/os/posix/linux/**",
            "hailort/libhailort/src/service/**",
        ],
    ),
    copts = ["-fvisibility=hidden"],
    # Match the port's public API exports and exception policy.
    cxxopts = ["-fno-exceptions"],
    includes = [
        ".",
        "common/include",
        "hailort",
        "hailort/drivers/common",
        "hailort/libhailort",
        "hailort/libhailort/include",
        "hailort/libhailort/src",
    ],
    linkopts = [
        "-lpci",
        "-lsocket",
        "-lm",
        "-latomic",
        "-Wl,-z,defs",
        "-Wl,--exclude-libs=ALL",
        "-Wl,-soname,libhailort.so.4.14.0",
    ],
    linkshared = True,
    linkstatic = True,
    local_defines = [
        "__LITTLE_ENDIAN__",
        "_QNX_SOURCE",
        "FIRMWARE_VERSION_MAJOR=4",
        "FIRMWARE_VERSION_MINOR=14",
        "FIRMWARE_VERSION_REVISION=0",
        "HAILORT_MAJOR_VERSION=4",
        "HAILORT_MINOR_VERSION=14",
        "HAILORT_REVISION_VERSION=0",
        "HAILO_ENABLE_PROFILER_BUILD",
    ],
    visibility = ["//visibility:public"],
    deps = [
        "@hailo_pevents//:pevents",
        "@hailo_protobuf//:lite",
        "@hailo_readerwriterqueue//:readerwriterqueue",
        "@hailo_spdlog//:spdlog",
    ],
)

cc_library(
    name = "c_api",
    srcs = [":libhailort.so"],
    hdrs = glob(["hailort/libhailort/include/hailo/*.h"]),
    includes = ["hailort/libhailort/include"],
    visibility = [
        "@//apps/pose_estimator:__pkg__",
        "@//deploy/qnx/rpi5:__pkg__",
    ],
)

# Link the port's own consumer. Its example HEF is not part of this build.
cc_binary(
    name = "c_vstreams_example",
    srcs = [
        "hailort/libhailort/examples/c/common/common.h",
        "hailort/libhailort/examples/c/common/hailo_thread.h",
        "hailort/libhailort/examples/c/vstreams_example/vstreams_example.c",
    ],
    includes = ["hailort/libhailort/examples/c/common"],
    visibility = ["//visibility:public"],
    deps = [":c_api"],
)
