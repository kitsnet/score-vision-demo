# Managed counter restart on Linux

This check starts from the independent counter built in [Chapter 3](03-lifecycle-and-logging.md). The vision repository supplied the tutorial and patch inputs at `68a9c4b11c149fbbe9f754b11d4ce639c6742a1a`. Assemble the application in its own repository. The bundle target below belongs to that repository.

## What passed

On x86_64 Debian 13 with GCC 14.2 and Bazel 8.8.2, Launch Manager started three unprivileged roles. The counter used genuine LoLa shared memory. The test sent SIGKILL only to publisher 34. Launch Manager recorded wait status 9 and activated `fallback_run_target`. After three seconds the State Manager requested `Full`. Publisher 49 started. The recovery limit was three requests per State Manager lifetime.

| Observation | Before SIGKILL | After recovery |
| --- | --- | --- |
| Publisher epoch | 806983670574 | 812306761635 |
| Sequences observed | 1–12 | 1–12 |
| Consumer PID and Linux start ticks | 35 / 80697 | 35 / 80697 |
| Cumulative successful subscriptions | 1 | 1 |

The consumer retained the Chapter 2 optional proxy. Its sole successful `Subscribe` path logs `SUBSCRIBED` immediately after storing the proxy. The loop never resets it and calls `Unsubscribe` only at shutdown. The same consumer received both epochs. State Manager also retained its PID and start ticks. SIGTERM to Launch Manager produced an orderly shutdown with exit code zero. This exercise did not test SIGSTOP, budget exhaustion or operator requests.

## Repeat the check

Use the Chapter 3 GCC workaround if needed. Build once with the updated lockfile, commit the counter sources and lockfile, then repeat the second command from a clean checkout. The repeat used the same Bazel cache. These are the commands with the local Bazel binary and Java trust store paths used here.

```sh
/tmp/bazel --output_user_root=/tmp/bzl --host_jvm_args=-Djavax.net.ssl.trustStore=/etc/ssl/certs/java/cacerts build --lockfile_mode=update --config=host --jobs=3 //deploy/lifecycle:bundle
/tmp/bazel --output_user_root=/tmp/bzl --host_jvm_args=-Djavax.net.ssl.trustStore=/etc/ssl/certs/java/cacerts build --lockfile_mode=error --config=host --jobs=3 //deploy/lifecycle:bundle
```

Use the readiness record from `ApplicationHealth`. Emit `RUN_TARGET <name>` in the State Manager callback, `SUBSCRIBED <pid>` on successful subscription and `READING <pid> <epoch> <sequence>` for each reading, all at DIAG info level. Adjust the test IDs if your inventory differs. Save this as `check.py` in the counter root.

```python
import os
import re
import signal
import subprocess
import time
from pathlib import Path

os.environ["MW_LOG_CONFIG_FILE"] = os.path.abspath("etc/logging/launch_manager.json")
log = Path("manager.log")
with log.open("w") as stream:
    manager = subprocess.Popen(
        ["./bin/launch_manager", "-c", "etc/launch_manager_config.bin"],
        stdout=stream,
        stderr=subprocess.STDOUT,
    )


def wait(condition):
    for _ in range(200):
        data = log.read_text(errors="replace")
        if "could not be set up" in data:
            raise RuntimeError("supervision")
        assert manager.poll() is None
        if condition(data):
            return data
        time.sleep(0.1)
    raise RuntimeError("timeout")


def pids(data, role):
    return list(map(int, re.findall(r"READY " + role + r" (\d+)", data)))


def readings(data):
    return [tuple(map(int, m)) for m in re.findall(r"READING\s+(\d+)\s+(\d+)\s+(\d+)", data)]


def identity(pid):
    d = Path("/proc") / str(pid)
    return (d / "comm").read_text().strip(), (d / "stat").read_text().split()[21]


try:
    before = wait(lambda d: "RUN_TARGET Full" in d and len(readings(d)) >= 12)
    (pub,) = pids(before, "publisher")
    (con,) = pids(before, "consumer")
    (state,) = pids(before, "state_manager")
    old = identity(con), identity(state)
    assert identity(pub)[0] == "publisher" and old[0][0] == "consumer"
    for role, pid, uid in [
        ("publisher", pub, 21001),
        ("consumer", con, 21002),
        ("state_manager", state, 21003),
    ]:
        assert f"READY {role} {pid} uid={uid} gid={uid} supplementary_groups=0" in before
    assert before.count("SUBSCRIBED") == 1
    epoch = readings(before)[-1][1]
    assert identity(pub)[0] == "publisher"
    os.kill(pub, signal.SIGKILL)
    after = wait(lambda d: len([r for r in readings(d) if r[1] != epoch]) >= 12)
    assert old == (identity(con), identity(state))
    assert pids(after, "consumer") == [con] and pids(after, "state_manager") == [state]
    assert after.count("SUBSCRIBED") == 1
    assert "RUN_TARGET fallback_run_target" in after and after.count("RUN_TARGET Full") == 2
    first, second = pids(after, "publisher")
    assert first != second and identity(second)[0] == "publisher"
    assert f"publisher pid: {pub} terminated while ready (unexpected), wait status: 9" in after
    data = readings(after)
    assert {r[0] for r in data} == {con}
    assert len({r[1] for r in data}) == 2
    for a, b in zip(data, data[1:]):
        if a[1] == b[1]:
            assert a[2] < b[2]

finally:
    manager.terminate()
    rc = manager.wait(timeout=15)
    print(log.read_text(errors="replace")[:20000])
    assert rc == 0
assert "Launch Manager completed with exit code value: 0" in log.read_text()
print("PASS", first, second, old, data[0], data[-1])
```

Run from the counter root in a disposable Linux container. The bundle includes `prepare.py` and the role configuration inputs. Only the installer and Launch Manager need container root for credential changes and ACLs. The default rootless Docker shared memory mount here rejected POSIX ACLs with `Operation not supported` during Alive setup. An anonymous volume at `/dev/shm` supported ACLs. It needs mode 1777 so each role can create its own LoLa objects. The volume is private to this run and removed on exit.

```sh
tarfile=bazel-bin/deploy/lifecycle/counter.tar
docker run --rm --network none --ipc none -v /dev/shm -i -w /lab \
  -v "$PWD/check.py:/check.py:ro" python:3.13-slim-trixie \
  sh -ec 'chmod 1777 /dev/shm; tar xf -; python3 prepare.py; python3 /check.py' < "$tarfile"
```

Expect a final `PASS` line. PIDs, start ticks and epochs vary between runs.
