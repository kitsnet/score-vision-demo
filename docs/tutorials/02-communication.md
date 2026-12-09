# 2. Send a typed event over LoLa

A publisher offers an instance of a service using a C++ *skeleton*. A consumer finds that instance and subscribes using a *proxy*. Their shared interface is the event name and the type of its samples. LoLa is the shared-memory transport used by this `mw::com` implementation. The deployment manifest maps that interface and instance to transport IDs, sample limits and permissions. [Pinned Communication tutorial](https://github.com/eclipse-score/communication/tree/5fb9ce19b40dd745232ebbf379f766f0b9d4ed20/score/mw/com/doc/tutorial) · [Reference transport adapter](../../libs/transport/score_transport.h)

Use one event named `reading` with an epoch and a sequence. The epoch comes from the local monotonic clock when the publisher starts and identifies a process lifetime within the current host boot. The sequence identifies a reading within that lifetime. Give the consumer at most four outstanding samples. Copy the last value out of the callback so that printing cannot hold a middleware slot.

## Add the interface and both applications

Create the following files from the repository root.

#### `interfaces/BUILD.bazel`

```starlark
load("@rules_cc//cc:defs.bzl", "cc_library")

cc_library(
    name = "counter",
    hdrs = ["counter.h"],
    visibility = ["//apps:__subpackages__"],
    deps = ["@score_communication//score/mw/com"],
)
```

#### `interfaces/counter.h`

```cpp
#pragma once

#include <cstdint>
#include <stdexcept>
#include <string>
#include <utility>
#include <array>

#include "score/mw/com/runtime.h"
#include "score/mw/com/types.h"

namespace counter {
namespace com = score::mw::com;

struct Reading {
    std::uint64_t publisher_epoch;
    std::uint64_t sequence;
};

template <class Trait>
class Interface : public Trait::Base {
  public:
    using Trait::Base::Base;
    typename Trait::template Event<Reading> reading{*this, "reading"};
};
using Skeleton = com::AsSkeleton<Interface>;
using Proxy = com::AsProxy<Interface>;

template <class Result>
auto require(Result result, const char* message) {
    if (!result.has_value()) {
        throw std::runtime_error(message);
    }
    return std::move(result).value();
}

inline auto initialize(const char* manifest) {
    const std::string path{manifest};
    const std::array<score::safecpp::zstring_view, 3> args{
        "score_counter", "--service_instance_manifest", path};
    com::runtime::InitializeRuntime({args.data(), args.size()});
    return require(com::InstanceSpecifier::Create("Counter/Source"), "bad specifier");
}
}  // namespace counter
```

#### `apps/publisher/main.cpp`

```cpp
#include "interfaces/counter.h"

#include <chrono>
#include <csignal>
#include <iostream>
#include <thread>

namespace {
volatile std::sig_atomic_t stopping = 0;
void stop(int) { stopping = 1; }
}  // namespace

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "usage: publisher MANIFEST\n";
        return 2;
    }
    try {
        std::signal(SIGINT, stop);
        std::signal(SIGTERM, stop);
        auto service = counter::Skeleton::Create(counter::initialize(argv[1]));
        auto publisher = counter::require(std::move(service), "create skeleton");
        if (!publisher.OfferService().has_value()) {
            throw std::runtime_error("offer Counter/Source");
        }
        const auto epoch = static_cast<std::uint64_t>(
            std::chrono::steady_clock::now().time_since_epoch().count());
        for (std::uint64_t sequence = 1; !stopping; ++sequence) {
            auto slot = publisher.reading.Allocate();
            if (slot.has_value()) {
                auto sample = std::move(slot).value();
                *sample = {epoch, sequence};
                if (!publisher.reading.Send(std::move(sample)).has_value()) {
                    std::cerr << "send failed\n";
                }
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(200));
        }
        publisher.StopOfferService();
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
```

#### `apps/consumer/main.cpp`

```cpp
#include "interfaces/counter.h"

#include <chrono>
#include <csignal>
#include <iostream>
#include <optional>
#include <thread>

namespace {
volatile std::sig_atomic_t stopping = 0;
void stop(int) { stopping = 1; }
}  // namespace

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "usage: consumer MANIFEST\n";
        return 2;
    }
    try {
        std::signal(SIGINT, stop);
        std::signal(SIGTERM, stop);
        const auto instance = counter::initialize(argv[1]);
        std::optional<counter::Proxy> proxy;
        while (!stopping) {
            if (!proxy) {
                auto handles = counter::Proxy::FindService(instance);
                if (handles.has_value() && !handles.value().empty()) {
                    auto candidate = counter::Proxy::Create(handles.value().front());
                    if (candidate.has_value() && candidate.value().reading.Subscribe(4U).has_value()) {
                        proxy.emplace(std::move(candidate).value());
                        std::cout << "SUBSCRIBED" << std::endl;
                    }
                }
            }
            if (proxy) {
                std::optional<counter::Reading> latest;
                (void)proxy->reading.GetNewSamples(
                    [&](counter::com::SamplePtr<counter::Reading> sample) noexcept {
                        latest = *sample;
                    },
                    4U);
                if (latest) {
                    std::cout << latest->publisher_epoch << ' ' << latest->sequence << std::endl;
                }
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(100));
        }
        if (proxy) {
            proxy->reading.Unsubscribe();
        }
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
```

#### Application BUILD files

Use this for `apps/publisher/BUILD.bazel`. Create `apps/consumer/BUILD.bazel` with the same contents and change `name` to `consumer`.

```starlark
load("@rules_cc//cc:defs.bzl", "cc_binary")

cc_binary(
    name = "publisher",
    srcs = ["main.cpp"],
    deps = ["//interfaces:counter"],
)
```

## Generate consistent role manifests

Use the same service type, event, service ID and instance ID in both manifests. Each process has its own stable `global.applicationID`. For this shell-run example allow the current effective UID to provide and consume the service. `QM` selects the non-safety-rated quality-management deployment class here. The generator chooses a fresh service ID for each independent run to reduce collisions with another demo or retained state. Keep the manifests for the life of both processes, including across provider replacement.

#### `config/generate.py`

```python
import copy
import json
import os
from pathlib import Path
import secrets
import sys

out = Path(sys.argv[1])
out.mkdir(mode=0o700, parents=True)
uid = os.geteuid()
service_id = 60000 + secrets.randbelow(5000)
deployment = {
    "serviceTypes": [{
        "serviceTypeName": "/Counter/Source",
        "version": {"major": 1, "minor": 0},
        "bindings": [{
            "binding": "SHM",
            "serviceId": service_id,
            "events": [{"eventName": "reading", "eventId": 1}],
        }],
    }],
    "serviceInstances": [{
        "instanceSpecifier": "Counter/Source",
        "serviceTypeName": "/Counter/Source",
        "version": {"major": 1, "minor": 0},
        "instances": [{
            "instanceId": 1,
            "asil-level": "QM",
            "binding": "SHM",
            "permission-checks": "strict",
            "allowedProvider": {"QM": [uid]},
            "allowedConsumer": {"QM": [uid]},
            "events": [{
                "eventName": "reading",
                "numberOfSampleSlots": 8,
                "maxSubscribers": 1,
            }],
        }],
    }],
}
for role, app_id in (("publisher", 12001), ("consumer", 12002)):
    manifest = copy.deepcopy(deployment)
    manifest["global"] = {"asil-level": "QM", "applicationID": app_id}
    (out / f"{role}.json").write_text(json.dumps(manifest, indent=2) + "\n")
```

## Build and run

```sh
bazel build --lockfile_mode=update --config=host //apps/publisher //apps/consumer
python3 config/generate.py build/counter
```

From separate terminals at the repository root, start the consumer first and then start the publisher.

```sh
bazel-bin/apps/consumer/consumer build/counter/consumer.json
```

```sh
bazel-bin/apps/publisher/publisher build/counter/publisher.json
```

Expect one `SUBSCRIBED` line and increasing sequences within the same epoch. Stop and rerun the publisher with the same manifest. For a crash check, identify the publisher PID for this run and use `kill -KILL PID` before restarting the publisher. The same consumer process should resume output with a new epoch, retaining its original proxy and subscription. End the run with Ctrl-C in each terminal, consumer first. To start over, use a fresh directory for a new matched pair of manifests.

The middleware uses fallback console logging until you add the logging files in Chapter 3. If discovery stays idle, check the shared instance specifier and effective user IDs. Run in a shell that permits local IPC and shared memory. An operation-not-permitted error starting the LoLa message-passing listener can indicate a restricted execution sandbox. If samples stop but discovery succeeded, check that the event name and budgets agree and that the callback releases every sample. Missing sequence numbers are possible when a bounded queue falls behind. Test order within an epoch and resumed output after replacement.

> **Codex task:** Run both processes with the consumer first, then replace only the publisher. Record the consumer PID, subscription count and sample epochs. Keep the application's build and service configuration in the repo and report which transport actually ran.

Continue with [managed startup, supervision and logging](03-lifecycle-and-logging.md).
