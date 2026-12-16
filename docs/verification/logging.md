# Logging verification across platforms

[Verification status](../status.md)

The Pi capture covers real video and a replacement estimator. The earlier tests used synthetic video and checked DataRouter access under the deployment policy. See [logging profiles](../deployment.md#logging-profiles-and-datarouter) for the current configuration.

## Application logging and DataRouter

### Raspberry Pi 5 Ethernet capture on 10 December 2026

TShark 5.0.0 on the Windows workstation decoded 2,697 verbose DLTv1 records in 238 UDP datagrams from the already deployed QNX 8 Pi 5 multimedia image. The capture spanned 23.8 seconds and covered IMX708 video, MoveNet inference, HDMI presentation and one estimator SIGKILL recovery. The Ethernet stream carried ECU `VISN` from UDP port `3491` to `239.255.42.99:3490`. These selected records are from that capture.

```text
Packet  App   Context  Decoded payload
1       CAM   DIAG     FRAME 11594404428580629923 31211 0
1       VIEW  DIAG     OVERLAY 11594404428580629923 31211 805341258826053369
51      VSM   DIAG     RUN_TARGET fallback_run_target recovery
53      VIEW  DIAG     RAW 11594404428580629923 31369 0
79      VIEW  DIAG     RAW 11594404428580629923 31450 0
81      POSE  DIAG     READY pose_estimator 1126419 uid=21002 gid=21002 supplementary_groups=0
81      VSM   DIAG     RECOVERY_REQUEST FullVision 2
82      VSM   DIAG     RUN_TARGET FullVision request
83      VIEW  DIAG     OVERLAY 11594404428580629923 31462 16019091805775080671
```

Serial checks confirmed the estimator changed from PID 909331 to 1126419. The camera, viewer and DataRouter kept their PIDs. The camera epoch stayed fixed and the resumed overlay used the replacement estimator's epoch.

The initial Windows UDP probe joined the group successfully, then its first blocking receive timed out after 1.5 seconds. On retry, `netsh interface ipv4 show joins` showed one reference to `239.255.42.99` on Ethernet 4 while the socket was open. The membership disappeared when the socket closed. The receiver got live DLTv1 datagrams with ECU `VISN`, and Windows receive metadata confirmed the incoming Ethernet adapter and destination `239.255.42.99:3490`. The original timeout did not recur in the retry.

Chipmunk CLI 0.3.0 and the portable COVESA DLT Viewer from release 2.31.1 each decoded all 2,697 records offline after adding DLT storage headers to the captured messages. The COVESA command-line PCAP import did not produce an export in the workstation test. Live UDP multicast delivery to the Chipmunk and COVESA viewers remains unverified. [Pi 5 viewer settings](../quickstart/raspberry-pi-5.md#watch-remote-diagnostics)

### Earlier Linux and QNX runs

On Linux x86_64, native and Docker standalone SIGKILL/restart passed over genuine LoLa. Docker Lifecycle passed crash recovery, initialization failure, bounded recovery and Alive Supervision. In the crash scenario the non-root DataRouter sent decoded verbose DLTv1 records from all four vision apps to the multicast listener in the container. Those records included a replacement estimator's READY. The pinned Baselibs console-recorder unit target passed with the single-write record change. The Linux Docker Lifecycle test took 109.2 seconds including all three scenarios.

The QNX x86_64 KVM autonomous deployment used genuine LoLa and the enforced immutable policy. DataRouter ran as UID/GID 21006 in `vision_datarouter_t` outside Launch Manager and registered its logging endpoint. The guest-local receiver decoded verbose DLTv1 `DIAG` from all four apps, including the replacement estimator's READY. The policy denied Camera registration of the logging endpoint and DataRouter registration of a LoLa endpoint. `secpolmonitor` had identified the non-root socket client's missing `network/jailroot` ability before the grant was added. The deployment test took 52.4 seconds and verified zero-exit shutdown. A separate KVM boot with the remote-enabled configuration and no network adapter reported readiness and rendered synchronized overlays. [Deployment](../deployment.md#logging-profiles-and-datarouter) · [DataRouter policy](../security.md#datarouter-policy)

The local QNX AArch64 cross-build passed with QNX SDP 8.0.4 and lockfile enforcement. It covered the vision apps, Launch Manager, DataRouter, both compiled Lifecycle configurations, the per-process logging configurations, policy activation helper and Logging verification targets. The final x86_64 and AArch64 builds produced byte-identical policy binaries.

## Previous dependency alignment and Logging build verification

On Linux x86_64, the C++17 vision apps, Launch Manager bundle, remote Logging client and DataRouter linked with the lockfile enforced. The client exited successfully with the default console fallback. Its symbol table included both the remote registrant and recorder factory. Unit tests and C++, Python and Starlark formatting passed. The native and Docker ITF standalone restart tests and Docker ITF managed crash recovery, initialization failure and Alive Supervision passed using typed `mw::com` over genuine LoLa.

The local QNX AArch64 cross-build passed with QNX SDP 8.0.4 and the lockfile enforced. It built the five deployment binaries, both compiled Lifecycle configurations, the security policy and activation helper, and both Logging executables. The client contained the remote registrant and recorder factory. The trusted AArch64 workflow on the previous main revision builds the deployment payload. The updated hosted target list requires a dispatch from main after merge.

The local QNX x86_64 KVM preflight and all five uncached integration targets passed with C++17, QNX SDP 8.0.4 and the lockfile enforced. The remote Logging client and DataRouter linked for QNX x86_64. The staged and autonomous tests used genuine LoLa and exercised restart, bounded initialization failure, managed recovery, enforced authorization, and all five autonomous supervision scenarios. Both autonomous tests booted the same 74,463,844-byte IFS with SHA-256 `2191bdc03a29b531c9472e28b4a2261b79bcf917d85f0c8ecbbd2047a53d47d5`. They verified the active immutable policy and zero-exit Launch Manager shutdown. The five tests totaled 208.5 s. The warm combined invocation took 225.3 s.

The serial policy observer recorded the old policy denying Lifecycle 0.11.0’s `SPAWN_SETUID` request. The final policy generated from the same managed identities compiled byte-identically for both QNX builds. The autonomous tests confirmed all four security-type and credential assignments across recovery and verified the expected authorization denials. That baseline verified the client and DataRouter builds. [Selected versions, flags and build commands](../testing.md#logging-build-verification) · [QNX authorization](../security.md#what-secpol-controls)
