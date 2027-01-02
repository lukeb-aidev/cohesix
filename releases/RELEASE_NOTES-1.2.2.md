<!-- Author: Lukas Bower -->
<!-- Purpose: Summarize the Cohesix 1.2.2 patch since 1.2.1. -->
<!-- Copyright 2027 Lukas Bower -->

# Changes since Cohesix 1.2.1

- **Raspberry Pi 4 USB keyboards.** The USB driver now watches for a stalled transfer after the keyboard starts sending periodic reports. It checks for a late response before attempting recovery and can rediscover a reconnected keyboard without restarting the Pi.
- **Keyboard diagnostics.** The console reports a stalled keyboard and clears the ready indicator when the device stops responding.
- **Dependency updates.** This patch updates the SwarmUI desktop runtime and libraries used for data handling and signature verification. SwarmUI keeps its existing application permissions.
