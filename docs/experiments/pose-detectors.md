# Pose detector comparisons

[Verification status](../status.md)

These standalone probes predate the directory refactor. The [MoveNet replay](../verification/inference.md#movenet-multipose-replay) records end-to-end results with LoLa. Only MoveNet was integrated into the demonstration.

## Alternative pose detectors

The x86_64 CPU comparison used two inference threads, five warm-up calls and 40 timed calls on the same prepared two-person frame. Timing covers model calls and output retrieval. A separate count check sampled 16 frames from the recorded NV12 clip, including six with two visible people. All models used a 0.25 person score cutoff. YOLOv8s used host non-maximum suppression with a 0.45 IoU cutoff. The count check covers this clip only. Landmark accuracy needs labelled keypoints.

| Model | Input size | Linux CPU median / p95 | QNX KVM CPU median / p95 | Person counts matched on Linux |
| --- | --- | --- | --- | --- |
| MoveNet MultiPose Lightning FP16 v1 | 256 × 160 | 16.6 / 21.2 ms | 141.0 / 155.3 ms | 14/16 |
| RTMO-t | 416 × 416 | 74.4 / 96.8 ms | 75.5 / 97.3 ms | 15/16 |
| YOLO26n-pose | 640 × 640 | 89.1 / 121.9 ms | 98.3 / 129.6 ms | 16/16 |
| YOLOv8s-pose | 640 × 640 | 277.8 / 307.5 ms | 297.8 / 372.9 ms | 15/16 |

Linux used LiteRT 2.1.4 with XNNPACK for MoveNet and ONNX Runtime 1.23.2 for the alternatives. Both YOLO models returned two detections on all six two-person samples. On the fixed timing frame, RTMO-t returned four detections for two people on both platforms. All four models returned 17 keypoints per detection. [RTMO-t ONNX export](https://download.openmmlab.com/mmpose/v1/projects/rtmo/onnx_sdk/rtmo-t_8xb32-600e_body7-416x416-f48f75cb_20231219.zip) · [Ultralytics model assets](https://github.com/ultralytics/assets/releases/tag/v8.4.0)

The QNX numbers use the guest monotonic clock. The standalone ONNX C API probe ran all three alternatives with two threads and 40 measured calls after five warm-ups. It staged ONNX Runtime 1.24.4 from the QNX 8.0.5 package repository in the existing SDP 8.0.4 guest. The release printed duplicate ONNX schema registration warnings at startup and completed inference. The alternative models still need end-to-end testing as LoLa estimator processes. [QNX ONNX Runtime package listing](https://repo.oss.qnx.com/8.0.5/extra/x86_64/)

Hailo publishes a 640 × 640 YOLOv8s-pose HEF for Hailo-8L and reports 107 FPS at batch size one on its PCIe test host. The Pi application still has to resize and convert NV12, transfer the tensors, decode poses, and publish them. QNX publicly announced Hailo-8 support on SDP 8.0 and tested it on a Pi 5. The linked v2.19.0 HEF uses a newer format than the QNX HailoRT 4.14 port accepts. Two [earlier 8L models](hailo-qnx.md#choosing-an-8l-model) passed static checks. The v2.11.0 HEF also ran on the Pi 5 with a zero-filled input [before and after driver restart](hailo-qnx.md#observations). [Hailo-8L model table](https://github.com/hailo-ai/hailo_model_zoo/blob/v2.19.0/docs/public_models/HAILO8L/HAILO8L_pose_estimation.rst) · [QNX and Hailo announcement](https://qnx.software/en/press-release/2026/qnx-and-hailo-join-forces-to-advance-reliable-physical-ai-at-the-edge)

### YOLOv7 W6 and the Hailo Model Zoo graph

The official YOLOv7 W6 Pose checkpoint was exported to FP32 ONNX at three input sizes. The 960-pixel run uses the upstream notebook’s 64-pixel stride-aware letterbox on our 640 × 360 footage. Hailo’s published FP32 ONNX graph was also run at its fixed 640 × 640 input size. These probes used the same frame sample, two inference threads, five warm-up calls and 40 measured calls. YOLOv7 and YOLOv8s used a 0.25 score cutoff and 0.45 IoU suppression for the count check. [YOLOv7 weights and notebook](https://github.com/WongKinYiu/yolov7#pose-estimation) · [Hailo Model Zoo graph config](https://github.com/hailo-ai/hailo_model_zoo/blob/v2.19.0/hailo_model_zoo/cfg/networks/yolov8s_pose.yaml)

| Model | Input size | Linux CPU median / p95 | QNX KVM CPU median / p95 | Person counts matched on Linux |
| --- | --- | --- | --- | --- |
| Hailo Model Zoo YOLOv8s-pose, FP32 ONNX | 640 × 640 | 287.7 / 325.8 ms | 368.8 / 413.6 ms | 15/16 |
| YOLOv7 W6 Pose | 960 × 576 | 1,628.6 / 1,851.3 ms | 1,737.8 / 2,331.7 ms | 15/16 |
| YOLOv7 W6 Pose | 640 × 384 | 605.8 / 744.7 ms | 763.9 / 876.2 ms | 16/16 |
| YOLOv7 W6 Pose | 384 × 256 | 245.2 / 307.4 ms | 253.8 / 326.0 ms | 15/16 |

The 384-pixel YOLOv7 export missed the second person on the most occluded sample. The QNX timing probe used 3 GiB of guest RAM to stage the large FP32 exports. The Hailo graph’s nine raw output tensors were decoded on CPU, reproducing the full graph’s bounding boxes, scores, and 17 keypoints on the timing frame. A [live Pi experiment](hailo-qnx.md#live-diagnostic-observations) decoded quantized Hailo-8L outputs. Comparison against the same recorded frames remains open.
