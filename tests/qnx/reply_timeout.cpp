// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include <devctl.h>
#include <fcntl.h>
#include <process.h>
#include <sys/dispatch.h>
#include <sys/neutrino.h>
#include <sys/procfs.h>
#include <sys/states.h>
#include <sys/wait.h>
#include <unistd.h>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace
{
uint64_t now_ns()
{
    timespec ts{};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000000000ULL + ts.tv_nsec;
}
constexpr char endpoint[] = "reply-timeout";
void require(bool ok, const char* operation)
{
    if (!ok)
    {
        std::printf("FAIL %s errno=%d\n", operation, errno);
        std::exit(1);
    }
}

int client(bool expect_pulse)
{
    const int coid = name_open(endpoint, _NAME_FLAG_COF_NOEVENT);
    require(coid >= 0, "name_open");
    int request = 1;
    iov_t part{};
    SETIOV(&part, &request, sizeof(request));
    const uint64_t timeout = 750000000;
    const auto start = now_ns();
    require(TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, nullptr, &timeout, nullptr) == 0,
            "TimerTimeout");
    const auto result = MsgSendv(coid, &part, 1, nullptr, 0);
    const int error = result == -1 ? errno : 0;
    const auto elapsed = (now_ns() - start) / 1000000;
    std::printf("client result=%d error=%d (%s) elapsed_ms=%llu\n",
                result,
                error,
                std::strerror(error),
                static_cast<unsigned long long>(elapsed));
    require(elapsed >= 750, "premature return");
    require(expect_pulse ? result == 41 : result == -1 && error == ETIMEDOUT, "first send");
    request = 2;
    require(MsgSendv(coid, &part, 1, nullptr, 0) == 42, "retry");
    name_close(coid);
    return 0;
}

void run(const char* label, unsigned flags)
{
    std::printf("channel=%s\n", label);
    const bool expect_pulse = !flags || (flags & _NTO_CHF_UNBLOCK);
    dispatch_t* dpp = nullptr;
    if (flags)
    {
        const int chid = ChannelCreate(flags);
        require(chid >= 0, "ChannelCreate");
        dpp = dispatch_create_channel(chid, 0);
        require(dpp != nullptr, "dispatch_create_channel");
    }
    auto* channel = name_attach(dpp, endpoint, 0);
    require(channel != nullptr, "name_attach");
    const auto child =
        spawnl(P_NOWAIT, "/proc/boot/reply_timeout", "reply_timeout", expect_pulse ? "pulse" : "timeout", nullptr);
    require(child > 0, "spawnl");
    union
    {
        _pulse pulse;
        int request;
    } msg{};
    _msg_info info{};
    const auto id = MsgReceive(channel->chid, &msg, sizeof(msg), &info);
    require(id > 0 && msg.request == 1 && info.pid == child, "first receive");
    char path[64];
    std::snprintf(path, sizeof(path), "/proc/%d/ctl", child);
    const int fd = open(path, O_RDONLY);
    require(fd >= 0, "open ctl");
    auto state = [&] {
        procfs_status status{};
        status.tid = info.tid;
        const int rc = devctl(fd, DCMD_PROC_TIDSTATUS, &status, sizeof(status), nullptr);
        require(rc == 0 && status.tid == info.tid, "thread status");
        return status.state;
    };
    require(state() == STATE_REPLY, "initial REPLY");
    std::printf("server received, client pid=%d tid=%d state=REPLY\n", child, static_cast<int>(info.tid));
    // Keep this receiver alive but withhold the reply past the client deadline.
    // On timeout the same client thread will be SEND-blocked on request 2.
    require(usleep(1250000) == 0, "server delay");
    const auto after = state();
    close(fd);
    std::printf("before delayed reply client state=%s (%u)\n",
                after == STATE_REPLY  ? "REPLY"
                : after == STATE_SEND ? "SEND"
                                      : "other",
                after);
    const int rc = MsgReply(id, 41, nullptr, 0);
    const int reply_error = rc < 0 ? errno : 0;
    require(expect_pulse ? after == STATE_REPLY && rc == 0 : after == STATE_SEND && rc == -1 && reply_error == ESRCH,
            "late reply");
    bool pulse = false;
    for (;;)
    {
        const auto next = MsgReceive(channel->chid, &msg, sizeof(msg), &info);
        if (next == 0 && msg.pulse.code == _PULSE_CODE_UNBLOCK)
        {
            pulse = true;
            continue;
        }
        require(next > 0 && msg.request == 2 && info.pid == child, "retry receive");
        require(MsgReply(next, 42, nullptr, 0) == 0, "retry reply");
        break;
    }
    int status{};
    require(waitpid(child, &status, 0) == child && WIFEXITED(status) && WEXITSTATUS(status) == 0, "client exit");
    std::printf("delayed reply rc=%d error=%d, retry OK, unblock pulse=%d\n", rc, reply_error, pulse);
    require(pulse == expect_pulse, "unblock pulse");
    require(name_detach(channel, dpp ? NAME_FLAG_DETACH_SAVEDPP : 0) == 0, "name_detach");
    if (dpp)
        dispatch_destroy(dpp);
}
}  // namespace
int main(int argc, char** argv)
{
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    if (argc == 2)
        return client(std::strcmp(argv[1], "pulse") == 0);
    run("name_attach default", 0);
    run("DISCONNECT | UNBLOCK", _NTO_CHF_DISCONNECT | _NTO_CHF_UNBLOCK);
    run("DISCONNECT only", _NTO_CHF_DISCONNECT);
    std::puts("REPLY_TEST_PASS");
}
