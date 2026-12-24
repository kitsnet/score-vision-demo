# Eclipse S-CORE on QNX

**An end-to-end showcase of agentic automotive software development**

This independent showcase integrates Eclipse S-CORE Communication, Lifecycle and Logging on Linux and QNX. The showcase code and deployment configuration are maintained in this repository. [Eclipse S-CORE](https://eclipse-score.github.io/score/) · [QNX](https://www.qnx.com/)

Adopting an automotive software platform means making reusable communication, startup and diagnostics modules work together on a developer machine, in repeatable tests and on target hardware. The product is a working showcase of that adoption path. Its vision pipeline demonstrates how the same integration can grow from a synthetic Linux example into a QNX deployment with a physical camera, display and native inference library.

One experienced automotive software engineer built the showcase in their spare time using ChatGPT and Codex through a standard ChatGPT Plus subscription. Codex went from implementing and testing locally to diagnosing the QNX deployment and measuring recovery on the board after it found a way to use the serial console directly. [Development journey](docs/development-journey.md)

The independent integration course starts with an empty repository and a two-process counter verified on standalone Linux. Its later chapters guide you through adapting that integration for managed startup, QNX, automated validation and physical deployment. [Independent integration course](docs/tutorials/README.md)

On a Raspberry Pi 5 running QNX 8, an IMX708 camera feeds live video to HDMI while MoveNet draws a skeleton over each detected person. If the pose estimator crashes or stops making progress, video keeps moving. The platform restarts the estimator and overlays return. The optional status panel shows which fault triggered recovery and how long the switch back to full service took. [Board walkthrough](docs/quickstart/raspberry-pi-5.md) · [Recorded recovery results](docs/verification/pi5.md#demonstration-status-hud)

In one moving-scene sample the viewer submitted about 30 frames per second to QNX Screen, with a median of 22 ms from capture to submission. The displayed pose was about 153 ms old at the median. In a separate fault run, the first overlay from the replacement estimator appeared 3.50 s after the crash marker. The video timing ends at application submission, before HDMI scanout and panel response. These are development measurements on the pinned setup. [Measurement setup and full results](docs/verification/pi5.md#low-latency-live-presentation)

![Synthetic viewer output with a 17-keypoint pose overlay](docs/viewer-output.png)

*Synthetic viewer output from the runnable demo. Physical demonstration media will be supplied separately.*

## Run the demo or build your own

| Start here | What you will do |
| --- | --- |
| [Linux quick start](docs/quickstart/linux.md) | Run the three vision processes with a synthetic scene and see the viewer recover through an estimator restart. A QNX license and a camera are unnecessary for this path. |
| [Virtual QNX quick start](docs/quickstart/virtual-qnx.md) | Build a bootable image with a licensed SDK, see it start unaided in QEMU, and run automated recovery checks. |
| [Raspberry Pi 5 quick start](docs/quickstart/raspberry-pi-5.md) | Boot a synthetic image, add the camera and HDMI display, and follow application diagnostics over Ethernet. |
| [Hosted QNX CI guide](docs/quickstart/qnx-ci.md) | Follow the demo's validation of the proposed merge on a hardware-accelerated QNX guest. |
| [Independent integration course](docs/tutorials/README.md) | Start with an empty directory and a two-process counter. Add managed startup, QNX deployment, automated validation, and a board-specific extension over seven chapters. |
| [Repository layout](docs/repository-layout.md) | Trace a frame through the source, identify which files to edit and find the tests for a change. |

## How the platform fits together

**Communication.** The camera, estimator and viewer run in separate processes. Typed `mw::com` interfaces carry video and poses over LoLa shared memory. The viewer subscribes directly to the camera and estimator, so video continues while its existing pose subscription waits for a replacement estimator. [Architecture and event contracts](docs/architecture.md)

**Lifecycle.** Launch Manager starts and supervises the processes. Run Targets define which roles run, and Alive Supervision detects a stalled loop. Video continues in RawVision while the State Manager makes bounded attempts to restore FullVision. QNX enforces process and resource permissions from early boot. [Health supervision](docs/health-supervision.md) · [Authorization model](docs/security.md)

**Logging.** Applications emit diagnostics through the Baselibs `mw::log` frontend. With a remote profile, the S-CORE Logging backend writes them to shared memory. The optional DataRouter process reads the buffers and sends verbose DLTv1 over UDP multicast on Ethernet. A workstation can follow the video, inference and recovery records while Lifecycle manages the vision processes independently. [Logging architecture](docs/architecture.md#application-logging) · [Pi 5 remote diagnostics](docs/quickstart/raspberry-pi-5.md#watch-remote-diagnostics)

```mermaid
flowchart LR
    subgraph APP["Vision application process"]
        LOG["Baselibs mw::log frontend"] --> BACKEND["S-CORE Logging remote backend"]
    end
    BACKEND --> SHM["Logging shared-memory buffers"]
    SHM --> ROUTER["Independent DataRouter process"]
    ROUTER -->|"DLTv1 UDP multicast over Ethernet"| HOST["Workstation viewer"]
```

## How we built it

The maintainer used ChatGPT project conversations to explore the design, formulate tasks and review results. The first implementation came out of those conversations as a source bundle. Codex took on implementation and verification in the local development environment. The maintainer made design and approval decisions, handled the hardware and judged what appeared on HDMI. [Lessons and reusable instructions](docs/lessons-learned.md)

For a platform of its scale, S-CORE proved agent-friendly in this project. Structured repositories, upstream examples, explicit Bazel dependencies and executable verification infrastructure gave Codex concrete references for implementation and repeatable ways to check its work.

S-CORE is designed to support a mix of quality management (QM) and ASIL B applications. The maintainer chose QM for this showcase. The reported results cover measured development behavior. Safety qualification, hard real-time guarantees and detection accuracy measurement are outside the project scope. [S-CORE Platform Safety Manual](https://eclipse-score.github.io/score/main/safety/platform_safety_manual.html)

[Verification status](docs/status.md) · [Technical test guide](docs/testing.md) · [Contributing](CONTRIBUTING.md)

## Licensing

Original project contributions are licensed under Apache-2.0. Upstream material retains its applicable notices and terms. QNX SDK and runtime packages are obtained separately under their own terms. [License](LICENSE) · [Project notice](NOTICE) · [Third-party notices](third_party/NOTICE)
