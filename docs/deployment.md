# Autonomous QNX 8 deployment

Build the x86_64 multiboot IFS on a Linux host with QEMU and the licensed QNX SDP 8.0.5. The QNX testing guide covers the compiler license and archive staging. [SDK setup](testing.md#qnx-8-with-lola-in-qemu)

```sh
bazel build --lockfile_mode=error --distdir=/path/to/qnx-distdir --config=qnx-x86_64 //deploy/qnx:image
./deploy/qnx/run_qemu.sh bazel-bin/deploy/qnx/vision_deployment_x86_64.ifs
```

The launcher uses QEMU's PC machine with two CPUs and 1 GiB RAM. It requires KVM by default. Pass `--tcg` to select software emulation for local development. The default supervision and recovery timing is intended for accelerated QEMU. Software emulation can cause false expiries or shutdown failures. The serial console opens on the terminal. Use Ctrl-a x to exit QEMU. To shut down Launch Manager gracefully first, send the SIGTERM shown below and wait for status zero.

## What boots

The image uses the pinned S-CORE Communication platform build file. QNX starts the instrumented SMP process manager and reopens the console on the 8250 UART. It brings up slogger2, POSIX pipes, random and the filesystem event manager. QNX provides POSIX shared memory via the process manager. The script waits for the required device nodes, formats a 32 MiB RAM block device with QNX6 and mounts it at `/tmp_discovery`. QNX6 provides filesystem notifications to LoLa and atomic replacement for the viewer. [Pinned platform source](https://github.com/eclipse-score/communication/blob/v0.8.0/quality/integration_testing/environments/qnx8_qemu/init_x86_64.build)

The common startup script invokes `secpolpush` and verifies the kernel reports an immutable policy ID. If either check fails, it reports failure on serial and exits before starting Launch Manager. It creates a root-owned runtime directory and a viewer-owned render subdirectory, then starts Launch Manager in `vision_launch_manager_t`. It publishes the manager PID on serial before the separate development access script starts typed PCI, pseudo-terminals, VirtIO networking and SSH. Launch Manager reads the compiled Run Target configuration and activates **FullVision**. Managed Linux and QNX deployments use the same [Alive windows and recovery delay](health-supervision.md#configuration-and-latency).

| Guest path | Contents |
| --- | --- |
| `/proc/boot/secpol.bin` | Immutable policy compiled from the reviewed sources with SDP 8.0.5 |
| `/opt/score-vision/lifecycle/bin` | Read-only managed executables, boot script and console log writer |
| `/opt/score-vision/lifecycle/etc` | Read-only compiled Launch Manager configuration, logging configuration and six LoLa manifests (eight with SOVD) |
| `/tmp_discovery` | Root-owned QNX6 mount point with writable LoLa discovery leaves and partial-restart markers |
| `/var/score-vision` | Link to the runtime directory on QNX6. Its `etc` link resolves the existing relative configuration paths to the IFS. |
| `/var/score-vision/render/latest.ppm` | Atomically replaced viewer output. The live PPM and its temporary replacement each need about 900 KiB. |
| `/var/score-vision/lifecycle.log`, `lifecycle.log.1` | Current and previous console logs, up to 8 MiB each. Rotation keeps frame, pose and lifecycle records available on unattended runs. |
| `/var/score-vision/launch_manager.pid`, `launch_manager.exit` | Boot PID and exit status recorded by the wrapper. A new boot recreates the RAM filesystem. |

Bazel generates the deployment manifests from the same Vision and Lifecycle Control templates used by the manual tests. The [Vision IDs](../generate_manifests.py) and [Control ID](../deploy/lifecycle/manifests.py) are **50001** for Vision/Camera, **50002** for Vision/Pose, **50003** for Lifecycle Control and **50006** for Vision/Status. The State Manager publishes Status for the optional managed viewer HUD. These IDs are outside the ranges used by the randomized tests. Camera, estimator, viewer, Launch Manager, State Manager and the external control client have application IDs **11001** through **11006**, respectively. The deployment applies the distinct Unix identities from `deploy/lifecycle/identities.json`. The control script starts the diagnostic client with its own UID, GID and security type. [Authorization model](security.md)

The IFS rules consume the same lifecycle packaging targets and generated manifests. `deploy/qnx/x86_64/` supplies the QEMU adaptation and `deploy/qnx/rpi5/` contains the BCM2712 board setup. `deploy/qnx/common/` owns the lifecycle bootstrap and log retention. The policy source and compilation instructions are shared across architectures. [Policy maintenance](../deploy/qnx/security/README.md)

## Local OpenSOVD on QNX x86_64

The optional `//deploy/qnx:sovd_image` adds two LoLa manifests, a [startup wrapper](../deploy/qnx/common/start-sovd), both diagnostic executables, the SDK curl client and a [dedicated policy variant](../deploy/qnx/security/README.md). The [managed KVM test](testing.md#sovd-build-verification) boots this image. After Launch Manager starts, `vision_diagnostics` publishes `Vision/PipelineStatus` on service ID **50007** independently of networking. Once `io-sock` creates `/dev/socket`, the guest starts `sovd_gateway`. Both processes write DIAG subscription records to the console.

For the [host demo](quickstart/virtual-qnx.md#watch-vision-from-the-host), `//deploy/qnx:sovd_http_image` uses the same policy, roles and manifests. It starts the gateway on the guest IPv4 address after `vtnet0` is configured. The `--sovd PORT` launcher option enables a restricted user network and forwards the selected port from host loopback to guest port 8080. SSH forwarding remains a separate option.

The [Pi 5 variant](../deploy/qnx/rpi5/README.md#local-opensovd-image) uses the same launcher and credentials. It leaves both processes off until the UART observer starts them.

From the trusted guest shell, use the gateway identity to query the local endpoint.

```sh
. /opt/score-vision/lifecycle/etc/identities.sh
on -T "$sovd_gateway_type" -u "$sovd_gateway_credentials" \
  curl --fail --max-time 3 --unix-socket /var/score-vision/diagnostics/private/vision.sock \
  http://localhost/sovd/v1/apps/vision/data/pipeline.status
```

The [response](architecture.md#local-vision-diagnostics) describes recent samples. If the diagnostics publisher exits, the gateway expires cached samples. Vision continues if either process exits. Neither has automatic restart. SIGTERM to the gateway removes the socket and its private directory. If a crash leaves that directory behind, boot a fresh guest.

## Inspect and control the guest

Run these commands from the QNX serial shell or an interactive development SSH session.

```sh
pidin -F '%a %e %48_ %n'
/opt/score-vision/lifecycle/bin/policy_exec
secpol -f capability -t vision_camera_t
pidin users
df -k /tmp_discovery
tail -n 40 /var/score-vision/lifecycle.log
slog2info

cd /var/score-vision
/opt/score-vision/lifecycle/bin/vision-control RawVision
/opt/score-vision/lifecycle/bin/vision-control FullVision
kill -TERM "$(cat launch_manager.pid)"
waitfor /var/score-vision/launch_manager.exit 40
cat launch_manager.exit
```

Optional SSH and SFTP use the inherited development configuration, which includes a public fixture host key and passwordless root login. Keep this image off untrusted networks. The launcher defaults to no NIC. With `--ssh` or `--sovd`, QEMU restricts guest network access and forwards only the selected host loopback ports. ITF confines its forwarding to a loopback-only network namespace.

```sh
./deploy/qnx/run_qemu.sh bazel-bin/deploy/qnx/vision_deployment_x86_64.ifs --ssh 2222
# In a second host terminal, use the empty password when prompted.
ssh -p 2222 root@127.0.0.1
scp -P 2222 root@127.0.0.1:/var/score-vision/render/latest.ppm ./latest.ppm
```

Launch Manager owns application shutdown. The boot wrapper records its actual wait status and reports it on serial. On failure it publishes the status immediately, even if a surviving child still holds the log pipe open. On a clean exit it drains the shutdown log first. QNX platform messages are available through `slog2info`. The deployment disables application core dumps to keep volatile usage bounded.

The managed image enables Alive Supervision for all four roles. From the serial console or privileged observer, suspend the estimator with `kill -STOP <pid>`, using the PID from its latest `READY pose_estimator` record. Observe `lifecycle.log` for the Alive expiry, manager-initiated termination and return to FullVision. [Fault injection and timing](health-supervision.md#recovery-scope-and-fault-injection)

The two autonomous ITF tests each boot `//deploy/qnx:image`, the same IFS as the direct launcher. Hosted x86_64 validation logs the byte size and SHA-256 from the Bazel output used by the tests. ITF connects after boot as the privileged development observer to inspect the running system, run authorization probes as unprivileged roles, and inject faults. The standalone restart test uses fixed Camera and Pose IDs in a fresh guest. The separately staged Lifecycle tests generate randomized manifests and launch the manager manually. [LoLa isolation](verification/lola-isolation.md#where-isolation-applies) [Test commands](testing.md#autonomous-boot) · [Guest image and runtime results](verification/qnx-x86_64.md)

## Raspberry Pi 5 deployment

The Pi 5 supports synthetic video and [live MoveNet on HDMI](quickstart/raspberry-pi-5.md) with firmware or U-Boot. The [live Hailo image](quickstart/hailo.md) adds a supervisor, PCIe driver and HailoRT worker and boots through firmware only. The [board guide](../deploy/qnx/rpi5/README.md) covers the pinned BSP and licensed PCI package, image assembly, boot files, serial, DHCP and per-boot public-key access. The manual AArch64 job cross-builds the payload and assembles the two synthetic IFS images when it can stage the PCI 3.0 package. Build the camera and Hailo images locally. Use the x86_64 IFS for hosted runtime regression and the exact Pi 5 image for local board verification. [Release verification](testing.md#raspberry-pi-5-release-verification)

## Logging profiles and DataRouter

The bundle and QNX image install per-process JSON under `etc/logging/`. Use the default build for console-only operation or select a profile with Bazel.

| `--define=vision_logging=…` | Vision application logging |
| --- | --- |
| `console` (default) | Console with operational and fault records |
| `diagnostic` | Console including frame-level `DIAG` records |
| `remote` | Operational console records and frame-level verbose DLTv1 |
| `remote-diagnostic` | Console and verbose DLTv1 including frame-level records |

The managed children receive `MW_LOG_CONFIG_FILE` from their Launch Manager configuration. Launch wrappers set it before starting Launch Manager, Control and DataRouter. Use an explicit, readable file when launching binaries from a shell. The standalone restart test stages its own diagnostic configurations and keeps the working directory shared. Baselibs loads `/etc/ecu_logging_config.json` first when it exists. The bundle-level `etc/logging.json` is the fallback for tools without an explicit file. [Baselibs configuration discovery](https://github.com/eclipse-score/baselibs/blob/v0.3.0/score/mw/log/configuration/configuration_file_discoverer.cpp)

On autonomous QNX, [startup](../deploy/qnx/common/startup.sh) pipes the managed processes’ console output through [bounded_log](../deploy/qnx/common/bounded_log.cpp) to the RAM filesystem. This includes the estimator's `HAILO_STATS` records. The serial shell reads that log on demand. A standalone process inherits the output destinations of its launcher.

The Pi [Hailo supervisor](../deploy/qnx/rpi5/hailo_supervisor.cpp) runs outside Launch Manager. On live images, [board startup](../deploy/qnx/rpi5/start-board.sh) pipes its stdout and stderr, including output inherited by the worker and driver, to a second `bounded_log` process. It keeps two 256 KiB files, `/var/score-vision/hailo.log` and `hailo.log.1`. The supervisor sets nonblocking output and ignores SIGPIPE before launching either child. A full or closed pipe can drop diagnostics. Use the estimator's `HAILO_STATS` in `lifecycle.log` to check continuing inference independently.

The standalone camera, Screen and Hailo probes, policy launcher, boot scripts and log writer's failure path use direct output for bring-up and troubleshooting.

With a remote-enabled Linux bundle, run `sudo python3 run_datarouter.py` from the prepared bundle in a separate terminal. This starts the upstream executable with `--no_adaptive_runtime` and the UID and GID from `identities.json`. Send it SIGTERM when done. On autonomous QNX, the optional development startup runs DataRouter in the background after Ethernet configuration. Launch Manager starts before this startup path. DataRouter has a separate console descriptor, stays independent of FullVision, RawVision and Off, and ends with the platform. Vision remains available when the QEMU launcher omits networking.

The channel in `etc/log-channels.json` sends verbose DLTv1 to UDP group `239.255.42.99`, port `3490`, using source port `3491`. The sender uses the route-selected interface unless the channel specifies `multicastInterface` as a local IPv4 address. Configure an external viewer that supports UDP multicast, such as Wireshark with DLT decoding, on a host that can receive traffic for that group. The receiver must join the group on the interface used by the sender. The x86_64 QEMU image selects `10.0.2.15` explicitly. With QEMU user-mode networking, run the receiver inside the guest on that interface. ITF copies the bounded binary capture over its existing SSH connection. The Pi 5 image uses the route through its wired Ethernet interface.

A client creates `/tmp/logging.APPID.UID.shmem`, truncates and maps it writable, and removes its name after the protocol exchange. DataRouter opens and maps it read-only. Each vision client allocates 128 KiB of buffer space plus the upstream shared metadata. Budget for old and replacement mappings to overlap during recovery. QNX uses its existing `/tmp` link to `/dev/shmem`, which is independent of LoLa discovery storage. The files are readable by the router using ordinary Unix permissions. Existing QNX deletion semantics apply. [Logging writer](https://github.com/eclipse-score/logging/blob/v0.2.11/score/mw/log/detail/data_router/shared_memory/writer_factory.cpp) · [Logging reader](https://github.com/eclipse-score/logging/blob/v0.2.11/score/mw/log/detail/data_router/shared_memory/reader_factory_impl.cpp)
