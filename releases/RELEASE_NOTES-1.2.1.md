<!-- Author: Lukas Bower -->
<!-- Purpose: Summarize changes in Cohesix 1.2.1 since 1.2.0. -->
<!-- Copyright 2026 Lukas Bower -->

# Changes since Cohesix 1.2.0

- **Raspberry Pi 4 Ethernet console.** If a wired client disconnects mid-command, its pending command can no longer block replies to the next authenticated client. The fix is in the Pi’s GENET Ethernet driver.
- **Kernel upgrade.** The Raspberry Pi 4 and QEMU images now run seL4 17.0.0, up from 16.0.0.
- **Linux host tools.** Use `--target-profile pi4_production` when building Linux tools for the Pi 4. This selects the Pi’s timer settings and matching Python defaults. QEMU under KVM remains the default.
- **Host dependency updates.** The native tools include security fixes for TLS certificate validation, QUIC networking and the Tokio runtime.

[Full changelog from 1.2.0 to 1.2.1](https://github.com/lukeb-aidev/cohesix/compare/v1.2.0...v1.2.1)
