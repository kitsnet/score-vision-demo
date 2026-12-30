# Run score-vision-demo on Linux

Start on Linux with synthetic video and dummy poses. The camera publishes frames, the estimator subscribes to frames and publishes poses, and the viewer subscribes to both. Start them as independent processes and see what happens when one service goes away. This walkthrough needs no camera, model or QNX SDK.

## Build and start the three processes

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

![Synthetic Linux viewer output with its 17-keypoint overlay](../viewer-output.png)

## Read vision diagnostics over a local socket

For this optional Linux x86_64 run, use a fresh directory. The extra LoLa subscriber needs space in both providers' manifests. Stop any previous demo and run the following commands as your ordinary user.

```sh
bazel build --lockfile_mode=error --config=sovd-linux //apps/vision_diagnostics //apps/sovd_gateway \
  //apps/camera_provider //apps/pose_estimator //apps/pose_viewer //deploy/lifecycle:standalone_logging_config
python3 generate_manifests.py --diagnostics build/observed
MW_LOG_CONFIG_FILE=bazel-bin/deploy/lifecycle/standalone_logging/vision_diagnostics.json \
  bazel-bin/apps/vision_diagnostics/vision_diagnostics build/observed/vision_diagnostics.json
```

Leave the diagnostics publisher running. In a second terminal start the gateway. It subscribes to `Vision/PipelineStatus` and serves the read-only OpenSOVD resource.

```sh
MW_LOG_CONFIG_FILE=bazel-bin/deploy/lifecycle/standalone_logging/sovd_gateway.json \
  bazel-bin/apps/sovd_gateway/sovd_gateway build/observed/sovd_gateway.json build/observed/sovd
```

In another terminal, read the OpenSOVD app and its current data. The socket directory is private to your user. The URL supplies the HTTP host and path. Both requests go through the Unix socket.

```sh
curl --fail --unix-socket build/observed/sovd/vision.sock http://localhost/sovd/v1/apps
curl --fail --unix-socket build/observed/sovd/vision.sock \
  'http://localhost/sovd/v1/apps/vision/data/pipeline.status?include-schema=true'
```

Before the providers start, both `data.camera` and `data.pose` are null. Start the three processes from the table above, replacing every `build/demo` with `build/observed`. Repeat the second request without `?include-schema=true` to see just the reading. Stop the estimator for a few seconds. The pose expires while the camera sequence advances. On restart, look for a new `estimator_epoch`.

Stop the diagnostics publisher to see both readings expire within about a second while video continues. Restart it with the same manifest. The gateway keeps its subscription and resumes reporting fresh data. Ctrl-C in the gateway terminal removes its socket directory. If a crash leaves the directory behind, supply a new directory name on the next launch. [Data semantics](../architecture.md#local-vision-diagnostics) · [Automated recovery test](../testing.md#sovd-build-verification)

### Watch through host loopback

To run the [host client](virtual-qnx.md#watch-vision-from-the-host) alongside the Linux demo, stop the Unix socket gateway first. Keep the same publisher, providers and manifests. Launch the gateway in TCP mode and run the client in another terminal.

```sh
MW_LOG_CONFIG_FILE=bazel-bin/deploy/lifecycle/standalone_logging/sovd_gateway.json \
  bazel-bin/apps/sovd_gateway/sovd_gateway build/observed/sovd_gateway.json --http 127.0.0.1:8080
```

```sh
python3 -m apps.sovd_client.main --watch
```

For the Bazel entry point, use `bazel run --config=host //apps/sovd_client -- --watch`. The Linux gateway accepts only loopback addresses. This mode allows other local users to read the metadata. Use the private socket for per-user access.

## Check crash recovery

After the standalone Linux build, run the following in a shell that permits local IPC and shared memory. This test relaunches each role after SIGKILL and verifies LoLa reconnection. The [separate lifecycle test](../testing.md#lifecycle-and-lola) exercises automatic recovery managed by Launch Manager.

```sh
python3 tests/restart.py --bazel-bin bazel-bin --manifest config/mw_com_config.json
```

For optional [DataRouter multicast logging](../deployment.md#logging-profiles-and-datarouter), see the deployment guide. For matcher unit tests, Docker and QNX integration tests, and formatting commands, see the [test guide](../testing.md). The [architecture](../architecture.md) explains the code and sample lifetimes. The [verification status](../status.md) records which platforms have passed.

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

Launch Manager applies process credentials when spawning children. The four managed applications run with distinct unprivileged UIDs and GIDs. Keep the working directory at the unpacked bundle root. Wait for an `OVERLAY`, then copy the viewer image with `sudo cat render/latest.ppm > /tmp/vision-latest.ppm`. In another terminal, take the estimator PID from the latest `READY pose_estimator PID` line and run `sudo kill -KILL PID`. Look for `RAW`, the fallback Run Target and the replacement estimator’s `READY` line. The camera and viewer keep their PIDs and overlays resume after about three seconds. Press Ctrl-C in the Launch Manager terminal for an orderly shutdown.

For a supervision demo, use `sudo kill -STOP PID` on a healthy estimator. Wait for Launch Manager's Alive expiry and kill records, advancing raw video and then a synchronized overlay from the replacement. [Supervision and recovery timing](../health-supervision.md)

To switch explicitly, run this from the bundle root. Use `FullVision` to restore inference.

```sh
control=$(python3 -c 'import json; i = json.load(open("identities.json"))["vision_control"]; print("{}:{}".format(i["uid"], i["gid"]))')
sudo setpriv --reuid="${control%:*}" --regid="${control#*:}" --clear-groups \
  env MW_LOG_CONFIG_FILE="$PWD/etc/logging/vision_control.json" \
  ./bin/vision_state_manager etc/vision_control.json RawVision
```

A deliberate switch to RawVision stays there until another request. The [architecture](../architecture.md#managed-lifecycle) describes readiness and the recovery limits.

Next, [boot the managed deployment on QNX](virtual-qnx.md) or [replay a recording with MoveNet](../movenet-replay.md). The [event contracts](../../interfaces/), [typed LoLa adapters](../../libs/transport/) and [component layout](../architecture.md#component-dependencies) are the starting points for adding another producer or consumer.
