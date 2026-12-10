// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/status_hud.h"
#include "apps/pose_viewer/hud_model.h"
#include "libs/transport/score_transport.h"
#include "score/mw/log/logging.h"
#include <algorithm>
#include <chrono>
#include <cstring>
#include <mutex>
#include <optional>
#include <thread>

namespace vision
{
namespace
{
using namespace std::chrono_literals;
using Color = std::array<uint8_t, 3>;
using Glyph = std::array<uint8_t, 7>;

constexpr std::string_view alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-./: ";
constexpr std::array<Glyph, alphabet.size()> glyphs{{
    {{0b01110, 0b10001, 0b10011, 0b10101, 0b11001, 0b10001, 0b01110}},  // 0
    {{0b00100, 0b01100, 0b00100, 0b00100, 0b00100, 0b00100, 0b01110}},  // 1
    {{0b01110, 0b10001, 0b00001, 0b00010, 0b00100, 0b01000, 0b11111}},  // 2
    {{0b11110, 0b00001, 0b00001, 0b01110, 0b00001, 0b00001, 0b11110}},  // 3
    {{0b00010, 0b00110, 0b01010, 0b10010, 0b11111, 0b00010, 0b00010}},  // 4
    {{0b11111, 0b10000, 0b10000, 0b11110, 0b00001, 0b00001, 0b11110}},  // 5
    {{0b00110, 0b01000, 0b10000, 0b11110, 0b10001, 0b10001, 0b01110}},  // 6
    {{0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b01000, 0b01000}},  // 7
    {{0b01110, 0b10001, 0b10001, 0b01110, 0b10001, 0b10001, 0b01110}},  // 8
    {{0b01110, 0b10001, 0b10001, 0b01111, 0b00001, 0b00010, 0b01100}},  // 9
    {{0b01110, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001}},  // A
    {{0b11110, 0b10001, 0b10001, 0b11110, 0b10001, 0b10001, 0b11110}},  // B
    {{0b01110, 0b10001, 0b10000, 0b10000, 0b10000, 0b10001, 0b01110}},  // C
    {{0b11100, 0b10010, 0b10001, 0b10001, 0b10001, 0b10010, 0b11100}},  // D
    {{0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b11111}},  // E
    {{0b11111, 0b10000, 0b10000, 0b11110, 0b10000, 0b10000, 0b10000}},  // F
    {{0b01110, 0b10001, 0b10000, 0b10111, 0b10001, 0b10001, 0b01111}},  // G
    {{0b10001, 0b10001, 0b10001, 0b11111, 0b10001, 0b10001, 0b10001}},  // H
    {{0b01110, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b01110}},  // I
    {{0b00111, 0b00010, 0b00010, 0b00010, 0b00010, 0b10010, 0b01100}},  // J
    {{0b10001, 0b10010, 0b10100, 0b11000, 0b10100, 0b10010, 0b10001}},  // K
    {{0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b10000, 0b11111}},  // L
    {{0b10001, 0b11011, 0b10101, 0b10101, 0b10001, 0b10001, 0b10001}},  // M
    {{0b10001, 0b11001, 0b10101, 0b10011, 0b10001, 0b10001, 0b10001}},  // N
    {{0b01110, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01110}},  // O
    {{0b11110, 0b10001, 0b10001, 0b11110, 0b10000, 0b10000, 0b10000}},  // P
    {{0b01110, 0b10001, 0b10001, 0b10001, 0b10101, 0b10010, 0b01101}},  // Q
    {{0b11110, 0b10001, 0b10001, 0b11110, 0b10100, 0b10010, 0b10001}},  // R
    {{0b01111, 0b10000, 0b10000, 0b01110, 0b00001, 0b00001, 0b11110}},  // S
    {{0b11111, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100, 0b00100}},  // T
    {{0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01110}},  // U
    {{0b10001, 0b10001, 0b10001, 0b10001, 0b10001, 0b01010, 0b00100}},  // V
    {{0b10001, 0b10001, 0b10001, 0b10101, 0b10101, 0b10101, 0b01010}},  // W
    {{0b10001, 0b10001, 0b01010, 0b00100, 0b01010, 0b10001, 0b10001}},  // X
    {{0b10001, 0b10001, 0b01010, 0b00100, 0b00100, 0b00100, 0b00100}},  // Y
    {{0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b10000, 0b11111}},  // Z
    {{0b00000, 0b00000, 0b00000, 0b11111, 0b00000, 0b00000, 0b00000}},  // -
    {{0b00000, 0b00000, 0b00000, 0b00000, 0b00000, 0b00110, 0b00110}},  // .
    {{0b00001, 0b00001, 0b00010, 0b00100, 0b01000, 0b10000, 0b10000}},  // /
    {{0b00000, 0b00110, 0b00110, 0b00000, 0b00110, 0b00110, 0b00000}},  // :
    {{0b00000, 0b00000, 0b00000, 0b00000, 0b00000, 0b00000, 0b00000}},  // space
}};

constexpr unsigned width = 8 + HudModel::Text::columns * 6;
constexpr unsigned height = 55;

template <unsigned Scale>
using Panel = std::array<uint8_t, width * height * 3 * Scale * Scale>;

template <unsigned Scale>
void rasterize(const HudModel::Text& text, Panel<Scale>& pixels)
{
    const auto pixel = [&](unsigned x, unsigned y, Color color) {
        auto* start = pixels.data() + (y * width * Scale + x) * 3;
        std::copy(color.begin(), color.end(), start);
    };
    constexpr Color background{17, 26, 37};
    for (unsigned y = 0; y < height * Scale; ++y)
        for (unsigned x = 0; x < width * Scale; ++x)
            pixel(x, y, background);
    for (unsigned row = 0; row < text.rows.size(); ++row)
    {
        const auto color =
            row == 2 ? (text.pose_current ? Color{149, 229, 188} : Color{255, 202, 125}) : Color{232, 240, 250};
        const auto line = std::string_view(text.rows[row].data());
        for (unsigned column = 0; column < line.size(); ++column)
        {
            const auto glyph = alphabet.find(line[column]);
            if (glyph == alphabet.npos)
                continue;
            for (unsigned y = 0; y < 7; ++y)
                for (unsigned x = 0; x < 5; ++x)
                    if (glyphs[glyph][y] & (16U >> x))
                        for (unsigned dy = 0; dy < Scale; ++dy)
                            for (unsigned dx = 0; dx < Scale; ++dx)
                                pixel((4 + column * 6 + x) * Scale + dx, (4 + row * 10 + y) * Scale + dy, color);
        }
    }
}

template <unsigned Scale>
void blit(const Panel<Scale>& panel, unsigned frame_width, unsigned frame_height, std::vector<uint8_t>& rgb)
{
    constexpr unsigned margin = 6 * Scale;
    constexpr unsigned row_bytes = width * Scale * 3;
    if (frame_width < width * Scale + 2 * margin || frame_height < height * Scale + 2 * margin)
        return;
    auto* dest = rgb.data() + ((frame_height - height * Scale - margin) * frame_width + margin) * 3;
    for (unsigned y = 0; y < height * Scale; ++y)
        std::memcpy(dest + y * frame_width * 3, panel.data() + y * row_bytes, row_bytes);
}
}  // namespace

struct StatusHud::Display
{
    std::mutex mutex;
    Panel<1> small{};
    Panel<2> large{};
    bool ready{};
    std::atomic<bool> stop{};
    std::thread worker;

    Display(StatusHud& hud, bool managed)
        : worker([this, &hud, managed] {
              HudModel model(managed);
              std::optional<Subscriber<Status>> service;
              if (managed)
                  service.emplace();
              Panel<1> next_small;
              Panel<2> next_large;
              HudModel::Text previous{};
              while (!stop)
              {
                  const auto started = std::chrono::steady_clock::now();
                  if (service)
                      service->poll([&](const VisionStatus& status) noexcept {
                          model.update_status(status);
                      });
                  const auto now = now_ns();
                  const auto latest = hud.latest_pose_.load(std::memory_order_relaxed);
                  model.measure(now,
                                hud.video_posts_.load(std::memory_order_relaxed),
                                hud.pose_results_.load(std::memory_order_relaxed));
                  const auto panel = model.text(now, latest & ~uint64_t{1}, latest & 1);
                  if (panel.rows[1] != previous.rows[1] || panel.rows[3] != previous.rows[3] ||
                      panel.rows[4] != previous.rows[4])
                  {
                      score::mw::log::LogInfo("DIAG")
                          << "HUD_STATUS" << std::string_view(panel.rows[0].data())
                          << std::string_view(panel.rows[1].data()) << std::string_view(panel.rows[2].data())
                          << std::string_view(panel.rows[3].data()) << std::string_view(panel.rows[4].data());
                  }
                  if (panel.rows != previous.rows)
                  {
                      rasterize<1>(panel, next_small);
                      rasterize<2>(panel, next_large);
                      const std::lock_guard<std::mutex> lock(mutex);
                      small = next_small;
                      large = next_large;
                      ready = true;
                  }
                  previous = panel;
                  std::this_thread::sleep_until(started + 250ms);
              }
          })
    {
    }

    ~Display()
    {
        stop = true;
        worker.join();
    }
};

StatusHud::StatusHud(bool managed) : display_(std::make_unique<Display>(*this, managed)) {}
StatusHud::~StatusHud() = default;

void StatusHud::observe_pose(const PoseFrame& pose, uint64_t now) noexcept
{
    if (!is_pose_result(pose, now))
        return;
    pose_results_.fetch_add(1, std::memory_order_relaxed);
    // Keep the result timestamp and its people/no-people flag in one atomic value.
    latest_pose_.store((pose.end_ns & ~uint64_t{1}) | (pose.count != 0), std::memory_order_relaxed);
}

void StatusHud::draw(unsigned frame_width, unsigned frame_height, std::vector<uint8_t>& rgb)
{
    const std::unique_lock<std::mutex> lock(display_->mutex, std::try_to_lock);
    if (!lock || !display_->ready)
        return;
    if (frame_width >= 960 && frame_height >= 2 * (height + 12))
        blit<2>(display_->large, frame_width, frame_height, rgb);
    else
        blit<1>(display_->small, frame_width, frame_height, rgb);
}
}  // namespace vision
