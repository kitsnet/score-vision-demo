# Development journey

This is the engineering record behind the [showcase](../README.md). Dates use the maintainer's local calendar. Git commits and PRs establish when changes entered the repository. Verification records and Actions jobs establish what ran and where. A review of relevant local Codex sessions establishes examples of work performed with tools and exchanges with the maintainer. The first observed activity in those records is an earliest confirmed example, and the precise date an access permission was first granted can be earlier. Git authorship alone cannot establish who proposed, executed or approved a change.

## Technical milestones and delegated work

| Period | Technical milestones | Engineering work delegated to Codex |
| --- | --- | --- |
| **Nov 30** | A three-process Linux prototype published Camera and Pose events. Bazel builds exercised genuine LoLa on Linux, Docker and QNX. The CMake development path used file snapshots. A QNX run under TCG exposed slow observation and an accelerated guest clock in later inference probes. [Initial commit](https://github.com/kitsnet/score-vision-demo/commit/878f234) · [Initial verification and QEMU timing](status.md#earlier-integration-verification--30-november-2026) | The first relevant local record already combines repository preparation and implementation with Bazel builds, process tests and a local fault command. The maintainer asked whether the existing three-app test could reuse upstream ITF and prove the QNX target. Codex built and tested the guest, investigated KVM access, and ran inference probes. The local record leaves the division of initial design and commit preparation in the preceding ChatGPT project open. |
| **Dec 1** | MoveNet replay and alternative detector probes followed the synthetic pipeline. The directory refactor established app, interface and shared library boundaries. S-CORE Lifecycle integration and removal of the historical CMake path preceded [PR #1], which added CI, and [PR #2], which made the QNX IFS boot Lifecycle autonomously. [Detector investigation](https://github.com/kitsnet/score-vision-demo/commit/3348bdf) · [Lifecycle integration](https://github.com/kitsnet/score-vision-demo/commit/ecae69c) · [CMake removal](https://github.com/kitsnet/score-vision-demo/commit/16fafe1) | Codex prepared commits, ran builds and restart checks, debugged QEMU and inspected hosted check and run results. The maintainer had asked for upstream test infrastructure reuse and reproducible SDK inputs. The earlier records already show local runtime responsibility before this PR workflow. |
| **Dec 2** | [PR #3] gave the roles distinct identities. [PR #4] enforced QNX policy before Lifecycle. [PR #5] added progress-based Alive Supervision. [PR #6] required KVM inside the actual test sandbox and separated autonomous crash and authorization from supervision. [PR #7] separated AArch64 cross-builds from routine x86_64 validation. [Passing hosted KVM jobs](https://github.com/kitsnet/score-vision-demo/actions/runs/46956021616) | Codex exercised policy diagnostics, injected managed faults, ran guest regressions and investigated runner behavior. An initial runner ACL passed outside Bazel and failed inside the sandbox. The resulting gate checked the actual execution context. Changes to required checks and policy went through maintainer review. |
| **Dec 3–4** | Dependency alignment and Logging checks landed in [PR #8], application logging and optional DataRouter in [PR #9], and SDK publication and Bazel cache maintenance in [PR #10] and [PR #11]. [PR #12] assembled the autonomous Pi deployment. [PR #13] fixed the reproduced Linux retained LoLa service-ID collision. The trusted 8.0.5 archive seed in [PR #15] preceded the migration in [PR #14]. [PR #16] added lightweight draft checks, strict documentation classification, cancellation and Linux output-base reuse. [Failed cache maintenance run](https://github.com/kitsnet/score-vision-demo/actions/runs/47098202265) · [Hosted 8.0.5 seed](https://github.com/kitsnet/score-vision-demo/actions/runs/47409459433) · [Runner-time baseline](ci-caching.md#runner-time-and-cache-refresh-decisions) | Codex investigated provisioning and managed startup, reproduced failures, built and audited images, and interpreted serial and DLT observations. The maintainer performed early physical boots and supplied board observations. In the SDK migration the maintainer explicitly approved the narrowly scoped SSH preauthentication credential transition, after diagnosis of two blocked autonomous tests. The early board records establish serial evidence reaching the agent. They leave the first direct serial operation open. |
| **Dec 6–7** | [PR #17] established standalone IMX708 and Screen probes under immutable policy, with separate diagnostic images for policy collection. [PR #18] integrated the vendor backends with dummy poses. [PR #19] added native TensorFlow Lite and MoveNet, fixed backward playback and measured inference profiles. [PR #20] deferred network boot. [PR #21] separated live video timing from inference timing, and [PR #22] added the recovery status HUD. [Hosted PR #18 KVM validation](https://github.com/kitsnet/score-vision-demo/actions/runs/47687190946) · [Pi measurements and recovery](status.md#managed-raspberry-pi-5-multimedia-pipeline) | The Dec 6–7 records show direct Codex serial-console operation, log collection, process inspection, fault commands and image staging. Codex ran configuration and presentation experiments and checked the replacement estimator against recorded frame IDs and process state. The maintainer connected HDMI and power, moved SD media and watched colors, stutter, overlays and the recovery panel. Moving subjects and empty scenes depended on human participation. The maintainer chose smooth video over exact temporal alignment for live presentation. |
| **Dec 8–9** | [PR #23] documented the XNNPACK experiment and kept the native runtime. [PR #24] prepared a source-only public release with separate cache opt-in and trusted licensed paths. [PR #25] restored reusable-workflow secret forwarding after a hosted QNX attempt staged the SDK and failed at compiler license staging. [Public marker experiment](ci-trust-model.md#public-experiment) · [Passing draft policy job](https://github.com/kitsnet/score-vision-demo/actions/runs/48178639075/job/147875323605) · [Failed licensed run](https://github.com/kitsnet/score-vision-demo/actions/runs/48370016796) | Codex built and tested the delegate prototype, analyzed controlled native replay, and helped investigate public CI, cache exposure and credential delivery. It could inspect and test workflow behavior. Decisions about licensing, retained resources, repository visibility, and readiness to merge belonged to the maintainer. The public internal ready-candidate run is a rollout check, with prior hosted runs and the local policy tests as supporting evidence. |

## How the standing instructions changed

- The early commits captured the process and subscription boundaries and the requirement to identify frames across provider restarts. The refactor and CMake removal made per-role packages and a single Bazel build path part of the working contract. [CMake removal](https://github.com/kitsnet/score-vision-demo/commit/16fafe1) · [Architecture](architecture.md)
- PRs #2–7 added autonomous image assembly, per-role identities, immutable security policy, progress-derived Alive and distinct runtime checks. They tied the test requirements to the platform behavior the maintainer cared about. [PR #4] · [PR #5] · [PR #6]
- PRs #8–10 added dependency alignment, platform logging and trusted SDK and cache handling. PR #17 recorded selective policy collection and the need to review operations before granting them. PR #21 made reuse of approved tools and evidence, focused testing and explicit approval for network-facing software standing rules. PR #24 extended the CI rules for public release. [Instruction history](https://github.com/kitsnet/score-vision-demo/commits/main/AGENTS.md) · [Current instructions](../AGENTS.md)

## Experiments that stopped

- **Alternate inference backends.** Standalone ONNX probes measured CPU time and person counts on a small clip. Some alternatives were faster in the KVM guest and some returned extra detections. End-to-end LoLa integration, labelled quality assessment and Hailo-8L execution remained open. The shipped example had a working MoveNet path, so the alternative probes stayed as evidence for later work. [Detector results](status.md#alternative-pose-detectors)
- **Paced playback.** A delay fixed the backward frame transitions observed on HDMI and kept exact overlays. It also tied perceived motion to inference cadence and added latency. The live mode now advances with the camera. Exact matching remains available for verification. [Physical paced playback](status.md#physical-movenet-and-chronological-playback) · [Live results](status.md#low-latency-live-presentation)
- **Network boot.** The host-side TFTP feasibility checks passed their limited scope. Neither board network boot path ran. The known-good QNX SD remained the recovery path, and separate EEPROM recovery media was unavailable. [Investigation and recovery notes](rpi5-network-boot.md)
- **XNNPACK on QNX.** The port built, CPU feature probes passed and delegate creation succeeded. The pinned delegate rejected a dynamic tensor before partitioning, leaving zero delegated nodes. The experiment stopped at the initial profile since further measurements would have been native inference. [PR #23] · [Graph and port findings](../third_party/tflite/README.md#xnnpack-experiment-deferred)

## Maintainer confirmation

- Confirm the initial ChatGPT and Codex handoff, which early architectural choices and commits originated there, and whether a commit-preparation-only phase existed before local builds and tests.
- Confirm the first direct serial operation, the order in which image staging, physical fault injection and unattended measurements were delegated, and any earlier approvals absent from the local sessions.
- Confirm any ChatGPT design or review contributions that should be attributed individually, and the precise owner approval and rollout milestones to cite once public ready-candidate validation is available.

The records show who issued specific observed commands and who reported physical observations. They leave portions of design authorship, first permissions and off-repository work unresolved.

[PR #1]: https://github.com/kitsnet/score-vision-demo/pull/1
[PR #2]: https://github.com/kitsnet/score-vision-demo/pull/2
[PR #3]: https://github.com/kitsnet/score-vision-demo/pull/3
[PR #4]: https://github.com/kitsnet/score-vision-demo/pull/4
[PR #5]: https://github.com/kitsnet/score-vision-demo/pull/5
[PR #6]: https://github.com/kitsnet/score-vision-demo/pull/6
[PR #7]: https://github.com/kitsnet/score-vision-demo/pull/7
[PR #8]: https://github.com/kitsnet/score-vision-demo/pull/8
[PR #9]: https://github.com/kitsnet/score-vision-demo/pull/9
[PR #10]: https://github.com/kitsnet/score-vision-demo/pull/10
[PR #11]: https://github.com/kitsnet/score-vision-demo/pull/11
[PR #12]: https://github.com/kitsnet/score-vision-demo/pull/12
[PR #13]: https://github.com/kitsnet/score-vision-demo/pull/13
[PR #14]: https://github.com/kitsnet/score-vision-demo/pull/14
[PR #15]: https://github.com/kitsnet/score-vision-demo/pull/15
[PR #16]: https://github.com/kitsnet/score-vision-demo/pull/16
[PR #17]: https://github.com/kitsnet/score-vision-demo/pull/17
[PR #18]: https://github.com/kitsnet/score-vision-demo/pull/18
[PR #19]: https://github.com/kitsnet/score-vision-demo/pull/19
[PR #20]: https://github.com/kitsnet/score-vision-demo/pull/20
[PR #21]: https://github.com/kitsnet/score-vision-demo/pull/21
[PR #22]: https://github.com/kitsnet/score-vision-demo/pull/22
[PR #23]: https://github.com/kitsnet/score-vision-demo/pull/23
[PR #24]: https://github.com/kitsnet/score-vision-demo/pull/24
[PR #25]: https://github.com/kitsnet/score-vision-demo/pull/25
