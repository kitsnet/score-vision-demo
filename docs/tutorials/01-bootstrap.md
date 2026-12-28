# 1. Bootstrap the repository

Choose a set of S-CORE modules that have been integrated together. Use Bazelisk to select a Bazel release, and Bzlmod, Bazel's external module resolver, to fetch modules and lock the result. A registry provides metadata for released modules. An override selects an exact source commit when a release does not match the baseline.

Use [SCRAMPLE](https://github.com/eclipse-score/scrample) as a small upstream example of module setup and [Reference Integration's known-good baseline](https://github.com/eclipse-score/reference_integration/blob/0e030f9f0857744d539d9d08907354a851b13b68/known_good.json) to select compatible modules. This independent counter uses the November Communication, Baselibs and Logging pins. The vision demo has since moved to newer releases. It adds Lifecycle, QNX and test modules only when those chapters need them. [Demo module configuration](../../MODULE.bazel)

## Create the directory and build inputs

On x86_64 Linux, use the system C++ compiler, Git, Python 3 and Bazelisk (`bazel` in the examples). From an empty parent directory:

```sh
mkdir score-counter
cd score-counter
git init
mkdir -p interfaces apps/publisher apps/consumer config
printf '%s\n' '/bazel-*' '/build/' > .gitignore
printf '%s\n' 8.8.2 > .bazelversion
```

Name your new Bazel module and create the files below. The S-CORE registry comes first, with the Bazel Central Registry as a fallback. This host setup selects regular shared memory and a stub tracing library. The LoLa implementation itself is the upstream one.

### `MODULE.bazel`

```starlark
module(name = "score_counter", version = "0.1.0")

bazel_dep(name = "rules_cc", version = "0.2.26")
bazel_dep(name = "score_baselibs", version = "0.2.21")
bazel_dep(name = "score_communication")
bazel_dep(name = "score_logging", version = "0.2.9")

git_override(
    module_name = "score_communication",
    remote = "https://github.com/eclipse-score/communication.git",
    commit = "5fb9ce19b40dd745232ebbf379f766f0b9d4ed20",
)
```

### `.bazelrc`

```text
common --registry=https://raw.githubusercontent.com/eclipse-score/bazel_registry/main/
common --registry=https://bcr.bazel.build
build:counter --@score_communication//score/memory/shared/flags:use_typedshmd=False
build:counter --@score_baselibs//score/analysis/tracing/generic_trace_library:implementation=@score_baselibs//score/analysis/tracing/generic_trace_library/stub_implementation
build:host --config=counter
build:host --cxxopt=-std=c++17
build:host --cxxopt=-Wno-error=deprecated-declarations
build:host --cxxopt=-Wno-error=mismatched-new-delete
```

## Check the workspace and lock the build

Create a root `BUILD.bazel` with `exports_files(["MODULE.bazel"])`. Then check that Bazel recognizes the workspace.

```sh
bazel query --lockfile_mode=update //:MODULE.bazel
```

Expect `//:MODULE.bazel`. Build the targets in Chapter 2 to exercise the actual middleware dependency graph. Check the build output for version resolution warnings. Bazel can select a higher transitive version when another module requires one. Commit the generated `MODULE.bazel.lock` after that build, then repeat with `--lockfile_mode=error`. Re-resolve and review intentionally when adding chapters.

Keep event contracts in `interfaces/`, private code in `apps/<role>/`, and application manifests or their generator under `config/`. Later chapters add `deploy/lifecycle/`, `deploy/qnx/` and `tests/`. Give the module and roles names that describe your application. Shared code can move into a library when a second caller needs it.

If module resolution fails, read the first missing module or fetch error. Check registry order, the Bazel version, and whether the selected upstream baseline uses a root override that you need to bring across. Bazel applies root overrides from your module. Compare the exact version request before adding one. For example, a missing `rules_boost` version in an older baseline is a registry and baseline diagnosis, with the fix determined by the pin you actually selected. Check access to upstream Git and the registry before changing pins in response to a download error.

> **Codex task:** Create the small Bazel root from this baseline and show the resolved module versions. Put the pins and lockfile in Git. Ask before widening the dependency set beyond the counter.

Continue with [typed communication](02-communication.md).
