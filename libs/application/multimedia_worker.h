// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "libs/application/frame_time.h"
#include "score/mw/log/logging.h"
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdlib>
#include <mutex>
#include <thread>

namespace vision
{
// Vendor setup and teardown calls may contact a service synchronously. Keep them
// off the application loop, but require worker progress for Alive supervision.
class MultimediaWorker
{
  public:
    template <class Step, class Close>
    MultimediaWorker(Step step, Close close)
        : thread_([this, step, close] {
              using namespace std::chrono_literals;
              while (!stopping_)
              {
                  step();
                  progress_ = now_ns();
                  std::unique_lock<std::mutex> lock(mutex_);
                  condition_.wait_for(lock, 8ms, [this] {
                      return wake_requested_ || stopping_;
                  });
                  wake_requested_ = false;
              }
              close();
              finished_ = true;
          })
    {
    }

    ~MultimediaWorker()
    {
        using namespace std::chrono_literals;
        stopping_ = true;
        wake();
        const auto deadline = std::chrono::steady_clock::now() + 2s;
        while (!finished_ && std::chrono::steady_clock::now() < deadline)
            std::this_thread::sleep_for(10ms);
        // The vendor call cannot be cancelled safely. Process exit reclaims its
        // resources and prevents callbacks from outliving their state.
        if (!finished_)
        {
            score::mw::log::LogError("DIAG") << "MULTIMEDIA_SHUTDOWN_TIMEOUT";
            std::_Exit(EXIT_FAILURE);
        }
        thread_.join();
    }

    void wake()
    {
        {
            const std::lock_guard<std::mutex> lock(mutex_);
            wake_requested_ = true;
        }
        condition_.notify_one();
    }

    bool healthy()
    {
        const auto progress = progress_.load();
        const bool current = fresh(progress, now_ns(), 3'000'000'000);
        if (!current && healthy_)
            score::mw::log::LogError("DIAG") << "MULTIMEDIA_WORKER_STALLED";
        healthy_ = current;
        return current;
    }

  private:
    std::atomic<uint64_t> progress_{now_ns()};
    std::atomic<bool> stopping_{false}, finished_{false};
    bool healthy_ = true;
    std::mutex mutex_;
    std::condition_variable condition_;
    bool wake_requested_ = false;
    std::thread thread_;
};

class MultimediaStats
{
  public:
    bool due()
    {
        const auto now = now_ns();
        if (now - last_report_ < 5'000'000'000)
            return false;
        const auto cpu = std::clock();
        elapsed_ms = (now - last_report_) / 1'000'000;
        cpu_ms = cpu >= cpu_time_ && cpu_time_ != std::clock_t(-1) ? 1000.0 * (cpu - cpu_time_) / CLOCKS_PER_SEC : 0;
        last_report_ = now;
        cpu_time_ = cpu;
        return true;
    }

    uint64_t elapsed_ms{};
    double cpu_ms{};

  private:
    uint64_t last_report_ = now_ns();
    std::clock_t cpu_time_ = std::clock();
};
}  // namespace vision
