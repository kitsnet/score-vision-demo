# Check Lifecycle recovery on a Raspberry Pi 5

Use these attended tests to check startup identities, effective authorization and recovery on the board. You can crash the camera, estimator or viewer, suspend any of the four managed applications, or stall the estimator loop. Start with the read-only [startup checks](#observe-startup).

The observer runs on your workstation. It reads the QNX boot record, process table and selected log lines over the Debug Probe. The Pi needs no QNX SSH service. The authorization trial adds a test probe. The local OpenSOVD trial adds the SDK curl client. Launch Manager and the Vision State Manager own recovery.

## Prepare the board

For a new card, start the [Pi OS and QNX trial-slot guide](pi5-maintenance-card.md) **before the first boot**. For an existing card, check the [workstation and board prerequisites](../../deploy/qnx/rpi5/tryboot/README.md#before-the-first-run).

Start in Pi OS with pinned SSH, the debug UART and a way to reset the board. Close other serial terminals. From the repository root in WSL, set `CARD` to the recorded eight-digit lowercase disk ID, `PORT` to the Windows COM name and `DISTDIR` to the absolute SDK staging path.

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --check
```

Look for `SSH and UART match` and a successful exit. This checks the Linux mounts, selector, boot flags and board connection. It can restore an idle Pi OS console to 115200 baud. It skips SFTP, trial-slot file checks, installation and reboot.

**Every trial below replaces the QNX image on partition 3, boots it once and requests an orderly return to Pi OS on partition 1.** Only run these commands with permission to deploy and reboot this board. Be ready to enter the Pi OS sudo password. The [runner guide](../../deploy/qnx/rpi5/tryboot/README.md#run-a-trial) covers credentials and other options.

## Observe startup

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --distdir "$DISTDIR" --profile synthetic
```

The runner checks FullVision, all four Alive monitors and workload progress. The observer then matches the immutable policy and Launch Manager from boot to the running system. Each role must start and report ready once, with the expected parent, executable, credentials and QNX security type. The estimator must report one Camera subscription and the viewer one each to Camera and Pose. This is a startup snapshot. It does not test which operations the policy denies.

## Check local OpenSOVD

Attach the IMX708 camera and stage the [multimedia dependencies](../../deploy/qnx/rpi5/README.md#managed-multimedia-image). The following command selects the [SOVD firmware image](../../deploy/qnx/rpi5/README.md#local-opensovd-image). It runs without a display and injects no fault.

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --distdir "$DISTDIR" --profile movenet-headless --sovd
```

The [observer](../../tests/qnx/pi5_sovd.py) checks managed vision first. It then starts the diagnostics publisher and gateway under separate credentials, reads `pipeline.status` through the private Unix socket as the gateway user and matches both readings to Camera and Pose log records. Look for advancing camera and pose sequences, a single subscription to each service and continued pose publication after both processes stop.

With permission to crash the estimator once, add `--kill-estimator`. The observer waits for the first successful read before sending SIGKILL. It checks automatic recovery, the same camera epoch, a fresh estimator epoch and unchanged diagnostics PIDs and subscriptions. No other fault or authorization scenario can be combined with `--sovd`. The image remains in the scratch slot after the [return to Pi OS](#read-the-result). [Recorded Pi 5 results](../verification/pi5-bring-up.md#local-opensovd-with-live-movenet)

## Check direct HTTP from the host

On a trusted, isolated development link, use `--sovd-http` in place of `--sovd`. This opens a plaintext listener on the Pi's Ethernet address for the duration of the checks. Any client with network access to that port can read the sample metadata. Leave off both flags to keep diagnostics disabled.

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --distdir "$DISTDIR" --profile movenet-headless --sovd-http
```

The observer reads the single IPv4 address of `cgem0` over UART. It starts the gateway there on port 8080, queries it twice with the [host HTTP client](../../apps/sovd_client/http_client.py) and matches both readings against the Camera and Pose records on serial. It stops the gateway and publisher and checks that poses keep advancing before returning to Pi OS. The host needs a route to the Pi's QNX address. The transfer to Pi OS still uses SSH, and QNX diagnostics use direct HTTP. For an interactive session, follow the [manual Pi demo](../../deploy/qnx/rpi5/README.md#read-opensovd-from-the-host).

## Check effective authorization

Use a scratch card and the synthetic profile. This opt-in test builds `//deploy/qnx/rpi5:authorization_image` with the usual immutable policy and an AArch64 [probe](../../tests/qnx/authorization_probe.cpp). The probe runs as the role under test. It attempts operations that should be denied, including requests to change the Run Target. A faulty permission could disrupt the workload. No extra network service is needed.

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --distdir "$DISTDIR" --profile synthetic --authorization
```

Look for `Authorization boot` and advancing overlay numbers. The [board record](../verification/pi5-bring-up.md#effective-authorization-on-the-trial-card) shows the results with one estimator crash. The [authorization checks](../security.md#integration-assumptions-and-enforcement) include the following.

- The development type can register a test path and connect to a test channel. With the same Unix IDs the camera type must fail both checks and cannot switch to the development type. Camera and DataRouter cannot register one another's endpoints.
- The viewer can create a file in its output directory. Other roles must respect the tested file and signal restrictions. The signal permission checks use signal zero.
- Unauthorized consumers can discover Camera, Pose and Status but cannot open the shared memory. The viewer must receive Status. On separate Camera and Pose service IDs the viewer must receive a sample from the expected owner and reject a foreign owner.
- The diagnostic control identity reads FullVision before and after the camera identity tries RawVision, FullVision and Off. Each camera attempt must fail when connecting to Control.

To repeat the policy, consumer and Control checks after one verified estimator crash and automatic recovery, add `--kill-estimator` to the same command. Expect `Authorization after-recovery` and a fresh estimator PID. No other fault option can be combined with `--authorization`. The usual [return checks](#read-the-result) still apply. The test image remains on partition 3 until you run another trial. Use the ordinary [startup command](#observe-startup) to replace it.

<a id="choose-one-fault-per-boot"></a>

## Choose one scenario per boot

Each scenario requires explicit permission and a fresh trial. Only the [recovery budget test](#exhaust-the-recovery-budget) injects more than one fault. The harness repeats the startup checks and rechecks the selected process's identity immediately before each injection. If the reply is lost, the harness fails without retrying the injection. Only the State Manager requests recovery. The observer never launches a replacement.

The examples use a synthetic camera and dummy poses. To test a physical Camera Module 3 and CPU MoveNet without a display, replace `--profile synthetic` with `--profile movenet-headless`. Fault injection is unavailable with `--check`, the display profile or the button and timeout profiles.

### Inject one camera crash

Use `--kill-camera` to send SIGKILL to the camera provider. On the live profile this leaves the QNX Sensor service running and tests whether another process can open the same IMX708 after an abrupt exit.

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --distdir "$DISTDIR" --profile synthetic --kill-camera
```

Look for `Camera SIGKILL` and two PID changes. Launch Manager must report wait status 9 for the camera and an expected stop of the original estimator. The replacement camera must reach Alive OK and supply raw video before the State Manager requests FullVision. Frame numbers can start over. The camera epoch must change. The headless trial also requires the same Sensor PID, a fresh IMX708 startup and the original capture mode and NV12 layout.

The message `matched video and pose publications` means the replacement camera published the sampled viewer frames during fallback and after recovery. In synthetic mode, each sampled overlay must also match a pose for that exact frame. In live mode, the viewer can draw a recent pose on newer video. The observer checks each sampled MoveNet result against its own source frame and pose publication, even when nobody is in view.

### Suspend the camera provider

Use `--stop-camera` to suspend the whole camera process with SIGSTOP while it owns its capture resources. **Leave the process suspended.** The workstation checks that the PID still exists. Allow about 8–10 seconds for [Alive expiry](../health-supervision.md#configuration-and-latency), plus recovery and shutdown time.

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --distdir "$DISTDIR" --profile synthetic --stop-camera
```

Look for `Camera SIGSTOP` and `viewer CAMERA_OFFLINE`. The viewer must report clearing stale video once before camera supervision expires. Only the camera may miss Alive reports. On the fourth empty window, Launch Manager must force that PID to exit. The first viewer frame after the clear must be raw video from the replacement camera. The [camera crash checks](#inject-one-camera-crash) for both replacements, frame matching and IMX708 reopening also apply.

### Inject one viewer crash

Use `--kill-viewer` to send SIGKILL to the viewer. This interrupts presentation while capture continues.

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --distdir "$DISTDIR" --profile synthetic --kill-viewer
```

Look for `Viewer SIGKILL` and new viewer and estimator PIDs. Launch Manager must report the viewer's unexpected exit with wait status 9 and an expected stop of the estimator. The camera keeps its PID and epoch. The new viewer must subscribe once each to Camera and Pose, show advancing raw video in fallback and resume overlays with synthetic poses.

With `--profile movenet-headless`, the observer requires advancing QNX Screen posts before sending SIGKILL. A board without a working Screen surface cannot run this fault test. Look for `window reopened on Screen PID` and advancing post sequences in fallback and FullVision. The Screen server must keep its PID. Each sampled post must match a camera publication and a viewer record for the same frame. Posts can succeed with HDMI disconnected.

### Suspend the viewer

Use `--stop-viewer` to suspend the whole viewer with SIGSTOP, including its Screen worker on the live image. **Leave the viewer suspended.** Allow about 8–10 seconds for [Alive expiry](../health-supervision.md#configuration-and-latency), plus recovery and shutdown time. The last picture may stay visible while the viewer cannot update it.

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --distdir "$DISTDIR" --profile synthetic --stop-viewer
```

Look for `Viewer SIGSTOP` and `viewer output paused`. From the first missed Alive window until the viewer exits, the observer must see no new raw frames, overlays or Screen posts from the viewer. During that gap, the original estimator must still publish poses for advancing camera frames. Only the viewer may miss Alive reports. Launch Manager must terminate it after the fourth empty window. The [viewer crash checks](#inject-one-viewer-crash) for the replacement processes, subscriptions and Screen window also apply.

### Inject one estimator crash

Use `--kill-estimator` to test recovery after an immediate exit. The workstation sends SIGKILL. Launch Manager must report an unexpected exit of the selected ready estimator with wait status 9. All Alive monitors must stay healthy until their respective processes exit.

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --distdir "$DISTDIR" --profile synthetic --kill-estimator
```

### Test Alive Supervision

Use `--stop-estimator` to test whether Launch Manager detects a loss of progress while the estimator still exists. The workstation sends SIGSTOP and checks that the PID survives. **Leave the estimator suspended.** Allow roughly 8–10 seconds for [Alive expiry](../health-supervision.md#configuration-and-latency), plus recovery and shutdown time.

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --distdir "$DISTDIR" --profile synthetic --stop-estimator
```

The viewer must report advancing raw video between the first failed reporting window and expiry. Only the estimator may miss Alive reports. On the fourth empty window, Launch Manager must report `EXPIRED`, log a forced stop for that PID and report its exit with wait status 9. The workstation never resumes or kills the suspended estimator.

### Stall the estimator loop

Use `--stall-estimator` to check whether Alive Supervision detects blocked work while the process remains scheduled. This test sends no stop signal. The workstation creates a temporary marker for the current PID and estimator epoch in the QNX RAM filesystem. The next fresh frame triggers a wait just before inference. The board removes the marker after two seconds. Removing it does not unblock the loop.

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --distdir "$DISTDIR" --profile synthetic --stall-estimator
```

Look for `stalled before inference on frame` in the summary. The estimator must log `ESTIMATOR_STALL` for that frame before the first missed Alive window. Its last pose must precede the stall. The same video, expiry and forced termination checks as for SIGSTOP apply. This exercises the estimator's development hook before the model call. It cannot diagnose a hang inside a particular model or driver.

### Suspend the Vision State Manager

Use `--stop-state-manager` to suspend the application that normally requests recovery. Launch Manager stays running and supervises it. **Leave the State Manager suspended.** Allow about 8–10 seconds for [Alive expiry](../health-supervision.md#configuration-and-latency), plus recovery and shutdown time.

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --distdir "$DISTDIR" --profile synthetic --stop-state-manager
```

Look for `State Manager SIGSTOP` and two new PIDs, one for the State Manager and one for the estimator. While the State Manager misses four reporting windows, the original camera, estimator and viewer must still make progress. The summary shows the viewer frames and matched frame and pose sequences sampled before expiry.

Launch Manager must terminate the suspended process, stop the estimator and start a State Manager in fallback. The replacement must report ready, observe fallback and log `RECOVERY_REQUEST FullVision 1` before the new estimator starts. The original viewer keeps its subscriptions and the camera keeps its epoch. This trial checks one request. It does not exercise the [four-request limit](../health-supervision.md#recovery-scope-and-fault-injection).

### Exhaust the recovery budget

Use `--exhaust-recovery-budget` to test what happens when the estimator keeps crashing. **This authorizes five estimator SIGKILLs on one boot.** To try just one crash, use [`--kill-estimator`](#inject-one-estimator-crash).

```sh
python3 -m tests.qnx.pi5 --card "$CARD" --port "$PORT" --distdir "$DISTDIR" --profile synthetic --exhaust-recovery-budget
```

1. Look for `Verified recovery 1/4` through `Verified recovery 4/4`. Each crash must lead to raw video in fallback, one numbered FullVision request and a working estimator with a new PID and epoch. The observer stops the sequence if any check fails.
2. After the fifth crash, look for `RECOVERY_EXHAUSTED after 4 requests`. The State Manager should leave inference off. The observer samples raw video, waits the configured three-second recovery delay plus one second and checks that video still advances. A fifth request, another estimator or fresh inference fails the test.
3. Wait for the normal return to Pi OS. The camera, viewer and State Manager must keep their PIDs throughout the scenario. The [request limit](../health-supervision.md#recovery-scope-and-fault-injection) applies to one State Manager process, so five separate boots would each exercise only its first request.

<a id="what-all-recovery-tests-check"></a>

### What the observer checks after each recovery

| Stage | Required evidence |
| --- | --- |
| Fallback | The viewer reports advancing raw frames before the State Manager requests FullVision. Only a camera fault changes the camera epoch. |
| Recovery | The State Manager requests FullVision once per recovery. A new estimator PID reports ready, subscribes to Camera and reaches Alive OK. Launch Manager keeps its PID. Only the State Manager suspension test replaces the State Manager. Each viewer PID subscribes once to Camera and once to Pose. |
| Output | Pose publications resume under a new estimator epoch. Synthetic overlays resume. Headless MoveNet must publish fresh inference results, and raw video is valid for an empty scene. |

These checks use log records and live process information. They cannot establish pixel correctness or visible HDMI output.

## Read the result

Wait for the final `PASS: Pi OS` line. The runner checks a fresh Linux boot ID, partition 1, a cleared trial flag and the unchanged selector. Partition 3 retains the last installed image. In `build/tryboot/<UTC timestamp>/`, look for `sha256`, `uart.log` and, on success, `result.txt`. Keep raw logs private because they can identify the board and network.

For each recovery the summary records the old and new estimator PIDs and epochs, raw frame sequences during fallback and viewer progress after recovery. The budget test also records the final exit and raw frame range after exhaustion. Viewer trials show both viewer PIDs and, on the live profile, the Screen PID and post sequences. Viewer suspension also records the matched frames and poses before expiry. Camera trials show both camera PIDs and epochs. Camera suspension records the last viewer frame before the clear and the first one after it. Estimator suspension and loop stalls record raw frames before expiry.

If the test fails, inspect the last UART records before retrying. The runner attempts shutdown after an observer failure. A lost UART or hung board can still require a physical reset. Confirm Pi OS with `--check` before another trial. [UART troubleshooting and recovery](../../deploy/qnx/rpi5/tryboot/README.md#if-a-trial-fails)

See the [startup results](../verification/pi5-bring-up.md#physical-lifecycle-observer) and the board records for each fault.

| Process | Crash | Suspension | Loop stall |
| --- | --- | --- | --- |
| Camera | [SIGKILL](../verification/pi5-bring-up.md#automated-camera-crash-on-the-trial-card) | [SIGSTOP](../verification/pi5-bring-up.md#automated-camera-suspension-on-the-trial-card) | — |
| Viewer | [SIGKILL](../verification/pi5-bring-up.md#automated-viewer-crash-on-the-trial-card) | [SIGSTOP](../verification/pi5-bring-up.md#automated-viewer-suspension-on-the-trial-card) | — |
| Estimator | [Single SIGKILL](../verification/pi5-bring-up.md#automated-estimator-crash-on-the-trial-card) · [Five crashes](../verification/pi5-bring-up.md#estimator-recovery-budget-on-the-trial-card) | [SIGSTOP](../verification/pi5-bring-up.md#automated-estimator-suspension-on-the-trial-card) | [Before inference](../verification/pi5-bring-up.md#automated-estimator-loop-stall-on-the-trial-card) |
| Vision State Manager | — | [SIGSTOP](../verification/pi5-bring-up.md#automated-state-manager-suspension-on-the-trial-card) | — |
