# 3. Manage startup, supervision and recovery

Add S-CORE Lifecycle so the counter comes up in a defined state and can recover a failed publisher. Launch Manager starts components and observes readiness and progress. Run Targets describe which set of components should run. A small State Manager decides whether and when to leave the degraded state.

Follow [Reference Integration's Drive Replay](https://github.com/eclipse-score/reference_integration/tree/main/showcases/drive_replay) for State Manager control and the [pinned Lifecycle package](https://github.com/eclipse-score/bazel_registry/tree/main/modules/score_lifecycle/0.11.0) for schema and Bazel integration. The [vision Launch Manager configuration](../../deploy/lifecycle/launch_manager_config.json) shows the v2 schema with supervision. [Demo health supervision](../health-supervision.md)

## Add dependencies and managed application code

1. Add `score_lifecycle` 0.11.0, `rules_pkg` 1.2.0 and `rules_python` 1.9.0 to `MODULE.bazel`. Use the 3.12 Python toolchain declarations in the [reference module](../../MODULE.bazel) for generators. For the demo's C++17 setup, copy the [Lifecycle patches](../../deploy/lifecycle/patches/) with their `BUILD.bazel`, preserve the local `single_version_override` stanza, and set `build:counter --@score_lifecycle//config:use_cout_log=true`. The console compatibility patch is relevant to that setting. The other Lifecycle patches preserve error and cause reporting used in the later acceptance checks. Take the Baselibs console-record patch and override if the same log is shared across roles.
2. Create `libs/application/health.h` and a private Bazel library using the [health implementation and dependencies](../../libs/application/). Adapt `ApplicationHealth`, using `COUNTER_MANAGED` and an agreed interval such as `COUNTER_ALIVE_INTERVAL_MS=250`. Keep the Alive object on the reporting thread. Use the same component names in C++ and the JSON. Call `score_mw_lifecycle_report_running()` after local setup and before waiting for a peer or a sample slot. Call `ReportAlive()` after a completed loop iteration, rate-limited to the interval. An empty consumer poll counts as progress. Keep the health calls inactive for direct shell runs.
3. Create `apps/state_manager/{BUILD.bazel,main.cpp}`. Add `@score_lifecycle//score/launch_manager:control_cc` and the health and Logging dependencies. Adapt the [control connection and recovery loop](../../apps/vision_state_manager/main.cpp), dropping the vision status publisher and frame timing. Initialize the control manifest via `InitializeRuntime`, create `ILmControl` for `StateManager/LaunchManager/Instance`, wait for the connection and record Run Target activations through the callback. Keep callback state alive until after the client is destroyed. On a settled automatic fallback, schedule a delayed request for `Full`, recheck the active target before requesting it, and bound attempts for each State Manager lifetime. Check for `fallback_run_target` in both the activation callback and the active target query. Its dependency `Degraded` describes which processes remain running. An explicit `Degraded` request must stay in effect.

### GCC 14 console logging

If GCC reports an ambiguous `operator<<` for `RunTargetActivationSource` in `lm_control_impl.hpp`, append this hunk to the end of the counter copy of `deploy/lifecycle/patches/cxx17_console_log.patch`. It prints the numeric source in one debug record. The callback still receives the typed source.

```diff
@@ -456,4 +457,4 @@
         LM_LOG_DEBUG() << "LmControl: activation_result received: run_target=" << sample->activated_run_target
-                       << "source=" << sample->activation_source;
+                       << "source=" << static_cast<unsigned>(sample->activation_source);
         if (!callback)
         {
```

## Describe and package the deployment

Create `deploy/lifecycle/identities.json` with UID, GID, security type and short log ID for `publisher`, `consumer`, `state_manager` and any separate operator client. Reserve distinct unprivileged UIDs and GIDs available in your development environment. The LoLa application IDs (12001, 12002 and new IDs for control roles), OS IDs and log IDs are separate namespaces. Derive their use consistently from the inventory. Give each managed role only its own configuration and required access.

Adapt `config/generate.py` to take publisher and consumer UIDs from that inventory instead of the invoking UID for managed builds. Give the State Manager a separate manifest derived from `@score_lifecycle//score/launch_manager:example_com_config`. Keep the service ID and numeric instance ID identical in both manifests. Preserve the two different instance specifiers from the template.

| File | Instance specifier | Access |
| --- | --- | --- |
| `etc/mw_com_config.json` | `LaunchManager/StateManager/Instance` | Launch Manager provides the control service. |
| `etc/state_manager.json` | `StateManager/LaunchManager/Instance` | State Manager consumes it through `ILmControl`. |

On Linux, set `allowedProvider.QM` to `[0]` for the privileged Launch Manager and `allowedConsumer.QM` to the authorized control client UIDs in both strict bindings. Keep the counter data endpoint restricted to the unprivileged publisher and consumer. Adapt the [managed manifest builder](../../deploy/lifecycle/manifests.py) for the control endpoint and the [Linux installer](../../deploy/lifecycle/prepare.py) for directory permissions. Keep shell-run manifests unprivileged.

Create `deploy/lifecycle/launch_manager_config.json`. Start with the v2 schema defaults in the reference. Set `bin_dir` for the unpacked bundle (`/proc/self/cwd/bin` on Linux), give each component its own binary and manifest argument, and set `sandbox.uid`, `sandbox.gid` and an empty `sandbox.supplementary_group_ids` list from your inventory. Use the `Reporting_And_Supervised` profile and `Running` readiness. With a 2000 ms supervision window, 250 ms reports leave room within a window of 1–12 indications. Specify the policy for missed windows and lifecycle timeouts in your configuration.

The target section of that JSON can start here:

```json
{
  "run_targets": {
    "Full": {"depends_on": ["publisher", "consumer", "state_manager"]},
    "Degraded": {"depends_on": ["consumer", "state_manager"]},
    "Off": {"depends_on": [], "transition_timeout_ms": 6000}
  },
  "initial_run_target": "Full",
  "fallback_run_target": {"depends_on": ["Degraded"]}
}
```

Add `deploy/lifecycle/BUILD.bazel`. In each of the three application `cc_binary` rules, set `visibility = ["//deploy/lifecycle:__pkg__"]` so this package can collect the executables. Declare the generated platform JSON as an input to `launch_manager_config` and package the compiler output (here `:config_lm_bin`). Include all three executables and `@score_lifecycle//score/launch_manager:launch_manager` in a `pkg_tar(name = "bundle", out = "counter.tar", ...)` with `bin/` and `etc/` mappings. Include the manifest generator or Linux bundle preparation script in the bundle. Keep a working directory with access to the manifest and log paths the configuration provides.

```starlark
load("@score_lifecycle//:defs.bzl", "launch_manager_config")

launch_manager_config(
    name = "config",
    config = "launch_manager_config.json",
)
```

## Bring up console logging and verify behavior

Replace the counter's test prints with `score::mw::log` calls and add the direct dependency `@score_baselibs//score/mw/log`. Put stable records such as `READY`, `SUBSCRIBED`, `READING` and `RUN_TARGET` under the `DIAG` context. Include role, PID, epoch and sequence where they apply. Generate one file per role under `etc/logging/` and pass its location in `MW_LOG_CONFIG_FILE`. A console file can start with `{"appId":"PUB","appDesc":"Counter publisher","logLevel":"kWarn","logMode":"kConsole","contextConfigs":[{"name":"DIAG","logLevel":"kInfo"}]}`. Add optional DataRouter later as its own Logging process, with its own identity, and confirm the Run Targets work when it is absent. [Logging generator and profiles](../../deploy/lifecycle/generate_logging_config.py) · [DataRouter setup](../deployment.md#logging-profiles-and-datarouter)

For a bundle that installs the adapted generator as `prepare.py` (it creates `etc/` manifests and arranges role access), run in a disposable Linux environment approved for credential transitions:

```sh
bazel build --lockfile_mode=update --config=host //deploy/lifecycle:bundle
bundle=$(mktemp -d)
tar -xf bazel-bin/deploy/lifecycle/counter.tar -C "$bundle"
cd "$bundle"
sudo python3 prepare.py
sudo env MW_LOG_CONFIG_FILE="$PWD/etc/logging/launch_manager.json" \
  ./bin/launch_manager -c etc/launch_manager_config.bin
```

Confirm the two roles reach readiness with their assigned credentials and that a stalled or absent publisher leaves a healthy consumer. Use the recorded PID of this run's publisher for two separate exercises. With SIGKILL, expect an unexpected exit, fallback, a replacement publisher and a new epoch on the same consumer. From a fresh healthy run, use SIGSTOP and confirm native Alive expiry, manager-initiated termination and recovery. Verify orderly shutdown and the exhausted-budget path. If startup stalls, check the resolved configuration, executable and manifest paths, credentials, then the readiness callback. For false supervision failures, compare completed loop work with the report window before tuning the timeout.

> **Codex task:** Add a test for each cause and assert the unchanged consumer PID and a new publisher epoch. Document the permitted fault operations and the recovery budget before testing.

The [independent Linux check](linux-counter-restart.md) covers managed startup, publisher SIGKILL, recovery on the original subscription and shutdown. SIGSTOP and budget exhaustion remain exercises.

**Linux checkpoint.** After publisher recovery, compare the consumer PID, subscription count and publisher epoch with the values before the crash. The same consumer should receive a new epoch through its original subscription. Shut down Launch Manager and check for a clean exit. This completes the Linux route. To deploy the same counter on a second platform, continue with [virtual QNX](04-virtual-qnx.md).
