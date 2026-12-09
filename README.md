# Eclipse S-CORE on QNX — An End-to-End Automotive Development Showcase

How do you take an existing open-source automotive software platform from a first application on a developer machine to a reproducible deployment on embedded hardware? This hackathon showcase gives automotive software developers, platform integrators and judges a working reference to build, inspect and adapt. It follows one application through Eclipse S-CORE integration, QNX debugging and automated execution, then adds a physical camera, display and inference library.

One experienced automotive software engineer built it in their spare time with ChatGPT and Codex through a standard ChatGPT Plus subscription. The project shows what a maintainer can delegate when the agent can work with the same build definitions, logs and test results the maintainer uses.

## Physical demonstration

A Raspberry Pi 5 boots QNX 8 from SD and runs the managed vision pipeline. An IMX708 camera supplies live video and MoveNet MultiPose supplies skeleton overlays on HDMI. When the estimator exits unexpectedly or stops making progress, video continues and Lifecycle brings the overlay back. The optional status panel shows the Run Target, video and pose rates, and the last recovery reason, duration and count.

The physical demo video and photographs are pending. The [board walkthrough](docs/tutorials/raspberry-pi-5.md) and [recorded physical results](docs/status.md#demonstration-status-hud) cover the demonstration today.

## What you can reproduce

| Environment | What you can do |
| --- | --- |
| Native Linux | Build pinned S-CORE modules with Bazel, run a synthetic scene over genuine LoLa shared memory, and start the same services directly or through Launch Manager. [First S-CORE application](docs/tutorials/first-score-application.md) |
| Local QNX in QEMU | Cross-build the x86_64 image, watch autonomous boot on serial, inspect Lifecycle and application logs, and debug failures with ITF. KVM is the default and TCG is an explicit local option. [Virtual QNX](docs/tutorials/virtual-qnx.md) |
| Hosted QNX CI | Validate the prospective merge commit with real QNX guests under KVM. Cross-build the AArch64 payload separately on demand. [Reproducible QNX CI](docs/tutorials/qnx-ci.md) |
| Physical Raspberry Pi 5 | Build an AArch64 image, stage the camera and display stack and TensorFlow Lite, boot under the reviewed QNX policy, and check live video, inference and recovery. [Hardware and library integration](docs/tutorials/raspberry-pi-5.md) |

## What the live example makes visible

The camera publishes NV12 video. The estimator consumes it and publishes 17 COCO keypoints per detected person. The viewer subscribes directly to both services. Typed S-CORE `mw::com` interfaces carry both event streams over LoLa shared memory. Frame epoch and sequence allow exact matching during verification. The live viewer advances with the camera and draws the latest fresh pose, which may come from an earlier frame.

Launch Manager starts the isolated roles and monitors completed loop work through native Alive Supervision. A State Manager applies bounded recovery through the FullVision and RawVision Run Targets. The original viewer keeps its subscriptions during estimator replacement. The autonomous image activates immutable QNX policy before starting Launch Manager. Optional DataRouter logging stays independent of the managed vision targets. [Architecture](docs/architecture.md) · [Health supervision](docs/health-supervision.md) · [Authorization](docs/security.md)

### Selected physical results

The live Pi 5 moving-scene run used 768 × 432 NV12 through LoLa and MoveNet with a 192-pixel long edge and one inference thread.

| Observation | Result |
| --- | --- |
| Successful QNX Screen posts | 30.03 per second |
| Camera capture to Screen post | 21.99 ms median, 26.58 ms P95 |
| Age of the displayed pose at Screen post | 152.64 ms median, 188.06 ms P95 |
| Estimator SIGKILL to first replacement overlay, in a separate live run | 3.50 s with advancing raw video through the interruption |
| Settled RawVision to settled FullVision, in the HUD demonstration | 3.04 s for each demonstrated fault, SIGKILL and SIGSTOP |

Screen post measures application submission. HDMI scanout and panel response come later. The two recovery measurements use different start and end events. [Live presentation results](docs/status.md#low-latency-live-presentation) · [HUD results](docs/status.md#demonstration-status-hud)

## How we worked

The maintainer set the architecture, acceptance criteria and approval boundaries, using ChatGPT to help reason through and review engineering decisions. Codex implemented changes and took on builds, runtime tests, QEMU and CI diagnosis, then approved serial-console operation, board diagnostics, fault injection and performance experiments. The maintainer handled cables, power and boot media and observed the display. In this project S-CORE proved agent-friendly because its module boundaries, upstream examples, versioned interfaces and runnable build and test definitions gave the agent concrete references and fast ways to check its work. That assessment comes from the integration experience.

| Period | Milestone |
| --- | --- |
| Nov 30–Dec 1, 2026 | Linux LoLa pipeline, replay experiments, Bazel-only repository and first managed QNX image |
| Dec 2–4 | Enforced policy, Alive Supervision, KVM CI, logging and locked SDK provisioning |
| Dec 6–8 | Physical camera and HDMI, native MoveNet, live presentation, and measured fault demonstrations |
| Dec 9 | Public-release trust and licensing checks, including a fix to hosted QNX credential forwarding |

[Development journey and attribution](docs/development-journey.md) · [Critical retrospective and recommendations](docs/lessons-learned.md)

## Scope and evidence

S-CORE is designed to support a mix of QM and ASIL B applications. This showcase is **QM only**. Functional safety engineering processes, safety management tooling and ASIL qualification are outside scope. Application timing describes the measured setup. Detection accuracy, hard real-time guarantees, longer crash-under-load verification and physical network boot remain outside the demonstrated evidence. [S-CORE Platform Safety Manual](https://eclipse-score.github.io/score/main/safety/platform_safety_manual.html) · [Verification status and open work](docs/status.md)

The project is published as Apache 2.0 source. Obtain the locked QNX SDK and separate board packages through your own entitlement. [License](LICENSE) · [Third-party notices](third_party/NOTICE) · [Test guide](docs/testing.md) · [Contribution guide](CONTRIBUTING.md)
