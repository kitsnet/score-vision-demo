# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Pinned sources for a native Bazel build of TensorFlow Lite's CPU C runtime."""

load("@bazel_tools//tools/build_defs/repo:http.bzl", "http_archive", "http_file")

_TENSORFLOW = (
    "https://codeload.github.com/tensorflow/tensorflow/tar.gz/refs/tags/v2.16.1",
    "c729e56efc945c6df08efe5c9f5b8b89329c7c91b8f40ad2bb3e13900bd4876d",
    "tensorflow-2.16.1",
)

# Use the dependency revisions from TensorFlow Lite 2.16.1's CPU build.
_DEPENDENCIES = {
    "eigen": (
        "https://storage.googleapis.com/mirror.tensorflow.org/gitlab.com/libeigen/eigen/-/archive/aa6964bf3a34fd607837dd8123bc42465185c4f8/eigen-aa6964bf3a34fd607837dd8123bc42465185c4f8.tar.gz",
        "35ba771e30c735a4215ed784d7e032086cf89fe6622dce4d793c45dd74373362",
        "eigen-aa6964bf3a34fd607837dd8123bc42465185c4f8",
    ),
    "farmhash": (
        "https://codeload.github.com/google/farmhash/tar.gz/0d859a811870d10f53a594927d0d0b97573ad06d",
        "18392cf0736e1d62ecbb8d695c31496b6507859e8c75541d7ad0ba092dc52115",
        "farmhash-0d859a811870d10f53a594927d0d0b97573ad06d",
    ),
    "fft2d": (
        "https://storage.googleapis.com/mirror.tensorflow.org/github.com/petewarden/OouraFFT/archive/v1.0.tar.gz",
        "5f4dabc2ae21e1f537425d58a49cdca1c49ea11db0d6271e2a4b27e9697548eb",
        "OouraFFT-1.0",
    ),
    "flatbuffers": (
        "https://codeload.github.com/google/flatbuffers/tar.gz/refs/tags/v23.5.26",
        "1cce06b17cddd896b6d73cc047e36a254fb8df4d7ea18a46acf16c4c0cd3f3f3",
        "flatbuffers-23.5.26",
    ),
    "fxdiv": (
        "https://codeload.github.com/Maratyszcza/FXdiv/tar.gz/63058eff77e11aa15bf531df5dd34395ec3017c8",
        "ec74d882a0a47cfd9c0f95bc4fae9901a4ade802a96a3b76e02671bb7340a4c5",
        "FXdiv-63058eff77e11aa15bf531df5dd34395ec3017c8",
    ),
    "gemmlowp": (
        "https://codeload.github.com/google/gemmlowp/tar.gz/16e8662c34917be0065110bfcd9cc27d30f52fdf",
        "c3feb896a1b42595cf9a508ed64ed0dc3cd84fffdb8eed790d02d0534ab322ce",
        "gemmlowp-16e8662c34917be0065110bfcd9cc27d30f52fdf",
    ),
    "pthreadpool": (
        "https://codeload.github.com/Maratyszcza/pthreadpool/tar.gz/4fe0e1e183925bf8cfa6aae24237e724a96479b8",
        "9e8fb6a8ce03616b84f773d7b50ebe0ea2fe3af5b7df6c6f96fa6b3f049a3303",
        "pthreadpool-4fe0e1e183925bf8cfa6aae24237e724a96479b8",
    ),
    "ruy": (
        "https://codeload.github.com/google/ruy/tar.gz/3286a34cc8de6149ac6844107dfdffac91531e72",
        "7c6f82bb6243befdd34472d631db8c18f22eeddf78608f082e5dd72ecb22b3a3",
        "ruy-3286a34cc8de6149ac6844107dfdffac91531e72",
    ),
}

def _fetch(ctx, archive, output):
    url, digest, prefix = archive
    ctx.download_and_extract(url, output = output, sha256 = digest, stripPrefix = prefix, type = "tar.gz")

def _clear_packages(ctx, directory, recursive = False):
    args = ["find", str(ctx.path(directory))]
    if not recursive:
        args += ["-maxdepth", "1"]
    result = ctx.execute(args + ["-type", "f", "(", "-name", "BUILD", "-o", "-name", "BUILD.bazel", ")", "-delete"])
    if result.return_code:
        fail("Cannot replace upstream Bazel packages: " + result.stderr)

def _runtime_repo_impl(ctx):
    _fetch(ctx, _TENSORFLOW, "")

    # The upstream BUILD files select TensorFlow's workspace-specific toolchain
    # and repositories. Build the CPU library from a single Bazel package.
    for directory in (
        "tensorflow",
        "tensorflow/core",
        "tensorflow/core/public",
        "third_party",
        "third_party/fft2d",
        "third_party/xla",
        "third_party/xla/third_party",
        "third_party/xla/third_party/tsl",
    ):
        _clear_packages(ctx, directory)
    _clear_packages(ctx, "tensorflow/lite", recursive = True)
    _clear_packages(ctx, "third_party/xla/third_party/tsl/tsl", recursive = True)
    for name, archive in _DEPENDENCIES.items():
        path = "deps/" + name
        _fetch(ctx, archive, path)
        _clear_packages(ctx, path, recursive = True)
    ctx.patch(ctx.attr.farmhash_patch, strip = 1)
    ctx.symlink(ctx.attr.build_file, "BUILD.bazel")

_runtime_repo = repository_rule(
    implementation = _runtime_repo_impl,
    attrs = {
        "build_file": attr.label(allow_single_file = True, mandatory = True),
        "farmhash_patch": attr.label(allow_single_file = True, mandatory = True),
    },
)

def _inference_impl(ctx):
    http_archive(
        name = "tflite_abseil",
        sha256 = "0320586856674d16b0b7a4d4afb22151bdc798490bb7f295eddd8f6a62b46fea",
        strip_prefix = "abseil-cpp-fb3621f4f897824c0dbe0615fa94543df6192f30",
        type = "tar.gz",
        urls = ["https://codeload.github.com/abseil/abseil-cpp/tar.gz/fb3621f4f897824c0dbe0615fa94543df6192f30"],
    )
    _runtime_repo(
        name = "tflite_cpu",
        build_file = "//third_party/tflite:runtime.BUILD",
        farmhash_patch = "//third_party/tflite:farmhash_byte_order.patch",
    )
    http_file(
        name = "movenet_multipose",
        sha256 = "d4489f89e6bd6777a8b9a1a16189832131f84ff90d82fae729e670b84d7948dd",
        urls = [
            "https://www.kaggle.com/api/v1/models/google/movenet/tflite/multipose-lightning-tflite-float16/1/download/1.tflite",
            "https://raw.githubusercontent.com/kleincode/Webcam-Pose-Estimation/fe226d846ff249ab3e6db96f6034278d4db405a2/assets/lite-model_movenet_multipose_lightning_tflite_float16_1.tflite",
        ],
    )
    http_file(
        name = "movenet_license",
        sha256 = "f9946796a8a5bd5981565142fa42e3b0cc36aef6f80e86beaf5905b3c0fef1b5",
        urls = ["https://raw.githubusercontent.com/kleincode/Webcam-Pose-Estimation/fe226d846ff249ab3e6db96f6034278d4db405a2/assets/lite-model_movenet_multipose_lightning_tflite_float16_1_tflite_LICENSE.txt"],
    )
    return ctx.extension_metadata(reproducible = False)

inference = module_extension(implementation = _inference_impl)
