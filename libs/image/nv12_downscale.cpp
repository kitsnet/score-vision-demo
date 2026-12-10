// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "libs/image/nv12_downscale.h"

namespace vision
{
namespace
{
// Division avoids overflow for strides and offsets supplied by an external producer.
bool plane_fits(std::size_t span, std::size_t stride, unsigned width, unsigned rows)
{
    return stride >= width && span >= width && (rows - 1) <= (span - width) / stride;
}

uint8_t average(const uint8_t* top, const uint8_t* bottom, unsigned spacing)
{
    return (unsigned(top[0]) + top[spacing] + bottom[0] + bottom[spacing] + 2) / 4;
}
}  // namespace

bool downscale_nv12_half(const Nv12View& source, VideoFrame& output)
{
    if (!source.pixels || source.width == 0 || source.width > 2 * max_width || source.width % 4 != 0 ||
        source.height == 0 || source.height > 2 * max_height || source.height % 4 != 0 ||
        source.uv_offset > source.size_bytes ||
        !plane_fits(source.uv_offset, source.y_stride, source.width, source.height) ||
        !plane_fits(source.size_bytes - source.uv_offset, source.uv_stride, source.width, source.height / 2))
        return false;

    const auto width = source.width / 2;
    const auto height = source.height / 2;
    auto* out = output.pixels.data();
    for (unsigned y = 0; y < height; ++y)
    {
        const auto* top = source.pixels + 2 * y * source.y_stride;
        const auto* bottom = top + source.y_stride;
        for (unsigned x = 0; x < width; ++x)
            *out++ = average(top + 2 * x, bottom + 2 * x, 1);
    }
    for (unsigned y = 0; y < height / 2; ++y)
    {
        const auto* top = source.pixels + source.uv_offset + 2 * y * source.uv_stride;
        const auto* bottom = top + source.uv_stride;
        for (unsigned x = 0; x < width; x += 2)
        {
            *out++ = average(top + 2 * x, bottom + 2 * x, 2);
            *out++ = average(top + 2 * x + 1, bottom + 2 * x + 1, 2);
        }
    }
    output.width = output.y_stride = output.uv_stride = width;
    output.height = height;
    output.uv_offset = width * height;
    output.size_bytes = output.uv_offset * 3 / 2;
    return true;
}
}  // namespace vision
