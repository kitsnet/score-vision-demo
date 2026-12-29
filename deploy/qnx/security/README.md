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

## Optional QNX diagnostics

The QEMU `//deploy/qnx:sovd_image` and Pi 5 `//deploy/qnx/rpi5:multimedia_sovd_image` targets use `:sovd_policy`. It retains the reviewed platform rules, including the Pi multimedia channels on AArch64, and extends them with the [diagnostics and gateway types](sovd/types.txt) and [gateway io-sock permissions](processes/sovd_gateway.txt). Declare both LoLa participants before `lola.txt`. With the opposite order, the policy compiled but the observer could not start its LoLa endpoint. The policy stays immutable. Launch Manager receives no additional transition or credential grants. The [managed diagnostics scenario](../../../docs/testing.md#sovd-build-verification) checks credentials, authorization and recovery in a fresh KVM guest.

## Pi 5 policy composition

[BUILD.bazel](BUILD.bazel) adds the [board services](processes/rpi5_board.txt), [I²C](processes/rpi5_i2c.txt), [DRM](processes/rpi5_drm.txt), [Screen](processes/rpi5_screen.txt) and [Sensor](processes/rpi5_sensor.txt) rules to the common inputs. The three multimedia services share a [RAM mapping rule](processes/rpi5_multimedia.txt) and [credential transitions](processes/rpi5_credentials.txt.in) rendered from the role identities.

| Pi payload | Compiled `secpol.bin` | Additional baseline for `secpolgenerate -S` | Collector configuration |
| --- | --- | --- | --- |
| Synthetic or multimedia | `:policy` | None | None |
| Multimedia collection | `:policy` | `:collection_policy` | [Multimedia](collection/multimedia.cfg) |
| Hailo probe | `:policy` | `:policy` | [Hailo](collection/hailo.cfg) |
| Live Hailo collection | `:policy` | `:hailo_live_policy` | [Hailo](collection/hailo.cfg) |
| Live Hailo enforced | `:hailo_enforced_policy` | None | None |

Use the [runtime channel labels](processes/rpi5_channels.txt) everywhere except multimedia collection. Its [alternate attachment and connection rules](collection/channels.txt) let Screen and Sensor keep their creator labels. Both live Hailo policies add the [estimator connection](processes/rpi5_hailo_live.txt). Only the enforced one includes the reviewed [driver and worker grants](processes/rpi5_hailo.txt).

The policy sources are modular by service. The compiled policies still cover groups of deployments. The x86_64 build includes the Pi SSH rules, and the synthetic Pi build includes multimedia grants. The corresponding services do not start on those targets. Removing those grants would change authorization and needs separate validation.

## Refine and verify a change

For hardware or service bring-up, use the [selective policy collection workflow](../../../docs/security.md#policy-development-for-hardware-and-services). The dedicated diagnostic image targets use the reviewed policy as their baseline.

On an enforced image, query the policy with `/opt/score-vision/lifecycle/bin/policy_exec`, actual types with `pidin -F '%a %48_ %n'`, and effective abilities with `pidin -p PID abilities`. Use `secpolmonitor -apnv` from the privileged serial console for a targeted reproduction. Include `-s` to observe successful checks. Use `slog2info` for driver startup errors. [QNX policy development](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/tuning.html) · [secpolmonitor](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/secpolmonitor.html)

For changes to the common application policy, rerun the independent autonomous deployment and supervision targets. They use genuine LoLa and cover credentials, authorization, recovery and graceful shutdown. [QNX acceptance tests](../../../docs/testing.md#autonomous-boot)
