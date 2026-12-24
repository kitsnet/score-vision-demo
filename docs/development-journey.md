# From a Linux prototype to live pose estimation on QNX

An automotive software engineer built this demo in their spare time with ChatGPT and Codex. One question connects the Linux prototype to the Pi 5 deployment. Can a viewer keep receiving video if the pose estimator fails? Once the demo reached a real camera and display, the harder question was how to tell whether the picture, inference and recovery were each working.

The [Hackathon-2026 submission](https://github.com/kitsnet/score-vision-demo/tree/Hackathon-2026) preserves the MoveNet demonstration and the [original day-by-day account](https://github.com/kitsnet/score-vision-demo/blob/Hackathon-2026/docs/development-journey.md). This page follows the decisions that changed the working system. See [lessons learned](lessons-learned.md) for advice and [verification status](status.md) for current coverage.

## The handoff made the platform testable

On 30 November 2026, ChatGPT handed the maintainer a Git bundle and a ZIP. The reported bundle commit was `1d379f8`. The [published history](https://github.com/kitsnet/score-vision-demo/commit/878f234) starts at `878f234`. Two tests had passed on a development transport that exchanged file snapshots. A Bazel dependency error brought the work into VS Code with Codex, where it could run against the actual toolchain and middleware.

The camera, estimator and viewer survived that transition. The second build path and file transport went away. The decisive [Linux and QNX tests](verification/linux.md#earlier-integration-verification--30-november-2026) killed and relaunched providers over genuine LoLa shared memory. The surviving consumers kept their proxies. Pairing each sequence with a producer epoch let the tests distinguish a replacement from the original process.

## The repository became the place to agree and verify

The maintainer used ChatGPT to explore designs and review results, and Codex to implement changes and reproduce failures. [Repository instructions](../AGENTS.md) captured recurring constraints. The maintainer chose the acceptance criteria and reviewed the changes.

Autonomous QNX boot changed what a test had to prove. The image had to enforce its policy and start Launch Manager before an external observer connected. A process exit and a loop that stopped reporting progress got [separate boot tests](testing.md#autonomous-boot). Even the test environment needed checking. QEMU could use KVM on a runner and lose access inside the Bazel sandbox. The [preflight](verification/qnx-x86_64.md#kvm-only-qnx-validation-and-shared-timing) moved inside that boundary.

## The agent gained a way to observe physical behavior

At first the maintainer pasted Pi startup logs into the conversation. They recall Codex identifying the serial console as a tool it could use directly and asking them to release the port. With the existing access, Codex could now inspect processes, inject faults and time recovery. The maintainer handled power, media, the camera and visual acceptance.

That division caught a defect the logs missed. Screen reported successful posts while red and blue were reversed on HDMI. Later, exact frame matching could make motion jump backwards when a slow MoveNet result arrived. Delayed playback restored order but cost 250 ms. The maintainer chose smooth video for the live display. The viewer now advances with the camera and expires old skeletons. Exact matching remains available for diagnostics. [First HDMI acceptance](verification/pi5.md#pr-18-dummy-inference-baseline) · [Paced playback](verification/inference.md#physical-movenet-and-chronological-playback) · [Live measurements](verification/pi5.md#low-latency-live-presentation)

The Hackathon milestone combined physical capture, CPU inference, HDMI and a [recovery HUD](verification/pi5.md#demonstration-status-hud). Video continued through two separate estimator faults, a crash and an Alive expiry. The overlays returned after each recovery. The observer could see which fault occurred and how long the return to FullVision took.

## Publication extended the verification boundary

Publishing source meant separating licensed SDK storage, candidate execution and status reporting. A manual regression passed on public main. In a separate PR, GitHub regenerated a prospective merge commit and left a passing result on the old SHA. The workflow now tests the prospective merge and publishes QNX status on the verified PR head. Automatic same-repository validation passed with all five checks required. End-to-end acceptance of an external PR remains open. [CI rollout](verification/ci.md#qnx-status-publication)

## After the Hackathon

The project isolated [Linux integration scenarios](verification/lola-isolation.md) in fresh containers. Tests could reuse fixed service IDs between containers while preserving LoLa state during each crash. A [two-process tutorial](tutorials/linux-counter-restart.md) reproduced the essential subscription and recovery behavior outside the vision application.

The next hardware change put YOLOv8s-pose on a Hailo-8L HAT. A zero-filled probe proved the network ran. Live video revealed duplicate skeletons. The smallest score grid had 20 logical columns but occupied 24 bytes per row. Correcting the [runtime layout](experiments/hailo-qnx.md#live-diagnostic-observations) fixed the visible duplicates. Keeping HailoRT in a worker also kept physical memory permissions out of the managed estimator.

During a worker restart test, a driver call kept the original worker and its endpoint alive after SIGKILL. In a separate test, suspending the worker left the estimator waiting past its timeout. A [QNX channel experiment](experiments/hailo-qnx.md#qnx-reply-timeout-experiment) established how to abandon a request. A [board supervisor](experiments/hailo-qnx.md#supervised-pi-5-results) could then replace the worker or driver while the estimator stayed alive.

Finally, reading a long log over the debug UART stalled inference. The same console that made unattended diagnosis possible had become a dependency of the worker. Moving statistics to the estimator and giving service diagnostics a separate nonblocking pipe let the board [recover during a 520-line serial read](experiments/hailo-qnx.md#worker-recovery-during-a-long-uart-read).
