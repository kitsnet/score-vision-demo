// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "libs/transport/score_transport.h"
#include "score/mw/lifecycle/ilm_control.hpp"
#include "score/mw/log/logging.h"
#include <charconv>
#include <fcntl.h>
#include <secpol/secpol.h>
#include <sys/dispatch.h>
#include <sys/iofunc.h>
#include <unistd.h>
#include <signal.h>
#include <cerrno>
#include <chrono>
#include <csignal>
#include <cstring>
#include <iostream>
#include <optional>
#include <string_view>
#include <thread>

namespace
{
using namespace std::chrono_literals;

volatile std::sig_atomic_t stop_requested = 0;

void stop(int)
{
    stop_requested = 1;
}

int failure(std::string_view message)
{
    score::mw::log::LogError("INIT") << message;
    return 1;
}

template <class T>
bool parse_number(const char* text, T& value)
{
    const auto end = text + std::strlen(text);
    const auto result = std::from_chars(text, end, value);
    return result.ec == std::errc{} && result.ptr == end;
}

template <class Service>
int probe_vision(std::string_view operation)
{
    if (operation == "offer")
    {
        std::signal(SIGTERM, stop);
        auto publisher = vision::Publisher<Service>::offer();
        if (!publisher)
            return failure(publisher.error().UserMessage());
        std::cout << "OFFERED " << Service::name << ' ' << getpid() << std::endl;
        // The observer stops the offer after exercising the proxy on a separate process.
        while (!stop_requested)
        {
            publisher->send([](auto& sample) {
                sample = {};
            });
            std::this_thread::sleep_for(50ms);
        }
        return 0;
    }

    if (operation != "receive")
        return failure("invalid vision operation");
    using Proxy = typename vision::Binding<Service>::Proxy;
    const auto specifier = vision::specifier(Service::name);
    const auto handles = Proxy::FindService(specifier);
    if (!handles.has_value() || handles.value().size() != 1)
        return failure("expected exactly one discoverable provider");
    std::cout << "DISCOVERED " << Service::name << std::endl;
    auto created = Proxy::Create(handles.value().front());
    if (!created.has_value())
    {
        std::cout << "PROXY_REJECTED " << Service::name << std::endl;
        return 3;
    }
    auto proxy = std::move(created).value();
    if (!proxy.sample.Subscribe(1U).has_value())
        return failure("subscription failed after proxy creation");
    bool received = false;
    for (unsigned attempt = 0; attempt < 100 && !received; ++attempt)
    {
        if (!proxy.sample
                 .GetNewSamples(
                     [&](auto) noexcept {
                         received = true;
                     },
                     1U)
                 .has_value())
            return failure("sample retrieval failed");
        std::this_thread::sleep_for(20ms);
    }
    proxy.sample.Unsubscribe();
    if (!received)
        return failure("subscription did not deliver a sample");
    std::cout << "RECEIVED " << Service::name << std::endl;
    return 0;
}

int probe_control(const char* target)
{
    using namespace score::mw::lifecycle;
    auto created = ILmControl::Create("StateManager/LaunchManager/Instance");
    if (!created.has_value())
        return failure("invalid Lifecycle Control client configuration");
    auto control = std::move(created).value();
    if (!control->wait_for_connection(2s).has_value())
    {
        std::cout << "CONTROL_PROXY_REJECTED" << std::endl;
        return 3;
    }
    if (std::string_view(target) == "read")
    {
        auto result = control->get_active_run_target();
        if (!result.has_value())
            return failure("could not read active Run Target");
        std::cout << "CONTROL_ACTIVE " << result.value().as_string_view() << std::endl;
        return 0;
    }
    const auto result = control->activate_run_target(RunTargetName{target}, true);
    std::cout << (result.has_value() ? "CONTROL_ACTIVATED " : "CONTROL_METHOD_REJECTED ") << target << std::endl;
    return result.has_value() ? 0 : 4;
}

std::optional<int> probe_attach(const char* path)
{
    dispatch_t* dispatch = dispatch_create();
    if (!dispatch)
        return std::nullopt;
    resmgr_connect_funcs_t connect{};
    resmgr_io_funcs_t io{};
    iofunc_attr_t attr{};
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect, _RESMGR_IO_NFUNCS, &io);
    iofunc_attr_init(&attr, S_IFNAM | 0666, nullptr, nullptr);
    const int id = resmgr_attach(dispatch, nullptr, path, _FTYPE_ANY, 0, &connect, &io, &attr);
    const int error = id == -1 ? errno : 0;
    if (id != -1)
        resmgr_detach(dispatch, id, _RESMGR_DETACH_ALL);
    dispatch_destroy(dispatch);
    return error;
}

int probe_secpol(std::string_view operation, const char* argument, const char* detail)
{
    int error = 0;
    if (operation == "attach")
    {
        const auto attached = probe_attach(argument);
        if (!attached)
            return failure("dispatch_create failed before attempting resource registration");
        error = *attached;
    }
    else if (operation == "connect")
    {
        pid_t pid{};
        int chid{};
        if (!parse_number(argument, pid) || pid <= 0 || !parse_number(detail, chid) || chid < 0)
            return failure("invalid channel address");
        const int connection = ConnectAttach(0, pid, chid, _NTO_SIDE_CHANNEL, 0);
        if (connection == -1)
            error = errno;
        else
            ConnectDetach(connection);
    }
    else
    {
        if (operation != "transition")
            return failure("invalid security policy operation");
        const auto type = secpol_get_type_id(nullptr, argument);
        if (type == SECPOL_INVALID_TYPE)
            return failure("unknown transition target");
        if (secpol_transition_type(nullptr, argument, SECPOL_TYPE_NAME) != 0)
            error = errno;
    }
    std::cout << "SECPOL_RESULT " << operation << ' ' << argument << ' ' << (error == 0 ? "OK" : std::strerror(error))
              << std::endl;
    return error == 0 ? 0 : (error == EPERM || error == EACCES ? 3 : 1);
}

int serve_channel()
{
    const int chid = ChannelCreate(0);
    if (chid == -1)
        return failure("ChannelCreate failed");
    std::signal(SIGTERM, stop);
    std::cout << "PROBE_CHANNEL " << getpid() << ' ' << chid << std::endl;
    while (!stop_requested)
        std::this_thread::sleep_for(50ms);
    ChannelDestroy(chid);
    return 0;
}

int probe_unix(std::string_view operation, const char* argument)
{
    int result = -1;
    if (operation == "signal")
    {
        pid_t pid{};
        if (!parse_number(argument, pid) || pid <= 0)
            return failure("invalid signal target");
        result = kill(pid, 0);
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
        return failure("invalid Unix operation");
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
    if (argc != 7)
        return failure("expected uid gid operation argument detail security-type");
    uid_t uid{};
    gid_t gid{};
    if (!parse_number(argv[1], uid) || !parse_number(argv[2], gid) || uid == 0 || uid != getuid() || uid != geteuid() ||
        gid != getgid() || gid != getegid() || getgroups(0, nullptr) != 0)
        return failure("unexpected probe credentials");
    std::cout << "PROBE_CREDENTIALS " << uid << ' ' << gid << " 0" << std::endl;
    const auto expected_type = secpol_get_type_id(nullptr, argv[6]);
    if (expected_type == SECPOL_INVALID_TYPE || secpol_type_id() != expected_type)
        return failure("unexpected probe security type");
    std::cout << "PROBE_SECURITY_TYPE " << argv[6] << std::endl;

    const std::string_view operation(argv[3]);
    if (operation == "attach" || operation == "connect" || operation == "transition")
        return probe_secpol(operation, argv[4], argv[5]);
    if (operation == "channel-server")
        return serve_channel();
    if (operation != "offer" && operation != "receive" && operation != "control")
        return probe_unix(operation, argv[4]);

    vision::init_transport(argv[4]);
    if (operation == "control")
        return probe_control(argv[5]);
    const std::string_view service(argv[5]);
    if (service == "Camera")
        return probe_vision<vision::Camera>(operation);
    if (service == "PipelineStatus")
        return probe_vision<vision::PipelineStatus>(operation);
    if (service == "Status")
        return probe_vision<vision::Status>(operation);
    if (service != "Pose")
        return failure("invalid service");
    return probe_vision<vision::Pose>(operation);
}
