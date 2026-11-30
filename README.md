# Eclipse S-CORE vision demo

A camera publishes an image of a moving target. A pose estimator publishes 17 keypoints for each frame it processes. A viewer draws those points as a stick figure on the matching frame and writes an image you can open. Stop the estimator and the picture keeps moving. Start it again and the figure comes back.

The three programs communicate through S-CORE’s typed `mw::com` events over LoLa shared memory. The demo runs on Linux and in a QNX 8 x86_64 guest. The camera and poses are synthetic. Raspberry Pi 5 capture, model inference and display output are future work.

![Viewer output showing the synthetic target with its green 17-keypoint pose](docs/viewer-output.png)

## Run it on Linux

Use an x86_64 Linux host with a C++17 compiler, Python 3 and Bazelisk. The repository selects Bazel 8.8.2 and pins the S-CORE modules. The first build downloads the dependencies. Run these commands from the repository root.

```sh
bazel build --lockfile_mode=error --config=host //:camera_provider //:pose_estimator //:pose_viewer
python3 generate_manifests.py build/demo
```

The second command creates a new directory with one manifest per process. Each has its own application ID and grants access to your user. Use the same three files throughout a run, including restarts.

Start each command in a separate terminal, from the repository root. You can start them in any order.

| Terminal | Command |
| --- | --- |
| Viewer | `bazel-bin/pose_viewer build/demo/pose_viewer.json build/demo/latest.ppm` |
| Estimator | `bazel-bin/pose_estimator build/demo/pose_estimator.json` |
| Camera | `bazel-bin/camera_provider build/demo/camera_provider.json` |

Open `build/demo/latest.ppm` in an image viewer. Reload it to see a later frame. The viewer prints `OVERLAY` when it draws a pose and `RAW` when it shows the camera alone. Press Ctrl-C in the estimator terminal, watch for `RAW`, then rerun the estimator command. The camera and viewer keep their PIDs. When finished, stop the viewer, then the estimator, then the camera.

## Check crash recovery

After the Linux build, run the following in a shell that permits local IPC and shared memory. The test starts its own processes and prepares a fresh set of manifests. It kills each role in turn and checks that the viewer recovers a matching frame and pose.

```sh
python3 tests/restart.py --bin-dir bazel-bin --manifest config/mw_com_config.json
```

For the Docker and QNX integration tests, the lightweight CMake development build, and formatting commands, see the [test guide](docs/testing.md). The [architecture](docs/architecture.md) explains the code and sample lifetimes. The [verification status](docs/status.md) records which platforms have passed.

Licensed under [Apache 2.0](LICENSE).
