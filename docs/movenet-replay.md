# Replay a recording with MoveNet MultiPose

First complete the [Linux build and manifest steps](tutorials/first-score-application.md#build-and-start-the-three-processes). Stop the three demo processes before restarting them with the commands below. Download Google’s MoveNet MultiPose Lightning FP16 v1 model and convert your recording to tightly packed, limited-range BT.601 NV12 at 30 fps. This example uses a 640 × 360 frame. The camera loops the recording until you stop it. [TensorFlow’s model reference](https://github.com/tensorflow/examples/blob/master/lite/examples/pose_estimation/raspberry_pi/setup.sh#L32-L36)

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

The Pi multimedia image sets `VISION_TFLITE_LIBRARY` to its Bazel-built `/usr/lib/libtensorflowlite_c.so` and supplies the same model. [Runtime and model pins](../third_party/tflite/README.md)
