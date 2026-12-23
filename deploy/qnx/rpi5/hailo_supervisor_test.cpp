// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "deploy/qnx/rpi5/hailo_supervisor.h"
#include <gtest/gtest.h>
#include <sys/wait.h>
#include <unistd.h>
#include <cerrno>
#include <fstream>
#include <string>
#include <thread>

namespace
{
using namespace std::chrono_literals;
using std::this_thread::sleep_for;

volatile std::sig_atomic_t stopping = 0;
void stop(int)
{
    stopping = 1;
}

// Re-exec this test as policy_exec so the supervisor exercises real child
// ownership, signals, descriptor inheritance and waitpid on Linux.
int launches(const char* role)
{
    std::ifstream records(role);
    int count = 0;
    int pid;
    while (records >> pid)
        ++count;
    return count;
}

int service(int argc, char** argv)
{
    alarm(8);
    // Exercise inherited diagnostics on both sides of the worker restart.
    if (access("test-logging", F_OK) == 0 &&
        (write(STDERR_FILENO, "child", 5) != -1 || (errno != EAGAIN && errno != EPIPE)))
        return 2;
    if (argc == 3 && std::string(argv[1]) == "rpi5_hailo_driver_t")
    {
        std::ofstream("drivers", std::ios::app) << getpid() << '\n';
        while (access("fail-driver", F_OK) != 0)
            sleep_for(5ms);
        unlink("fail-driver");
        return 1;
    }
    if (argc != 5 || std::string(argv[1]) != "rpi5_hailo_probe_t")
        return 2;
    std::ofstream("workers", std::ios::app) << getpid() << '\n';
    const int attempt = launches("workers");
    const int fd = std::atoi(argv[4]);
    const std::string scenario = argv[3];
    // A replacement may be scheduled before its new driver.
    const int expected = scenario == "exhaust" ? attempt : 1;
    while (launches("drivers") < expected)
        sleep_for(5ms);
    if (scenario == "exhaust" || (scenario == "retry" && attempt == 2))
        return 1;
    if (scenario == "stale")
    {
        std::ofstream("worker.endpoint").put('x');
        return 1;
    }
    if (scenario == "startup" && attempt == 1)
        pause();
    if (scenario == "shutdown")
    {
        std::signal(SIGTERM, stop);
        if (write(fd, "F", 1) != 1)
            return 2;
        kill(getppid(), SIGUSR1);
        while (!stopping)
            sleep_for(1ms);
        if (write(fd, "I", 1) == 1)
            std::ofstream("final-report").put('x');
        return 0;
    }
    if (scenario == "idle")
    {
        for (int i = 0; i < 40; ++i)
        {
            if (write(fd, "I", 1) != 1)
                return 2;
            sleep_for(10ms);
        }
    }
    else
    {
        if (write(fd, "F", 1) != 1)
            return 2;
        sleep_for(80ms);
        if (attempt == 1)
        {
            if (scenario == "driver")
                std::ofstream("fail-driver").put('x');
            else if (scenario == "stall")
                raise(SIGSTOP);
            else
                return 1;
            pause();
        }
    }
    kill(getppid(), SIGUSR1);
    pause();
    return 0;
}

class HailoSupervisor : public testing::Test
{
  protected:
    vision::board::Services
        services{"/proc/self/exe", "driver.endpoint", "worker.endpoint", 500ms, 200ms, 100ms, 200ms, 5ms, 10ms};

    void SetUp() override
    {
        stopping = 0;
        for (const auto* path :
             {"workers", "drivers", "worker.endpoint", "fail-driver", "final-report", "test-logging"})
            unlink(path);
    }

    void check(const char* scenario, int drivers, int workers, int result = EXIT_SUCCESS)
    {
        EXPECT_EQ(vision::board::supervise(services, scenario, stopping), result);
        EXPECT_EQ(launches("drivers"), drivers);
        EXPECT_EQ(launches("workers"), workers);
        EXPECT_EQ(waitpid(-1, nullptr, WNOHANG), -1);
        EXPECT_EQ(errno, ECHILD);
    }
};

// Isolate changes to descriptors and signal disposition from GoogleTest.
void recoverWithUnavailableLog(const vision::board::Services& services, bool close_reader)
{
    alarm(5);
    int ends[2];
    if (pipe(ends) != 0 || dup2(ends[1], STDOUT_FILENO) < 0 || dup2(ends[1], STDERR_FILENO) < 0 ||
        !vision::board::configure_log_pipe())
        _exit(2);
    close(ends[1]);
    if (close_reader)
        close(ends[0]);
    else
    {
        char data[4096]{};
        while (write(STDOUT_FILENO, data, sizeof(data)) > 0)
        {
        }
        if (errno != EAGAIN)
            _exit(3);
    }
    std::ofstream("test-logging").put('x');
    _exit(vision::board::supervise(services, "exit", stopping));
}

TEST_F(HailoSupervisor, ReplacesWorkerWithFullLogPipe)
{
    ASSERT_EXIT(recoverWithUnavailableLog(services, false), testing::ExitedWithCode(0), "");
    EXPECT_EQ(launches("drivers"), 1);
    EXPECT_EQ(launches("workers"), 2);
}

TEST_F(HailoSupervisor, ReplacesWorkerAfterLogReaderExits)
{
    ASSERT_EXIT(recoverWithUnavailableLog(services, true), testing::ExitedWithCode(0), "");
    EXPECT_EQ(launches("drivers"), 1);
    EXPECT_EQ(launches("workers"), 2);
}

TEST_F(HailoSupervisor, KeepsProgressReaderOpenUntilWorkerShutdown)
{
    check("shutdown", 1, 1);
    EXPECT_EQ(access("final-report", F_OK), 0);
}
TEST_F(HailoSupervisor, IdleReceiveCyclesKeepWorkerAliveUntilOrderlyShutdown)
{
    check("idle", 1, 1);
}
TEST_F(HailoSupervisor, ConfirmedWorkerExitReusesDriver)
{
    check("exit", 1, 2);
}
TEST_F(HailoSupervisor, UnconfirmedReplacementEscalatesToPairRestart)
{
    check("retry", 2, 3);
}
TEST_F(HailoSupervisor, StoppedWorkerForcesPairRestart)
{
    check("stall", 2, 2);
}
TEST_F(HailoSupervisor, DriverExitForcesPairRestart)
{
    check("driver", 2, 2);
}
TEST_F(HailoSupervisor, StartupWithoutProgressIsBounded)
{
    check("startup", 2, 2);
}
TEST_F(HailoSupervisor, PersistentFailuresConsumeOnlyThreeRestarts)
{
    check("exhaust", 4, 4, EXIT_FAILURE);
}
TEST_F(HailoSupervisor, LingeringEndpointPreventsDuplicateService)
{
    check("stale", 1, 1, EXIT_FAILURE);
}
TEST_F(HailoSupervisor, RefusesAnAlreadyOwnedEndpoint)
{
    std::ofstream("worker.endpoint").put('x');
    check("exit", 0, 0, EXIT_FAILURE);
}
}  // namespace

int main(int argc, char** argv)
{
    if (argc > 1 && std::string(argv[1]).find("rpi5_") == 0)
        return service(argc, argv);
    const auto* tmp = std::getenv("TEST_TMPDIR");
    if (!tmp || chdir(tmp) != 0)
        return 1;
    std::signal(SIGUSR1, stop);
    testing::InitGoogleTest(&argc, argv);
    return RUN_ALL_TESTS();
}
