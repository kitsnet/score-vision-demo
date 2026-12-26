# Reproduce the Raspberry Pi 5 vision demo

This walkthrough starts with synthetic video, then adds a Camera Module 3 (IMX708), HDMI and CPU inference with MoveNet MultiPose. If you have a Hailo-8L HAT, use the same camera and display setup and follow the [live Hailo walkthrough](hailo.md) for the accelerator image. Both publish poses over LoLa and support the recovery HUD.

| Image | Backend | Boot method |
| --- | --- | --- |
| `image` or `uboot_image` | Synthetic camera, dummy poses and PPM files | Firmware or U-Boot |
| `multimedia_image` or `multimedia_uboot_image` | IMX708, MoveNet or dummy poses, Screen on HDMI | Firmware or U-Boot |
| `hailo_live_image` | IMX708, YOLOv8s-pose on Hailo, Screen on HDMI | Firmware only |

These images enforce an immutable security policy. Use [collection images](../security.md#policy-development-for-hardware-and-services) only for diagnostics. [Board measurements](../verification/pi5.md) · [Hailo service recovery results](../experiments/hailo-qnx.md#supervised-pi-5-results)

The standalone instructions below boot QNX directly and need no Pi OS. For repeated tests, [prepare a separate Pi OS card before its first boot](pi5-maintenance-card.md), then [deploy a synthetic or MoveNet image over SFTP from WSL](../../deploy/qnx/rpi5/tryboot/README.md) or [test Lifecycle recovery](pi5-lifecycle.md). Raspberry Pi OS remains the default on that card. Keep the debug UART connected and reset access available.

## Stage and build

Use your own licensed QNX SDP 8.0.5 and stage the pinned SDK and BCM2712 PCI 3.0 package in the same distribution directory. Start with the synthetic image to isolate boot and runtime storage from camera and display setup. [BSP, package and boot variants](../../deploy/qnx/rpi5/README.md#bsp-and-sdk)

```sh
distdir=/path/to/qnx-distdir
bazel build --lockfile_mode=error --distdir="$distdir" \
  --config=qnx-aarch64 --define=vision_logging=remote-diagnostic //deploy/qnx/rpi5:image
```

Follow the [synthetic boot checks](../../deploy/qnx/rpi5/README.md#initial-physical-board-verification). Stage the separate multimedia bundle, then build the MoveNet firmware image with the optional recovery HUD. The pinned QNX AArch64 toolchain builds TensorFlow Lite, and Bazel packages its C library and the pinned model into the IFS. [Multimedia package staging](../qnx-sdp.md#stage-the-raspberry-pi-multimedia-bundle) · [Runtime and model inputs](../../third_party/tflite/README.md)

```sh
python3 deploy/qnx/rpi5/multimedia/stage.py --distdir "$distdir"
bazel build --lockfile_mode=error --distdir="$distdir" \
  --config=qnx-aarch64 --define=vision_logging=remote-diagnostic \
  --define=vision_viewer_hud=1 //deploy/qnx/rpi5:multimedia_image
sha256sum bazel-bin/deploy/qnx/rpi5/ifs-rpi5-multimedia.bin
```

Add `--define=vision_estimator=dummy` when you need to isolate camera and display behavior from inference. The board guide also covers assembling the U-Boot variant. [Multimedia build options](../../deploy/qnx/rpi5/README.md#managed-multimedia-image)

## Boot and check the physical pipeline

1. Prepare the firmware and DTB files on SD. Install the selected IFS using the filename in `config.txt`. Keep known-good boot media available. [Firmware file layout](../../deploy/qnx/rpi5/README.md#firmware-boot-files) · [Installing the multimedia IFS](../../deploy/qnx/rpi5/README.md#boot-the-multimedia-image)
2. With the board unpowered, connect the camera, HDMI0 display and debug UART. Boot with Ethernet unplugged. Capture serial from reset and record the commit, IFS hash and active immutable policy ID.
3. Check role readiness, the camera's negotiated NV12 mode, MoveNet initialization and Screen dimensions. Observe movement, multiple people and an empty scene on HDMI. Compare visual behavior with the diagnostic records.
4. Use the [managed acceptance procedure](../../deploy/qnx/rpi5/README.md#managed-pipeline-acceptance) to test separate crash and Alive Supervision scenarios, camera replacement and orderly shutdown. Use the [presentation measurement procedure](../../deploy/qnx/rpi5/README.md#measure-live-presentation) to record capture-to-Screen-post and displayed pose age as separate quantities.

For another peripheral, follow the same progression used here. Confirm a standalone vendor probe under the intended identities, wire the backend into its application role, and verify the assembled image under the reviewed immutable policy. Bring a new library up behind the existing application boundary, with a known fixture and the previous backend available for comparison. [Hardware diagnostic targets](../../deploy/qnx/rpi5/README.md#standalone-hardware-diagnostics) · [Policy collection and review](../security.md#policy-development-for-hardware-and-services)

## Watch remote diagnostics

The synthetic and MoveNet build commands above use `remote-diagnostic`, which includes frame-level records on the console and in the verbose DLTv1 stream. The `remote` profile sends the same detail over the network and keeps the console at operational verbosity. The Hailo walkthrough uses local diagnostics. To follow Hailo over Ethernet, change its logging flag to `--define=vision_logging=remote-diagnostic` when building. Connect the Pi and the workstation to the same wired development subnet. [Logging profiles](../deployment.md#logging-profiles-and-datarouter) · [Pi Ethernet setup](../../deploy/qnx/rpi5/README.md#first-boot-and-development-network)

DataRouter starts independently of the vision Run Target when `cgem0` gets IPv4 within the boot wait. If the wait expired, check `ifconfig cgem0` for IPv4 and `pidin ar` for a running DataRouter. If DataRouter is absent, start it once from the Pi's serial console.

```sh
/opt/score-vision/lifecycle/bin/start-datarouter </dev/null &
```

The channel sends from UDP source port `3491` to **`239.255.42.99:3490`**. The DLT ECU ID on the wire is `VISN`. [DataRouter startup and channel configuration](../deployment.md#logging-profiles-and-datarouter)

Filter on application IDs `CAM` (camera), `POSE` (estimator), `VIEW` (viewer) and `VSM` (State Manager). Start with `DIAG` for frame and recovery records, then use `POSE/INFR` for inference timings and `INIT` for application startup diagnostics. Launch Manager (`LCLM`), the operator command (`CTRL`) and DataRouter (`DR`) log to the console in this deployment. [Application IDs and contexts](../architecture.md#application-logging)

### Wireshark

1. Select the workstation's physical Ethernet interface. Apply the capture filter `udp and dst host 239.255.42.99 and dst port 3490`. Keep a multicast receiver joined on that interface if the network only forwards multicast to group members.
2. Select a packet. In **Analyze → Decode As**, assign **DLT** to UDP destination port `3490` if Wireshark shows UDP only. Expand **Diagnostic Log and Trace** to inspect ECU, application, context and arguments. A single datagram can carry multiple records.
3. Use `dlt.ecu_id == "VISN" && dlt.context_id == "DIAG"` to find diagnostic packets. Add `&& dlt.application_id == "VIEW"` to find packets containing viewer records. Save the original capture as `.pcapng` if you also want to inspect the other contexts later. [Wireshark Decode As guide](https://www.wireshark.org/docs/wsug_html_chunked/ChCustProtocolDissectionSection.html) · [DLT display fields](https://www.wireshark.org/docs/dfref/d/dlt.html)

For terminal capture with the same decoder, find the wired interface using `tshark -D` and substitute its name or number for `IFACE`.

```sh
tshark -i IFACE -f 'udp and dst host 239.255.42.99 and dst port 3490' -w vision-dlt.pcapng
tshark -r vision-dlt.pcapng -d udp.port==3490,dlt -Y 'dlt.ecu_id == "VISN"'
```

### ESR Labs Chipmunk

In Chipmunk 4.4.0, configure a live **UDP** source with the **DLT** parser. Set **Socket Address** to `0.0.0.0:3490`. Select **Add Multicast** and enter `239.255.42.99` in **Address** and the workstation's wired IPv4 address in **Interface Address**. Start the session and filter by application or context. The deployment sends verbose records, so the parser can read the arguments directly. [Chipmunk releases](https://github.com/esrlabs/chipmunk/releases/tag/4.4.0) · [UDP dialog fields](https://github.com/esrlabs/chipmunk/blob/4.4.0/crates/app/src/host/ui/session_setup/main_config/udp.rs)

The Pi capture decoded offline in Chipmunk CLI 0.3.0. A separate Windows socket confirmed live multicast delivery on the wired adapter. Live reception in the Chipmunk desktop viewer remains unverified. If its session is empty, check for packets in Wireshark and inspect the group membership on the wired adapter with `netsh interface ipv4 show joins`. [Capture and viewer results](../verification/logging.md#raspberry-pi-5-ethernet-capture-on-10-december-2026)

### COVESA DLT Viewer

The version 2.31.1 manual describes a live UDP alternative. Add an ECU with ID `VISN` and interface type **UDP**. In the UDP settings, choose the workstation's wired adapter in **Receiving interface**, set the port to `3490`, enable **Multicast on network interface** and enter `239.255.42.99`. The portable build decoded the Pi capture offline as a `.dlt` file. Live compatibility still needs verification, including display of multiple DLTv1 records from one datagram. [DLT Viewer manual](https://github.com/COVESA/dlt-viewer/blob/2.31.1/doc/dlt_viewer_user_manual.tex#L1096-L1176) · [UDP release notes](https://github.com/COVESA/dlt-viewer/blob/2.31.1/ReleaseNotes_Viewer.txt)

### Follow an estimator recovery

Start the capture in FullVision and look for advancing `CAM/DIAG FRAME` and `VIEW/DIAG OVERLAY` records. Identify the live estimator from the latest `READY pose_estimator` record and confirm its PID from serial. Keep capturing while you run `kill -KILL PID` once from serial. Look for advancing `VIEW/DIAG RAW`, a `VSM/DIAG RECOVERY_REQUEST FullVision` record, `POSE/DIAG READY` with a new PID, and resumed `VIEW/DIAG OVERLAY` with a new estimator epoch and the same camera epoch. Keep the Lifecycle console log alongside the capture for Launch Manager's native termination and Run Target records. [Estimator recovery procedure](../../deploy/qnx/rpi5/README.md#demonstration-status-hud) · [Recorded logging results](../verification/logging.md#raspberry-pi-5-ethernet-capture-on-10-december-2026)
