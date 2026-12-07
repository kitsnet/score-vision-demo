# Eclipse S-CORE vision demo

A camera publishes video. A pose estimator publishes 17 keypoints per person. A viewer draws the detected poses on the matching frame and writes an image you can open. Stop the estimator and the picture keeps moving. Start it again and the overlays come back.

The three programs build with Bazel and communicate through S-CORE’s typed `mw::com` events over LoLa shared memory. The default demo uses synthetic video and poses on Linux and in a QNX 8 x86_64 guest. Recorded NV12 and MoveNet MultiPose are available as opt-in modes. See the [verification status](docs/status.md) for platform results.

![Viewer output showing the synthetic target with its green 17-keypoint pose](docs/viewer-output.png)

## Boot the QNX 8 x86_64 deployment

Build the IFS with the licensed QNX SDK and boot it directly in QEMU. The guest activates an immutable QNX security policy, then starts Launch Manager and reaches **FullVision** with synthetic NV12, dummy inference and PPM rendering.

```sh
bazel build --lockfile_mode=error --distdir=/path/to/qnx-distdir --config=qnx-x86_64 //deploy/qnx:image
./deploy/qnx/run_qemu.sh bazel-bin/deploy/qnx/vision_deployment_x86_64.ifs
```

The launcher requires KVM and opens the serial console with networking disabled. Pass `--tcg` to opt into local software emulation. Hosted QNX validation requires KVM. See the [deployment guide](docs/deployment.md) for SDK setup, development-only SSH, Run Target control and retrieving the rendered image. The [authorization model](docs/security.md) documents Unix identities, LoLa access, and the QNX policy for limiting accidental interference in this development image.

## Build the Raspberry Pi 5 image

Use the licensed QNX SDP 8.0.5 and the pinned BCM2712 PCI package to assemble the Pi 5 IFS. See the [Raspberry Pi 5 guide](deploy/qnx/rpi5/README.md) for firmware files, serial and Ethernet setup, and the physical-board checklist. [Verification status](docs/status.md)

```sh
bazel build --lockfile_mode=error --distdir=/path/to/qnx-distdir \
  --config=qnx-aarch64 --define=vision_logging=remote-diagnostic //deploy/qnx/rpi5:image
```

For live IMX708 video and MoveNet MultiPose overlays on HDMI, build the [Pi 5 multimedia image](deploy/qnx/rpi5/README.md#managed-multimedia-image) with its separately staged QNX packages. The standard Pi image uses synthetic NV12, dummy inference and PPM output. The multimedia image also supports dummy inference for comparison.

On HDMI the viewer advances with the camera and draws the latest fresh skeleton, which can come from an earlier frame. Select `VISION_VIEWER_MODE=exact` when you need to verify matching camera and pose frame IDs. [Presentation modes and measurement](deploy/qnx/rpi5/README.md#measure-live-presentation)

## Run with Launch Manager on Linux

The lifecycle demo starts in **FullVision** with synthetic NV12 video and dummy poses. The bundle contains Launch Manager, the three vision applications, the State Manager, and the compiled Run Target configuration. The preparation step creates role manifests for this session. Use an x86_64 Linux host with Python 3, a C++17 compiler and Bazelisk.

```sh
bazel build --lockfile_mode=error --config=host --define=vision_logging=diagnostic //deploy/lifecycle:bundle
demo=$(mktemp -d)
tar -xf bazel-bin/deploy/lifecycle/vision_lifecycle.tar -C "$demo"
sudo python3 "$demo/prepare.py"
cd "$demo"
test -r etc/logging/launch_manager.json &&
  sudo env MW_LOG_CONFIG_FILE="$PWD/etc/logging/launch_manager.json" ./bin/launch_manager -c etc/launch_manager_config.bin
```

Launch Manager 0.11.0 applies process credentials when spawning children. The four managed applications run with distinct unprivileged UIDs and GIDs. Keep the working directory at the unpacked bundle root. Wait for an `OVERLAY`, then copy the viewer image with `sudo cat render/latest.ppm > /tmp/vision-latest.ppm`. In another terminal, take the estimator PID from the latest `READY pose_estimator PID` line and run `sudo kill -KILL PID`. Look for `RAW`, the fallback Run Target and the replacement estimator’s `READY` line. The camera and viewer keep their PIDs and overlays resume after about three seconds. Press Ctrl-C in the Launch Manager terminal for an orderly shutdown.

For a supervision demo, use `sudo kill -STOP PID` on a healthy estimator. Wait for Launch Manager's Alive expiry and kill records, advancing raw video and then a synchronized overlay from the replacement. [Supervision and recovery timing](docs/health-supervision.md)

To switch explicitly, run this from the bundle root. Use `FullVision` to restore inference.

```sh
control=$(python3 -c 'import json; i = json.load(open("identities.json"))["vision_control"]; print("{}:{}".format(i["uid"], i["gid"]))')
sudo setpriv --reuid="${control%:*}" --regid="${control#*:}" --clear-groups \
  env MW_LOG_CONFIG_FILE="$PWD/etc/logging/vision_control.json" \
  ./bin/vision_state_manager etc/vision_control.json RawVision
```

A deliberate switch to RawVision stays there until another request. The [architecture](docs/architecture.md#managed-lifecycle) describes readiness and the recovery limits.

## Run the three processes directly on Linux

Use an x86_64 Linux host with a C++17 compiler, Python 3 and Bazelisk. The repository selects Bazel 8.8.2 and pins the S-CORE modules. The first build downloads the dependencies. Run these commands from the repository root.

```sh
bazel build --lockfile_mode=error --config=host //apps/camera_provider //apps/pose_estimator //apps/pose_viewer \
  //deploy/lifecycle:standalone_logging_config
python3 generate_manifests.py build/demo
```

The second command creates a development directory with one manifest per process. Each has its own application ID and grants access to your user. Use the same three files throughout a run, including restarts.

Start each command in a separate terminal, from the repository root. You can start them in any order.

| Terminal | Command |
| --- | --- |
| Viewer | `MW_LOG_CONFIG_FILE=bazel-bin/deploy/lifecycle/standalone_logging/pose_viewer.json bazel-bin/apps/pose_viewer/pose_viewer build/demo/pose_viewer.json build/demo/latest.ppm` |
| Estimator | `MW_LOG_CONFIG_FILE=bazel-bin/deploy/lifecycle/standalone_logging/pose_estimator.json bazel-bin/apps/pose_estimator/pose_estimator build/demo/pose_estimator.json` |
| Camera | `MW_LOG_CONFIG_FILE=bazel-bin/deploy/lifecycle/standalone_logging/camera_provider.json bazel-bin/apps/camera_provider/camera_provider build/demo/camera_provider.json` |

Open `build/demo/latest.ppm` in an image viewer. Reload it to see a later frame. The viewer prints `OVERLAY` when it draws a pose and `RAW` when it shows the camera alone. Press Ctrl-C in the estimator terminal, watch for `RAW`, then rerun the estimator command. The camera and viewer keep their PIDs. When finished, stop the viewer, then the estimator, then the camera.

## Replay a recording with MoveNet MultiPose

Follow the Linux build and manifest steps above. Download Google’s MoveNet MultiPose Lightning FP16 v1 model and convert your recording to tightly packed, limited-range BT.601 NV12 at 30 fps. This example uses a 640 × 360 frame. The camera loops the recording until you stop it. [TensorFlow’s model reference](https://github.com/tensorflow/examples/blob/master/lite/examples/pose_estimation/raspberry_pi/setup.sh#L32-L36)

```sh
curl -fL 'https://www.kaggle.com/api/v1/models/google/movenet/tflite/multipose-lightning-tflite-float16/1/download/1.tflite' \
  -o build/demo/movenet-multipose.tflite ||
  curl -fL 'https://raw.githubusercontent.com/kleincode/Webcam-Pose-Estimation/fe226d846ff249ab3e6db96f6034278d4db405a2/assets/lite-model_movenet_multipose_lightning_tflite_float16_1.tflite' \
    -o build/demo/movenet-multipose.tflite
sha256sum build/demo/movenet-multipose.tflite
ffmpeg -i recording.mp4 -an \
  -vf 'fps=30,scale=640:360:force_original_aspect_ratio=decrease:force_divisible_by=2:out_color_matrix=bt601:out_range=tv,pad=640:360:(ow-iw)/2:(oh-ih)/2' \
  -pix_fmt nv12 -f rawvideo build/demo/recording.nv12
```

The model’s SHA-256 is `d4489f89e6bd6777a8b9a1a16189832131f84ff90d82fae729e670b84d7948dd`. Use a native TensorFlow Lite shared library that exports the `TfLite*` C API. For example, from a TensorFlow v2.16.1 source checkout, build with the commands below. [TensorFlow Lite C build guide](https://github.com/tensorflow/tensorflow/blob/v2.16.1/tensorflow/lite/g3doc/guide/build_cmake.md#build-tensorflow-lite-c-library)

```sh
cmake -S /path/to/tensorflow/tensorflow/lite/c -B build/tflite -DCMAKE_BUILD_TYPE=Release \
  -DTFLITE_ENABLE_XNNPACK=OFF -DTFLITE_ENABLE_RUY=OFF
cmake --build build/tflite --parallel
```

Start these in separate terminals.

| Terminal | Command |
| --- | --- |
| Viewer | `MW_LOG_CONFIG_FILE=bazel-bin/deploy/lifecycle/standalone_logging/pose_viewer.json bazel-bin/apps/pose_viewer/pose_viewer build/demo/pose_viewer.json build/demo/latest.ppm` |
| Estimator | `MW_LOG_CONFIG_FILE=bazel-bin/deploy/lifecycle/standalone_logging/pose_estimator.json VISION_TFLITE_LIBRARY="$PWD/build/tflite/libtensorflowlite_c.so" bazel-bin/apps/pose_estimator/pose_estimator build/demo/pose_estimator.json build/demo/movenet-multipose.tflite` |
| Camera | `MW_LOG_CONFIG_FILE=bazel-bin/deploy/lifecycle/standalone_logging/camera_provider.json bazel-bin/apps/camera_provider/camera_provider build/demo/camera_provider.json build/demo/recording.nv12 640 360` |

With diagnostic logging, the estimator records the number of people, inference stages and pose publication time for each processed frame. To swap back to dummy inference, stop the estimator and relaunch it with the same manifest and no model argument. Leave the camera and viewer running.

Set `VISION_MOVENET_LONG_EDGE=192` when launching the estimator to try a smaller model input. The default is 256 pixels. Choose a multiple of 32 from 32 to 256. Set `VISION_MOVENET_THREADS` to a value from 1 to 4, with a default of 2. The estimator preserves aspect ratio, and the viewer draws the result on the original camera frame. Smaller inputs can lose people and keypoints, especially near the image edges.

The Pi multimedia image sets `VISION_TFLITE_LIBRARY` to its Bazel-built `/usr/lib/libtensorflowlite_c.so` and supplies the same model. [Runtime and model pins](third_party/tflite/README.md)

## Check crash recovery

After the standalone Linux build, run the following in a shell that permits local IPC and shared memory. This test relaunches each role after SIGKILL and verifies LoLa reconnection. The [separate lifecycle test](docs/testing.md#lifecycle-and-lola) exercises automatic recovery managed by Launch Manager.

```sh
python3 tests/restart.py --bazel-bin bazel-bin --manifest config/mw_com_config.json
```

For optional [DataRouter multicast logging](docs/deployment.md#logging-profiles-and-datarouter), see the deployment guide. For matcher unit tests, Docker and QNX integration tests, and formatting commands, see the [test guide](docs/testing.md). The [architecture](docs/architecture.md) explains the code and sample lifetimes. The [verification status](docs/status.md) records which platforms have passed.

## PR and release verification

Ready PRs require the four Linux checks and `qnx/validation`. Full validation builds and runs the five QNX x86_64 integration targets under KVM, including two independent boots of the autonomous IFS shown above. Drafts and proven documentation-only changes use lightweight checks. The QEMU image is the project’s reference deployment for automated S-CORE regression testing. [PR validation and maintainer dispatch](CONTRIBUTING.md#pre-merge-ci)

The manual **QNX AArch64 Build** workflow cross-builds the deployment payload on demand and assembles the Raspberry Pi 5 IFS variants when the licensed PCI package is available. Raspberry Pi release and hackathon submission milestones require local runtime verification on the physical board. [AArch64 dispatch](CONTRIBUTING.md#optional-qnx-aarch64-build) · [Verification strategy](docs/testing.md#verification-strategy)

## Source layout

Each process has its own package under `apps/`. The Camera and Pose contracts live in `interfaces/`. Shared application support, transport adapters, NV12 conversion, and the synthetic scene live in `libs/`. The managed deployment and manifest preparation live in `deploy/lifecycle/`.

Licensed under [Apache 2.0](LICENSE).

See [contributor instructions](CONTRIBUTING.md) for the branch and pull request workflow and the maintainer-only QNX CI setup.
