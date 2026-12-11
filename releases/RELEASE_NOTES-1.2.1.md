<!-- Author: Lukas Bower -->
<!-- Purpose: Describe the Cohesix 1.2.1 maintenance changes, installation options and measured performance. -->
<!-- Copyright 2026 Lukas Bower -->

# Cohesix 1.2.1

Cohesix 1.2.1 updates the target to seL4 17 and fixes wired console recovery on Raspberry Pi 4. When a TCP client disconnects while a command is pending, the GENET driver now lets a later authenticated session receive responses. The native tools also include TLS, QUIC and Tokio dependency updates.

### Installation

- **Apple Silicon Mac** — Use the signed and notarized `Cohesix-1.2.1-MacOS.pkg` installer, or extract the macOS archive for the portable tools and Quickstart.
- **ARM64 Linux** — Install the controller and SwarmUI Debian packages. Verify `installers.json.asc` against `installers.json` with the published Debian key, then compare each package hash with the manifest. The publisher fingerprint is `6840 71A2 AF49 8008 930C F6AE EBB8 ECC4 9397 F8C2`.
- **Raspberry Pi 4** — The Pi archive contains the whole-card SD image. Pair it with a 1.2.1 host archive. The included Quickstart covers card writing, first-boot network setup and authenticated console access.

### Performance compared with 1.2.0

On the same Jetson and directly connected Pi, two 1.2.1 RAM boots delivered 106.58 and 125.68 requests/s. The December 1.2.0 SD control delivered 99.31 requests/s. PING p95 was 10.261 and 10.061 ms for 1.2.1 and 10.055 ms for the control. Both releases missed the historical Mac thresholds on this setup.

On the same Jetson under KVM, median successful throughput increased 6.74% at medium load and 6.66% at high load. Medium-load p99 rose from 3.438 s to 3.545 s. High-load p99 fell from 5.855 s to 5.369 s. All 43,346 operations succeeded across the eight measured runs. These figures describe the tested workloads and hosts. The strict executable-Worker high-pressure qualification remains open.

The distributed archives and both native installer sets passed the five-part release factory verification. The Pi 4 booted from the read-back SD card, saved its wired DHCP settings, and accepted the packaged client over Ethernet. Each target image uses build-time evaluation credentials. Private deployments require their own provisioned image.

The Worker fault-class mismatch was recorded on earlier candidate `caed3038`. Each of the four matched KVM performance runs on final candidate `37593926` recorded 256 READY Workers and zero Worker fault or teardown records. Those runs did not exercise the deliberate fault check. Release owner Lukas Bower accepted that remaining uncertainty for 1.2.1.
