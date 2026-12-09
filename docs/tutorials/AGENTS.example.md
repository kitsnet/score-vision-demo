# Example AGENTS.md for an S-CORE integration

Copy the instructions below to the new repository's root and replace names, target paths and permissions with the maintainer's actual choices. Document the approved device and access route separately from credentials.

- Read the README, architecture notes and verification status before changing code. Use these files and reviewed PRs as engineering memory. Keep the task objective, acceptance criteria and relevant upstream baseline in the repository.
- Use Bazel with Bzlmod. Start from the agreed S-CORE baseline, keep modules external, and check in the resolved lockfile. Explain a pin, override or patch in the same change.
- Keep one executable per role and shared event contracts in `interfaces/`. Use typed `mw::com` over LoLa. Keep middleware sample ownership short and buffer sizes bounded. Give each application a stable manifest ID and derive managed permissions from one identity inventory.
- Keep local initialization, service availability, and supervision distinct. Report readiness after local setup and Alive after completed loop work, including a healthy idle iteration. Keep recovery bounded. Use S-CORE logging for diagnostics.
- Test portable logic without middleware and process interaction with genuine LoLa. Test standalone provider replacement, managed process crashes, and supervision expiry independently. Record the revision, commands, transport, accelerator, image digest where relevant, and observed result.
- Reuse approved local build and test access and prior evidence for unaffected behavior. Use only the maintainer-designated target and agreed serial and fault operations. Pause for approval before installing, enabling or exposing network-facing software or changing boot recovery, privilege grants or licensed resource distribution. The maintainer handles physical changes and visual acceptance unless separately agreed.
- Develop on a task branch and use a draft PR. Keep licensed inputs and credentials out of Git and public artifacts. Separate trusted package publication and status writing from candidate execution. The maintainer approves merges after the current candidate meets the required checks.
