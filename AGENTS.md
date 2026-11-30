# Project instructions

Read the [quick start](README.md) for the runnable demo and the [architecture](docs/architecture.md) for the event contracts and process boundaries.

- Keep three independent executables. The viewer subscribes directly to Camera and Pose. Consumers must survive provider SIGKILL and keep their existing LoLa proxy and subscription across relaunch.
- Use typed `mw::com` skeletons and proxies for the S-CORE build. Give each role its own manifest with a distinct, stable `global.applicationID`.
- Keep S-CORE modules as external Bzlmod dependencies. Follow SCRAMPLE and reference_integration registry and override patterns, and check in the resolved `MODULE.bazel.lock`.
- Identify video by producer epoch and sequence. Keep buffers bounded and release middleware samples before inference or rendering. Preserve NV12 frames and 17 COCO keypoints per person.
- Use synthetic frames and dummy inference for host integration. Keep native LoLa SIGKILL tests and CMake snapshot tests separate, and name the transport when reporting results.
- Update [architecture](docs/architecture.md) for changed design decisions and [status](docs/status.md) for verified behavior and open work. Raspberry Pi 5 deployment on QNX 8, physical capture and neural-network inference are later milestones. Safety qualification is outside the project scope.
- Scope changes to the task and preserve unrelated user work.

## Component layout

- Keep each executable and its private implementation in its own `apps/<role>/` package. MoveNet and its runtime loading belong to the estimator. Matching and rendering belong to the viewer. Applications may depend on interfaces and shared libraries. Keep application-to-application dependencies out of the build graph.
- Keep shared event contracts and service types in `interfaces/`. This package has no project dependencies.
- Use `libs/application/` for process helpers and frame timing, `libs/transport/` for LoLa and snapshot adapters, `libs/image/` for NV12 utilities, and `libs/synthetic_scene/` for generated frames and poses. Shared libraries may use interfaces and other libraries they need. Keep reusable libraries independent of application code.
- Keep headers beside their implementation and include them by repository-root-relative path. Define focused Bazel targets with explicit dependencies and restrict visibility to intended consumers. Keep CMake on the same application sources with the snapshot adapter.
