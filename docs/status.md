# Verification status

## Verified on 30 November 2026

| Environment | Transport | Check |
| --- | --- | --- |
| Linux x86_64 host | Bazel, typed mw::com over LoLa | Built all three applications with Bazel 8.8.2 and the checked-in module lockfile. Ran the three-process restart scenario with local IPC enabled. |
| Linux x86_64 in Docker | Bazel, typed mw::com over LoLa | Ran the same restart scenario inside ITF’s disposable container. |
| QNX 8 x86_64 in QEMU | Bazel, typed mw::com over LoLa | Cross-built the applications and guest image using SDP 8.0.4. Passed the same restart scenario in the guest under software emulation. |
| Linux x86_64 host | CMake, file snapshots | Passed the development restart scenario and matcher unit test. |

The manual Linux launch also produced the image shown in the README. The S-CORE C++, Python and Starlark format checks passed. See the [test guide](testing.md) for the commands and the observations each restart test checks.

## Open work

- **Raspberry Pi 5.** Cross-build and deploy to QNX 8 on AArch64. Verify Camera Module 3 image layout, strides and capture timestamps, then add QNX Screen output.
- **Inference.** Select a model and runtime, establish distribution rights, and measure latency and memory on the Pi. Keep deterministic inputs for integration tests.
- **Crash behavior under load.** Exercise longer runs, repeated forced exits and a consumer killed while holding a middleware sample. Resource cleanup and throughput under those conditions still need measurement.
- **CI.** The Linux workflow defines separate LoLa and development jobs. Remote execution is unverified.

The demo has no production safety qualification.
