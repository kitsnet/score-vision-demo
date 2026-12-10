# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

load("@rules_cc//cc:defs.bzl", "cc_binary", "cc_library")

# CPU sources from the upstream 2.16.1 Lite build. NNAPI is a stub and
# accelerator delegates are disabled. The built-in kernel resolver is retained.
_TFLITE_DIR = "tensorflow/lite/"

_TFLITE_SOURCES = glob(
    [_TFLITE_DIR + path for path in [
        "*.cc",
        "c/*.cc",
        "core/*.cc",
        "core/acceleration/configuration/*.cc",
        "core/api/*.cc",
        "core/async/*.cc",
        "core/async/c/*.cc",
        "core/async/interop/*.cc",
        "core/async/interop/c/*.cc",
        "core/c/*.cc",
        "delegates/*.cc",
        "experimental/resource/*.cc",
        "kernels/*.cc",
        "kernels/internal/*.cc",
        "kernels/internal/optimized/*.cc",
    ]],
    exclude = [_TFLITE_DIR + path for path in [
        "**/*_test.cc",
        "c/c_api_for_testing.cc",
        "c/test_util.cc",
        "core/acceleration/configuration/xnnpack_plugin.cc",
        "create_op_resolver_with_selected_ops.cc",
        "delegates/delegate_test_util.cc",
        "kernels/acceleration_test_util.cc",
        "kernels/acceleration_test_util_internal.cc",
        "kernels/internal/test_util.cc",
        "kernels/subgraph_test_util.cc",
        "kernels/test_delegate_providers.cc",
        "kernels/test_main.cc",
        "kernels/test_util.cc",
        "kernels/variable_ops_wrapper.cc",
        "minimal_logging_android.cc",
        "minimal_logging_ios.cc",
        "mmap_allocation_disabled.cc",
        "tflite_with_xnnpack.cc",
    ]],
) + [_TFLITE_DIR + path for path in [
    "core/kernels/register.cc",
    "core/tools/verifier.cc",
    "core/tools/verifier_internal.cc",
    "delegates/external/external_delegate.cc",
    "delegates/nnapi/nnapi_delegate_disabled.cc",
    "experimental/remat/metadata_util.cc",
    "kernels/internal/optimized/4bit/fully_connected_reference.cc",
    "kernels/internal/reference/comparisons.cc",
    "kernels/internal/reference/portable_tensor_utils.cc",
    "kernels/internal/utils/sparsity_format_converter.cc",
    "nnapi/nnapi_implementation_disabled.cc",
    "profiling/platform_profiler.cc",
    "profiling/root_profiler.cc",
    "profiling/telemetry/c/telemetry_setting_internal.cc",
    "profiling/telemetry/profiler.cc",
    "profiling/telemetry/telemetry.cc",
    "schema/schema_utils.cc",
]]

cc_library(
    name = "pthreadpool",
    srcs = [
        "deps/pthreadpool/src/fastpath.c",
        "deps/pthreadpool/src/memory.c",
        "deps/pthreadpool/src/portable-api.c",
        "deps/pthreadpool/src/pthreads.c",
    ],
    hdrs = ["deps/pthreadpool/include/pthreadpool.h"],
    copts = [
        "-O3",
        "-fPIC",
    ],
    defines = ["PTHREADPOOL_NO_DEPRECATED_API=1"],
    includes = [
        "deps/fxdiv/include",
        "deps/pthreadpool/include",
    ],
    local_defines = [
        "FXDIV_USE_INLINE_ASSEMBLY=0",
        "PTHREADPOOL_USE_FASTPATH=1",
    ],
    textual_hdrs = glob([
        "deps/pthreadpool/src/*.h",
        "deps/fxdiv/include/*.h",
    ]),
)

cc_library(
    name = "cpu_math",
    srcs = [
        "deps/farmhash/src/farmhash.cc",
        "deps/fft2d/fftsg.c",
        "deps/fft2d/fftsg2d.c",
    ] + glob(
        [
            "deps/ruy/ruy/*.cc",
            "deps/ruy/ruy/profiler/*.cc",
        ],
        exclude = [
            "**/*test*.cc",
            "**/*benchmark*.cc",
            "**/example.cc",
            "**/tune_tool.cc",
        ],
    ),
    hdrs = glob([
        "deps/eigen/Eigen/**",
        "deps/eigen/unsupported/Eigen/**",
        "deps/farmhash/src/farmhash.h",
        "deps/flatbuffers/include/**/*.h",
        "deps/gemmlowp/**/*.h",
        "deps/ruy/ruy/**/*.h",
    ]),
    copts = [
        "-O3",
        "-fPIC",
    ],
    defines = [
        "EIGEN_MPL2_ONLY",
        "EIGEN_NEON_GEBP_NR=4",
    ],
    includes = [
        "deps/eigen",
        "deps/farmhash/src",
        "deps/flatbuffers/include",
        "deps/ruy",
    ],
)

cc_binary(
    name = "libtensorflowlite_c.so",
    srcs = _TFLITE_SOURCES + glob([
        "tensorflow/lite/**/*.h",
        "third_party/fft2d/*.h",
        "third_party/xla/third_party/tsl/tsl/**/*.h",
    ]) + ["tensorflow/core/public/version.h"],
    additional_linker_inputs = ["tensorflow/lite/c/version_script.lds"],
    copts = [
        "-O3",
        "-fPIC",
    ],
    defines = ["TF_LITE_DISABLE_X86_NEON"],
    includes = [
        ".",
        "deps/gemmlowp",
        "third_party/xla/third_party/tsl",
    ],
    linkopts = [
        "-Wl,--no-undefined",
        "-Wl,--version-script,$(location tensorflow/lite/c/version_script.lds)",
    ],
    linkshared = True,
    linkstatic = True,
    tags = ["manual"],
    visibility = ["//visibility:public"],
    deps = [
        ":cpu_math",
        ":pthreadpool",
        "@tflite_abseil//absl/container:flat_hash_set",
        "@tflite_abseil//absl/flags:flag",
        "@tflite_abseil//absl/hash",
        "@tflite_abseil//absl/status",
        "@tflite_abseil//absl/strings",
        "@tflite_abseil//absl/synchronization",
        "@tflite_abseil//absl/types:variant",
    ],
)

exports_files([
    "LICENSE",
    "deps/eigen/COPYING.APACHE",
    "deps/eigen/COPYING.BSD",
    "deps/eigen/COPYING.MINPACK",
    "deps/eigen/COPYING.MPL2",
    "deps/eigen/COPYING.README",
    "deps/farmhash/COPYING",
    "deps/fft2d/readme.txt",
    "deps/fft2d/readme2d.txt",
    "deps/flatbuffers/LICENSE",
    "deps/fxdiv/LICENSE",
    "deps/gemmlowp/LICENSE",
    "deps/pthreadpool/LICENSE",
    "deps/ruy/LICENSE",
])
