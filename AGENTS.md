# Project instructions

Read the [quick start](README.md) for the runnable demo and the [architecture](docs/architecture.md) for the event contracts and process boundaries.

- Keep the three vision executables independent. The viewer subscribes directly to Camera and Pose. Surviving consumers keep their existing LoLa proxies and subscriptions across provider SIGKILL and relaunch.
- Use Bazel as the sole project build system. Use typed `mw::com` skeletons and proxies over genuine S-CORE LoLa in all application builds. Give each role its own manifest with a distinct, stable `global.applicationID`.
- Keep S-CORE modules as external Bzlmod dependencies. Follow SCRAMPLE and reference_integration registry and override patterns, and check in the resolved `MODULE.bazel.lock`.
- Identify video by producer epoch and sequence. Keep buffers bounded and release middleware samples before inference or rendering. Preserve NV12 frames and 17 COCO keypoints per person.
- Keep Launch Manager configuration and packaging in `deploy/lifecycle/` and recovery policy in `apps/vision_state_manager/`. Preserve direct shell startup. Report readiness after local initialization, independent of data-service availability.
- Test application logic with middleware-free unit tests. Use genuine S-CORE middleware with synthetic frames and dummy inference for multiprocess integration. Keep managed lifecycle and standalone LoLa SIGKILL tests separate, and name the transport when reporting results.
- Update [architecture](docs/architecture.md) for changed design decisions and [status](docs/status.md) for verified behavior and open work. Raspberry Pi 5 deployment on QNX 8, physical capture and neural-network inference are later milestones. Safety qualification is outside the project scope.
- Scope changes to the task and preserve unrelated user work.

## Component layout

- Keep each executable and its private implementation in its own `apps/<role>/` package. MoveNet and its runtime loading belong to the estimator. Matching and rendering belong to the viewer. Applications may depend on interfaces and shared libraries. Keep application-to-application dependencies out of the build graph.
- Keep shared event contracts and service types in `interfaces/`. This package has no project dependencies.
- Use `libs/application/` for process helpers and frame timing, `libs/transport/` for LoLa adapters, `libs/image/` for NV12 utilities, and `libs/synthetic_scene/` for generated frames and poses. Shared libraries may use interfaces and other libraries they need. Keep reusable libraries independent of application code.
- Keep headers beside their implementation and include them by repository-root-relative path. Define focused Bazel targets with explicit dependencies and restrict visibility to intended consumers.
- Work on a dedicated branch from `main`, keep changes scoped to one logical task, run relevant tests before opening a PR, and target PRs at `main`. Do not merge without maintainer approval or bypass failing CI checks.
