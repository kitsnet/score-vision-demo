// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_estimator/movenet.h"
#include "libs/application/frame_time.h"
#include "libs/image/nv12.h"
#include <dlfcn.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>
#include <string>

namespace vision
{
namespace
{
// The stable TensorFlow Lite C ABI lets the dummy estimator run without TensorFlow Lite installed.
struct TfLiteModel;
struct TfLiteInterpreterOptions;
struct TfLiteInterpreter;
struct TfLiteTensor;
enum TfLiteStatus : int
{
    kTfLiteOk = 0,
    kTfLiteError = 1,
};
enum TfLiteType : int
{
    kTfLiteFloat32 = 1,
    kTfLiteInt32 = 2,
    kTfLiteUInt8 = 3,
};

class TensorFlowLite
{
    using Library = std::unique_ptr<void, int (*)(void*)>;

    static Library open(const char* path)
    {
        Library library(dlopen(path, RTLD_NOW | RTLD_LOCAL), dlclose);
        if (!library)
            throw std::runtime_error(std::string("cannot load TensorFlow Lite: ") + dlerror());
        return library;
    }

    template <class Function>
    Function symbol(const char* name)
    {
        dlerror();
        const auto address = dlsym(library_.get(), name);
        if (const auto* error = dlerror())
            throw std::runtime_error(std::string("TensorFlow Lite C API: ") + error);
        return reinterpret_cast<Function>(address);
    }

    Library library_;

  public:
    explicit TensorFlowLite(const char* path) : library_(open(path)) {}

#define TFLITE_FUNCTION(result, name, ...) result (*const name)(__VA_ARGS__) = symbol<decltype(name)>(#name)
    TFLITE_FUNCTION(TfLiteModel*, TfLiteModelCreateFromFile, const char*);
    TFLITE_FUNCTION(void, TfLiteModelDelete, TfLiteModel*);
    TFLITE_FUNCTION(TfLiteInterpreterOptions*, TfLiteInterpreterOptionsCreate, void);
    TFLITE_FUNCTION(void, TfLiteInterpreterOptionsDelete, TfLiteInterpreterOptions*);
    TFLITE_FUNCTION(void, TfLiteInterpreterOptionsSetNumThreads, TfLiteInterpreterOptions*, int32_t);
    TFLITE_FUNCTION(TfLiteInterpreter*, TfLiteInterpreterCreate, const TfLiteModel*, const TfLiteInterpreterOptions*);
    TFLITE_FUNCTION(void, TfLiteInterpreterDelete, TfLiteInterpreter*);
    TFLITE_FUNCTION(int32_t, TfLiteInterpreterGetInputTensorCount, const TfLiteInterpreter*);
    TFLITE_FUNCTION(int32_t, TfLiteInterpreterGetOutputTensorCount, const TfLiteInterpreter*);
    TFLITE_FUNCTION(TfLiteTensor*, TfLiteInterpreterGetInputTensor, const TfLiteInterpreter*, int32_t);
    TFLITE_FUNCTION(const TfLiteTensor*, TfLiteInterpreterGetOutputTensor, const TfLiteInterpreter*, int32_t);
    TFLITE_FUNCTION(TfLiteStatus, TfLiteInterpreterResizeInputTensor, TfLiteInterpreter*, int32_t, const int*, int32_t);
    TFLITE_FUNCTION(TfLiteStatus, TfLiteInterpreterAllocateTensors, TfLiteInterpreter*);
    TFLITE_FUNCTION(TfLiteStatus, TfLiteInterpreterInvoke, TfLiteInterpreter*);
    TFLITE_FUNCTION(TfLiteType, TfLiteTensorType, const TfLiteTensor*);
    TFLITE_FUNCTION(int32_t, TfLiteTensorNumDims, const TfLiteTensor*);
    TFLITE_FUNCTION(int32_t, TfLiteTensorDim, const TfLiteTensor*, int32_t);
    TFLITE_FUNCTION(void*, TfLiteTensorData, const TfLiteTensor*);
#undef TFLITE_FUNCTION
};

constexpr int image_alignment = 32;
constexpr int max_detections = 6;
constexpr int detection_size = 56;
constexpr int person_score_index = 55;
constexpr float min_person_score = .25f;

int padded_extent(int size)
{
    return (size + image_alignment - 1) / image_alignment * image_alignment;
}

template <class Pixel>
void write_rgb(const VideoFrame& frame, int width, int height, int stride, int rows, Pixel* output)
{
    const float x_scale = float(frame.width) / width;
    const float y_scale = float(frame.height) / height;
    std::fill_n(output, stride * rows * 3, Pixel{});
    for (int y = 0; y < height; ++y)
    {
        const auto source_y = std::clamp((y + .5f) * y_scale - .5f, 0.f, float(frame.height - 1));
        const auto y0 = unsigned(source_y);
        const auto y1 = std::min(y0 + 1, frame.height - 1);
        const auto dy = source_y - y0;
        for (int x = 0; x < width; ++x)
        {
            const auto source_x = std::clamp((x + .5f) * x_scale - .5f, 0.f, float(frame.width - 1));
            const auto x0 = unsigned(source_x);
            const auto x1 = std::min(x0 + 1, frame.width - 1);
            const auto dx = source_x - x0;
            const auto top_left = nv12_rgb(frame, x0, y0);
            const auto top_right = nv12_rgb(frame, x1, y0);
            const auto bottom_left = nv12_rgb(frame, x0, y1);
            const auto bottom_right = nv12_rgb(frame, x1, y1);
            auto* pixel = output + (y * stride + x) * 3;
            for (unsigned c = 0; c < top_left.size(); ++c)
            {
                const auto top = top_left[c] + dx * (top_right[c] - top_left[c]);
                const auto bottom = bottom_left[c] + dx * (bottom_right[c] - bottom_left[c]);
                pixel[c] = Pixel(top + dy * (bottom - top) + .5f);
            }
        }
    }
}

bool normalized(float value)
{
    return value >= 0.f && value <= 1.f;
}
}  // namespace

struct MoveNet::Interpreter
{
    TensorFlowLite api;
    std::unique_ptr<TfLiteModel, decltype(api.TfLiteModelDelete)> model;
    std::unique_ptr<TfLiteInterpreter, decltype(api.TfLiteInterpreterDelete)> handle;
    const unsigned long_edge;
    std::array<int, 4> shape{};
    TfLiteType input_type{};

    Interpreter(const char* library, const char* path, unsigned input_long_edge, unsigned threads)
        : api(library),
          model(api.TfLiteModelCreateFromFile(path), api.TfLiteModelDelete),
          handle(nullptr, api.TfLiteInterpreterDelete),
          long_edge(input_long_edge)
    {
        if (!model)
            throw std::runtime_error(std::string("cannot open TensorFlow Lite model: ") + path);
        const std::unique_ptr<TfLiteInterpreterOptions, decltype(api.TfLiteInterpreterOptionsDelete)> options(
            api.TfLiteInterpreterOptionsCreate(), api.TfLiteInterpreterOptionsDelete);
        if (!options)
            throw std::runtime_error("cannot configure TensorFlow Lite interpreter");
        api.TfLiteInterpreterOptionsSetNumThreads(options.get(), static_cast<int32_t>(threads));
        handle.reset(api.TfLiteInterpreterCreate(model.get(), options.get()));
        if (!handle || api.TfLiteInterpreterGetInputTensorCount(handle.get()) != 1 ||
            api.TfLiteInterpreterGetOutputTensorCount(handle.get()) != 1)
            throw std::runtime_error("cannot create a TensorFlow Lite interpreter for MoveNet MultiPose");
        const auto* input = api.TfLiteInterpreterGetInputTensor(handle.get(), 0);
        input_type = api.TfLiteTensorType(input);
        if (api.TfLiteTensorNumDims(input) != 4 || api.TfLiteTensorDim(input, 3) != 3 ||
            (input_type != kTfLiteInt32 && input_type != kTfLiteUInt8))
            throw std::runtime_error("expected a MoveNet MultiPose integer RGB input tensor");
    }

    InferenceTiming estimate(const VideoFrame& frame, PoseFrame& pose)
    {
        const auto longest = std::max(frame.width, frame.height);
        const int width = std::max(1u, frame.width * long_edge / longest);
        const int height = std::max(1u, frame.height * long_edge / longest);
        const std::array<int, 4> resized{1, padded_extent(height), padded_extent(width), 3};
        if (shape != resized)
        {
            if (api.TfLiteInterpreterResizeInputTensor(handle.get(), 0, resized.data(), resized.size()) != kTfLiteOk ||
                api.TfLiteInterpreterAllocateTensors(handle.get()) != kTfLiteOk)
                throw std::runtime_error("cannot allocate MoveNet tensors for this frame size");
            shape = resized;
        }
        auto* rgb = api.TfLiteTensorData(api.TfLiteInterpreterGetInputTensor(handle.get(), 0));
        if (!rgb)
            throw std::runtime_error("MoveNet RGB tensor has no buffer");
        if (input_type == kTfLiteInt32)
            write_rgb(frame, width, height, shape[2], shape[1], static_cast<int32_t*>(rgb));
        else
            write_rgb(frame, width, height, shape[2], shape[1], static_cast<uint8_t*>(rgb));

        const auto preprocessed = now_ns();
        if (api.TfLiteInterpreterInvoke(handle.get()) != kTfLiteOk)
            throw std::runtime_error("MoveNet inference failed");
        const auto inferred = now_ns();
        const auto* output = api.TfLiteInterpreterGetOutputTensor(handle.get(), 0);
        if (api.TfLiteTensorType(output) != kTfLiteFloat32 || api.TfLiteTensorNumDims(output) != 3 ||
            api.TfLiteTensorDim(output, 0) != 1 || api.TfLiteTensorDim(output, 1) != max_detections ||
            api.TfLiteTensorDim(output, 2) != detection_size)
            throw std::runtime_error("expected a MoveNet MultiPose float output tensor with shape [1, 6, 56]");
        const auto* detections = static_cast<const float*>(api.TfLiteTensorData(output));
        if (!detections)
            throw std::runtime_error("MoveNet output tensor has no buffer");

        // MoveNet uses the padded tensor as its coordinate space. Undo the right and bottom padding.
        const auto x_scale = float(shape[2]) / width;
        const auto y_scale = float(shape[1]) / height;
        pose.count = 0;
        for (int index = 0; index < max_detections; ++index)
        {
            const auto* detection = detections + index * detection_size;
            const auto score = detection[person_score_index];
            if (!normalized(score) || score < min_person_score)
                continue;
            auto& person = pose.people[pose.count++];
            person.confidence = score;
            for (unsigned joint = 0; joint < person.points.size(); ++joint)
            {
                const auto y = detection[3 * joint] * y_scale;
                const auto x = detection[3 * joint + 1] * x_scale;
                const auto confidence = detection[3 * joint + 2];
                person.points[joint] =
                    normalized(x) && normalized(y) && normalized(confidence) ? Keypoint{x, y, confidence} : Keypoint{};
            }
        }
        return {preprocessed, inferred, now_ns()};
    }
};

MoveNet::MoveNet(const char* library, const char* model, unsigned long_edge, unsigned threads)
{
    if (long_edge == 0 || long_edge > default_long_edge || long_edge % image_alignment != 0)
        throw std::invalid_argument("VISION_MOVENET_LONG_EDGE must be a multiple of 32 between 32 and 256");
    if (threads < 1 || threads > 4)
        throw std::invalid_argument("VISION_MOVENET_THREADS must be between 1 and 4");
    interpreter_ = std::make_unique<Interpreter>(library, model, long_edge, threads);
}
MoveNet::~MoveNet() = default;

InferenceTiming MoveNet::estimate(const VideoFrame& frame, PoseFrame& pose)
{
    return interpreter_->estimate(frame, pose);
}
}  // namespace vision
