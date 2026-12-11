<!-- Author: Lukas Bower -->
<!-- Purpose: Describe the 1.2.1 maintenance changes, installation choices and qualification status. -->
<!-- Copyright 2026 Lukas Bower -->

# Cohesix 1.2.1

This maintenance candidate updates Cohesix's seL4 and host dependencies and
repairs wired console recovery on the Raspberry Pi 4.

- The GENET console retires a disconnected TCP session's pending command wait.
  This restores independent receive progress so a later authenticated
  connection can proceed after the old session disappears.
- The selected target builds use seL4 17. Host dependencies include TLS, QUIC
  and Tokio security updates, and native Linux tools bind to the selected
  generated profile.
- The Python SDK, NeMo kit and SwarmUI app select version 1.2.1. Use the
  matching host and target bundle, and verify its `MANIFEST.sha256` before use.

The Mac and Linux ARM64 archives contain the corresponding host tools, QEMU
image, and Python wheel. The Pi 4 archive contains the SD image and requires a
matching host archive for operation. Signed native installers are separate
host downloads. Follow the Quickstart included with your release.

Canonical pressure, physical Pi and package qualification remain in progress.
The 1.2.0 release records retain the results and identities for that release.
