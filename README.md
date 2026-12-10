# Eclipse S-CORE on QNX

**An end-to-end showcase of agentic automotive software development**

Adopting an automotive software platform means making reusable communication, startup and diagnostics modules work together on a developer machine, in repeatable tests and on target hardware. The product is a working showcase of that adoption path. Its vision pipeline demonstrates how the same integration can grow from a synthetic Linux example into a QNX deployment with a physical camera, display and native inference library.

One experienced automotive software engineer built the showcase in their spare time using ChatGPT and Codex through a standard ChatGPT Plus subscription. Codex went from implementing and testing locally to diagnosing the QNX deployment and measuring recovery on the board after it found a way to use the serial console directly. [Development journey](docs/development-journey.md)

The independent integration course starts with an empty repository and a two-process counter verified on standalone Linux. Its later chapters guide you through adapting that integration for managed startup, QNX, automated validation and physical deployment. [Independent integration course](docs/tutorials/README.md)

On a Raspberry Pi 5 running QNX 8, an IMX708 camera feeds live video to HDMI while MoveNet draws a skeleton over each detected person. If the pose estimator crashes or stops making progress, video keeps moving. The platform restarts the estimator and overlays return. The optional status panel shows which fault triggered recovery and how long the switch back to full service took. [Board walkthrough](docs/quickstart/raspberry-pi-5.md) · [Recorded recovery results](docs/status.md#demonstration-status-hud)

In one moving-scene sample the viewer submitted about 30 frames per second to QNX Screen, with a median of 22 ms from capture to submission. The displayed pose was about 153 ms old at the median. In a separate fault run, the first overlay from the replacement estimator appeared 3.50 s after the crash marker. The video timing ends at application submission, before HDMI scanout and panel response. These are development measurements on the pinned setup. [Measurement setup and full results](docs/status.md#low-latency-live-presentation)

![Synthetic viewer output with a 17-keypoint pose overlay](docs/viewer-output.png)

*Synthetic viewer output from the runnable demo. Physical demonstration media will be supplied separately.*

## Run the demo or build your own

| Start here | What you will do |
| --- | --- |
| [Linux quick start](docs/quickstart/linux.md) | Run the three vision processes with a synthetic scene and see the viewer recover through an estimator restart. A QNX license and a camera are unnecessary for this path. |
| [Virtual QNX quick start](docs/quickstart/virtual-qnx.md) | Build a bootable image with a licensed SDK, see it start unaided in QEMU, and run automated recovery checks. |
| [Raspberry Pi 5 quick start](docs/quickstart/raspberry-pi-5.md) | Boot a synthetic image first, then add the camera, HDMI display and native inference runtime. |
| [Hosted QNX CI guide](docs/quickstart/qnx-ci.md) | Follow the demo's validation of the proposed merge on a hardware-accelerated QNX guest. |
| [Independent integration course](docs/tutorials/README.md) | Start with an empty directory and a two-process counter. Add managed startup, QNX deployment, automated validation, and a board-specific extension over seven chapters. |

## How the platform fits together

The camera, estimator and viewer run in separate processes. S-CORE's `mw::com` C++ interfaces define the messages they exchange. LoLa is the shared-memory mechanism that carries those messages between processes on the same host. The viewer subscribes directly to the camera for video and separately to the estimator for poses. It can therefore keep presenting video while its existing pose subscription waits for a new estimator. [Architecture and event contracts](docs/architecture.md)

S-CORE Lifecycle starts and supervises the processes. A *Run Target* tells Launch Manager which group of processes should be running. When the estimator stops reporting completed work, a mechanism called Alive Supervision detects the stall. The application stays useful in a video-only target while the State Manager makes bounded attempts to restore full service. QNX enforces process and resource permissions from early boot. [Health supervision](docs/health-supervision.md) · [Authorization model](docs/security.md)

## How we built it

The maintainer used ChatGPT project conversations to explore the design, formulate tasks and review results. The first implementation came out of those conversations as a source bundle. Codex took on implementation and verification in the local development environment. The maintainer made design and approval decisions, handled the hardware and judged what appeared on HDMI. [Lessons and reusable instructions](docs/lessons-learned.md)

For a platform of its scale, S-CORE proved agent-friendly in this project. Structured repositories, upstream examples, explicit Bazel dependencies and executable verification infrastructure gave Codex concrete references for implementation and repeatable ways to check its work.

S-CORE is designed to support a mix of quality management (QM) and ASIL B applications. The maintainer chose QM for this showcase. The reported results cover measured development behavior. Safety qualification, hard real-time guarantees and detection accuracy measurement are outside the project scope. [S-CORE Platform Safety Manual](https://eclipse-score.github.io/score/main/safety/platform_safety_manual.html)

[Verification status](docs/status.md) · [Technical test guide](docs/testing.md) · [Contributing](CONTRIBUTING.md) · [Apache 2.0 license](LICENSE) · [Third-party notices](third_party/NOTICE)
