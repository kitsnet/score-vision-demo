# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Reject unintended QEMU acceleration fallback."""

import logging
import os

import pytest


@pytest.fixture(scope="session", autouse=True)
def require_qemu_acceleration():
    # ITF logs QEMU stdout and stderr together. Treat regression to fallback as a failure.
    logger = logging.getLogger("QEMU")
    kvm_error = ""
    fell_back = False

    def observe(record):
        nonlocal kvm_error, fell_back
        message = record.getMessage()
        if "failed to initialize kvm" in message:
            kvm_error = message
        if "falling back to tcg" in message:
            fell_back = True
        return True

    logger.addFilter(observe)
    try:
        yield
    finally:
        logger.removeFilter(observe)
    if fell_back or kvm_error:
        message = f"QNX test infrastructure: unexpected QEMU acceleration (requested {os.getenv('SCORE_ITF_QEMU_ACCEL', 'kvm')})."
        if fell_back:
            message += " QEMU fell back to TCG software emulation."
        if kvm_error:
            message += f" {kvm_error}."
        if "Permission denied" in kvm_error:
            message += " Check that your shell has access to /dev/kvm, then run bazel shutdown before retrying."
        pytest.fail(message)
