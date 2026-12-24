# Application health supervision

Managed Linux and QNX deployments use Launch Manager Alive Supervision from S-CORE Lifecycle 0.11.0. All four roles use the public C++ Alive and readiness interfaces from `@score_lifecycle//score/launch_manager:alive_cc` and `@score_lifecycle//score/launch_manager:report_running_cc`. Standalone applications run without a Launch Manager connection. The Vision State Manager keeps its four-request recovery budget. [Lifecycle source](https://github.com/eclipse-score/lifecycle/tree/v0.11.0/score/launch_manager)

| Property | Mechanism and scope |
| --- | --- |
| Process termination detection | Launch Manager observes child exits and applies the fallback Run Target. The crash scenarios exercise this separately from supervision. |
| Application liveness supervision | Launch Manager evaluates per-process Alive indications. The suspension scenario sends SIGSTOP and observes Launch Manager terminating the stopped process. |
| Execution progress monitoring | Each application's own loop sends Alive indications after completing work. The estimator stall scenario blocks that loop while the process remains scheduled. Heartbeat, deadline and logical checkpoints from the separate Health Monitor are deferred. |
| Data freshness validation | The estimator and viewer retain the existing capture-age, pose-age and frame identity checks. Temporary input loss is expected. |
| Output correctness | Frame matching and synthetic overlay checks cover the demo's data contract. Alive indications describe execution progress. |
| System-level watchdog supervision | External hardware supervision of Launch Manager itself is deferred to a hardware milestone. |

## Application reporting

The application constructs one Alive client after local initialization and before the acknowledged readiness call. Launch Manager passes the shared-memory object name in `LCM_ALIVE_INTERFACE_PATH`. The pinned API already throws when that variable is missing. The local Lifecycle patch propagates the connection errors that 0.11.0 otherwise only logs. A managed application with a broken connection exits before readiness. Only the application's main thread calls `ReportAlive()`. Reporting stops when the loop exits or sees a stop request. Destroying the client releases its shared-memory mapping. `ReportFailure()` is unimplemented in 0.11.0. [Alive API and implementation](https://github.com/eclipse-score/lifecycle/tree/v0.11.0/score/launch_manager/src/alive)

| Role | Completed work that allows a report |
| --- | --- |
| Camera | Acquisition and the publication attempt have returned. A dropped sample can occur in a live loop. A blocked acquisition or send prevents reporting. |
| Estimator | Polling, frame validation and any selected inference and publication have returned. A poll without a fresh frame also permits reporting. |
| Viewer | Discovery and event polling, matching, and any rendering or stale-image removal have returned. Idle or raw video operation continues to report progress. |
| State Manager | Activation events and recovery timers have been processed, including any Control calls due in that iteration. Idle waiting, pending activation, failed Control calls that return, deliberate RawVision and exhausted budget all continue to report progress. A blocked call withholds reports. |

### Pi hardware workers

For IMX708 and Screen, the main loop also checks the [capture or presentation worker](architecture.md#managed-raspberry-pi-multimedia). A worker can report progress while retrying an unavailable device. A three-second stall suppresses the application's Alive reports, after which the normal Lifecycle reporting windows apply.

The [Hailo worker and driver](architecture.md#service-recovery) are separate board processes. A failed or timed-out inference lets the estimator skip that frame and report progress. The board supervisor watches the worker's own progress pipe, allowing idle receives during camera outages. Suspending the **estimator** tests Lifecycle expiry. Suspending the **worker** during inference tests the QNX request timeout and board service recovery. [Separate fault procedures and evidence](quickstart/hailo.md#distinguish-the-two-recovery-paths)

## Configuration and latency

The deployment configuration sets `Reporting_And_Supervised` for all four roles. The 0.11.0 config compiler discards the Alive block for plain `Reporting`. The generator derives the minimum spacing between application reports as the reporting cycle divided by eight, rounded up. It writes that value as `VISION_ALIVE_INTERVAL_MS` for each managed process. The application uses a monotonic clock and skips missed report times. [Launch configuration](../deploy/lifecycle/launch_manager_config.json) · [Config compiler](https://github.com/eclipse-score/lifecycle/blob/v0.11.0/scripts/config_mapping/lifecycle_config.py)

| Setting | Default |
| --- | --- |
| Application reporting interval | 250 ms, subject to loop completion |
| Launch Manager evaluation cycle | 250 ms |
| Per-component reporting cycle | 2,000 ms for every role |
| Allowed indications per reporting cycle | 1 through 12 inclusive |
| Failed-cycle tolerance | 3 |
| Readiness timeout | 15 s |
| Intentional SIGTERM allowance | 5 s |
| Off transition timeout | 6 s |
| Recovery delay after fallback activation | 3 s |

The monitor starts after the component reaches its configured ready condition, even while other components in the Run Target are still starting. It anchors reporting windows to activation and consumes timestamped indications at evaluation ticks. A window outside its inclusive count bounds adds a failure. A passing window removes one accrued failure until the count returns to zero. The fourth accumulated failure expires supervision. After a healthy period, a stop that leaves one indication in the current window can require that window's remainder plus four empty windows. The expected detection range is roughly 8–10 seconds on Linux and accelerated QNX, plus evaluation and scheduling delay, depending on phase and the previously accumulated count. Overflows and data loss use separate failure paths. These timings are configuration estimates and depend on clock and scheduler behavior. [Alive evaluation](https://github.com/eclipse-score/lifecycle/blob/v0.11.0/score/launch_manager/src/daemon/src/alive_monitor/details/supervision/Alive.cpp)

The pinned failure handler first checks that the process is still active and that the event is newer than its current supervision start time. It then logs the component and PID and sends SIGKILL directly. This handles a SIGSTOPed process without resuming it or waiting for the graceful shutdown timeout. The resulting unexpected exit aborts the current transition if one is active and selects the reserved fallback target. Intentional deactivation stops evaluation before SIGTERM and escalates to SIGKILL after the configured shutdown allowance if needed. Deactivation clears cycle state, with fresh window boundaries on activation. Upstream treats a damaged checkpoint ring as a separate fault and can report that fault again on restart. [Process state and termination](https://github.com/eclipse-score/lifecycle/blob/v0.11.0/score/launch_manager/src/daemon/src/process_group_manager/details/component.cpp) · [Run Target graph](https://github.com/eclipse-score/lifecycle/blob/v0.11.0/score/launch_manager/src/daemon/src/process_group_manager/details/graph.cpp)

Linux and accelerated QNX use the same timing for synthetic video and dummy inference. The three-second recovery delay gives the viewer time to demonstrate advancing raw video between fallback and FullVision. The readiness and shutdown settings allow normal initialization and cleanup. Optional TCG runs use the same configuration. Guest-clock distortion and scheduling under software emulation can exhaust otherwise healthy reporting windows during rendering or inference. Reassess the reporting window and count range for heavier backends or new hardware. Hosted VM observations include scheduling and polling delays. [KVM timing and earlier TCG observations](verification/qnx-x86_64.md#kvm-only-qnx-validation-and-shared-timing)

## Recovery scope and fault injection

The failed estimator is taken out in fallback while Camera, Viewer and State Manager continue. The viewer keeps both LoLa subscriptions and advances raw video during the outage. The State Manager requests FullVision after the fallback settles and the timer expires. If the camera or viewer fails, its replacement starts in fallback. The surviving video role stays up and the estimator is recreated on return to FullVision. The four-request limit is per State Manager process. Because State Manager is itself in fallback, its replacement starts there with a fresh budget and the default FullVision restoration intent. A persistently failing fallback member can still make Launch Manager retry the fallback. [Managed lifecycle](architecture.md#managed-lifecycle)

For suspension testing, send `kill -STOP <pid>` from the privileged observer. Wait for FullVision and a visible overlay. Use diagnostic logging to inspect individual frame identities. The observer leaves the PID stopped and waits for Launch Manager's expiry and termination records. For an estimator loop stall, create `.fault-stall-estimator.<pid>.<epoch>` in the managed working directory as its owner. The next accepted frame blocks before inference, with the stall marker in the lifecycle log. The process remains scheduled. Use the PID from the latest estimator `READY` record and the estimator epoch from the last field of its `POSE` record. The marker targets both the PID and epoch of that process instance. Remove the test file when done. The normal QNX working directory is root-owned, and regular applications have no permission to create the marker there. The test exposes no network API. [QNX test commands](testing.md#autonomous-boot)

## Other S-CORE mechanisms

The Rust-backed Health Monitor has a public C++ alias, `@score_lifecycle//score/health_monitor:health_monitoring_cc`. The upstream C++ supervised application example uses its builder and monitors. C++ unit and integration targets also exist with a stub supervisor. Heartbeats supervise checkpoint frequency, deadlines supervise paired events, and logical monitors supervise transitions. The worker evaluates on a configured cycle and sends Alive through the same Lifecycle API while its checkpoints are healthy. A monitor failure stops reporting and destruction joins the worker. Its scheduling requirements, Rust standard library, Baselibs Rust thread and logging support, and build/toolchain requirements are additional to the native Alive client. [Health Monitor sources](https://github.com/eclipse-score/lifecycle/tree/v0.11.0/score/health_monitor) · [Supervised app example](https://github.com/eclipse-score/lifecycle/tree/v0.11.0/examples/cpp_supervised_app)

The demo uses direct progress reporting on all platforms. A Bazel build probe of the public Health Monitor alias on the previous Lifecycle 0.10.1 baseline stopped during Linux x86_64 analysis because the Rust crate-universe module extension had no lockfile entry. Both QNX configurations stopped at Rust toolchain resolution with no matching toolchain. Lifecycle's Rust toolchain development registrations do not configure the demo as a root module for QNX Rust cross-builds. The upstream Rust Health Monitor test rule is Linux-only in this release. Rust lists QNX 8 on both architectures as Tier 3 with full standard library support still in progress. A QNX integration would need separate Rust toolchain and target runtime validation for x86_64 and AArch64, followed by scheduler and policy verification. Hardware watchdog supervision of Launch Manager is separate and remains deferred. The project is QM and outside safety qualification. [Lifecycle module](https://github.com/eclipse-score/lifecycle/blob/v0.10.1/MODULE.bazel) · [Rust QNX target support](https://doc.rust-lang.org/stable/rustc/platform-support/nto-qnx.html) · [Health Monitor assumptions](https://github.com/eclipse-score/lifecycle/blob/v0.11.0/score/health_monitor/docs/safety_analysis/aou_requirements.rst)
