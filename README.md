# S-CORE Vision Demo

Run a camera, pose estimator and viewer as three independent processes on Linux or QNX 8. On a Raspberry Pi 5, the viewer shows live IMX708 video on HDMI and draws a skeleton for each detected person. Stop the estimator and the picture keeps moving. In a managed deployment, the overlay returns when the replacement estimator publishes fresh poses.

The standard Pi multimedia image runs **MoveNet MultiPose** on the CPU. An optional image runs **YOLOv8s-pose on a Hailo-8L HAT**. Both pipelines publish the project's Camera and Pose events through Eclipse S-CORE Communication. They share the same viewer and optional on-screen recovery display (HUD).

## Run the demo or build your own

| Start here | What you can try |
| --- | --- |
| [Linux x86_64](docs/quickstart/linux.md) | Build with Bazel, start three processes from a shell and restart the estimator. Synthetic frames and dummy poses need no camera, model or QNX license. |
| [MoveNet replay](docs/movenet-replay.md) | Run real inference on a recording and inspect exact frame matches on Linux. |
| [Virtual QNX](docs/quickstart/virtual-qnx.md) | Build a bootable image with a licensed SDK. Check crash recovery and authorization in one KVM guest and detection of stalled processes in another. |
| [Pi OS trial card](docs/quickstart/pi5-maintenance-card.md) | Prepare a scratch card for repeated QNX deployments from WSL. Start before the first Pi OS boot. |
| [Raspberry Pi 5](docs/quickstart/raspberry-pi-5.md) | Boot from SD, add Camera Module 3 and HDMI, run MoveNet and follow diagnostics over Ethernet. |
| [Pi 5 Lifecycle tests](docs/quickstart/pi5-lifecycle.md) | Check startup, effective authorization, recovery from vision process crashes and Alive Supervision for all four managed roles on an attended multiboot card. |
| [Hailo on Pi 5](docs/quickstart/hailo.md) | Build the enforced live image, verify accelerator output and observe worker and driver recovery. |
| [Independent integration course](docs/tutorials/README.md) | Start with a two-process Linux counter. Add managed recovery, then adapt it for QNX, CI and a board. |

![Synthetic Linux viewer output with a 17-keypoint pose overlay](docs/viewer-output.png)

*The Linux quick start writes this synthetic scene to `build/demo/latest.ppm`.*

<a id="how-the-platform-fits-together"></a>

## Why video survives an inference outage

```mermaid
flowchart LR
    C[Camera provider] -->|NV12 video| V[Pose viewer]
    C -->|NV12 video| E[Pose estimator]
    E -->|17 keypoints per person| V
    E <-->|Live Hailo images only| W[HailoRT worker]
    S[Vision State Manager] -.->|Managed HUD only| V
```

**Communication.** The viewer subscribes directly to both providers through typed `mw::com` proxies over LoLa shared memory. It retains its subscriptions across a provider restart. In live mode, new camera frames drive the display and stale poses expire. [Frame identity and presentation](docs/architecture.md#frame-identity-and-ownership)

**Lifecycle.** Launch Manager detects an estimator exit or loss of loop progress. The fallback runs camera and viewer without inference. The State Manager makes bounded requests to restore FullVision. On live Hailo images a separate board supervisor can replace the worker or driver while the estimator stays up. [Alive Supervision](docs/health-supervision.md) · [Hailo recovery](docs/quickstart/hailo.md#distinguish-the-two-recovery-paths)

**Logging.** Applications use Baselibs `mw::log`. The optional S-CORE DataRouter sends verbose DLTv1 records over UDP multicast. The vision processes start and recover independently of Ethernet. [Logging profiles](docs/deployment.md#logging-profiles-and-datarouter) · [Watch remote diagnostics](docs/quickstart/raspberry-pi-5.md#watch-remote-diagnostics)

**Vision diagnostics.** [Watch live samples from the host](docs/quickstart/virtual-qnx.md#watch-vision-from-the-host) with a Python client. It shows when pose data expires and when the estimator restarts. The OpenSOVD gateway receives frame identities and timing through LoLa and serves them over a [private Unix socket](docs/quickstart/linux.md#read-vision-diagnostics-over-a-local-socket) or opt-in HTTP over TCP. [QNX KVM tests](docs/testing.md#sovd-build-verification) exercise provider restarts both standalone and under Lifecycle with an enforced security policy. On a Pi 5, [read live IMX708 and MoveNet data over Ethernet](deploy/qnx/rpi5/README.md#read-opensovd-from-the-host) on a trusted development link.

## What ran on the board

- **MoveNet with a moving subject.** The viewer submitted 30.03 frames/s to QNX Screen. Median capture-to-post time was 22 ms and the median age of the displayed pose was 153 ms. In separate [recovery runs](docs/verification/pi5.md#demonstration-status-hud), the HUD distinguished a crash from an Alive expiry. [Presentation measurements](docs/verification/pi5.md#low-latency-live-presentation)
- **Hailo with an empty scene.** A 20-minute run under immutable policy averaged 28.53 completed inferences/s and 30.03 Screen posts/s. Separate runs checked [visible tracking](docs/experiments/hailo-qnx.md#patched-image-cold-boot) and [automatic recovery after service faults](docs/experiments/hailo-qnx.md#supervised-pi-5-results). [Sustained run](docs/experiments/hailo-qnx.md#sustained-inference-and-serial-console-traffic)

The runs used different workloads. Screen timing ends before HDMI scanout and panel response. These development results establish neither detection accuracy nor real-time guarantees. This independent [Eclipse S-CORE](https://eclipse-score.github.io/score/) integration is a quality management (QM) demonstrator. Safety qualification is outside its scope.

<a id="how-we-built-it"></a>

## Explore the project

- [Architecture](docs/architecture.md) · [Repository layout](docs/repository-layout.md) · [QNX deployment](docs/deployment.md) · [Authorization and trust boundaries](docs/security.md)
- [Verification status and open work](docs/status.md) · [Test guide](docs/testing.md) · [Hosted QNX CI](docs/quickstart/qnx-ci.md) · [Contributing](CONTRIBUTING.md)

The [development journey](docs/development-journey.md) follows the work from a ChatGPT prototype through Codex-assisted board bring-up and accelerator recovery. [Lessons learned](docs/lessons-learned.md) collects practical advice for similar integrations. The [Hackathon-2026 tag](https://github.com/kitsnet/score-vision-demo/tree/Hackathon-2026) preserves the original submission.

## Licensing

Original contributions are licensed under Apache-2.0. Upstream material retains its applicable notices and terms. Obtain the QNX SDK and runtime packages separately under their own terms. [License](LICENSE) · [Project notice](NOTICE) · [Third-party notices](third_party/NOTICE)
