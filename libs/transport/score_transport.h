// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include "score/mw/com/runtime.h"
#include "score/mw/com/types.h"
#include "score/mw/log/logging.h"
#include "score/result/result.h"
#include <unistd.h>
#include <array>
#include <exception>
#include <memory>
#include <string>
#include <string_view>
#include <utility>

namespace vision
{
namespace com = score::mw::com;
constexpr const char* transport_argument = "<role-manifest.json>";

template <class Service>
struct Binding
{
    template <class Trait>
    class Interface : public Trait::Base
    {
      public:
        using Trait::Base::Base;
        typename Trait::template Event<typename Service::Sample> sample{*this, "sample"};
    };

    using Skeleton = com::AsSkeleton<Interface>;
    using Proxy = com::AsProxy<Interface>;
};

inline auto specifier(const char* name)
{
    auto result = com::InstanceSpecifier::Create(std::string("Vision/") + name);
    if (!result.has_value())
    {
        // These names are compiled into the event contracts.
        score::mw::log::LogFatal("INIT") << "Invalid built-in instance specifier" << std::string_view(name);
        std::terminate();
    }
    return std::move(result).value();
}
inline void init_transport(const char* manifest)
{
    const std::string manifest_path{manifest};
    std::array<score::safecpp::zstring_view, 3> args{"score_vision_demo", "--service_instance_manifest", manifest_path};
    const score::cpp::span<score::safecpp::zstring_view> arguments{args.data(), args.size()};
    com::runtime::InitializeRuntime(arguments);
}
template <class Service>
class Publisher
{
    using Skeleton = typename Binding<Service>::Skeleton;
    std::unique_ptr<Skeleton> skeleton_;

    explicit Publisher(std::unique_ptr<Skeleton> skeleton) : skeleton_(std::move(skeleton)) {}

  public:
    static score::Result<Publisher> offer()
    {
        auto result = Skeleton::Create(specifier(Service::name));
        if (!result.has_value())
        {
            // Error borrows this text until the caller logs it.
            static const auto message = std::string("could not create skeleton for Vision/") + Service::name;
            return score::Unexpected{result.error().WithUserMessage(message)};
        }
        auto skeleton = std::make_unique<Skeleton>(std::move(result).value());
        auto offered = skeleton->OfferService();
        if (!offered.has_value())
        {
            static const auto message = std::string("could not offer Vision/") + Service::name;
            return score::Unexpected{offered.error().WithUserMessage(message)};
        }
        return Publisher(std::move(skeleton));
    }
    Publisher(Publisher&&) noexcept = default;
    ~Publisher()
    {
        if (skeleton_)
            skeleton_->StopOfferService();
    }
    template <class Fill>
    bool send(Fill fill)
    {
        auto result = skeleton_->sample.Allocate();
        if (!result.has_value())
            return false;
        auto s = std::move(result).value();
        fill(*s);
        return skeleton_->sample.Send(std::move(s)).has_value();
    }
};
template <class Service>
class Subscriber
{
    using Proxy = typename Binding<Service>::Proxy;
    com::InstanceSpecifier spec_;
    std::unique_ptr<Proxy> proxy_;

  public:
    Subscriber() : spec_(specifier(Service::name)) {}
    ~Subscriber()
    {
        if (proxy_)
            proxy_->sample.Unsubscribe();
    }
    template <class Receive>
    void poll(Receive receive)
    {
        if (!proxy_)
        {
            auto handles = Proxy::FindService(spec_);
            if (!handles.has_value() || handles.value().empty())
                return;
            auto result = Proxy::Create(handles.value().front());
            if (!result.has_value())
                return;
            auto candidate = std::make_unique<Proxy>(std::move(result).value());
            if (!candidate->sample.Subscribe(4U).has_value())
                return;
            proxy_ = std::move(candidate);
            score::mw::log::LogInfo("DIAG") << "SUBSCRIBED" << std::string_view(Service::name) << getpid();
        }
        // LoLa reconnects this subscription when the provider offers the service again.
        (void)proxy_->sample.GetNewSamples(
            [&](com::SamplePtr<typename Service::Sample> s) noexcept {
                receive(*s);
            },
            4U);
    }
};
}  // namespace vision
