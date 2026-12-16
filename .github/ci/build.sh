#!/usr/bin/env bash
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

set -euo pipefail

case "$1" in
  linux-applications)
    time bazel build --lockfile_mode=error --config=host \
      //apps/camera_provider //apps/pose_estimator //apps/pose_viewer //apps/vision_state_manager //tests/logging
    ;;
  linux-lifecycle)
    time bazel build --lockfile_mode=error --config=host --define=vision_logging=remote-diagnostic \
      --define=vision_viewer_hud=1 \
      //deploy/lifecycle:bundle
    ;;
  linux-cache)
    bash "$0" linux-applications
    bash "$0" linux-lifecycle
    time bazel build --lockfile_mode=error --config=host //tests:native_restart
    time bazel build --lockfile_mode=error //apps/pose_viewer:matcher_test //apps/pose_viewer:screen_pixels_test //apps/pose_viewer:hud_model_test //libs/image:nv12_downscale_test //deploy/lifecycle:manifest_test \
      //deploy/qnx/rpi5:shell_dependencies_test //:format.check
    ;;
  qnx-x86_64|qnx-x86_64-runtime)
    verb=build
    config=qnx-x86_64
    test_flags=()
    if [[ "$1" == qnx-x86_64-runtime ]]; then
      verb=test
      config=itf-qnx-x86_64
      test_flags=(--local_test_jobs=1 --nocache_test_results --test_output=all)
    fi
    time bazel "$verb" --lockfile_mode=error --config="$config" --config=logging \
      --define=vision_logging=remote-diagnostic --distdir="${RUNNER_TEMP}/qnx-distdir" "${test_flags[@]}" \
      //tests/qnx:restart //tests/qnx:lifecycle //tests/qnx:lifecycle_init_failure \
      //tests/qnx:deployment //tests/qnx:supervision //tests/logging
    ;;
  qnx-aarch64)
    image_targets=()
    if compgen -G "${RUNNER_TEMP}/qnx-distdir/com.qnx.qnx800.target.pci.hw.bcm2712_*.qpkg" >/dev/null; then
      image_targets=(//deploy/qnx/rpi5:image //deploy/qnx/rpi5:uboot_image)
    fi
    time bazel build --lockfile_mode=error --config=qnx-aarch64 --config=logging \
      --define=vision_logging=remote-diagnostic --distdir="${RUNNER_TEMP}/qnx-distdir" \
      //deploy/lifecycle:qnx_binaries //deploy/lifecycle:qnx_config //deploy/lifecycle:qnx_autonomous_config \
      //deploy/lifecycle:qnx_logging_config //deploy/qnx/security:policy //deploy/qnx/security:policy_exec //tests/logging \
      @tflite_cpu//:libtensorflowlite_c.so \
      "${image_targets[@]}"
    if [[ ${#image_targets[@]} -gt 0 ]]; then
      images=(bazel-bin/deploy/qnx/rpi5/ifs-rpi5.{bin,raw})
      stat -Lc 'Raspberry Pi 5 IFS: %s bytes (%n)' "${images[@]}"
      sha256sum "${images[@]}"
      if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
        echo 'Assembled the Raspberry Pi 5 firmware and U-Boot IFS images. Physical board verification is pending.' >> "$GITHUB_STEP_SUMMARY"
      fi
    else
      message='Raspberry Pi 5 IFS assembly skipped because the locked BCM2712 PCI package could not be staged. The AArch64 payload build completed.'
      echo "::warning::$message"
      if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
        echo "$message" >> "$GITHUB_STEP_SUMMARY"
      fi
    fi
    ;;
  *)
    echo "::error::Unknown CI build configuration."
    exit 1
    ;;
esac
