// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "deploy/qnx/rpi5/hailo_supervisor.h"
#include <fcntl.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
#include <algorithm>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <thread>

extern char** environ;

namespace vision::board
{
namespace
{
using Clock = std::chrono::steady_clock;
using std::this_thread::sleep_for;

bool absent(const char* path)
{
    return access(path, F_OK) == -1 && errno == ENOENT;
}

// Only signal unreaped direct children. A worker killed inside the driver
// can remain alive until the driver itself exits.
struct Child
{
    pid_t pid{-1};
    bool start(const char* launcher,
               const char* type,
               const char* program,
               const char* uid = nullptr,
               const char* fd = nullptr)
    {
        const char* args[] = {launcher, type, program, uid, fd, nullptr};
        pid_t child{};
        const int error = posix_spawn(&child, launcher, nullptr, nullptr, const_cast<char**>(args), environ);
        if (error != 0)
        {
            std::fprintf(stderr, "HAILO spawn %s failed error=%d\n", program, error);
            return false;
        }
        pid = child;
        std::fprintf(stderr, "HAILO started %s pid=%d\n", program, int(pid));
        return true;
    }

    bool running()
    {
        if (pid < 0)
            return false;
        int status{};
        pid_t result;
        do
        {
            result = waitpid(pid, &status, WNOHANG);
        } while (result < 0 && errno == EINTR);
        if (result == 0)
            return true;
        std::fprintf(stderr, "HAILO pid=%d wait=%d status=%d\n", int(pid), int(result), status);
        pid = -1;
        return false;
    }

    void terminate(const Services& s)
    {
        if (!running())
            return;
        kill(pid, SIGTERM);
        kill(pid, SIGCONT);
        const auto limit = Clock::now() + s.grace;
        while (running())
        {
            if (Clock::now() >= limit)
            {
                kill(pid, SIGKILL);
                break;
            }
            sleep_for(s.poll);
        }
    }
};

struct Progress
{
    int ends[2]{-1, -1};
    ~Progress()
    {
        for (int fd : ends)
            if (fd >= 0)
                close(fd);
    }

    bool launch(Child& worker, const Services& s, const char* uid)
    {
        if (pipe(ends) < 0 || fcntl(ends[0], F_SETFD, FD_CLOEXEC) < 0 || fcntl(ends[0], F_SETFL, O_NONBLOCK) < 0 ||
            fcntl(ends[1], F_SETFD, 0) < 0 || fcntl(ends[1], F_SETFL, O_NONBLOCK) < 0)
        {
            std::perror("HAILO progress pipe");
            return false;
        }
        char fd[24];
        std::snprintf(fd, sizeof(fd), "%d", ends[1]);
        const bool ok = worker.start(s.launcher, "rpi5_hailo_probe_t", "/bin/hailo_worker", uid, fd);
        close(ends[1]);
        ends[1] = -1;
        return ok;
    }
};

bool clear_pair(Child& worker, Child& driver, const Services& s)
{
    worker.terminate(s);
    driver.terminate(s);
    const auto limit = Clock::now() + s.teardown;
    do
    {
        const bool worker_alive = worker.running();
        const bool driver_alive = driver.running();
        if (!worker_alive && !driver_alive && absent(s.worker) && absent(s.driver))
            return true;
        sleep_for(s.poll);
    } while (Clock::now() < limit);
    std::fprintf(stderr, "HAILO teardown incomplete, refusing replacement\n");
    return false;
}
}  // namespace

// The boot pipeline duplicates stdout onto stderr. Children inherit both
// descriptors. Losing diagnostics must not stop recovery or kill the family.
bool configure_log_pipe()
{
    const int flags = fcntl(STDOUT_FILENO, F_GETFL);
    return flags >= 0 && fcntl(STDOUT_FILENO, F_SETFL, flags | O_NONBLOCK) == 0 &&
           std::signal(SIGPIPE, SIG_IGN) != SIG_ERR;
}

int supervise(const Services& s, const char* uid, const volatile std::sig_atomic_t& stopping)
{
    Child driver, worker;
    if (!absent(s.worker) || !absent(s.driver))
    {
        std::fprintf(stderr, "HAILO cannot establish exclusive endpoint ownership\n");
        return EXIT_FAILURE;
    }
    constexpr unsigned budget = 3;
    for (unsigned attempt = 0; !stopping; ++attempt)
    {
        if (attempt)
        {
            std::fprintf(stderr, "HAILO restart %u/%u\n", attempt, budget);
            sleep_for(s.backoff);
            if (stopping)
                break;
        }
        Progress progress;
        const bool reused = driver.running();
        bool confirmed = false;
        if ((reused || driver.start(s.launcher, "rpi5_hailo_driver_t", "/sbin/hailo8-qnx-pcie-driver")) &&
            progress.launch(worker, s, uid))
        {
            auto deadline = Clock::now() + s.startup;
            while (!stopping && driver.running() && worker.running())
            {
                char events[256];
                const auto n = read(progress.ends[0], events, sizeof(events));
                if (n > 0)
                {
                    deadline = Clock::now() + s.stall;
                    if (!confirmed && std::find(events, events + n, 'F') != events + n)
                    {
                        confirmed = true;
                        std::fprintf(stderr, "HAILO inference confirmed attempt=%u\n", attempt);
                    }
                }
                else if (Clock::now() >= deadline)
                {
                    std::fprintf(stderr, "HAILO worker progress timeout\n");
                    break;
                }
                sleep_for(s.poll);
            }
        }
        // Keep the reader alive through the worker's final reply or idle
        // report. Closing it before TERM can kill the worker with SIGPIPE.
        if (stopping || attempt == budget)
        {
            const bool clean = clear_pair(worker, driver, s);
            if (!stopping)
                std::fprintf(stderr, "HAILO recovery budget exhausted\n");
            return stopping && clean ? EXIT_SUCCESS : EXIT_FAILURE;
        }
        // Try the same driver once after a confirmed worker has fully exited.
        // An unsuccessful replacement or a stalled process requires pair teardown.
        if (confirmed && !worker.running() && driver.running() && absent(s.worker))
            continue;
        if (!clear_pair(worker, driver, s))
            return EXIT_FAILURE;
    }
    return clear_pair(worker, driver, s) ? EXIT_SUCCESS : EXIT_FAILURE;
}
}  // namespace vision::board
