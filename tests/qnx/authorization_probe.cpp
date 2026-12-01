// SPDX-License-Identifier: Apache-2.0
#include "libs/transport/score_transport.h"
#include "score/mw/lifecycle/ilm_control.hpp"
#include <fcntl.h>
#include <unistd.h>
#include <signal.h>
#include <cerrno>
#include <chrono>
#include <csignal>
#include <cstring>
#include <thread>

namespace
{
using namespace std::chrono_literals;

volatile std::sig_atomic_t stop_requested = 0;

void stop(int)
{
    stop_requested = 1;
}

void require(bool condition, const char* message)
{
    if (!condition)
        throw std::runtime_error(message);
}

template <class Service>
int probe_vision(std::string_view operation)
{
    if (operation == "offer")
    {
        std::signal(SIGTERM, stop);
        vision::Publisher<Service> publisher;
        std::cout << "OFFERED " << Service::name << ' ' << getpid() << std::endl;
        // The observer stops the offer after exercising the proxy on a separate process.
        while (!stop_requested)
        {
            publisher.send([](auto& sample) {
                sample = {};
            });
            std::this_thread::sleep_for(50ms);
        }
        return 0;
    }

    require(operation == "receive", "invalid vision operation");
    using Proxy = typename vision::Binding<Service>::Proxy;
    const auto specifier = vision::specifier(Service::name);
    const auto handles = Proxy::FindService(specifier);
    require(handles.has_value() && handles.value().size() == 1, "expected exactly one discoverable provider");
    std::cout << "DISCOVERED " << Service::name << std::endl;
    auto created = Proxy::Create(handles.value().front());
    if (!created.has_value())
    {
        std::cout << "PROXY_REJECTED " << Service::name << std::endl;
        return 3;
    }
    auto proxy = std::move(created).value();
    require(proxy.sample.Subscribe(1U).has_value(), "subscription failed after proxy creation");
    bool received = false;
    for (unsigned attempt = 0; attempt < 100 && !received; ++attempt)
    {
        require(proxy.sample
                    .GetNewSamples(
                        [&](auto) noexcept {
                            received = true;
                        },
                        1U)
                    .has_value(),
                "sample retrieval failed");
        std::this_thread::sleep_for(20ms);
    }
    proxy.sample.Unsubscribe();
    require(received, "subscription did not deliver a sample");
    std::cout << "RECEIVED " << Service::name << std::endl;
    return 0;
}

int probe_control(const char* target)
{
    using namespace score::mw::lifecycle;
    auto created = ILmControl::Create("StateManager/LaunchManager/Instance");
    require(created.has_value(), "invalid Lifecycle Control client configuration");
    auto control = std::move(created).value();
    if (!control->wait_for_connection(2s).has_value())
    {
        std::cout << "CONTROL_PROXY_REJECTED" << std::endl;
        return 3;
    }
    if (std::string_view(target) == "read")
    {
        auto result = control->get_active_run_target();
        require(result.has_value(), "could not read active Run Target");
        std::cout << "CONTROL_ACTIVE " << result.value().as_string_view() << std::endl;
        return 0;
    }
    const auto result = control->activate_run_target(RunTargetName{target}, true);
    std::cout << (result.has_value() ? "CONTROL_ACTIVATED " : "CONTROL_METHOD_REJECTED ") << target << std::endl;
    return result.has_value() ? 0 : 4;
}

int probe_unix(std::string_view operation, const char* argument)
{
    int result = -1;
    if (operation == "signal")
    {
        result = kill(std::stoi(argument), 0);
    }
    else if (operation == "unlink")
    {
        result = unlink(argument);
    }
    else if (operation == "write")
    {
        const int fd = open(argument, O_WRONLY);
        if (fd >= 0)
        {
            close(fd);
            result = 0;
        }
    }
    else if (operation == "create")
    {
        const int fd = open(argument, O_WRONLY | O_CREAT | O_EXCL, 0600);
        if (fd >= 0)
        {
            close(fd);
            unlink(argument);
            result = 0;
        }
    }
    else
    {
        throw std::runtime_error("invalid Unix operation");
    }
    if (result == 0)
    {
        std::cout << "UNIX_ALLOWED " << operation << ' ' << argument << std::endl;
        return 0;
    }
    const int error = errno;
    std::cout << "UNIX_ERROR " << operation << ' ' << argument << ' ' << std::strerror(error) << std::endl;
    return error == EACCES || error == EPERM || error == EROFS ? 3 : 1;
}
}  // namespace

int main(int argc, char** argv)
{
    try
    {
        require(argc == 6, "expected uid gid operation manifest-or-path service-or-target");
        const auto uid = static_cast<uid_t>(std::stoul(argv[1]));
        const auto gid = static_cast<gid_t>(std::stoul(argv[2]));
        require(uid != 0 && uid == getuid() && uid == geteuid() && gid == getgid() && gid == getegid() &&
                    getgroups(0, nullptr) == 0,
                "unexpected probe credentials");
        std::cout << "PROBE_CREDENTIALS " << uid << ' ' << gid << " 0" << std::endl;
        const std::string_view operation(argv[3]);
        if (operation != "offer" && operation != "receive" && operation != "control")
            return probe_unix(operation, argv[4]);

        vision::init_transport(argv[4]);
        if (operation == "control")
            return probe_control(argv[5]);
        const std::string_view service(argv[5]);
        if (service == "Camera")
            return probe_vision<vision::Camera>(operation);
        require(service == "Pose", "invalid service");
        return probe_vision<vision::Pose>(operation);
    }
    catch (const std::exception& error)
    {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
