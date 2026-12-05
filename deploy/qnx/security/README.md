# Autonomous QNX security policy

- [types.txt](types.txt) is the manually maintained list of types, attributes, and memberships. Review any unrestricted declarations there.
- [platform.txt](platform.txt) covers the early BSP. [lola.txt](lola.txt) defines shared LoLa rules. The files under [processes/](processes/) contain process-specific grants.
- Bazel renders Launch Manager's child credential and transition ranges from the managed entries in [identities.json](../../lifecycle/identities.json). The AArch64 policy also uses the camera and viewer IDs for multimedia credential transitions and Screen's client queries.
- Bazel calls `secpolcompile` and its licensing library from the pinned QNX SDP 8.0.5 host package. The build uses the same shared license location as the pinned C++ toolchain. The ImageFS rule stages the result at `/proc/boot/secpol.bin`.

```sh
bazel build --lockfile_mode=error --config=qnx-x86_64 //deploy/qnx/security:policy
bazel build --lockfile_mode=error --config=qnx-aarch64 //deploy/qnx/security:policy
```

A focused check of the public S-CORE integration and pinned modules found no reusable policy fragment composer. The x86_64 and AArch64 configurations resolve the same multiarch SDK archive. The Linux-host tool produces a binary policy for the selected SDP format without taking a guest CPU option. Both autonomous IFS deployments include this policy. [QNX secpolcompile](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/secpolcompile.html) · [SDK and licensing](../../../docs/testing.md#qnx-8-with-lola-in-qemu)

## Refine and verify a change

1. Rebuild and boot the enforced image. Inspect its policy ID with `/opt/score-vision/lifecycle/bin/policy_exec`; inspect actual types with `pidin -F '%a %48_ %n'`. Use `secpol -f capability -t vision_camera_t` for policy rules and `pidin -p PID abilities` for a process's effective ability set.
2. On the privileged serial console use `secpolmonitor -apnv` for a targeted reproduction. It reports rejected abilities, channel connections and path registrations with the process and type. Include `-s` to see successful checks when tracing a permission that might already be available. Stop the monitor when the action finishes. The default boot does not run a monitor, and the Lifecycle log remains bounded.
3. Exercise initial FullVision, Camera and Pose overlays, a diagnostic Control request, camera, estimator and viewer recovery, RawVision and FullVision transitions, and graceful shutdown. For boot-only failures, temporarily start the monitor just after `secpolpush` in a local diagnostic build. Use `slog2info` to inspect driver startup failures.
4. Review the operation against the pinned LoLa dispatch and Lifecycle code and the QNX ability reference. Add permissions only for required operations with the smallest supported scope. Keep development tools and negative probes out of the application permission grants.
5. Rebuild the immutable policy and rerun `//tests/qnx:deployment`, which uses genuine LoLa and checks actual denials alongside recovery and credentials.

SDP 8.0.5 also ships `secpolgenerate` for the guest. Full policy collection requires a separate local development boot where the generator runs before pushing the policy. QNX documents how to use `-u -t 100` to collect startup events and export the generated text from `/dev/secpolgenerate/policy`. Review the output against the actions above and recompile the selected rules without `-m`. The shipped image uses the reviewed immutable policy and keeps generator activity out of boot and acceptance testing. [QNX policy development](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/using_security_policies.html) · [secpolgenerate](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/secpolgenerate.html) · [secpolmonitor](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/secpolmonitor.html)

See the [authorization model](../../../docs/security.md) for role assignments, upstream references and integration limits.
