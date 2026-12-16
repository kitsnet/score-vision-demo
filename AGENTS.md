# Project instructions

Read the [quick start](README.md) for the runnable demo and the [architecture](docs/architecture.md) for the event contracts and process boundaries.

- Keep the three vision executables independent. The viewer subscribes directly to Camera and Pose. Surviving consumers keep their existing LoLa proxies and subscriptions across provider SIGKILL and relaunch.
- Use Bazel as the sole project build system. Use typed `mw::com` skeletons and proxies over genuine S-CORE LoLa in all application builds. Give each role its own manifest with a distinct, stable `global.applicationID`.
- Keep S-CORE modules as external Bzlmod dependencies. Follow SCRAMPLE and reference_integration registry and override patterns, and check in the resolved `MODULE.bazel.lock`.
- Identify video by producer epoch and sequence. Keep buffers bounded and release middleware samples before inference or rendering. Preserve NV12 frames and 17 COCO keypoints per person.
- Keep Launch Manager configuration and packaging in `deploy/lifecycle/`, autonomous QNX image assembly in `deploy/qnx/`, and recovery policy in `apps/vision_state_manager/`. Preserve direct shell startup. Report readiness after local initialization, independent of data-service availability.
- Report native Lifecycle Alive indications from completed application loop work. Preserve healthy idle and dependency-outage behavior. Keep the State Manager's bounded recovery policy and verify supervision failures separately from process crashes. [Health supervision](docs/health-supervision.md)
- Test application logic with middleware-free unit tests. Use genuine S-CORE middleware with synthetic frames and dummy inference for multiprocess integration. Keep managed lifecycle and standalone LoLa SIGKILL tests separate, and name the transport when reporting results.
- Require KVM in hosted QNX validation. Keep TCG explicit for local development. Run the autonomous crash and authorization scenario and the autonomous supervision scenario as separate mandatory QNX targets.
- Generate the autonomous image's manifests at build time. Keep ITF an external observer and fault injector for the booted image, and keep the separate test that stages randomized manifests and launches Lifecycle manually. [QNX deployment](docs/deployment.md)
- Derive managed credentials, LoLa authorization, autonomous QNX application security types and runtime ownership from `deploy/lifecycle/identities.json`. Keep standalone development unprivileged. Record tested authorization separately from configuration in the [authorization model](docs/security.md).
- Keep per-process QNX policy rules under `deploy/qnx/security/processes/` and declarations and attribute membership in the manually maintained `types.txt`.
- Compile the reviewed QNX policy with the pinned SDK and enforce it before autonomous Launch Manager starts. Keep LoLa endpoint and recovery permissions consistent with the pinned implementation and its Assumptions of Use. Keep policy diagnostics and faults external to ordinary application domains.
- For hardware and service bring-up, start from the reviewed policy and prefer selectively unrestricted types under `secpolgenerate` to repeated incomplete restrictive builds. Use the explicit diagnostic image targets. Preserve process identities, application isolation and LoLa authorization. Keep normal deployments enforced by default and diagnostic artifacts visibly distinct. [Policy development workflow](docs/security.md#policy-development-for-hardware-and-services)
- Exercise complete initialization, normal operation, orderly shutdown and restart before analyzing a collection. Treat generated rules as evidence. Classify each operation as a service requirement, an avoidable operation, incorrect configuration, an incorrect credential transition or an implementation problem. Remove unnecessary privileged operations where practical.
- Scope legitimate grants so they remain valid across reboots, workloads and dynamic allocation. Balance the security benefit against maintenance and the demonstrator's objectives, including when choosing memory ranges for trusted platform services. Validate representative behavior under the reviewed, enforced immutable policy.
- Update [architecture](docs/architecture.md) for changed design decisions and [status](docs/status.md) for verified behavior and open work. Preserve the Raspberry Pi 5 QNX deployment, physical IMX708 capture, MoveNet inference, live HDMI presentation and recovery HUD verified for the [Hackathon-2026 submission](https://github.com/kitsnet/score-vision-demo/tree/Hackathon-2026). Safety qualification is outside the project scope.
- Scope changes to the task and preserve unrelated user work.
- Use Baselibs `mw::log` for application diagnostics and `DIAG` for integration records. Keep optional DataRouter startup independent of the vision Run Targets and Alive Supervision. [Logging deployment](docs/deployment.md#logging-profiles-and-datarouter)

## Operational approval and test scope

- Reuse already approved tools and access for authorized local build, test and board work. Obtain explicit maintainer approval before installing, enabling or exposing network-facing software.
- Test the changed behavior and the required merge checks. Reuse existing evidence for unchanged hardware, security policy, inference configuration and thermal behavior. Use a draft PR during development and reserve full validation for a reviewed candidate or a specific regression that needs it.

## Component layout

- Keep each executable and its private implementation in its own `apps/<role>/` package. MoveNet and its runtime loading belong to the estimator. Matching and rendering belong to the viewer. Applications may depend on interfaces and shared libraries. Keep application-to-application dependencies out of the build graph.
- Keep shared event contracts and service types in `interfaces/`. This package has no project dependencies.
- Use `libs/application/` for process helpers and frame timing, `libs/transport/` for LoLa adapters, `libs/image/` for NV12 utilities, and `libs/synthetic_scene/` for generated frames and poses. Shared libraries may use interfaces and other libraries they need. Keep reusable libraries independent of application code.
- Keep headers beside their implementation and include them by repository-root-relative path. Define focused Bazel targets with explicit dependencies and restrict visibility to intended consumers.
- Work on a dedicated branch from `main`, keep changes scoped to one logical task, run relevant tests before opening a PR, and target PRs at `main`. Do not merge without maintainer approval or bypass failing CI checks.

## Pull request validation

- Run Linux applications with unprivileged identities. In managed CI integration tests, use sudo for test orchestration and credential transitions on disposable GitHub-hosted runners. Review the entire external candidate before approving any native workflow, including Linux. When licensed CI is enabled, run QNX x86_64 validation automatically for ready same-repository PRs. For an external PR, require a maintainer dispatch from `main` with the reviewed full head SHA. [CI trust model](docs/ci-trust-model.md)
- Test GitHub's prospective merge commit and publish `qnx/validation` on the verified PR head. Require the four Linux checks and `qnx/validation` on the current candidate before merging. Status jobs use trusted metadata and run without a source checkout. Keep status-writing permissions and QNX credentials out of the same job.
- Build the S-CORE Logging client check and upstream DataRouter in Linux and both QNX build configurations. Keep build verification in `tests/logging/`. [Logging build checks](docs/testing.md#logging-build-verification)
- Keep QNX AArch64 cross-builds on demand through the manual workflow. Require local Raspberry Pi 5 verification at relevant release milestones. Defer hardware-in-the-loop CI until a dedicated board runner supports boot verification, authorized fault injection and controlled teardown. [Verification strategy](docs/testing.md#verification-strategy)
- Provision locked QNX archives in private GHCR through the trusted publisher. Treat candidate lockfile metadata as data and keep package write access out of candidate builds. Require explicit repository opt-in for licensed CI and persistent QNX caches. Restore dedicated Bazel caches only for eligible jobs and publish shared snapshots only from trusted main maintenance. [CI caching](docs/ci-caching.md)
- Follow the [contribution guide](CONTRIBUTING.md) for dispatch, retries and required branch protection. Keep routine CI pre-merge and retain manual regression runs.
