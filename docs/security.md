# Unix and LoLa authorization

This is the authorization baseline for the development deployment. The QNX image retains its development serial console and isolated SSH configuration. The privileged ITF observer uses those credentials to read logs and images, stage test probes and inject faults.

## Identities and service access

[identities.json](../deploy/lifecycle/identities.json) supplies the managed Unix IDs for the Launch Manager FlatBuffer, the LoLa allowlists, viewer directory ownership, diagnostic control and test assertions. Launch Manager retains UID/GID 0. QNX applies numeric IDs directly and the image's inherited system accounts use other numbers. No login accounts are created for the numeric roles. Linux bundle preparation checks for an existing account or group with any of the allocated IDs.

| Role | UID | GID | LoLa application ID |
| --- | ---: | ---: | ---: |
| Camera provider | 21001 | 21001 | 11001 |
| Pose estimator | 21002 | 21002 | 11002 |
| Pose viewer | 21003 | 21003 | 11003 |
| Launch Manager | 0 | 0 | 11004 |
| Vision State Manager | 21004 | 21004 | 11005 |
| Diagnostic Lifecycle control | 21005 | 21005 | 11006 |

| Service | Provider | Consumers |
| --- | --- | --- |
| Vision/Camera | Camera provider | Pose estimator, pose viewer |
| Vision/Pose | Pose estimator | Pose viewer |
| Lifecycle Control | Launch Manager | Vision State Manager, diagnostic Lifecycle control |

The IFS receives deterministic service IDs. The managed Linux bundle and manual QNX integration generate randomized IDs with the same authorization matrix. Direct Linux development and standalone restart tests use randomized IDs and the shell user's UID. LoLa application IDs remain stable across both modes and independent of Unix credentials. Role manifests include only the instances each role needs. A process can supply its own manifest, so service authorization depends on the IPC objects and provider identity checks.

## Implementation in the pinned releases

- Launch Manager 0.10.1 forks, applies scheduling and resource limits, calls `setgid`, `setgroups`, and `setuid`, then changes directory and execs the component. An empty supplementary list clears inherited groups. Changing credentials and signalling differently owned children require privilege. QNX uses the same launch path with platform-specific group and security-type calls. [Process launcher](https://github.com/eclipse-score/lifecycle/blob/v0.10.1/score/launch_manager/src/daemon/src/process_group_manager/details/process_launcher.cpp)
- LoLa accepts `"permission-checks": "strict"`. The skeleton applies `allowedConsumer` as per-UID ACLs to its shared-memory resources, granting read access to event data and read/write to control data. The proxy opens the objects and verifies their owner against `allowedProvider`. Strict mode removes the permissive fallback for absent permission lists. Method setup also checks the connecting UID against the service's consumer list. Lifecycle Control uses the same LoLa binding. [Skeleton memory manager](https://github.com/eclipse-score/communication/blob/2b964fd93436b59839c017822fefbc9138083298/score/mw/com/impl/bindings/lola/skeleton_memory_manager.cpp) · [Proxy checks](https://github.com/eclipse-score/communication/blob/2b964fd93436b59839c017822fefbc9138083298/score/mw/com/impl/bindings/lola/proxy.cpp) · [Method connection handling](https://github.com/eclipse-score/communication/blob/2b964fd93436b59839c017822fefbc9138083298/score/mw/com/impl/bindings/lola/messaging/message_passing_service_instance.cpp)
- `OfferService` has no `allowedProvider` UID check. Discovery can return a foreign offer before the proxy rejects the shared-memory owner. An unauthorized offer can still reserve resources and disrupt availability. The provider test offers the same isolated service first as its legitimate provider and then as a different role. A trusted proxy must accept the first owner and reject the second.
- The QNX message transport uses `resmgr_attach` to register each LoLa endpoint in the path manager. The ordinary non-root domain denied this operation in the boot test. The deployment uses QNX `on` to grant the inheritable `pathspace` ability to the Launch Manager subtree and the diagnostic client. This grant allows registrations beyond the LoLa endpoints until it can be narrowed with policy. [QNX dispatch engine](https://github.com/eclipse-score/communication/blob/2b964fd93436b59839c017822fefbc9138083298/score/message_passing/qnx_dispatch/qnx_dispatch_engine.cpp) · [QNX abilities reference](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/abilities_reference.html)

## Filesystem and shared resources

The IFS owns executables, libraries and immutable configuration as root. The root-owned runtime directory is traversable by the children. Its process records and bounded lifecycle logs are owner-only. The viewer owns its mode-0700 render directory and creates the temporary PPM there before renaming it over the live image. The other roles have no deployment-owned output directories.

The QNX6 discovery root and intermediate directories use mode 0755 and root ownership. LoLa's final search directory must have mode 0777. A sticky bit changes the mode and LoLa can attempt to reset it. The shared partial-restart marker directory also requires mode 0777. Restricting writes at the intermediate levels prevents additional service directories in the autonomous tree, while access to discovery leaves and markers still permits interference. The separate random-ID fixture lets LoLa create its own service directories. The OS owns the POSIX shared-memory namespace and LoLa owns the service object lifecycle, including reuse during partial restart. [Discovery path creation](https://github.com/eclipse-score/communication/blob/2b964fd93436b59839c017822fefbc9138083298/score/mw/com/impl/bindings/lola/service_discovery/flag_file.cpp)

## Validation and follow-up

The tests use `pidin users` on QNX and `/proc/PID/status` on Linux alongside the application's readiness record. The QNX ITF observer stages a separate probe and verifies its UID, GID and group list before a test. It checks denial of filesystem operations and signal 0, proxy rejection against an active legitimate service and refusal to connect to Lifecycle Control with the diagnostic manifest. Positive controls include valid overlays, same-identity signal checks, viewer writes, diagnostic transitions and proxy acceptance of isolated legitimate offers. See the [verification status](status.md) for actual runs.

For secpol, assign distinct process types for Launch Manager and each role, and verify those types after recovery. Restrict channel connections, namespace registrations, signals, process inspection and access to privileged resource managers. Evaluate shared-memory creation, attachment and discovery entries against the service matrix. Limit Launch Manager's credential, scheduling and signalling abilities to what the managed processes require, and replace the inherited broad `pathspace` grant with scoped endpoint access. [QNX security policies](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/security_policies.html)
