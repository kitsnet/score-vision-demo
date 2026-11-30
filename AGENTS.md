# Project instructions

Read the [quick start](README.md) for the runnable demo and the [architecture](docs/architecture.md) for the event contracts and process boundaries.

- Keep three independent executables. The viewer subscribes directly to Camera and Pose. Consumers must survive provider SIGKILL and keep their existing LoLa proxy and subscription across relaunch.
- Use typed `mw::com` skeletons and proxies for the S-CORE build. Give each role its own manifest with a distinct, stable `global.applicationID`.
- Keep S-CORE modules as external Bzlmod dependencies. Follow SCRAMPLE and reference_integration registry and override patterns, and check in the resolved `MODULE.bazel.lock`.
- Identify video by producer epoch and sequence. Keep buffers bounded and release middleware samples before inference or rendering. Preserve NV12 frames and 17 COCO keypoints per person.
- Use synthetic frames and dummy inference for host integration. Keep native LoLa SIGKILL tests and CMake snapshot tests separate, and name the transport when reporting results.
- Update [architecture](docs/architecture.md) for changed design decisions and [status](docs/status.md) for verified behavior and open work. Raspberry Pi 5 deployment on QNX 8, physical capture and neural-network inference are later milestones. Safety qualification is outside the project scope.
- Scope changes to the task and preserve unrelated user work.
