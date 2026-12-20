# Quantum Android runner

Use a dedicated disposable Ubuntu 24.04 x86_64 machine, not a personal PC or a machine containing secrets. Public repositories should not expose persistent self-hosted runners to untrusted code. Prefer an isolated ephemeral runner and restrict job access to trusted maintainers. Target 64 GiB RAM and at least 500 GiB free build storage; more may be needed.

1. Run `bash android/prepare-runner.sh` as a normal user with sudo access.
2. In repository Settings > Actions > Runners, register a Linux x64 runner with the custom label `quantum-android`, following GitHub's instructions. Keep registration tokens private.
3. Use the Android Build workflow on `android-x86_64` with `full_build: true`. Manual dispatch requires the workflow to exist on the default branch as well; a maintainer must approve that addition before dispatch.
4. Check logs and the generated source lock. The current build entrypoint builds platform targets only; ISO packaging and boot verification are separate unfinished work. No release should be published before those checks pass.

The runner is not provisioned by this repository. Do not register a personal computer merely to satisfy CI.
