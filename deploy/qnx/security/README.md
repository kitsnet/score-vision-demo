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

For hardware or service bring-up, use the [selective policy collection workflow](../../../docs/security.md#policy-development-for-hardware-and-services). The dedicated diagnostic image targets use the reviewed policy as their baseline.

On an enforced image, query the policy with `/opt/score-vision/lifecycle/bin/policy_exec`, actual types with `pidin -F '%a %48_ %n'`, and effective abilities with `pidin -p PID abilities`. Use `secpolmonitor -apnv` from the privileged serial console for a targeted reproduction. Include `-s` to observe successful checks. Use `slog2info` for driver startup errors. [QNX policy development](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/tuning.html) · [secpolmonitor](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/secpolmonitor.html)

For changes to the common application policy, rerun the independent autonomous deployment and supervision targets. They use genuine LoLa and cover credentials, authorization, recovery and graceful shutdown. [QNX acceptance tests](../../../docs/testing.md#autonomous-boot)
