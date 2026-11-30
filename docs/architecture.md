# How a frame reaches the viewer

```mermaid
flowchart LR
    C[camera_provider] -->|Vision/Camera · VideoFrame| E[pose_estimator]
    C -->|Vision/Camera · VideoFrame| V[pose_viewer]
    E -->|Vision/Pose · PoseFrame| V
```

The viewer subscribes to the camera itself so that losing the estimator only costs it the overlay. Each executable has its own entry point and runs its own loop.

| Process | What it does |
| --- | --- |
| [Camera](../apps/camera_provider/main.cpp) | Publishes synthetic or recorded NV12 video. Each new process picks an epoch and starts its sequence at one. Replay reads one frame at a time into owned memory and continues the sequence when the recording loops. |
| [Estimator](../apps/pose_estimator/main.cpp) | Copies the latest valid, recent frame. After polling returns, it runs the selected backend and publishes a pose for that frame. The default dummy backend sleeps for 65 ms to simulate slow inference. |
| [Viewer](../apps/pose_viewer/main.cpp) | Polls both services, picks the newest frame with a matching, fresh pose, and renders it. Without a match it shows the latest raw frame. It atomically replaces a PPM file so readers can open a complete image. |

## Component dependencies

Each executable owns its implementation in `apps/<role>/`. The Camera and Pose types in `interfaces/` have no dependencies on the rest of the project. Application code uses those contracts and the shared libraries below.

| Library | Responsibility |
| --- | --- |
| [`application`](../libs/application/) | Signal handling, command-line startup and logging. Frame timing and epoch generation have their own target so other libraries can use them independently of transport. |
| [`transport`](../libs/transport/) | Publisher and subscriber adapters. A shared header selects LoLa in Bazel and file snapshots in CMake. |
| [`image`](../libs/image/) | NV12-to-RGB conversion shared by MoveNet and the viewer. |
| [`synthetic_scene`](../libs/synthetic_scene/) | Generated NV12 frames and corresponding deterministic poses for the demo. |

Headers sit beside their implementations and use repository-root-relative include paths. The Bazel packages expose shared library headers and keep app-specific headers private to their application. [S-CORE module folder structure](https://eclipse-score.github.io/score/v0.7.3/design_decisions/process/DR-003-proc.html) · [S-CORE C++ header layout](https://eclipse-score.github.io/score/v0.7.5/design_decisions/architecture/DR-003-arch.html)

## Frame identity and ownership

A frame’s identity is the pair **(camera epoch, sequence)**. An estimator copies that pair and the capture timestamp into its result and adds its own epoch. Restarting the camera can reuse a sequence number. A new camera epoch tells the viewer to discard its old history. A new estimator epoch identifies which process produced a pose. [Event types](../interfaces/types.h)

Video events have fixed capacity for tightly packed NV12 up to 1280 × 720. Pose events hold up to 16 people, each with 17 normalized COCO keypoints. Subscribers copy samples into application-owned memory during delivery. The middleware can reclaim its slots as soon as the callback returns, before inference or rendering begins. [LoLa adapter](../libs/transport/score_transport.h)

The viewer retains up to 24 frames and 24 poses. A match requires the same frame identity, a capture less than one second old, and a pose completed less than 600 ms ago. A skipped frame can leave a pose without a match. After one second without fresh camera input, the viewer clears its history and removes the output file. [Matcher](../apps/pose_viewer/matcher.h) · [Renderer](../apps/pose_viewer/render.h)

## Estimator backends

The MoveNet backend loads a native TensorFlow Lite C library at startup. It converts the owned NV12 frame into RGB, resizes it to the configured long edge while preserving aspect ratio, and pads the right and bottom edges to dimensions divisible by 32. The estimator reads `VISION_MOVENET_LONG_EDGE` at startup and defaults to 256 pixels. It maps the model’s output back to the original frame and publishes zero to six people in the existing Pose event. [MoveNet backend](../apps/pose_estimator/movenet.cpp)

A replacement estimator uses the same Camera and Pose service contracts and estimator-role manifest. It echoes the source frame ID and capture timestamp, and creates a new estimator epoch when it starts. Relaunch one estimator at a time. The viewer’s existing subscriptions and matches apply to either backend.

## Discovery and restart

Bazel links the external S-CORE communication revision selected from the reference integration. The root module records that pin, and the checked-in lockfile records the registry inputs and module extension results. [Dependency pins](../MODULE.bazel) · [Lockfile](../MODULE.bazel.lock)

A publisher offers a typed skeleton. A subscriber polls for the service until it can create a typed proxy and subscribe to its event. Once subscribed, it keeps the proxy alive. LoLa handles the provider’s disappearance and return. The demo or test operator relaunches the stopped process. [Upstream partial-restart design](https://github.com/eclipse-score/communication/tree/2b964fd93436b59839c017822fefbc9138083298/score/mw/com/impl/bindings/lola/dependability/partial_restart)

The two services share one deployment template. The manifest generator assigns the same service IDs to all participants in a run and a distinct, stable `global.applicationID` to each role. LoLa uses the application ID to track a consumer’s state, including when multiple consumers share a Unix UID. [Deployment template](../config/mw_com_config.json) · [Generator](../generate_manifests.py) · [Upstream configuration tutorial](https://github.com/eclipse-score/communication/blob/2b964fd93436b59839c017822fefbc9138083298/score/mw/com/doc/tutorial/chapter_2/README.rst)

CMake explicitly selects the development transport. Each publisher atomically replaces one snapshot file, and a slow reader can skip intermediate frames. This build exercises the application logic with ordinary filesystem access. LoLa allocation, discovery and reconnection are exercised by the Bazel builds. [Development adapter](../libs/transport/dev_transport.h)
