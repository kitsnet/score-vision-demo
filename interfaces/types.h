// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <array>
#include <cstdint>
#include <type_traits>
namespace vision
{
constexpr unsigned max_width = 1280;
constexpr unsigned max_height = 720;
constexpr unsigned capacity = max_width * max_height * 3 / 2;
struct FrameId
{
    uint64_t epoch{}, sequence{};
};
inline bool operator==(FrameId a, FrameId b)
{
    return a.epoch == b.epoch && a.sequence == b.sequence;
}
inline bool operator!=(FrameId a, FrameId b)
{
    return !(a == b);
}
struct VideoFrame
{
    FrameId id;
    uint64_t capture_ns{};
    uint32_t width{}, height{}, y_stride{}, uv_stride{}, uv_offset{}, size_bytes{};
    std::array<uint8_t, capacity> pixels;
};

inline bool valid(const VideoFrame& frame)
{
    if (frame.width == 0 || frame.width > max_width || frame.height == 0 || frame.height > max_height ||
        frame.width % 2 != 0 || frame.height % 2 != 0)
        return false;

    const auto luma_bytes = frame.width * frame.height;
    return frame.y_stride == frame.width && frame.uv_stride == frame.width && frame.uv_offset == luma_bytes &&
           frame.size_bytes == luma_bytes + luma_bytes / 2;
}

struct Keypoint
{
    float x{}, y{}, confidence{};
};
struct Person
{
    float confidence{};
    std::array<Keypoint, 17> points{};
};
struct PoseFrame
{
    FrameId id;
    uint64_t estimator_epoch{}, capture_ns{}, start_ns{}, end_ns{};
    uint32_t count{};
    std::array<Person, 16> people{};
};
static_assert(std::is_trivially_copyable_v<VideoFrame> && std::is_trivially_copyable_v<PoseFrame>);

struct Camera
{
    using Sample = VideoFrame;
    static constexpr const char* name = "Camera";
};

struct Pose
{
    using Sample = PoseFrame;
    static constexpr const char* name = "Pose";
};

// All times are CLOCK_MONOTONIC. Zero epochs indicate absent samples.
// The gateway must still expire cached samples if publication stops.
struct PipelineSnapshot
{
    uint64_t camera_epoch{}, camera_sequence{}, camera_capture_ns{};
    uint64_t estimator_epoch{}, pose_sequence{}, pose_capture_ns{}, inference_us{};
};
static_assert(std::is_trivially_copyable_v<PipelineSnapshot>);

struct PipelineStatus
{
    using Sample = PipelineSnapshot;
    static constexpr const char* name = "PipelineStatus";
};

enum class VisionTarget : uint8_t
{
    unknown,
    full,
    raw,
};

enum class RecoveryPhase : uint8_t
{
    idle,
    fallback,
    waiting,
    restoring,
    exhausted,
};

enum class RecoveryReason : uint8_t
{
    none,
    unknown,
    unexpected_exit,
    alive_failure,
};

struct VisionStatus
{
    uint64_t published_ns{};
    uint32_t recovery_requests{};
    uint32_t recovery_ms{};  // Fallback settled to FullVision settled. Zero until completion.
    VisionTarget target{};
    RecoveryPhase phase{};
    RecoveryReason last_reason{};
};
static_assert(std::is_trivially_copyable_v<VisionStatus>);

struct Status
{
    using Sample = VisionStatus;
    static constexpr const char* name = "Status";
};
}  // namespace vision
