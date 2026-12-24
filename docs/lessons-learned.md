# Lessons learned

These are the decisions we would carry into another S-CORE integration. The [development journey](development-journey.md) tells the story. The [original Hackathon retrospective](https://github.com/kitsnet/score-vision-demo/blob/Hackathon-2026/docs/lessons-learned.md) preserves the longer handoff analysis, account observations and prompt examples.

## Start with one event and one restart

Build the smallest useful producer and consumer with the pinned Bazel modules and real LoLa. Start the consumer first. Kill and relaunch the producer while keeping the consumer alive. Require a new producer epoch, advancing sequences and a single subscription in the surviving process. This tests discovery, sample delivery and recovery before cameras or models complicate diagnosis. The [Linux counter](tutorials/linux-counter-restart.md) is a working example.

Keep the environment intact during a fault. Give the next independent scenario a fresh container or guest. A [retained LoLa marker](verification/lola-isolation.md#where-isolation-applies) can break the next run even if the previous processes are gone. Shared development hosts still need their own service ID strategy.

## Decide what the viewer must show

Exact matching answers “which frame produced this pose?” A live display has another requirement. Motion should continue when inference runs slowly or disappears. The [first physical viewer](verification/inference.md#physical-movenet-and-chronological-playback) could go backwards as results arrived. Delaying video fixed ordering at the cost of latency.

Drive live presentation from the camera, limit pose age from capture time and clear a skeleton on a newer empty result. Measure frame cadence, capture-to-post latency and displayed pose age separately. Ask someone to check colors, motion and overlays on HDMI. A successful Screen post establishes only that the application handed off a buffer. [Physical measurements](verification/pi5.md#low-latency-live-presentation)

## Check the model before tuning it

- **Can the runtime execute the graph?** The Pi created an [XNNPACK delegate](experiments/xnnpack.md) but delegated zero MoveNet nodes. That ended the accelerated timing experiment.
- **Does the worker interpret the output correctly?** The Hailo probe completed before live video exposed [four padding bytes per score row](experiments/hailo-qnx.md#live-diagnostic-observations). Check stream sizes, quantization and layout. Try a moving person and an empty scene.
- **Which measurement decides the configuration?** At a 192-pixel long edge, one MoveNet thread delivered about 99% of two-thread throughput in the [Pi sweep](verification/inference.md#pi-5-movenet-configuration-sweep). Comparing accuracy across models still needs the same labelled footage.

## Give each failure an owner

An empty scene, a missing service and a stalled process can all produce a picture without a skeleton. Check result counts and ages, process identities and supervisor records together.

| Observation | Check next |
| --- | --- |
| Recent poses with zero people | The path completed inference. Test a known subject before judging detection quality. |
| Estimator stopped reporting Alive | Check for Launch Manager expiry and termination, then a replacement PID and epoch. Exercise a crash separately. [Supervision checks](health-supervision.md#recovery-scope-and-fault-injection) |
| Estimator is progressing but Hailo replies stopped | Inspect the [service logs and restart attempts](quickstart/hailo.md#distinguish-the-two-recovery-paths). A registered endpoint can outlive a functioning worker. Require a completed reply after recovery. |
| Failures coincide with diagnostics | Repeat the workload with a busy or absent log reader. The [UART regression](experiments/hailo-qnx.md#serial-output-can-stall-inference) showed that a synchronous statistics write could stall the worker. |

Keep timers and budgets tied to their owner. A HUD recovery duration starts at settled fallback. A Hailo outage measured from the first failed call excludes the wait for that call to fail. Neither measures the whole interval from fault injection to a visible replacement overlay.

## Verify the deployed system

Run the KVM preflight inside the Bazel sandbox. Audit the [packed image](verification/pi5.md#image-variants-and-policy-comparison) and boot the exact candidate when the change needs physical verification. Record the revision, image hash, policy ID and workload. Keep known-good boot media and a recovery path. [Network boot](experiments/rpi5-network-boot.md) stopped when separate EEPROM recovery media was unavailable.

For a new device, collect operations selectively through initialization, use, shutdown and restart. Review the reason for each permission. The [Hailo worker](security.md#raspberry-pi-5-hailo-trust-boundary) needs access to a physical memory pool. Keeping that grant outside the managed application makes the trust decision explicit. Recheck under the enforced policy and distinguish inspection of grants from an attempted access.

## Working with an agent

Put recurring constraints in [repository instructions](../AGENTS.md) and link to commands, revisions and results. The maintainer used separate conversations for design review and implementation. The project did not measure whether that improved productivity. What made the handoff concrete was a result the next person could reproduce.

Agree on access, physical handoffs and stopping conditions. Give the agent the first failing observation and the outcome to verify. For example, a focused board task might read as follows.

> On the approved development board, check whether a worker restart interrupts video. Record the image hash, policy, PIDs and camera epoch. Compare the first unavailable and resumed records with Screen posts. Coordinate the HDMI check with me. Reuse the earlier model sweep.

Use the same discipline in CI. Review the complete candidate before approving external execution, check which licensed inputs and caches it can access, and tie results to the tested revision. The [public CI experiments](ci-trust-model.md#public-experiment) showed why a workflow's intended permissions alone cannot establish what an approved run can read.

[Example agent instructions](tutorials/AGENTS.example.md) · [Verification strategy](testing.md#verification-strategy) · [Contribution guide](../CONTRIBUTING.md)
