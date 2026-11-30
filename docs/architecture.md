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
| [Camera](../src/camera_provider.cpp) | Allocates a video event, fills it with a 640 × 480 NV12 image, and publishes it. Each new process picks an epoch and starts its sequence at one. |
| [Estimator](../src/pose_estimator.cpp) | Copies the latest valid, recent frame. After polling returns, it produces a deterministic pose for that frame. A 65 ms delay simulates inference that takes longer than capture. |
| [Viewer](../src/pose_viewer.cpp) | Polls both services, picks the newest frame with a matching, fresh pose, and renders it. Without a match it shows the latest raw frame. It atomically replaces a PPM file so readers can open a complete image. |

## Frame identity and ownership

A frame’s identity is the pair **(camera epoch, sequence)**. An estimator copies that pair and the capture timestamp into its result and adds its own epoch. Restarting the camera can reuse a sequence number. A new camera epoch tells the viewer to discard its old history. A new estimator epoch identifies which process produced a pose. [Event types](../src/types.h)

Video events have fixed capacity for tightly packed NV12 up to 1280 × 720. Pose events hold up to 16 people, each with 17 normalized COCO keypoints. Subscribers copy samples into application-owned memory during delivery. The middleware can reclaim its slots as soon as the callback returns, before inference or rendering begins. [LoLa adapter](../src/score_transport.h)

The viewer retains up to 24 frames and 24 poses. A match requires the same frame identity, a capture less than one second old, and a pose completed less than 600 ms ago. A skipped frame can leave a pose without a match. After one second without fresh camera input, the viewer clears its history and removes the output file. [Matcher](../src/matcher.h) · [Renderer](../src/render.h)

## Discovery and restart

Bazel links the external S-CORE communication revision selected from the reference integration. The root module records that pin, and the checked-in lockfile records the registry inputs and module extension results. [Dependency pins](../MODULE.bazel) · [Lockfile](../MODULE.bazel.lock)

A publisher offers a typed skeleton. A subscriber polls for the service until it can create a typed proxy and subscribe to its event. Once subscribed, it keeps the proxy alive. LoLa handles the provider’s disappearance and return. The demo or test operator relaunches the stopped process. [Upstream partial-restart design](https://github.com/eclipse-score/communication/tree/2b964fd93436b59839c017822fefbc9138083298/score/mw/com/impl/bindings/lola/dependability/partial_restart)

The two services share one deployment template. The manifest generator assigns the same service IDs to all participants in a run and a distinct, stable `global.applicationID` to each role. LoLa uses the application ID to track a consumer’s state, including when multiple consumers share a Unix UID. [Deployment template](../config/mw_com_config.json) · [Generator](../generate_manifests.py) · [Upstream configuration tutorial](https://github.com/eclipse-score/communication/blob/2b964fd93436b59839c017822fefbc9138083298/score/mw/com/doc/tutorial/chapter_2/README.rst)

CMake explicitly selects the development transport. Each publisher atomically replaces one snapshot file, and a slow reader can skip intermediate frames. This build exercises the application logic with ordinary filesystem access. LoLa allocation, discovery and reconnection are exercised by the Bazel builds. [Development adapter](../src/dev_transport.h)
