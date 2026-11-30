// SPDX-License-Identifier: Apache-2.0
#pragma once
// CMake development transport. Each channel holds its latest sample as a file.
#include "interfaces/types.h"
#include <unistd.h>
#include <filesystem>
#include <fstream>
#include <memory>
#include <stdexcept>
namespace vision
{
constexpr const char* transport_argument = "<snapshot-directory>";
inline void init_transport(const char*) {}
template <class Service>
class Publisher
{
    using T = typename Service::Sample;
    std::filesystem::path path_, temp_;

  public:
    explicit Publisher(const char* dir)
        : path_(std::filesystem::path(dir) / Service::name),
          temp_(path_.string() + "." + std::to_string(getpid()) + ".tmp")
    {
    }
    ~Publisher()
    {
        std::error_code ec;
        std::filesystem::remove(temp_, ec);
    }
    template <class Fill>
    bool send(Fill fill)
    {
        auto sample = std::make_unique<T>();
        fill(*sample);
        std::ofstream out(temp_, std::ios::binary | std::ios::trunc);
        out.write(reinterpret_cast<const char*>(sample.get()), sizeof(T));
        out.close();
        if (!out)
            throw std::runtime_error("snapshot write");
        std::filesystem::rename(temp_, path_);
        return true;
    }
};
template <class Service>
class Subscriber
{
    using T = typename Service::Sample;
    std::filesystem::path path_;
    FrameId last_{};
    uint64_t generation_{};

  public:
    explicit Subscriber(const char* dir) : path_(std::filesystem::path(dir) / Service::name) {}
    template <class Receive>
    void poll(Receive receive)
    {
        std::ifstream in(path_, std::ios::binary);
        if (!in)
            return;
        auto sample = std::make_unique<T>();
        if (!in.read(reinterpret_cast<char*>(sample.get()), sizeof(T)))
            return;
        uint64_t gen = sample->id.epoch;
        if constexpr (std::is_same_v<T, PoseFrame>)
            gen = sample->estimator_epoch;
        if (last_ == sample->id && generation_ == gen)
            return;
        last_ = sample->id;
        generation_ = gen;
        receive(*sample);
    }
};
}  // namespace vision
