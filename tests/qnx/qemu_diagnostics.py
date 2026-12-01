"""Report QEMU acceleration fallback in the pytest summary."""

import logging
import warnings

import pytest


@pytest.fixture(scope="session", autouse=True)
def report_qemu_acceleration_fallback():
    # ITF logs the QEMU console at INFO. Repeat a fallback in pytest's summary.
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
    if fell_back:
        message = "QEMU fell back to TCG software emulation."
        if kvm_error:
            message += f" {kvm_error}."
        if "Permission denied" in kvm_error:
            message += " Check that your shell has access to /dev/kvm, then run bazel shutdown before retrying."
        warnings.warn(message, pytest.PytestWarning)
