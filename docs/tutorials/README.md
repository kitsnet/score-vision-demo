# Build an independent S-CORE integration

Begin with an empty directory on x86_64 Linux. Build a synthetic counter in two processes with a single typed event, then take that same application through managed startup, a QNX virtual machine, CI and a Raspberry Pi 5. The counter keeps the application logic small so you can debug one platform boundary at a time. If you want to run the vision demo as it ships, start with the [Linux quick start](../quickstart/linux.md).

**Linux-only route.** Complete Chapters 1–3 on x86_64 Linux. Finish by [restarting the managed publisher](linux-counter-restart.md) and checking that the same consumer receives a new epoch without subscribing again. You can stop here without a QNX SDK, VM or board. Chapters 4–7 extend the same application to QNX.

Each chapter names files to create in your repository and supplies either working example source or an adaptation procedure. When adapting a reference file, copy its relevant implementation into your repository and preserve license notices. Replace project paths, application identities, interfaces and authorization rules with yours. Commands for the resulting counter are run from its own repository root.

| Chapter | Build or observe | Evidence |
| --- | --- | --- |
| [1. Bootstrap](01-bootstrap.md) | Create the Bazel module and resolve a compatible S-CORE baseline. | Included in the independent Linux check. |
| [2. Typed communication](02-communication.md) | Send a counter event over real LoLa shared memory. | Independent Linux build and runtime check. |
| [3. Lifecycle and logging](03-lifecycle-and-logging.md) | Start both applications, supervise progress and recover in a degraded target. | [Independent managed Linux startup and publisher SIGKILL](linux-counter-restart.md). |
| [4. Virtual QNX](04-virtual-qnx.md) | Cross-build and boot your application under enforced policy. | Adaptation from the demonstrated x86_64 IFS. |
| [5. Automated validation](05-automated-validation.md) | Observe the booted image with ITF and validate a reviewed merge candidate in hosted CI. | Adaptation from the demo's validated QNX jobs and its documented rollout checks. |
| [6. Physical deployment](06-physical-deployment.md) | Make and boot your own AArch64 application image on Pi 5. | Adaptation from the demonstrated Pi 5 boot and deployment. |
| [7. Platform extensions](07-extending-the-platform.md) | Add a board backend or a library behind the existing application boundary. | Worked reference from the physical vision pipeline. |

Chapters 1 and 2 require Bazelisk, a C++17 compiler, Git, Python 3 and local IPC and shared memory. From Chapter 3, changing process credentials requires a suitable development environment. Chapter 4 adds an entitled QNX SDP 8.0.5 installation and QEMU, and hosted runtime tests require access to KVM (Linux hardware virtualization). The Pi chapter needs a licensed board package, Raspberry Pi 5, boot media and serial access. Stop after any chapter with the acceptance check for that environment. [Example repository instructions for Codex](AGENTS.example.md)

## Coverage before publication

The adaptation sequence was checked against the pinned Communication example and headers, the demo's Lifecycle schema and generators, the QNX ImageFS and toolchain rules, the ITF fixtures and CI workflows, and the explicit Pi 5 boot and packaging inputs. These provide reusable pieces at every stage. Configuration, identities, observability and policy for the counter have to be integrated and tested against its own processes. The public-main QNX results and physical measurements apply to score-vision-demo. [Pinned inputs](../../MODULE.bazel) · [Project verification status](../status.md)

The Chapter 1–2 files were assembled in a fresh temporary directory on x86_64 Linux and built with Bazel 8.8.2 using the existing download cache and the pinned upstream Communication module. A repeat build passed with `--lockfile_mode=error`. The runtime check used genuine LoLa shared memory with host IPC access. The consumer started before the publisher, subscribed once and received increasing sequences. It kept the same PID and subscription through both an orderly publisher stop/relaunch and a SIGKILL/relaunch, receiving a new epoch each time. Both surviving processes stopped cleanly at the end. The separate [managed counter check](linux-counter-restart.md) extends this evidence through Chapter 3 startup, a targeted publisher crash and orderly shutdown. Counter QNX, hosted counter CI and physical board runs remain unverified.

Before presenting Chapters 3–7 as a fully verified lab, budget a separate local validation session for managed Linux Alive expiry and recovery budget exhaustion, and a licensed x86_64 session for IFS boot plus fresh KVM guests for crash/authorization and supervision. Treat a hosted internal and fork rollout as separate owner-reviewed exercises. Book a board session to boot the exact counter IFS and record serial results and policy ID. A hardware extension deserves its own end-to-end fixture and human acceptance where the outcome is physical.
