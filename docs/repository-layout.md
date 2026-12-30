# Repository layout

[Directory map](#directory-map) · [File types](#file-types) · [Deployment inputs](#deployment-inputs) · [Tests](#find-the-right-test) · [Layout review](#layout-review)

New to the code? Follow one frame below. When changing code, open the owning package's `BUILD.bazel` alongside the source. When reviewing a change, trace its inputs through packaging to the test that exercises the deployed behavior. [AGENTS.md](../AGENTS.md) gives project instructions and [CONTRIBUTING.md](../CONTRIBUTING.md) covers pull requests and required checks.

## Follow one frame

1. The [camera](../apps/camera_provider/main.cpp) publishes an NV12 image. Open [interfaces/types.h](../interfaces/types.h) to see how `VideoFrame` and `PoseFrame` share a `FrameId` made of camera epoch and sequence.
2. The [estimator loop](../apps/pose_estimator/estimator.h) copies the frame, releases the LoLa sample before inference and publishes a pose. The [viewer](../apps/pose_viewer/main.cpp) subscribes directly to Camera and Pose. Its Camera subscription keeps video moving during estimator recovery.
3. To find out why a skeleton appears on a particular frame, open [presentation.h](../apps/pose_viewer/presentation.h). It delegates exact matching to [matcher.h](../apps/pose_viewer/matcher.h) and live overlay selection to [live_presentation.h](../apps/pose_viewer/live_presentation.h). [render.h](../apps/pose_viewer/render.h) draws the result.

Try this from the repository root on the [Linux development setup](quickstart/linux.md). The first two commands work with Git alone.

```sh
git ls-files 'apps/pose_viewer/*'
git grep -n -w 'Matcher' -- apps/pose_viewer
bazel query --lockfile_mode=error 'tests(//apps/pose_viewer:all)'
bazel test --lockfile_mode=error --test_output=errors //apps/pose_viewer:matcher_test
```

In `//apps/pose_viewer:matcher_test`, the part before the colon names the package. The rest names a target in its [BUILD.bazel](../apps/pose_viewer/BUILD.bazel). Read `srcs` and `hdrs` for files, `deps` for dependencies, `data` for runtime inputs and `visibility` for allowed consumers.

A subdirectory belongs to the enclosing package until it has a Bazel build file of its own. For example, [common/bounded_log_test.py](../deploy/qnx/common/bounded_log_test.py) runs as `//deploy/qnx:bounded_log_test`. To list package boundaries in this checkout, run `git ls-files BUILD.bazel '*/BUILD.bazel'`.

## Directory map

Paths are relative to the repository root. Use this table to choose the package for a change. The [architecture](architecture.md#component-dependencies) explains the dependency boundaries.

| Path | What belongs here |
| --- | --- |
| [interfaces/](../interfaces/) | Event payloads, validation and service types for Camera, Pose, managed Status and optional PipelineStatus. |
| [apps/camera_provider/](../apps/camera_provider/) | Synthetic and replay sources, plus [IMX708 capture](../apps/camera_provider/imx708.cpp) on the Pi. |
| [apps/pose_estimator/](../apps/pose_estimator/) | Dummy inference, [MoveNet and runtime loading](../apps/pose_estimator/movenet.cpp), and the [Hailo client](../apps/pose_estimator/hailo_client.h), [worker](../apps/pose_estimator/hailo_worker.cpp) and [YOLO decoder](../apps/pose_estimator/yolo_pose.cpp). |
| [apps/pose_viewer/](../apps/pose_viewer/) | Matching, rendering, PPM files, QNX Screen output and the recovery HUD. |
| [apps/vision_diagnostics/](../apps/vision_diagnostics/) | Optional C++ subscriber to Camera and Pose that publishes metadata on Vision/PipelineStatus over LoLa. |
| [apps/sovd_gateway/](../apps/sovd_gateway/) | C++ PipelineStatus subscriber and Rust OpenSOVD server on Linux x86_64, QNX x86_64 and QNX AArch64. |
| [apps/sovd_client/](../apps/sovd_client/) | Python host client for reading or watching pipeline status over HTTP. |
| [apps/vision_state_manager/](../apps/vision_state_manager/) | Lifecycle calls and Status publication in [main.cpp](../apps/vision_state_manager/main.cpp), bounded retry decisions in [recovery_policy.cpp](../apps/vision_state_manager/recovery_policy.cpp). |
| [apps/rpi5_camera_probe/](../apps/rpi5_camera_probe/) and [apps/rpi5_screen_probe/](../apps/rpi5_screen_probe/) | Standalone hardware diagnostics for board bring-up. |
| [libs/application/](../libs/application/) | Command-line startup, signal handling, errors and logging. [Frame timing and epoch generation](../libs/application/BUILD.bazel) have separate targets. |
| [libs/transport/](../libs/transport/) | [Typed LoLa publisher and subscriber adapters](../libs/transport/score_transport.h), including discovery and sample delivery. |
| [libs/image/](../libs/image/) | NV12-to-RGB conversion for MoveNet, the Hailo worker and the viewer, plus NV12 downscaling for physical capture. |
| [libs/synthetic_scene/](../libs/synthetic_scene/) | Generated NV12 frames and corresponding deterministic poses. |
| [config/](../config/) and [generate_manifests.py](../generate_manifests.py) | Vision service template, shared LoLa manifest construction and standalone command line. |
| [deploy/lifecycle/](../deploy/lifecycle/) | Managed identities, Launch Manager configuration, manifests, logging profiles and packaging for Linux and QNX. |
| [deploy/qnx/](../deploy/qnx/) | Autonomous images. [common/](../deploy/qnx/common/) holds shared startup and runtime helpers, [x86_64/](../deploy/qnx/x86_64/) adapts QEMU boot, [rpi5/](../deploy/qnx/rpi5/) assembles board images and owns [Hailo service recovery](../deploy/qnx/rpi5/hailo_supervisor.cpp), and [security/](../deploy/qnx/security/) builds policy. |
| [tests/](../tests/) | Shared multiprocess scenarios, platform fixtures and logging build checks. Look beside the implementation for [unit tests](#find-the-right-test). |
| [third_party/](../third_party/) | [TensorFlow Lite](../third_party/tflite/) and [Hailo](../third_party/hailo/) dependency recipes, the [QNX credential helper](../third_party/qnx_credential_helper.py) and [upstream notices](../third_party/NOTICE). Bazel resolves S-CORE modules externally. |
| [.github/](../.github/) | [Workflows](../.github/workflows/) select jobs, [local actions](../.github/actions/) share setup, and [ci/](../.github/ci/) holds scripts and policy tests. Review all three for [trust and credential changes](ci-trust-model.md). |
| [docs/](./) | [Quick starts](quickstart/) run this demo. [Tutorials](tutorials/README.md) build a separate example. [Status](status.md) summarizes results and open work, [verification/](verification/) records the runs, and [experiments/](experiments/) tracks investigations. |

## File types

| Files | How to read them |
| --- | --- |
| [MODULE.bazel](../MODULE.bazel), [MODULE.bazel.lock](../MODULE.bazel.lock) | Edit Bzlmod dependencies, toolchains and overrides in the module. Commit the resolved lockfile with dependency changes. [.bazelversion](../.bazelversion) pins Bazel and [.bazelrc](../.bazelrc) defines registries and build profiles. |
| [BUILD.bazel](../BUILD.bazel), `*.bzl`, `*.BUILD` | Package targets, reusable [Starlark rules and macros](../deploy/qnx/rpi5/ifs.bzl) or [extensions](../third_party/tflite/dependencies.bzl), and [build definitions for external repositories](../third_party/tflite/runtime.BUILD). The root package also exposes application aliases and the portable test suite. |
| `*.cpp`, `*.h`, `*_test.cpp` | C++ implementations, adjacent headers and GoogleTest cases. Many policies live entirely in headers. Use repository-root-relative includes. |
| `*.py`, `*.sh`, `*.yml` | Python generators, audits and tests, shell scripts and GitHub Actions definitions. Check the interpreter and where the file runs. Some guest commands such as [vision-control](../deploy/qnx/common/vision-control) have no extension. |
| `*.json`, `*.conf`, `*.cfg` | JSON covers service templates, role identities and [reviewed shell dependencies](../deploy/qnx/rpi5/shell-dependencies.json). The Pi uses `.conf` for [sensor settings](../deploy/qnx/rpi5/multimedia/sensor-rpi5.conf) and `.cfg` for [policy collection](../deploy/qnx/security/collection/). |
| `*.build`, `*.txt`, `*.txt.in` | Lowercase [build fragments](../deploy/qnx/rpi5/boot.build) feed QNX image assembly. Context matters for text files. Compare [firmware settings](../deploy/qnx/rpi5/config.txt), [security declarations](../deploy/qnx/security/types.txt) and a [credential template](../deploy/qnx/security/processes/rpi5_credentials.txt.in). |
| `*.patch` | Local changes to external sources. Trace each patch to the module, dependency recipe or board build that applies it. For example, the root module applies both the [Lifecycle patches](../deploy/lifecycle/patches/) and the [QEMU patches](../tests/qnx/) when resolving dependencies. |
| `*.md`, `*.png`, [LICENSE](../LICENSE), [NOTICE](../NOTICE) | Guides, illustrations and project licensing. For upstream provenance see [third_party/NOTICE](../third_party/NOTICE). |

[.clang-format](../.clang-format) and [pyproject.toml](../pyproject.toml) configure C++ and Python formatting. The [Bazel formatting targets](testing.md#formatting) also check Starlark.

**Local output.** `build/` holds staging files and demo output. `bazel-bin/`, `bazel-out/` and `bazel-testlogs/` point into Bazel's output tree. Use `git ls-files` to see tracked files and [.gitignore](../.gitignore) for exclusions. Keep SDK archives, licenses, credentials, downloaded models, captures and built images out of Git.

## Deployment inputs

**Which manifest should I edit?** Start with [config/mw_com_config.json](../config/mw_com_config.json) for vision services. The generated `etc/mw_com_config.json` in the managed bundle serves a different purpose. It describes Launch Manager's Control service. The [packaging rules](../deploy/lifecycle/BUILD.bazel) take its template from the external Lifecycle module.

| Change | Follow these inputs to their consumers |
| --- | --- |
| Standalone LoLa | [generate_manifests.py](../generate_manifests.py) produces three role files for the invoking user. Add `--diagnostics` to include the standalone observer. Reuse them across restarts in the same run. |
| Managed LoLa | [manifests.py](../deploy/lifecycle/manifests.py) combines the shared vision builder with Lifecycle's Control template and [identities.json](../deploy/lifecycle/identities.json). [prepare.py](../deploy/lifecycle/prepare.py) installs manifests in the Linux bundle. [generate_deployment_manifests.py](../deploy/lifecycle/generate_deployment_manifests.py) creates six deterministic files at build time for autonomous QNX. |
| Startup and supervision | [launch_manager_config.json](../deploy/lifecycle/launch_manager_config.json) defines Run Targets and supervision. [generate_launch_config.py](../deploy/lifecycle/generate_launch_config.py) applies platform and role settings before [Bazel packages the compiled configuration](../deploy/lifecycle/BUILD.bazel). See [Alive Supervision](health-supervision.md) for what each loop reports. |
| Credentials and permissions | Trace [identities.json](../deploy/lifecycle/identities.json) through [boot settings](../deploy/qnx/common/generate_identity_settings.py) and [generated transitions](../deploy/qnx/security/generate_roles.py). Maintain types and memberships in [types.txt](../deploy/qnx/security/types.txt), shared LoLa rules in [lola.txt](../deploy/qnx/security/lola.txt) and grants in [processes/](../deploy/qnx/security/processes/). Check [tested authorization](security.md) separately. |
| Diagnostics | [generate_logging_config.py](../deploy/lifecycle/generate_logging_config.py) builds per-role profiles. [logging.json](../deploy/lifecycle/logging.json) supplies the fallback. Follow [log-channels.json](../deploy/lifecycle/log-channels.json) for the optional [DataRouter](deployment.md#logging-profiles-and-datarouter) and [tests/support/diagnostics.py](../tests/support/diagnostics.py) for integration records. |
| Pi boot or hardware | Start with the [image targets](../deploy/qnx/rpi5/BUILD.bazel), [multimedia package](../deploy/qnx/rpi5/multimedia/) and [image audit](../deploy/qnx/rpi5/README.md#image-variants-and-checks). Review changed shell commands before updating their recorded hashes. The [board guide](../deploy/qnx/rpi5/README.md) distinguishes enforced images from diagnostic collectors. |

## Find the right test

| Scope | Where to look |
| --- | --- |
| Application logic and build inputs | Look for adjacent `*_test.cpp` or `*_test.py` files. [//:linux_portable_tests](../BUILD.bazel) lists the portable checks, including manifests, Pi audits and formatting. |
| Standalone and managed LoLa | [restart.py](../tests/restart.py) kills and relaunches the vision processes directly. [lifecycle.py](../tests/lifecycle.py) checks managed recovery. Both use [support/](../tests/support/). The [Linux tests](../tests/linux/) use the S-CORE Integration Test Framework (ITF) to run scenarios in fresh Docker containers. When adding a Python dependency, check both the Bazel runfiles and the Docker uploads used by [test_restart.py](../tests/linux/test_restart.py) and [test_lifecycle.py](../tests/linux/test_lifecycle.py). |
| QNX test fixtures | [//tests/qnx:image](../tests/qnx/BUILD.bazel) serves standalone restart. [test_sovd.py](../tests/qnx/test_sovd.py) uses a separate `//tests/qnx:sovd_image` for local diagnostics. [test_lifecycle.py](../tests/qnx/test_lifecycle.py) stages randomized manifests and starts Launch Manager manually on `//tests/qnx:lifecycle_image`. |
| Autonomous QNX | [//deploy/qnx:image](../deploy/qnx/BUILD.bazel) starts Lifecycle at boot. [test_deployment.py](../tests/qnx/test_deployment.py) observes and injects faults from outside. `//tests/qnx:deployment` covers crashes and authorization, while `//tests/qnx:supervision` exercises stalls in a separate guest. |
| Hailo | [Portable decoder, statistics and supervisor checks](testing.md#middleware-independent-unit-tests) run on Linux. Check [service replacement](experiments/hailo-qnx.md#automatic-service-recovery) on the [enforced live Pi image](quickstart/hailo.md). |
| Logging | [//tests/logging](../tests/logging/BUILD.bazel) builds the client and upstream DataRouter. [dlt.py](../tests/dlt.py) decodes runtime traffic. |
| Docs and CI | Run `python3 .github/ci/check_links.py` for local links and anchors. Run `python3 -m unittest discover -s .github/ci -p 'test_*.py'` with `jq` on `PATH` for the full [CI policy suite](../.github/ci/). |

See the [test guide](testing.md) for exact flags, prerequisites and platform coverage. When moving a file, check Bazel labels, Python imports, bundle destinations, test uploads and Markdown links. Update this map when ownership or entry points change.

## Layout review

The split between contracts, libraries and roles makes it possible to test frame selection without starting middleware. Keep that split and the adjacent tests. Use the same ownership boundaries when reorganizing deployment and test code.

- **Linux test fixtures.** Keep shared Docker setup under `tests/linux/` and leave each scenario in charge of its own payload. Run both ITF targets after changing shared uploads.
- **Pi image checks.** Keep host-side audits together within the board package. They can share Python helpers without creating a new Bazel package or changing public image labels. Verify both the portable tests and the packed images after a move.
- **Manifest generation.** The root script doubles as a library for managed builds. If more consumers arrive, consider extracting the shared vision builder beside its template in `config/`. Preserve the root command and check both the Linux bundle and Docker uploads when changing import paths.
