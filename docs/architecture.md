# How a frame reaches the viewer

```mermaid
flowchart LR
    C[camera_provider] -->|Vision/Camera · VideoFrame| E[pose_estimator]
    C -->|Vision/Camera · VideoFrame| V[pose_viewer]
    E -->|Vision/Pose · PoseFrame| V
    S[vision_state_manager] -.->|Vision/Status · VisionStatus · managed HUD only| V
```

The viewer subscribes to the camera itself so that losing the estimator only costs it the overlay. Each executable has its own entry point and runs its own loop.

[Frame ownership](#frame-identity-and-ownership) · [Inference choices](#estimator-backends) · [Managed recovery](#managed-lifecycle) · [Pi capture and display](#managed-raspberry-pi-multimedia) · [Hailo services](#advanced-hailo-integration)

| Process | What it does |
| --- | --- |
| [Camera](../apps/camera_provider/main.cpp) | Publishes synthetic, recorded or Raspberry Pi IMX708 NV12 video. Each new process picks an epoch and starts its sequence at one. Replay reads one frame at a time into owned memory and continues the sequence when the recording loops. |
| [Estimator](../apps/pose_estimator/estimator.h) | Copies the latest valid, recent frame. After polling returns, it runs the selected backend and publishes a pose for that frame. The default dummy backend sleeps for 65 ms to simulate slow inference. |
| [Viewer](../apps/pose_viewer/main.cpp) | Polls Camera and Pose. Exact mode renders the newest frame with a matching, fresh pose or the latest raw frame when there is no match. Live mode renders new camera frames with the latest valid skeleton available. The same RGB renderer feeds atomic PPM output and, on Raspberry Pi 5, QNX Screen. |

## Component dependencies

Applications share the Camera, Pose, Status and PipelineStatus contracts without depending on each other’s implementations. As long as the Pose contract stays stable, the estimator can switch inference backends without requiring changes to the viewer. See the [directory map](repository-layout.md#directory-map) for package ownership.

The contracts have no project dependencies. Shared libraries can use the contracts and each other while remaining independent of application code. For example, the [synthetic scene](../libs/synthetic_scene/BUILD.bazel) depends directly on the [frame timing target](../libs/application/BUILD.bazel), so it can generate test frames without linking the LoLa transport.

Headers sit beside their implementations and use repository-root-relative include paths. The Bazel packages expose shared library headers and keep app-specific headers private to their application. [S-CORE module folder structure](https://eclipse-score.github.io/score/v0.7.3/design_decisions/process/DR-003-proc.html) · [S-CORE C++ header layout](https://eclipse-score.github.io/score/v0.7.5/design_decisions/architecture/DR-003-arch.html)

The QNX application and ImageFS toolchains share one pinned QNX SDP 8.0.5 repository for both guest architectures. The same SDK supplies the Linux policy compiler and the Raspberry Pi BSP build tools. CPU-specific compiler tools come from the upstream descriptor included in the archive. [SDK provisioning and compatibility](qnx-sdp.md)

## Local vision diagnostics

The optional diagnostics path runs on [Linux](quickstart/linux.md#read-vision-diagnostics-over-a-local-socket), [QNX x86_64](testing.md#sovd-build-verification) and [QNX AArch64 on Pi 5](quickstart/pi5-lifecycle.md#check-local-opensovd). All communication between the five applications uses typed `mw::com` events over LoLa.

```mermaid
flowchart LR
    C[camera_provider] -->|Vision/Camera| D[vision_diagnostics]
    E[pose_estimator] -->|Vision/Pose| D
    D -->|Vision/PipelineStatus| G[sovd_gateway]
    Client[Local HTTP client] <-->|Private Unix socket| G
    Host[Host client] <-->|Optional HTTP over TCP| G
```

The [diagnostics publisher](../apps/vision_diagnostics/main.cpp) polls Camera and Pose every 20 ms. After releasing both services' samples, it publishes one [PipelineSnapshot](../interfaces/types.h) with source epochs, sequences, monotonic capture timestamps and inference duration. No pixels or keypoints enter this event. `Vision/PipelineStatus` is separate from the State Manager's `Vision/Status` recovery HUD event.

The gateway's [only LoLa subscription](../apps/sovd_gateway/subscriber.cpp) is PipelineStatus. Every 20 ms it copies the latest metadata and recalculates both ages from the original capture times, even when no new event arrives. The [OpenSOVD server](../apps/sovd_gateway/main.rs) reads the result through an in-process C ABI and serves `pipeline.status` over one listener per gateway process. HTTP clients cannot hold middleware samples or request inference. The gateway embeds the server pinned by S-CORE Diagnostics 0.6.1. The [upstream example gateway](testing.md#sovd-build-verification) remains a separate build.

The private Unix socket uses directory permissions to limit local access. The [host client](../apps/sovd_client/main.py) can also read the same resource directly over TCP. The [QEMU HTTP image](quickstart/virtual-qnx.md#watch-vision-from-the-host) starts the gateway after the guest configures its IPv4 address. The launcher forwards only a host loopback port. On [Pi 5](../deploy/qnx/rpi5/README.md#read-opensovd-from-the-host) a serial operator explicitly selects the board address. The client makes outbound GET requests and keeps only the last seen epochs between readings. [HTTP trust boundary](security.md#direct-http-for-development)

Both manifest generators accept `--diagnostics` to reserve one extra four-sample subscription on Camera and Pose, plus one four-sample subscription on PipelineStatus. Standalone runs share the invoking UID. The [autonomous SOVD image](deployment.md#local-opensovd-on-qnx-x86_64) builds all eight manifests together and gives the two optional processes [distinct credentials and policy types](security.md#identities-and-service-access). Both run independently of Run Targets, Alive Supervision and the State Manager's recovery budget. The [Pi 5 SOVD image](../deploy/qnx/rpi5/README.md#local-opensovd-image) packages the same diagnostics components alongside the multimedia stack. The workstation starts them over UART after verifying the IMX708 and MoveNet baseline. Standard images omit both processes.

Epochs and sequences are decimal strings to preserve 64-bit values. The pose sequence refers to a source frame in the reported camera epoch and can lag behind video. Both ages measure time from source capture to the last poll. Inference duration measures estimator start to completion. A sample expires at one second. A new camera epoch clears the old pose immediately. An empty scene can still have a fresh pose result. A null value means no qualifying sample was observed and says nothing about whether a process is running.

## Handling failures

The demo follows the [S-CORE C++ error handling guidance](https://eclipse-score.github.io/score/v0.7.6/contribute/development/cpp/coding_guidelines.html#error-handling). Fallible setup and processing steps return Baselibs `score::Result<T>`. The caller checks the result before using its value. The [application error domain](../libs/application/error.h) supplies the error category. The [LoLa adapter](../libs/transport/score_transport.h) preserves the middleware error and adds the operation and service name. Error details are borrowed string views, so their storage must outlive the result.

| Failure | Response |
| --- | --- |
| Bad configuration, missing required offer, failed readiness, replay or output I/O, MoveNet failure | Return through the owning scopes so resources are released. The [application runner](../libs/application/application.h) logs the error and returns 1. Incorrect argument counts return 2. |
| Unavailable camera or pose provider, failed Status offer, temporary Hailo outage | Continue the work that is still possible. Consumers keep polling, the State Manager can recover without a HUD, and the estimator skips the unavailable result and reports progress. |
| Hailo worker setup or inference failure | Release the worker's resources and exit with an error. The board supervisor owns the retry budget. |
| Invalid compiled-in service name or failed monotonic clock read | Call `std::terminate()` explicitly. The service contract or the time base for freshness and supervision is unusable, including in callbacks and worker threads. |

Application code neither throws nor catches C++ exceptions. The toolchains retain exception support for dependencies. The integration leaves third-party exception handling and the existing immediate exits for unsafe multimedia teardown unchanged.

## Frame identity and ownership

A frame’s identity is the pair **(camera epoch, sequence)**. An estimator copies that pair and the capture timestamp into its result and adds its own epoch. Both producers [read a random epoch](../libs/application/epoch.h) from `/dev/urandom` at startup. A failed read prevents readiness. Restarting the camera can reuse a sequence number. A new camera epoch tells the viewer to discard its old history. A new estimator epoch identifies which process produced a pose. [Event types](../interfaces/types.h)

Video events have fixed capacity for tightly packed NV12 up to 1280 × 720. Pose events hold up to 16 people, each with 17 normalized COCO keypoints. Subscribers copy samples into application-owned memory during delivery. The middleware can reclaim its slots as soon as the callback returns, before inference or rendering begins. [LoLa adapter](../libs/transport/score_transport.h)

The viewer resolves its [output and mode settings](../apps/pose_viewer/viewer_settings.h) at startup. After each poll, the [presentation decision](../apps/pose_viewer/presentation.h) tells the loop to render a frame, clear the outputs once on camera loss, or wait. The loop retains responsibility for Screen, PPM, HUD updates and Alive indications.

Use `VISION_VIEWER_MODE=exact` for verification and diagnostics that require the same camera epoch and sequence in the video and pose. This is the default for PPM output. The matcher retains up to 24 frames and 24 poses. It matches captures less than one second old with poses completed less than 600 ms ago. A skipped frame can leave a pose without a match. [Matcher](../apps/pose_viewer/matcher.h)

Use `VISION_VIEWER_MODE=live` for low-latency visualization. This is the default for Screen and the managed Pi multimedia images. The viewer keeps one latest camera frame and one latest pose result. Only new camera frames trigger rendering. The latest valid skeleton can come from an earlier frame and is reused without interpolation or prediction. A newer zero-person result clears the skeleton for the next frame, and the viewer expires poses by their source capture time. `VISION_VIEWER_MAX_POSE_AGE_MS` defaults to 250. Camera epoch changes and a one-second loss of fresh camera input clear overlay state. The same input timeout hides the Screen window and removes the PPM file. [Live presentation policy](../apps/pose_viewer/live_presentation.h)

## Estimator backends

| Backend | Selection | Where inference runs |
| --- | --- | --- |
| Dummy | [Standalone Linux](quickstart/linux.md) without a model, synthetic images or the Pi multimedia build with `--define=vision_estimator=dummy` | The estimator synthesizes poses from frame identity. |
| MoveNet MultiPose | [Model argument](movenet-replay.md) or the default [Pi multimedia image](quickstart/raspberry-pi-5.md) | TensorFlow Lite in the estimator. The Pi profile uses a 192-pixel long edge and one thread. |
| YOLOv8s-pose | [Live Hailo images](quickstart/hailo.md) on Pi 5 | A separate HailoRT worker handles conversion, accelerator I/O and decoding. The estimator subscribes to Camera and publishes Pose over LoLa. |

The MoveNet backend loads a native TensorFlow Lite C library at startup. It converts the owned NV12 frame into RGB, resizes it to the configured long edge while preserving aspect ratio, and pads the right and bottom edges to dimensions divisible by 32. The estimator reads `VISION_MOVENET_LONG_EDGE` at startup and defaults to 256 pixels. It maps the model’s output back to the original frame and publishes zero to six people in the existing Pose event. [MoveNet backend](../apps/pose_estimator/movenet.cpp)

The Pi multimedia image uses TensorFlow Lite's native AArch64 NEON kernels. MoveNet's pose-selection graph contains dynamic tensors that the pinned 2.16.1 XNNPACK delegate rejects before partitioning. [Runtime and experiment results](../third_party/tflite/README.md#xnnpack-experiment-deferred)

A replacement estimator uses the same Camera and Pose service contracts and estimator-role manifest. It echoes the source frame ID and capture timestamp, and creates a new estimator epoch when it starts. Relaunch one estimator at a time. The viewer keeps its subscriptions across replacements. The [live Hailo client](../apps/pose_estimator/hailo_main.cpp) is a separate build, so passing `--hailo` to the standard binary would give it a model filename.

## Discovery and restart

Bazel resolves Communication 0.8.0, Baselibs 0.3.0, Logging 0.2.11 and Lifecycle 0.11.0 from the S-CORE registry. The checked-in lockfile records the registry inputs and module extension results. [Dependency pins](../MODULE.bazel) · [Lockfile](../MODULE.bazel.lock)

A publisher offers a typed skeleton. A subscriber polls for the service until it can create a typed proxy and subscribe to its event. Once subscribed, it keeps the proxy alive. LoLa handles the provider’s disappearance and return whether the process is started from a shell or by Launch Manager. `SUBSCRIBED` records each proxy’s initial subscription. [Upstream partial-restart design](https://github.com/eclipse-score/communication/tree/v0.8.0/score/mw/com/impl/bindings/lola/dependability/partial_restart)

Camera, Pose and Status share one deployment template. The generator omits Status from standalone manifests. The manifest generator assigns the same service IDs to all participants in a run and a distinct, stable `global.applicationID` to each role. Each manifest includes the instances its role offers or consumes, with matching authorization lists across participants. LoLa uses the application ID to track a consumer’s state, including when multiple consumers share a Unix UID. [Deployment template](../config/mw_com_config.json) · [Generator](../generate_manifests.py) · [Upstream configuration tutorial](https://github.com/eclipse-score/communication/blob/v0.8.0/score/mw/com/doc/tutorial/chapter_2/README.rst)

The [managed manifest builder](../deploy/lifecycle/manifests.py) takes parsed templates, role identities and service IDs. It combines the State Manager’s Status provider and Control consumer before serializing each role once. Linux bundle preparation, manually staged QNX tests and autonomous image generation share this builder. Only the [Linux installer](../deploy/lifecycle/prepare.py) looks up host accounts, scans retained LoLa resources and sets file ownership and permissions.

Fresh ITF Docker containers and the standalone QNX guest use the autonomous deployment’s fixed service IDs for the services they run. Direct Linux launches and manually staged QNX Lifecycle tests keep randomized IDs. [Target isolation](verification/lola-isolation.md)

By default the managed Linux bundle excludes Camera, Pose and Status service IDs already present in LoLa partial-restart markers or shared-memory object names when preparing a deployment. LoLa can retain these resources after shutdown when consumers still hold the usage lock. Reusing an ID for a different provider UID can fail when LoLa sets permissions on the existing marker. [Managed preparation](../deploy/lifecycle/prepare.py)

Application logic such as frame matching can be unit tested without starting S-CORE middleware. Multiprocess integration tests exercise LoLa allocation, discovery and reconnection through the applications’ normal entry points. [Test guide](testing.md)

## Application logging

```mermaid
flowchart LR
    L["Baselibs mw::log"] --> C[Local console]
    L --> B[Remote backend]
    B --> M[Shared logging buffers]
    M --> D[Optional DataRouter]
    D -->|DLTv1 UDP multicast| H[Workstation]
```

The four vision applications use the Baselibs `score::mw::log` frontend. The deployment assigns `CAM`, `POSE`, `VIEW` and `VSM` to those applications, `CTRL` to the State Manager's operator entry point, and preserves the upstream `LCLM` and `DR` identifiers. The common `DIAG` context carries START, READY, subscriptions, frame and pose identities, render state, Run Target and recovery events, and the estimator stall marker. `INIT`, `INFR` and `CTRL` carry startup, inference and operator diagnostics. Frame-level records use debug severity. Normal console output filters them out.

The four application binaries link Baselibs' console recorder and Logging's statically registered DLTv1 remote backend. Each launched process selects its own configuration through `MW_LOG_CONFIG_FILE`. Baselibs reads the optional ECU configuration before the process configuration. Launch Manager retains Lifecycle's upstream C++ console logger. Its build selects either that logger or the Baselibs frontend, with no switch for remote registration. The project keeps the existing console option. [Logging profiles](deployment.md#logging-profiles-and-datarouter) · [Verification](testing.md#logging-build-verification)

DataRouter is an optional unmonitored QM platform process. It reads shared logging buffers and sends verbose DLTv1 over UDP multicast. The vision Run Targets and Alive Supervision have no dependency on it. [Logging deployment](deployment.md#logging-profiles-and-datarouter)

## Managed lifecycle

The four managed roles use native Lifecycle Alive Supervision. An Alive client connects before the application reports ready, then reports on its own execution path after completed loop work. Launch Manager begins evaluation when the role reaches its ready condition. On expiry it sends SIGKILL to the failed process, then handles the exit through the existing fallback. The State Manager owns the same bounded FullVision recovery. [Progress checkpoints and timing](health-supervision.md)

Launch Manager owns process creation, termination and Run Target transitions. Its reporting handshake uses the public `score_mw_lifecycle_report_running()` API, which returns whether readiness was acknowledged. The same binaries run in either mode. Managed components run with distinct numeric credentials and empty supplementary group lists. The standalone development generator grants the current user access to the three vision roles. [Authorization design](security.md) The deployment sets `VISION_LIFECYCLE_MANAGED=1` to enable readiness reporting for managed children. Direct shell launches leave it unset. Applications have their own SIGTERM handlers. [Launch configuration](../deploy/lifecycle/launch_manager_config.json) · [Readiness API](https://github.com/eclipse-score/lifecycle/blob/v0.11.0/score/launch_manager/src/lifecycle_client/src/report_running.h)

| Application | Reports ready when |
| --- | --- |
| Camera provider | Camera is offered and the selected source is initialized. For IMX708, the [capture worker](../apps/camera_provider/imx708.cpp) has started. Readiness does not wait for a sensor connection or the first frame. |
| Pose estimator | It has initialized the local backend and frame buffer and offered Pose. Camera discovery and the first Hailo worker connection can happen later. |
| Pose viewer | The viewer has reserved RGB storage, initialized the selected outputs and polled Camera and Pose once. For Screen, the [presentation worker](../apps/pose_viewer/screen_output.cpp) has started. Neither service discovery success nor the first display post is required. |
| State Manager | It has connected to Launch Manager and registered its Run Target activation callback. Initial discovery has a bounded retry. |

**FullVision** starts all four components in parallel. **RawVision** keeps the camera, viewer and State Manager. An unexpected exit makes Lifecycle 0.11.0 activate its reserved `fallback_run_target`, which uses RawVision membership. After a successful fallback from FullVision, the State Manager consumes the activation event and requests FullVision through the public Control API. `VISION_RECOVERY_DELAY_MS` sets the delay. Managed Linux and QNX deployments use 3000 ms from the same configuration. The State Manager makes at most four automatic requests per State Manager process. A failing estimator stays out of the degraded target after the budget runs out. A State Manager that has accepted an explicit RawVision activation keeps inference off until FullVision is requested again. [State Manager](../apps/vision_state_manager/main.cpp) · [Drive Replay reference](https://github.com/eclipse-score/reference_integration/tree/main/showcases/drive_replay)

The State Manager passes settled activations, target reads, request results and monotonic time to its private [recovery policy](../apps/vision_state_manager/recovery_policy.cpp). The application owns the callback lock, Lifecycle calls, logging, Status publication and Alive reports. When the delay expires, it checks the active target again. A failed read defers the check by one delay without spending a request. A different target cancels the pending check. A rejected request counts against the budget and retries after the delay while budget remains.

The pinned release supports a single recovery target. An estimator crash preserves both video processes, their existing subscriptions and the camera stream epoch. A camera or viewer crash starts its replacement in the fallback and preserves the other video process. RawVision membership also stops the estimator in those two cases, so FullVision starts a new estimator. If a fallback member persistently fails to activate, Launch Manager can keep trying the fallback until shutdown. The State Manager’s four-request budget applies to reactivating FullVision after a successful fallback. [Lifecycle 0.11.0 limits](https://github.com/eclipse-score/lifecycle/blob/v0.11.0/score/launch_manager/docs/product_documentation/known_limitations.rst)

After reporting ready, the State Manager tries to offer `Vision/Status` over LoLa. Recovery continues if the offer fails. The [viewer](security.md) subscribes on a [separate worker](../apps/pose_viewer/status_hud.cpp) only when managed and running with the HUD enabled. Viewer readiness and video rendering do not depend on receiving Status.

The event carries the latest settled Run Target, recovery phase, automatic FullVision request counter and latest recovery history. Lifecycle's existing activation event distinguishes an unexpected ready-process exit from an exit following a successful Alive Supervision force-stop of that process instance. Fallbacks without either observation carry an unknown cause. The State Manager measures duration from the first settled fallback to the next settled FullVision and retains it after recovery. The HUD has no Launch Manager Control access. [Recovery activation source](../deploy/lifecycle/patches/recovery_activation_source.patch)

Launch Manager uses the built-in **Off** target on SIGTERM, with enough time for each child’s configured shutdown window. The deployment uses the upstream `launch_manager_config` macro to compile the JSON into a FlatBuffer. Linux packages the binaries and templates in a tarball. The staged QNX Lifecycle fixture places the binaries and compiled config under `/opt/score-vision/lifecycle` and stages the per-run manifests on its writable filesystem. To use replay or MoveNet under management, change the relevant `process_arguments` and estimator environment in the deployment JSON, stage the files and runtime library, then rebuild the configuration. [Deployment package](../deploy/lifecycle/BUILD.bazel)

The enforced autonomous QNX images package the selected binaries, security-type-aware Launch Manager configuration, six deterministic manifests and an immutable security policy. The boot script mounts QNX6 for LoLa discovery and runtime output, pushes the policy into the QNX kernel, then starts typed Launch Manager with a writable working directory. Lifecycle sets each child’s configured credentials and security type when spawning it on every launch. Development access starts separately. The wrapper records the manager's PID and wait status in root-owned runtime state. The viewer replaces images inside its own private render directory. Launch Manager and the State Manager own Run Target changes and recovery of the managed roles. [QNX security model](security.md) · [QNX deployment guide](deployment.md)

The x86_64 QEMU deployment is the reference for automated regression testing of the common S-CORE integration. Both autonomous CI targets boot the same `//deploy/qnx:image` as the direct launcher. ITF connects after boot and observes the deployment or injects faults. The Raspberry Pi 5 Bazel targets use the pinned BCM2712 BSP startup and serial driver with the same autonomous payload, QNX6 discovery and runtime storage, and policy activation. Firmware and U-Boot consume different startup arguments from a single boot build file. Each pair shares one [image declaration](../deploy/qnx/rpi5/BUILD.bazel). The three Hailo variants use firmware boot only. Each flashable output passes one [packed image audit](../deploy/qnx/rpi5/audit/verify_image.py) for the kernel bootstrap, shell dependencies, policy and selected inference payload. The Pi 5 startup checks the BSP-configured random service and starts fsevmgr before the RAM block driver. It formats and mounts QNX6 and checks writable file operations before entering common Lifecycle startup. Serial diagnostics are best effort and mandatory command failures keep their original exit status. The serial shell opens after the platform wrapper returns, including on failure. The Pi starts the shared PCI server and RP1 MSI-X configurator after launching Lifecycle. The RP1 readiness marker gates cooling, networking, multimedia and any Hailo services. Ethernet resets the PHY before starting the Cadence driver and waits for IPv4 before starting DataRouter. SSH/SFTP is enabled from serial for the unprivileged operator account. Image assembly runs on demand and runtime verification uses local physical hardware. [Raspberry Pi 5 deployment](../deploy/qnx/rpi5/README.md) · [Verification strategy](testing.md#verification-strategy)

### Managed Raspberry Pi multimedia

The Pi multimedia images add the Screen and DRM servers, camera I²C and CSI routing, and the Sensor Framework IMX708 and PiSP stack. Screen starts before Sensor Framework following the QNX CTI startup. All multimedia variants use IMX708 capture and Screen presentation. Changing the [estimator backend](#estimator-backends) preserves Run Targets, supervision, deployment identities and LoLa manifests. Lifecycle starts independently of the platform services and Ethernet. The camera and viewer own their respective vendor API connections. [Pi deployment and acceptance](../deploy/qnx/rpi5/README.md#managed-multimedia-image)

The pinned IMX708 Camera API enumerates 1536 × 864 and 2304 × 1296 NV12 at 30 FPS. The provider requests 1536 × 864 and verifies the selected mode. A callback reads the Y stride, UV stride and UV offset on each sample, then downsamples to packed 768 × 432 before returning the camera-owned buffer. The filter averages 2 × 2 Y samples and separately averages each U and V channel over 2 × 2 chroma samples. A single latest-frame slot and a publishing buffer bound retained data. The provider checks Camera API buffer-fill timestamps against the local monotonic clock and uses the callback's monotonic arrival time for out-of-domain or non-increasing values. Camera reconnects within a process keep the epoch and sequence. A process restart creates a new epoch.

The viewer polls Camera and Pose directly. Rendering converts the latest new NV12 frame to RGB, then wakes the Screen worker with the image and selected overlay in a single pending slot. The worker checks pose age again when drawing the skeleton. Screen uses three managed buffers, nonblocking dequeue and post, and packed RGBA8888 with B, G, R and opaque alpha in memory on the little-endian Pi. A busy worker can replace a pending image with the next camera frame. Screen scales the window on its assigned HDMI display with a centered, aspect-preserving rectangle. An optional PPM path enables concurrent diagnostic output.

When enabled, the viewer counts successful Screen posts and valid pose results, including results with zero people. A separate HUD worker samples those counts, reads managed status and refreshes the panel up to four times per second. The presentation worker uses the panel on frames already being posted. Missing results affect the estimator availability label while the recovery cause comes from Lifecycle. [HUD setup and checks](../deploy/qnx/rpi5/README.md#demonstration-status-hud)

The managed MoveNet estimator initializes its C interpreter before reporting ready. It allocates input and output tensors for the first camera frame and publishes zero to six people with that frame's epoch and sequence. Its loop reports Alive after the inference and publication attempt. Capture and Screen continue on their own loops. Screen diagnostics record successful post timestamps, camera capture timestamps and the source capture timestamps of displayed poses. [Live presentation measurements](../deploy/qnx/rpi5/README.md#measure-live-presentation)

Camera and Screen workers keep synchronous vendor calls off the LoLa loops. Unavailable services retry at one-second intervals, and a camera stream that stops yielding valid frames is reopened after two seconds. If Sensor Framework reports the handle invalid, the camera provider clears it and resumes open attempts. Three consecutive unexpected close failures exit the camera provider for Lifecycle recovery. Managed applications report readiness after local setup and report Alive only while both their own loops and the hardware workers make progress. A worker stalled for three seconds suppresses further Alive reports until it resumes. Shutdown stops the worker and releases vendor resources, with a two-second bound for a stuck vendor call.

#### Advanced Hailo integration

The [live Pi images](quickstart/hailo.md) install [`pose_estimator_hailo`](../apps/pose_estimator/hailo_main.cpp) as `pose_estimator` and launch it with `--hailo`. It shares the [estimator loop](../apps/pose_estimator/estimator.h), role identity and Alive checkpoints with the standard binary. Only the two live images include this client, the worker and the supervisor.

```mermaid
flowchart LR
    C[Camera] -->|LoLa| E[Managed estimator]
    E -->|LoLa| V[Viewer]
    C -->|LoLa| V
    E -->|One NV12 frame via MsgSendv| W[HailoRT worker]
    W -->|Frame ID and decoded poses| E
    W --> D[PCIe driver]
    S[Board supervisor] -.->|Starts and monitors| W
    S -.->|Starts and monitors| D
```

After the estimator loop releases the LoLa sample, the [client](../apps/pose_estimator/hailo_client.h) sends the populated NV12 bytes to the [worker](../apps/pose_estimator/hailo_worker.cpp) over a local QNX channel. The worker checks the sender's effective UID against the generated estimator identity. It centers the RGB frame in a 640 × 640 input, runs the pinned 8L network and [decodes up to 16 people](../apps/pose_estimator/yolo_pose.cpp). The client checks the reply size, frame identity, person count and completion timestamp. The driver and worker hold the [hardware permissions](security.md#raspberry-pi-5-hailo-trust-boundary).

##### Request timeout

The worker registers a channel with disconnect notifications and omits `_NTO_CHF_UNBLOCK`. On the [default named channel](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/n/name_attach.html), a [reply timeout](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html) would require the worker to respond to an unblock pulse. The estimator can now abandon an outstanding send or reply after its 750 ms timer expires, report loop progress and retry a fresh frame after 250 ms on the same connection. It publishes no pose for the abandoned frame. Keep exactly one receiver on this channel. It attempts the old reply before receiving another request, so a retry is still SEND-blocked when the late reply fails. Concurrent receivers could [reuse the receive ID](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.getting_started/topic/s1_msg_ntochfunblock.html) and deliver an old reply to a new request. The [QNX experiment](experiments/hailo-qnx.md#qnx-reply-timeout-experiment) checks the single-receiver case. Other IPC failures cause a new lookup. The timer covers `MsgSendv` only. Initial name lookup and service restart remain separate concerns.

The estimator publishes the normalized joints with its own epoch and the original frame identity and capture time. While the worker is unavailable the estimator retries without publishing poses. The viewer can continue presenting live video and expires stale poses as usual.

##### Service recovery

Lifecycle supervises the estimator. The [Pi board supervisor](../deploy/qnx/rpi5/hailo_supervisor.cpp) owns the Hailo driver and worker as direct children. Their restarts are independent of Lifecycle Run Targets and the State Manager's recovery budget.

The supervisor launches the driver first. The worker waits for the device before opening HailoRT. A private nonblocking pipe carries one byte after a successful inference reply or an idle receive timeout. Either shows loop progress, so a camera outage can last indefinitely. Only a successful reply confirms inference. The estimator counts validated replies and logs [throughput](quickstart/hailo.md#boot-and-verify-inference) through `mw::log`. The worker performs no periodic console writes. On live images, a separate nonblocking pipe carries supervisor and child diagnostics to a rotating RAM log. A slow or absent reader can lose diagnostics without holding up progress reporting or recovery. The supervisor allows 15 seconds for initial progress and three seconds between subsequent reports.

After a confirmed worker exits and its endpoint disappears, the supervisor tries one replacement on the surviving driver. A stall, driver exit or failed replacement requires stopping the pair. The supervisor sends TERM and CONT to the worker, then the driver, allowing each one second before KILL. It allows another three seconds for both children to exit and both endpoints to disappear. If teardown fails, it refuses to launch duplicates. Each restart consumes one of three attempts per supervisor lifetime, with a one-second delay. Exhaustion stops the pair and leaves camera and presentation running. See the [board checks](experiments/hailo-qnx.md#automatic-service-recovery).

#### Multimedia policy

The demonstrator trusts DRM, Screen and Sensor Framework with direct mappings of BCM2712 system RAM for the pinned stack's dynamically allocated buffers. The three services retain their own process types and credentials. The DRM clients can connect to the anonymous DMA-BUF channel created during DRM initialization and continue using it after DRM drops privileges. Device and LoLa access remain subject to each application's authorization. [Pi multimedia trust boundary](security.md#raspberry-pi-5-multimedia-trust-boundary)

Dedicated Pi 5 multimedia collection targets reuse the reviewed policy sources, deployment payload and service startup sequence. They package a separate policy activator and a launcher that requires a generated mutable policy. The collector relaxes only the selected platform service types. Multimedia collection selects explicit Screen and Sensor attachment rules and camera and viewer connections for channels that retain their initialization types. Hailo collection keeps the normal multimedia labels. The [policy inputs](../deploy/qnx/security/README.md#pi-5-policy-composition) separate service permissions from the choice of channel labels and collector configuration. Normal images package the immutable policy activator and launcher. [Policy development workflow](security.md#policy-development-for-hardware-and-services)

## Pi 5 maintenance boot

The optional [one-shot deployment command](../deploy/qnx/rpi5/tryboot/README.md) runs on the workstation. Raspberry Pi OS owns the SD filesystem and the network transfer. The host checks a pinned SSH connection against the physical UART, then sends the audited synthetic or MoveNet IFS to RAM. A short-lived privileged helper checks the card and the fixed boot assets, replaces the inactive IFS and requests a single firmware boot of partition 3. Partition 1 remains the default.

The Windows bridge holds one serial handle across both reboots. [Reconnecting the probe](verification/pi5-bring-up.md#debug-probe-reconnects-and-com5) can make the Pi OS login service cycle baud rates. Before pairing, the unprivileged Pi OS helper rechecks the card and boot ID. It can restore a known fallback speed to the configured 115200 baud when only the login prompt owns the terminal. The workstation still has to receive a fresh random challenge over UART before it can upload anything.

The first Linux banner starts a burst of serial output. [Closing COM5 during that burst](verification/pi5-bring-up.md#closing-com5-during-uart-traffic) can stall the Windows reader and later opens. The bridge keeps logging through the burst. The host checks for a fresh Pi OS boot over pinned SSH while the port is still open, then drains any late output before closing. A confirmed return and a clean bridge exit are separate requirements for a pass.

The workstation checks FullVision, Alive Supervision and workload progress over the debug UART. On a live trial it follows camera and estimator epochs through inference and viewer records. The display profile also requires a connected HDMI port in Pi OS and advancing QNX Screen posts. The workstation waits for a successful Launch Manager exit, stops any multimedia services in reverse dependency order and requests a normal reboot. A hung board still requires an independent reset. [Board evidence](verification/pi5-bring-up.md#one-shot-qnx-boot-from-raspberry-pi-os)

An optional [physical test observer](testing.md#extending-the-test-harness-to-a-physical-target) uses the same UART session after workload progress. It checks the immutable policy ID and Launch Manager PID from boot against the live system, then compares Lifecycle diagnostics with QNX process credentials, parent PIDs and security types. Its adapter exposes log reads and credential checks to the shared test scenario. The trial runner retains control of deployment and teardown, including on an observation failure.

The [authorization trial](quickstart/pi5-lifecycle.md#check-effective-authorization) uses a test-only synthetic image. It adds the same probe used by the virtual QNX guest, compiled for AArch64. The ordinary startup scripts, managed executables, generated manifests and enforced policy remain unchanged. The workstation starts each probe over the trusted UART with the selected type and Unix credentials. The probe verifies its identity before operating. Separate discovery directories and service IDs keep test offers away from live Camera and Pose. No probe runs at boot or listens on the network.

The [estimator recovery tests](quickstart/pi5-lifecycle.md#choose-one-scenario-per-boot) require explicit authorization and verify the target before each fault. SIGKILL tests a direct exit. SIGSTOP suspends the entire process. A separate [loop-stall test](quickstart/pi5-lifecycle.md#stall-the-estimator-loop) uses the [existing hook](../apps/pose_estimator/estimator.h) to block the processing thread before inference. The UART shell creates a marker scoped to the current PID and estimator epoch, then removes it in the same command. Once the thread enters the wait, it stops reporting Alive even after the marker disappears.

For both estimator loss-of-progress tests, the viewer must keep receiving camera frames while Launch Manager detects four empty Alive windows and terminates the estimator. Only the deployed State Manager requests FullVision. The observer compares the fallback interval, producer epochs, process tree and subscription records across recovery. It accepts raw video with fresh empty MoveNet results on a headless board and requires overlays with synthetic poses.

The [recovery budget test](quickstart/pi5-lifecycle.md#exhaust-the-recovery-budget) keeps the same State Manager through five successive estimator crashes. The observer checks each numbered request and verifies the replacement's identity and output before it can inject the next fault. After the fifth exit it expects `RECOVERY_EXHAUSTED`, three surviving applications and continued raw video. The observer waits beyond the recovery delay and checks for further progress before the normal shutdown.

The [camera crash](quickstart/pi5-lifecycle.md#inject-one-camera-crash) and [camera suspension](quickstart/pi5-lifecycle.md#suspend-the-camera-provider) tests exercise a different fallback transition. RawVision needs a camera and viewer. Launch Manager stops the original estimator and replaces the failed camera. The viewer keeps both subscriptions. A new camera epoch lets the observer distinguish resumed capture from queued frames even when sequence numbers repeat. The State Manager's request for FullVision brings up a new estimator.

During camera suspension the viewer must keep reporting Alive as its video expires. The [viewer loop](../apps/pose_viewer/main.cpp) logs `CAMERA_OFFLINE` after clearing its configured outputs. On Screen this clears pending video. The [Screen worker](../apps/pose_viewer/screen_output.cpp) independently hides a stale window. The observer checks the viewer's log for one clear before camera supervision expires and a gap in output until the original camera exits. The first resumed frame must belong to the replacement camera.

The [viewer crash](quickstart/pi5-lifecycle.md#inject-one-viewer-crash) and [viewer suspension](quickstart/pi5-lifecycle.md#suspend-the-viewer) tests keep the original camera and its stream epoch. Launch Manager stops the estimator and starts a new viewer in fallback. The replacement needs its own Camera and Pose subscriptions. On the multimedia image the observer verifies that the replacement opens a window with the same geometry on the original Screen server. The viewer loop and Screen worker run independently. The observer matches each sampled Screen post to its viewer record and camera publication by frame identity.

Suspending the viewer stops both its loop and its Screen worker. It cannot clear a stale picture while suspended. The observer checks for a gap in render and post records between the first failed Alive window and the viewer's exit. It also checks that the original estimator published poses for advancing camera frames during that gap. This distinguishes a stalled viewer from a loss of input.

The [State Manager suspension test](quickstart/pi5-lifecycle.md#suspend-the-vision-state-manager) leaves all three vision loops running until supervision expires. Launch Manager can enter fallback without a request from the suspended process. It stops the estimator and starts a replacement State Manager. The observer checks the order of the old process's exit, the new process's readiness, the fallback notification and the first FullVision request. The camera and viewer survive both transitions.

For camera, viewer and State Manager faults the observer uses the camera epoch and sequence number to match viewer samples to published frames. Exact mode also requires a matching pose for each sampled overlay. Live mode decouples video and pose timing, so the observer traces each sampled MoveNet result to its own frame and pose using both producer epochs.

The [local return experiment](../deploy/qnx/rpi5/tryboot/README.md#local-return-by-button-or-timeout) moves shutdown into a separate firmware-only MoveNet IFS. A root-only helper in the trusted BSP domain reads the BCM2712 power input without configuring it. A debounced press and release or a 120-second monotonic deadline starts the same shutdown sequence. The board checks process types, executable paths, the recorded manager PID, exit status and device removal before requesting a reboot. The workstation observes shutdown over UART. This preserves application isolation and the standard immutable policy. The timer needs a running QNX system and leaves the BSP watchdog and DRM behavior unchanged.

S-CORE lists secure software update among its [stakeholder requirements](https://eclipse-score.github.io/score/main/requirements/stakeholder/index.html#dependability). The [feature catalogue](https://eclipse-score.github.io/score/main/features/index.html) and the project's pinned modules provide no ready-made Pi slot installer or image promotion policy. The [Persistency update mechanism](https://eclipse-score.github.io/score/main/features/persistency/index.html) concerns key-value store versions. The trial uses [Lifecycle](https://eclipse-score.github.io/score/main/features/lifecycle/index.html) for process supervision and shutdown. The State Manager has no SD access. The maintenance path trusts the workstation build and verifies transfer integrity. Package authentication, rollback protection and promotion remain outside this development workflow.

## CI provisioning

Ready PRs validate the prospective merge candidate. Drafts run Linux policy tests and allow explicit validation of the reviewed head. Before approving any external native PR run, a maintainer reviews the candidate and its executable inputs. Licensed CI and persistent QNX caches have separate repository opt-ins. [CI trust decision](ci-trust-model.md) The resolver can prove a documentation-only change from the candidate's full Git diff against its verified base, using the classifier from that base. Fork QNX validation still starts with a maintainer reviewing the exact head and dispatching from `main`. Linux shares one Bazel output base for builds. ITF gives standalone restart, managed crash recovery, failed initialization and Alive Supervision separate Docker containers. The container retains its LoLa state throughout each scenario, including provider relaunches. QNX cancels automatic superseded build jobs independently of the trusted publisher queue. [PR validation](../CONTRIBUTING.md#pre-merge-ci)

QNX CI resolves the exact merge candidate before requesting its SDK. A main-branch workflow reads the candidate lockfile through the GitHub API and serializes private OCI publication by archive checksum. Validation receives read-only package access. Trusted setup stages the verified archive and compiler license before candidate checkout. Status jobs use metadata and a separate status-only write grant. QNX status publication is keyed by PR head under strict branch protection. The result remains bound to the tested merge parents and Git tree when GitHub regenerates the synthetic SHA. The shared Software Center SDK requires a verified local copy or private GHCR layer. Official archives retain authenticated Download Center fallback. Trusted manual maintenance takes snapshots of the dedicated Bazel download and action caches by configuration. The x86_64 maintenance and runtime commands share the same build targets, platform, toolchains and Logging settings. QNX runtime validation retains mandatory KVM, isolated networking and uncached test execution. [CI provisioning and trust boundaries](ci-caching.md)
