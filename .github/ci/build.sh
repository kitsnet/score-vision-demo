#!/usr/bin/env bash
set -euo pipefail

case "$1" in
  linux-applications)
    time bazel build --lockfile_mode=error --config=host --config=logging \
      //apps/camera_provider //apps/pose_estimator //apps/pose_viewer //apps/vision_state_manager //tests/logging
    ;;
  linux-lifecycle)
    time bazel build --lockfile_mode=error --config=host --define=vision_logging=remote-diagnostic \
      //deploy/lifecycle:bundle
    ;;
  linux-cache)
    bash "$0" linux-applications
    bash "$0" linux-lifecycle
    time bazel build --lockfile_mode=error --config=host //tests:native_restart
    time bazel build --lockfile_mode=error //apps/pose_viewer:matcher_test //deploy/lifecycle:manifest_test //:format.check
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
    time bazel build --lockfile_mode=error --config=qnx-aarch64 --config=logging \
      --define=vision_logging=remote --distdir="${RUNNER_TEMP}/qnx-distdir" \
      //deploy/lifecycle:qnx_binaries //deploy/lifecycle:qnx_config //deploy/lifecycle:qnx_autonomous_config \
      //deploy/lifecycle:qnx_logging_config //deploy/qnx/security:policy //deploy/qnx/security:policy_exec //tests/logging
    ;;
  *)
    echo "::error::Unknown CI build configuration."
    exit 1
    ;;
esac
