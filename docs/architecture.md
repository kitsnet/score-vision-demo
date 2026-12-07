# How a frame reaches the viewer

```mermaid
flowchart LR
    C[camera_provider] -->|Vision/Camera · VideoFrame| E[pose_estimator]
    C -->|Vision/Camera · VideoFrame| V[pose_viewer]
    E -->|Vision/Pose · PoseFrame| V
```

The viewer subscribes to the camera itself so that losing the estimator only costs it the overlay. Each executable has its own entry point and runs its own loop.

| Process | What it does |
| --- | --- |
| [Camera](../apps/camera_provider/main.cpp) | Publishes synthetic, recorded or Raspberry Pi IMX708 NV12 video. Each new process picks an epoch and starts its sequence at one. Replay reads one frame at a time into owned memory and continues the sequence when the recording loops. |
| [Estimator](../apps/pose_estimator/main.cpp) | Copies the latest valid, recent frame. After polling returns, it runs the selected backend and publishes a pose for that frame. The default dummy backend sleeps for 65 ms to simulate slow inference. |
| [Viewer](../apps/pose_viewer/main.cpp) | Polls both services. Exact mode renders the newest frame with a matching, fresh pose or the latest raw frame when there is no match. Live mode renders new camera frames with the latest valid skeleton available. The same RGB renderer feeds atomic PPM output and, on Raspberry Pi 5, QNX Screen. |

## Component dependencies

Each executable owns its implementation in `apps/<role>/`. The Camera and Pose types in `interfaces/` have no dependencies on the rest of the project. Application code uses those contracts and the shared libraries below.

| Library | Responsibility |
| --- | --- |
| [`application`](../libs/application/) | Signal handling, command-line startup and logging. Frame timing and epoch generation have their own target so other libraries can use them independently of transport. |
| [`transport`](../libs/transport/) | Typed LoLa publisher and subscriber adapters shared by the vision applications. |
| [`image`](../libs/image/) | NV12-to-RGB conversion shared by MoveNet and the viewer, and NV12 downscaling for physical capture. |
| [`synthetic_scene`](../libs/synthetic_scene/) | Generated NV12 frames and corresponding deterministic poses for the demo. |

Headers sit beside their implementations and use repository-root-relative include paths. The Bazel packages expose shared library headers and keep app-specific headers private to their application. [S-CORE module folder structure](https://eclipse-score.github.io/score/v0.7.3/design_decisions/process/DR-003-proc.html) · [S-CORE C++ header layout](https://eclipse-score.github.io/score/v0.7.5/design_decisions/architecture/DR-003-arch.html)

The QNX application and ImageFS toolchains share one pinned QNX SDP 8.0.5 repository for both guest architectures. The same SDK supplies the Linux policy compiler and the Raspberry Pi BSP build tools. CPU-specific compiler tools come from the upstream descriptor included in the archive. [SDK provisioning and compatibility](qnx-sdp.md)

## Frame identity and ownership

A frame’s identity is the pair **(camera epoch, sequence)**. An estimator copies that pair and the capture timestamp into its result and adds its own epoch. Restarting the camera can reuse a sequence number. A new camera epoch tells the viewer to discard its old history. A new estimator epoch identifies which process produced a pose. [Event types](../interfaces/types.h)

Video events have fixed capacity for tightly packed NV12 up to 1280 × 720. Pose events hold up to 16 people, each with 17 normalized COCO keypoints. Subscribers copy samples into application-owned memory during delivery. The middleware can reclaim its slots as soon as the callback returns, before inference or rendering begins. [LoLa adapter](../libs/transport/score_transport.h)

Use `VISION_VIEWER_MODE=exact` for verification and diagnostics that require the same camera epoch and sequence in the video and pose. This is the default for PPM output. The matcher retains up to 24 frames and 24 poses. It matches captures less than one second old with poses completed less than 600 ms ago. A skipped frame can leave a pose without a match. [Matcher](../apps/pose_viewer/matcher.h)

Use `VISION_VIEWER_MODE=live` for low-latency visualization. This is the default for Screen and the managed Pi multimedia images. The viewer keeps one latest camera frame and one latest pose result. Only new camera frames trigger rendering. The latest valid skeleton can come from an earlier frame and is reused without interpolation or prediction. A newer zero-person result clears the skeleton for the next frame, and the viewer expires poses by their source capture time. `VISION_VIEWER_MAX_POSE_AGE_MS` defaults to 250. Camera epoch changes and a one-second loss of fresh camera input clear overlay state. The same input timeout hides the Screen window and removes the PPM file. [Live presentation policy](../apps/pose_viewer/live_presentation.h)

## Estimator backends

The MoveNet backend loads a native TensorFlow Lite C library at startup. It converts the owned NV12 frame into RGB, resizes it to the configured long edge while preserving aspect ratio, and pads the right and bottom edges to dimensions divisible by 32. The estimator reads `VISION_MOVENET_LONG_EDGE` at startup and defaults to 256 pixels. It maps the model’s output back to the original frame and publishes zero to six people in the existing Pose event. [MoveNet backend](../apps/pose_estimator/movenet.cpp)

A replacement estimator uses the same Camera and Pose service contracts and estimator-role manifest. It echoes the source frame ID and capture timestamp, and creates a new estimator epoch when it starts. Relaunch one estimator at a time. The viewer’s existing subscriptions and matches apply to either backend.

## Discovery and restart

Bazel links the external S-CORE communication revision selected from the reference integration and Lifecycle 0.11.0 from the S-CORE registry. The checked-in lockfile records the registry inputs and module extension results. [Dependency pins](../MODULE.bazel) · [Lockfile](../MODULE.bazel.lock)

A publisher offers a typed skeleton. A subscriber polls for the service until it can create a typed proxy and subscribe to its event. Once subscribed, it keeps the proxy alive. LoLa handles the provider’s disappearance and return whether the process is started from a shell or by Launch Manager. `SUBSCRIBED` records each proxy’s initial subscription. [Upstream partial-restart design](https://github.com/eclipse-score/communication/tree/5fb9ce19b40dd745232ebbf379f766f0b9d4ed20/score/mw/com/impl/bindings/lola/dependability/partial_restart)

The two services share one deployment template. The manifest generator assigns the same service IDs to all participants in a run and a distinct, stable `global.applicationID` to each role. Each manifest includes the instances its role offers or consumes, with matching authorization lists across participants. LoLa uses the application ID to track a consumer’s state, including when multiple consumers share a Unix UID. [Deployment template](../config/mw_com_config.json) · [Generator](../generate_manifests.py) · [Upstream configuration tutorial](https://github.com/eclipse-score/communication/blob/5fb9ce19b40dd745232ebbf379f766f0b9d4ed20/score/mw/com/doc/tutorial/chapter_2/README.rst)

The managed Linux bundle excludes Camera and Pose service IDs already present in LoLa partial-restart markers or shared-memory object names when preparing a deployment. LoLa can retain these resources after shutdown when consumers still hold the usage lock. Reusing an ID for a different provider UID can fail when LoLa sets permissions on the existing marker. [Managed preparation](../deploy/lifecycle/prepare.py)

Application logic such as frame matching can be unit tested without starting S-CORE middleware. Multiprocess integration tests exercise LoLa allocation, discovery and reconnection through the applications’ normal entry points. [Test guide](testing.md)

## Application logging

The four vision applications use the Baselibs `score::mw::log` frontend. The deployment assigns `CAM`, `POSE`, `VIEW` and `VSM` to those applications, `CTRL` to the State Manager's operator entry point, and preserves the upstream `LCLM` and `DR` identifiers. The common `DIAG` context carries START, READY, subscriptions, frame and pose identities, render state, Run Target and recovery events, and the estimator stall marker. `INIT`, `INFR` and `CTRL` carry startup, inference and operator diagnostics. Frame-level records use debug severity. Normal console output filters them out.

The four application binaries link Baselibs' console recorder and Logging's statically registered DLTv1 remote backend. Each launched process selects its own configuration through `MW_LOG_CONFIG_FILE`. Baselibs reads the optional ECU configuration before the process configuration. Launch Manager retains Lifecycle's upstream C++ console logger. Its build selects either that logger or the Baselibs frontend, with no switch for remote registration. The project keeps the existing console option. [Logging profiles](deployment.md#logging-profiles-and-datarouter) · [Verification](testing.md#logging-build-verification)

DataRouter is an optional unmonitored QM platform process. It reads shared logging buffers and sends verbose DLTv1 over UDP multicast. The vision Run Targets and Alive Supervision have no dependency on it. [Logging deployment](deployment.md#logging-profiles-and-datarouter)

## Managed lifecycle

The four managed roles use native Lifecycle Alive Supervision. An Alive client connects before the application reports ready, then reports on its own execution path after completed loop work. Launch Manager begins evaluation when the role reaches its ready condition. On expiry it sends SIGKILL to the failed process, then handles the exit through the existing fallback. The State Manager owns the same bounded FullVision recovery. [Progress checkpoints and timing](health-supervision.md)

Launch Manager owns process creation, termination and Run Target transitions. Its reporting handshake uses the public `score_mw_lifecycle_report_running()` API, which returns whether readiness was acknowledged. The same binaries run in either mode. Managed components run with distinct numeric credentials and empty supplementary group lists. The standalone development generator grants the current user access to the three vision roles. [Authorization design](security.md) The deployment sets `VISION_LIFECYCLE_MANAGED=1` to enable readiness reporting for managed children. Direct shell launches leave it unset. Applications have their own SIGTERM handlers. [Launch configuration](../deploy/lifecycle/launch_manager_config.json) · [Readiness API](https://github.com/eclipse-score/lifecycle/blob/v0.11.0/score/launch_manager/src/lifecycle_client/src/report_running.h)

| Application | Reports ready when |
| --- | --- |
| Camera provider | The synthetic or replay source is initialized and Camera is offered. |
| Pose estimator | Its inference backend and frame buffer are ready and Pose is offered. It can wait for Camera after reporting. |
| Pose viewer | The RGB buffer and output path are ready and discovery has started for both services. |
| State Manager | Its `ILmControl` subscriber is connected to Launch Manager. Initial discovery has a bounded retry. |

**FullVision** starts all four components in parallel. **RawVision** keeps the camera, viewer and State Manager. An unexpected exit makes Lifecycle 0.11.0 activate its reserved `fallback_run_target`, which uses RawVision membership. After a successful fallback from FullVision, the State Manager consumes the activation event and requests FullVision through the public Control API. `VISION_RECOVERY_DELAY_MS` sets the delay. The Linux bundle and both managed QNX images use 3000 ms from the same configuration. Hosted QNX validation uses KVM. The State Manager makes at most four automatic requests per State Manager process. A failing estimator stays out of the degraded target after the budget runs out. A State Manager that has accepted an explicit RawVision activation keeps inference off until FullVision is requested again. [State Manager](../apps/vision_state_manager/main.cpp) · [Drive Replay reference](https://github.com/eclipse-score/reference_integration/tree/main/showcases/drive_replay)

The pinned release supports a single recovery target. An estimator crash preserves both video processes, their existing subscriptions and the camera stream epoch. A camera or viewer crash starts its replacement in the fallback and preserves the other video process. RawVision membership also stops the estimator in those two cases, so FullVision starts a new estimator. If a fallback member persistently fails to activate, Launch Manager can keep trying the fallback until shutdown. The State Manager’s four-request budget applies to reactivating FullVision after a successful fallback. [Lifecycle 0.11.0 limits](https://github.com/eclipse-score/lifecycle/blob/v0.11.0/score/launch_manager/docs/product_documentation/known_limitations.rst)

Launch Manager uses the built-in **Off** target on SIGTERM, with enough time for each child’s configured shutdown window. The deployment uses the upstream `launch_manager_config` macro to compile the JSON into a FlatBuffer. Linux packages the binaries and templates in a tarball. The staged QNX Lifecycle fixture places the binaries and compiled config under `/opt/score-vision/lifecycle` and stages the per-run manifests on its writable filesystem. To use replay or MoveNet under management, change the relevant `process_arguments` and estimator environment in the deployment JSON, stage the files and runtime library, then rebuild the configuration. [Deployment package](../deploy/lifecycle/BUILD.bazel)

The autonomous QNX images package the same binaries, security-type-aware Launch Manager configuration, six deterministic manifests and an immutable security policy. The boot script mounts QNX6 for LoLa discovery and runtime output, pushes the policy into the QNX kernel, then starts typed Launch Manager with a writable working directory. Lifecycle sets each child’s configured credentials and security type when spawning it on every launch. Development access starts separately. The wrapper records the manager's PID and wait status in root-owned runtime state. The viewer replaces images inside its own private render directory. Launch Manager and the State Manager own all Run Target changes and restarts. [QNX security model](security.md) · [QNX deployment guide](deployment.md)

The x86_64 QEMU deployment is the reference for automated regression testing of the common S-CORE integration. Both autonomous CI targets boot the same `//deploy/qnx:image` as the direct launcher. ITF connects after boot and observes the deployment or injects faults. The Raspberry Pi 5 Bazel targets use the pinned BCM2712 BSP startup and serial driver with the same autonomous payload, QNX6 discovery and runtime storage, and policy activation. Firmware and U-Boot consume different startup arguments from a single boot build file. Each variant checks the kernel bootstrap signature and reviewed shell dependencies against the assembled IFS before producing the flashable output. The Pi 5 startup checks the BSP-configured random service and starts fsevmgr before the RAM block driver. It formats and mounts QNX6 and checks writable file operations before entering common Lifecycle startup. Serial diagnostics are best effort and mandatory command failures keep their original exit status. The serial shell opens after the platform wrapper returns, including on failure. The Pi starts the shared PCI server and RP1 MSI-X configurator after launching Lifecycle. The RP1 readiness marker gates separate cooling, networking and optional multimedia tasks. Ethernet resets the PHY before starting the Cadence driver and waits for IPv4 before starting DataRouter. SSH/SFTP is enabled from serial for the unprivileged operator account. Image assembly runs on demand and runtime verification uses local physical hardware. [Raspberry Pi 5 deployment](../deploy/qnx/rpi5/README.md) · [Verification strategy](testing.md#verification-strategy)

### Managed Raspberry Pi multimedia

The Pi multimedia images add the Screen and DRM servers, camera I²C and CSI routing, and the Sensor Framework IMX708 and PiSP stack. Screen starts before Sensor Framework following the QNX CTI startup. The multimedia Launch Manager configuration selects IMX708 capture, MoveNet MultiPose and Screen presentation. A build flag selects the dummy estimator for multimedia regression runs. Both configurations use the same Run Targets, supervision, deployment identities and LoLa manifests as the synthetic image. Lifecycle starts independently of the platform services and Ethernet. Hardware access stays in the camera and viewer processes. [Pi deployment and acceptance](../deploy/qnx/rpi5/README.md#managed-multimedia-image)

The pinned IMX708 Camera API enumerates 1536 × 864 and 2304 × 1296 NV12 at 30 FPS. The provider requests 1536 × 864 and verifies the selected mode. A callback reads the Y stride, UV stride and UV offset on each sample, then downsamples to packed 768 × 432 before returning the camera-owned buffer. The filter averages 2 × 2 Y samples and separately averages each U and V channel over 2 × 2 chroma samples. A single latest-frame slot and a publishing buffer bound retained data. The provider checks Camera API buffer-fill timestamps against the local monotonic clock and uses the callback's monotonic arrival time for out-of-domain or non-increasing values. Camera reconnects within a process keep the epoch and sequence. A process restart creates a new epoch.

The viewer polls Camera and Pose directly. Rendering converts the latest new NV12 frame to RGB, then wakes the Screen worker with the image and selected overlay in a single pending slot. The worker checks pose age again when drawing the skeleton. Screen uses three managed buffers, nonblocking dequeue and post, and packed RGBA8888 with B, G, R and opaque alpha in memory on the little-endian Pi. A busy worker can replace a pending image with the next camera frame. Screen scales the window on its assigned HDMI display with a centered, aspect-preserving rectangle. An optional PPM path enables concurrent diagnostic output.

The managed MoveNet estimator initializes its C interpreter before reporting ready. It allocates input and output tensors for the first camera frame and publishes zero to six people with that frame's epoch and sequence. Its loop reports Alive after the inference and publication attempt. Capture and Screen continue on their own loops. Screen diagnostics record successful post timestamps, camera capture timestamps and the source capture timestamps of displayed poses. [Live presentation measurements](../deploy/qnx/rpi5/README.md#measure-live-presentation)

Camera and Screen workers keep synchronous vendor calls off the LoLa loops. Unavailable services retry at one-second intervals, and a camera stream that stops yielding valid frames is reopened after two seconds. If Sensor Framework reports the handle invalid, the camera provider clears it and resumes open attempts. Three consecutive unexpected close failures exit the camera provider for Lifecycle recovery. Managed applications report readiness after local setup and report Alive only while both their own loops and the hardware workers make progress. A worker stalled for three seconds suppresses further Alive reports until it resumes. Shutdown stops the worker and releases vendor resources, with a two-second bound for a stuck vendor call.

The demonstrator trusts DRM, Screen and Sensor Framework with direct mappings of BCM2712 system RAM for the pinned stack's dynamically allocated buffers. The three services retain their own process types and credentials. The DRM clients can connect to the anonymous DMA-BUF channel created during DRM initialization and continue using it after DRM drops privileges. Device and LoLa access remain subject to each application's authorization. [Pi multimedia trust boundary](security.md#raspberry-pi-5-multimedia-trust-boundary)

Dedicated Pi 5 multimedia collection targets reuse the reviewed policy sources, deployment payload and service startup sequence. They package a separate policy activator and a launcher that requires a generated mutable policy. The collector relaxes only the selected platform service types. The collector's base policy includes dedicated camera and viewer connection rules for multimedia endpoints that retain their initialization channel types. Normal images package the immutable policy activator and launcher. [Policy development workflow](security.md#policy-development-for-hardware-and-services)

## CI provisioning

Ready PRs validate the prospective merge candidate. Drafts run Linux policy tests and allow explicit validation of the reviewed head. The resolver can prove a documentation-only change from the candidate's full Git diff against its verified base, using the classifier from that base. Fork QNX validation still starts with a maintainer reviewing the exact head and dispatching from `main`. Linux shares one Bazel output base across application builds and both integration scenarios. QNX cancels automatic superseded build jobs independently of the trusted publisher queue. [PR validation](../CONTRIBUTING.md#pre-merge-ci)

QNX CI resolves the exact merge candidate before requesting its SDK. A main-branch workflow reads the candidate lockfile through the GitHub API and serializes private OCI publication by archive checksum. Validation receives read-only package access and stages the verified archive for Bazel. The shared Software Center SDK requires a verified local copy or private GHCR layer. Official archives retain authenticated Download Center fallback. Trusted manual maintenance takes snapshots of the dedicated Bazel download and action caches by configuration. The x86_64 maintenance and runtime commands share the same build targets, platform, toolchains and Logging settings. QNX runtime validation retains mandatory KVM, isolated networking and uncached test execution. [CI provisioning and trust boundaries](ci-caching.md)
