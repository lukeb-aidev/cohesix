<!-- Copyright 2026 Lukas Bower -->
<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Purpose: Define the reproducible macOS Apple Silicon host toolchain and external seL4 build contract. -->
<!-- Author: Lukas Bower -->

# Toolchain Setup — macOS 26 on Apple Silicon

macOS 26 on Apple Silicon is the primary Cohesix development host. This guide
installs host dependencies and explains how the current tree consumes, but does
not vendor, upstream seL4 build outputs.

## M28c Apple integration host

M28c additionally targets macOS 27 with Xcode 27 and its public macOS 27 SDK.
The feasibility host observed macOS 27.0 build `26A428`, Xcode 27.0 build
`27A266a`, an Apple M4 with 24 GiB unified memory and `en_AU` locale. XcodeGen
2.44.1 generates the local extension project from
`apps/swarmui/native/apple/project.yml`; its output is ignored. The Swift
package provides the actual-device capability probe and focused checks:

```bash
swift test --package-path apps/swarmui/native/apple
swift run --package-path apps/swarmui/native/apple CohesixPlatformProbe
swift run --package-path apps/swarmui/native/apple CohesixAssistanceProbe
xcodegen generate --spec apps/swarmui/native/apple/project.yml
xcodebuild -project apps/swarmui/native/apple/SwarmUIApple.xcodeproj \
  -scheme SwarmUIIntents -configuration Release \
  -derivedDataPath out/m28c/DerivedData CODE_SIGNING_ALLOWED=NO build
```

The selected `macos-desktop` package inventory now requires the extension's
Mach-O, Info.plist and both extracted App Intents metadata files. Pass the
Release `SwarmUIIntents.appex` directory to
`scripts/install/stage_swarmui.py --apple-extension-dir`. The extension needs
its sandbox, outbound network and shared Keychain access-group entitlements;
the parent app needs the same Keychain group while remaining outside the App
Sandbox. A matching Apple provisioning profile is required for the restricted
Keychain entitlement. Exact macOS development profiles for the parent and
extension now authorize their bundle IDs and the shared Keychain group; the
canonical development-signed app verifies and launches. A disposable
provisioned app/extension identity pair wrote, read and deleted one shared
Keychain item. The installed SwarmUI later enrolled a delegated connection;
its extension started, inspected and canceled selected service work on a
private KVM reference. Apple's macOS App Intents actions
appear in Shortcuts, but automatic App Shortcuts and the SiriKit capability
are unavailable on Mac. A user creates a Shortcut for the approved action;
spoken Siri is optional and outside the M28c developer gate.

The selected direct-distribution path is Developer ID Application signing
with hardened runtime. `scripts/install/sign_swarmui_macos.py sign --app <absolute-staged-app> --team-id <team> --identity-sha1 <Developer-ID-SHA1> --app-profile <absolute-app-profile> --extension-profile <absolute-extension-profile> --state-dir <new-evidence-dir>` validates and
embeds exact Apple provisioning for both bundle IDs, then signs the extension
and app with the same Keychain group. `sign-development` uses the same profiles
and an Apple Development identity for installed feasibility checks. The
`notarize` phase takes `--notary-profile`
instead of `--identity-sha1`, submits the exact archive with `notarytool`,
checks Apple's acceptance log, staples and assesses the app. Provision the
certificates, profiles and notary credential outside the repository. The
provisioned development signature and the earlier diagnostic Developer ID
qualification are recorded in the M28c feasibility record. The final
`canonical-stage-12` app and extension passed exact-profile Developer ID
signing, Apple notarisation submission
`b14be979-3330-4770-94f1-73fce245bf6e`, stapling and Gatekeeper. Installed
readback at `~/Applications/SwarmUI-M28c-Build2.app` matched the signed binary
hashes; [the completion record](audit/M28C_COMPLETION_RECORD.md) retains the
proof limits and selected local workbench result.

For the local Metal workbench, install the pinned optional Python
extra in a separate Apple Silicon environment:

```bash
python3 -m venv out/m28c/mlx-venv
out/m28c/mlx-venv/bin/python -m pip install -e 'tools/cohesix-py[apple-mlx,dev]'
PYTHONPATH=tools/cohesix-py out/m28c/mlx-venv/bin/python -m pytest -q tools/cohesix-py/tests/test_mlx_native.py
```

`cohesix.mlx_native.MlxSelection` accepts absolute local model/data directories,
their `tree_digest` values and a selected Metal memory limit. `infer`,
`train_lora` and `evaluate_heldout` require the pinned Apple GPU runtime and
return bounded artifact, device and resource observations. The four-step
diagnostic result is in the [component record](audit/M28C_MLX_COMPONENT_RECORD.md).
The installed SwarmUI Local MLX panel selects that Python runtime and a
private `cohesix.mlx_workbench` JSON profile, then invokes bounded inference
and held-out evaluation without a shell. Its results are local observations.
Milestone 28c1 owns Cohesix ticket admission, durable phase custody,
canary and rollback before these primitives are an accepted release path.

The optional vMLX compatibility host has `/Applications/vMLX.app` 1.6.65,
bundle `net.vmlx.app`, with bundled engine commit
`22f9c77711fb580df32f4d40bbaea989c2d5421b`. Its app gateway was
observed on loopback `127.0.0.1:8080` with zero loaded backends. A separate
bundled-engine smoke served the local M28c model on loopback port 18080 and
returned one chat response. vMLX repaired the scratch model's safetensors
alignment before loading: SHA-256 changed from
`989e3ef746b41999ca096055a60c87057b8e842824253391bc0d9ed8dfc6936e`
to `61840936148403ac34b1dd9a8e7eb71eade5d898587b158914c65e7b36113f60`.
Use an immutable enrolled source and a disposable model copy for future
compatibility checks; that detached smoke does not qualify the model or an
accepted Cohesix release lifecycle.
The focused `cohesix.vmlx_compat.VmlxClient` reached the bundled engine on a
separate loopback port and returned a bounded local response while exposing
only prompt/output digests as evidence. It requires an exact served model ID,
rejects redirects and tool calls, and never submits a Cohesix job. The copied
model's SHA-256 was unchanged during that second test. Run
`python3 -m pytest -q tools/cohesix-py/tests/test_vmlx_compat.py` for its
pure refusal checks. The later instruction-adapter frozen four-answer
compatibility result is recorded in the M28c MLX component record; admitted
generation and governed rollback acceptance move to `m28c1-vmlx-live`.
The same installed app's `vmlx-serve` entrypoint is SHA-256
`6ae7d9f0b5db2035b623fc0cacecc3f572bc46db18b69cc8fd611f71b0c2ac7d`.
The optional `cohesix.vmlx_runtime.VmlxSession` verifies this entrypoint and
the app signature, stages an exact local model in a private disposable copy,
binds a loopback process and rechecks its repaired model bytes across each
bounded request. A diagnostic session succeeded with the fused M28c adapter;
its local generation label is not a Cohesix admission or accepted deployment.

See the [Glossary](GLOSSARY.md) for Cohesix-specific build and evidence terms.

## Supported toolchain

| Component | Current contract | Source of truth |
| --- | --- | --- |
| Rust | 1.97.1 minimal profile, `rustfmt`, `clippy`, `aarch64-unknown-none` | `rust-toolchain.toml` |
| Host packages | Xcode Command Line Tools, Git, CMake, Ninja, LLVM 17, CPython 3.13, QEMU, coreutils, GNU `cpio`, `jq`, protobuf, `repo`, GNU make, OpenSSL 3, `pkgconf`, and ripgrep | `toolchain/setup_macos_arm64.sh` |
| AArch64 compiler | Official Arm GNU Toolchain 15.2.Rel1 macOS Arm64 archive; GCC 15.2.1; target `aarch64-none-elf` | `configs/sel4/profiles.toml` |
| seL4 archive tool | GNU `cpio` 2.15 at the exact Apple Silicon Homebrew Cellar path, with pinned binary SHA-256 and archive options | `configs/sel4/profiles.toml` |
| seL4 Python environment | Dedicated `out/toolchain/sel4-profile-venv`; two hash locks; exact 38-distribution closure | `configs/sel4/python-bootstrap.lock`, `configs/sel4/python-build-requirements.lock` |
| Repository Python environment | `.venv`; hash-locked host-test requirements plus editable `tools/cohesix-py` | `configs/test-plan-python-requirements.lock`, `toolchain/setup_repo_venv.sh` |
| Pi packaging tool | `mkimage` built from the official DENX U-Boot 2026.01 release tarball | `configs/sel4/profiles.toml` |
| Kernel baseline | Complete upstream seL4Test manifest 17.0.0 candidate source set, including seL4 commit `62e345c240a15671484530b4e6e069ce266c28d7` | `configs/sel4/profiles.toml`, `docs/audit/M26D1_SEL4_17_PI_NETWORK.md` |
| CAmkES companion | Upstream CAmkES 3.13.1 is the release paired with seL4 17.0.0 | Reference/smoke-test surface only; CAmkES is not a Cohesix build or target dependency |
| Target artifacts | Profile-selected generated headers/configuration, kernel, elfloader, rootserver, system image, and DTB outputs | `SEL4_BUILD_DIR` / `--sel4-build` |

The official kernel interface reference is the
[seL4 Reference Manual 17.0.0](https://sel4.systems/Info/Docs/seL4-manual-17.0.0.pdf).

## 1. Install host and Rust dependencies

The repository script is the canonical setup path:

```bash
./toolchain/setup_macos_arm64.sh
source "$HOME/.cargo/env"
source .venv/bin/activate
```

Setup applies the shared resource limits before installing packages or building
tools. `TP_HOST_JOBS` defaults to half the detected logical CPUs, rounded up and
capped at six jobs, with one job on hosts with one or two CPUs. Set it to an
integer from 1 through 64. For example, run
`TP_HOST_JOBS=2 ./toolchain/setup_macos_arm64.sh`.
A value above the detected CPU count requires `TP_ALLOW_OVERSUBSCRIBE=1`.

The default also sets `CARGO_BUILD_JOBS`, `CMAKE_BUILD_PARALLEL_LEVEL`,
`RAYON_NUM_THREADS`, `RUST_TEST_THREADS` and `MAKEFLAGS` from that cap. Set
`TP_PRESERVE_PARALLEL_ENV=1` to retain existing values of those variables. The
shared helper validates `TP_UI_WORKERS` between one and `TP_HOST_JOBS`, defaulting
to at most two workers. The `mkimage` build always uses the validated
`TP_HOST_JOBS` value for its explicit make job count.

It uses Homebrew only for the declared host packages and CPython base, installs
the pinned Rust toolchain and components, verifies and extracts the official Arm
GNU archive, recreates the dedicated hash-locked seL4 Python environment, and
builds `mkimage` from the verified official DENX U-Boot archive. It also creates
the separate repository `.venv` for host tests and the Cohesix Python client.
It checks `qemu-system-aarch64` and advertised HVF availability; it does not
establish compatibility with the Cohesix guest, build seL4, or download target
artifacts. On macOS 26.6.2, Homebrew QEMU 11.0.3 aborts before guest execution
for the canonical Cortex-A57/four-core/GICv3 HVF envelope. The previously
validated QEMU 10.1.0 HVF/GIC state-sync build remains the selected host runtime.
For an existing external installation, select its executable explicitly:

```bash
export QEMU_BIN="$HOME/cohesix/qemu/bin/qemu-system-aarch64"
"$QEMU_BIN" --version
shasum -a 256 "$QEMU_BIN"
codesign --verify --strict "$QEMU_BIN"
```

Compare the executable against its retained `BUILD-IDENTITY.txt`; the validated
macOS 26.6.2 build has SHA-256
`a0471828f464116c51c1d29ebae12a2a0fc713b4edec5c52e81bd5388040135a`.
The regression runner honors `QEMU_BIN` and binds the actual executable in each
launch artifact. A version or accelerator listing is not boot evidence, and
TCG cannot replace the canonical HVF acceptance lane.

Verify the result:

```bash
rustc --version
rustup target list --installed | rg '^aarch64-unknown-none$'
qemu-system-aarch64 --version | head -n 1
cmake --version | head -n 1
ninja --version
/opt/homebrew/Cellar/cpio/2.15/bin/cpio --version | head -n 1
shasum -a 256 /opt/homebrew/Cellar/cpio/2.15/bin/cpio
"$(brew --prefix python@3.13)/bin/python3.13" --version
PROFILE_CC=out/toolchain/arm-gnu-toolchain-15.2.rel1-darwin-arm64-aarch64-none-elf/bin/aarch64-none-elf-gcc
"$PROFILE_CC" -dumpfullversion
"$PROFILE_CC" -dumpmachine
protoc --version
repo version
.venv/bin/python -c \
  'import cohesix, pytest, serial; print("repository Python environment ready")'
out/toolchain/sel4-profile-venv/bin/python -c \
  'import importlib.metadata; print(*(importlib.metadata.version(name) for name in ("sel4-deps", "protobuf", "setuptools")))'
out/toolchain/u-boot-tools-build/tools/mkimage -V
shasum -a 256 out/toolchain/u-boot-tools-build/tools/mkimage
```

The repository `.venv` and `out/toolchain/sel4-profile-venv` are intentionally
different. The former runs host tests and the Python client; the latter is the
exact seL4 construction dependency closure. Do not substitute one for the
other. Use `--skip-venv` only when a separately managed repository environment
is intentional.

`configs/sel4/profiles.toml` pins the compiler archive URL, size, SHA-256
`37084c99bc05fda43a6c48900c638ae4fd6d93e2287ceb3e9bcda55437f1aadd`,
and the SHA-256 of GCC, G++, CPP, assembler, linker, objcopy, ar, and ranlib.
Setup writes `cohesix-compiler-provenance.json` beside the extracted toolchain;
the validator requires the archive, provenance, executable hashes, GCC 15.2.1,
and `aarch64-none-elf` target to agree.

Upstream seL4 archive rules invoke the bare command name `cpio` with GNU-only
`--append` and `--owner` behavior. The profile contract therefore binds GNU
`cpio` 2.15 by its resolved, versioned Homebrew Cellar path and executable
digest, validates every required option, prepends that exact directory to both
configure and build `PATH`, and records the identity in the causal host-input
stamp. The option closure includes `--reproducible`, so a fresh CMake configure
retains deterministic archive metadata. `/usr/bin/cpio` is BSD `cpio` and is
never an eligible substitute.

The Pi host-tool contract downloads the official DENX
`u-boot-2026.01.tar.bz2` archive, verifies size and SHA-256
`b60d5865cefdbc75da8da4156c56c458e00de75a49b80c1a2e58a96e30ad0d54`,
extracts it into `out/toolchain/u-boot-tools-source`, and builds `tools-only`
with deterministic build metadata. The result must report exactly `mkimage
version 2026.01`. Its provenance record binds the source archive, live binary
digest, setup script, and profile contract; every Pi profile validation checks
that record again.

Homebrew's LLVM 17 is available at `/opt/homebrew/opt/llvm/bin` on the standard
Apple Silicon prefix. Add it only for commands that need that toolchain:

```bash
export PATH="/opt/homebrew/opt/llvm/bin:$PATH"
```

Do not set model-specific flags such as `target-cpu=apple-m4` in shared scripts
or CI. Host binaries and caches must remain portable across supported Apple
Silicon machines.

## 2. Prepare the external seL4 project source

seL4 source remains outside this repository. A kernel-only checkout is not a
complete Cohesix build input: the seL4Test project, elfloader and support
libraries must come from the same pinned upstream manifest. Parameterize the
complete project location rather than embedding a developer home directory:

```bash
export COHESIX_SEL4_PROJECT="${COHESIX_SEL4_PROJECT:-$PWD/out/sel4/v17-worktree-project}"
mkdir -p "$COHESIX_SEL4_PROJECT"
(
  cd "$COHESIX_SEL4_PROJECT"
  repo init \
    -u https://github.com/seL4/sel4test-manifest.git \
    -b refs/tags/17.0.0
  repo sync -c
)
```

An optional `$HOME/seL4_17` checkout may hold the complete seL4Test 17.0.0
manifest plus its recreated `.venv_aarch64`. When the authenticated Pi overlay
is applied, it is eligible only for the Pi operational source policy; it cannot
replace the pristine QEMU/proof checkout or establish a build claim without a
fresh profile build and validation.

The complete repository revision set is pinned in
`configs/sel4/profiles.toml`. Validate it before configuration; checking only
the kernel `HEAD` is insufficient:

```bash
out/toolchain/sel4-profile-venv/bin/python scripts/sel4_profile.py configure \
  --profile qemu_smp_diagnostic \
  --source "$COHESIX_SEL4_PROJECT" \
  --build-dir out/sel4/profile-v2/qemu-smp-diagnostic \
  --dry-run
```

Production and proof-eligibility profiles require a clean manifest checkout.
Pi 4 operational profiles permit exactly the recorded VL805 high-BAR and
initial scheduling-context storage overlay. The schema-3 source contract lists
both kernel paths explicitly and rejects any other tracked or untracked change. Prepare a
separate pristine manifest checkout explicitly; never add the operational
overlay to the clean QEMU/proof source:

```bash
export COHESIX_SEL4_PI4_PROJECT="${COHESIX_SEL4_PI4_PROJECT:-$PWD/out/sel4/v17-pi4-project}"
mkdir -p "$COHESIX_SEL4_PI4_PROJECT"
(
  cd "$COHESIX_SEL4_PI4_PROJECT"
  repo init \
    -u https://github.com/seL4/sel4test-manifest.git \
    -b refs/tags/17.0.0
  repo sync -c
)
out/toolchain/sel4-profile-venv/bin/python scripts/sel4_profile.py prepare-source \
  --profile pi4_diagnostic \
  --source "$COHESIX_SEL4_PI4_PROJECT"
```

`prepare-source` first requires every manifest repository to be at its exact
pinned commit and pristine. It then authenticates and applies only
`configs/sel4/patches/bcm2711-operational.patch`. Repeating the
command is an idempotent no-op only when the checkout contains that exact diff;
wrong revisions, untracked files, staged changes, a changed patch, or any other
source dirt fail before application. `validate` never mutates source. The
proof-eligibility profile rejects that operational overlay because it must stay
source-clean relative to the upstream verified configuration. Do not silently
apply another revision or patch set. The overlay digest is canonicalized with
`git diff --binary --full-index --no-ext-diff --no-renames --no-color
--src-prefix=a/ --dst-prefix=b/` and compared byte-for-byte with the tracked
patch, so local
`core.abbrev`, color, rename, or external-diff settings cannot change the same
patch's identity.
The authenticated diff gives the Pi initial scheduling context 256 bytes at
all three boundaries: reservation, allocation, and capability size. Its eight
selected refills retain the root's 5,500/10,000 us CPU reservation. Generic
minimum SC objects, scheduler algorithms, and clean QEMU/proof sources remain
upstream. The compiler rejects a Pi root SC size other than eight bits; clean
targets require seven bits. Profile validation authenticates the complete diff
and build stamp before image composition. `prepare-source` schema-3 output uses
`targets`, an ordered list of paths, in place of the former single `target`.
The authenticated diff adds the Cohesix author, purpose, and 2026 copyright
metadata directly to both patched files' native comment headers. It therefore
satisfies the repository header contract without adding unauthenticated text
outside the raw diff.

The Homebrew `protobuf` package supplies `protoc`; it does not replace the
Python `google.protobuf` module required by nanopb. The canonical setup script
recreates `out/toolchain/sel4-profile-venv` from
`configs/sel4/python-bootstrap.lock` and
`configs/sel4/python-build-requirements.lock` with `--require-hashes` and
`--no-deps`. The two lock digests and the exact 38-distribution name/version set
are part of the profile contract; an extra, missing, changed, or content-drifted
distribution is rejected.

The closure pins `setuptools==80.9.0` because the upstream nanopb generator
used by this project imports `pkg_resources`. Setup smoke-tests that
import; selecting a newer environment that removes it is a hard provisioning
failure rather than a profile-build workaround.

```bash
out/toolchain/sel4-profile-venv/bin/python -c \
  'import google.protobuf, jsonschema, libarchive, lxml, yaml'
```

The wrapper passes that interpreter to CMake and prepends its `bin` directory to
the artifact-build `PATH`, because nanopb launches its generator through
`/usr/bin/env python3`. The completed build stamp records the interpreter,
executable and installed-file content identities, complete distribution
closure, both lock digests, and exact `PATH` prefixes. The isolated environment
does not write package metadata into either seL4 source checkout.

The upstream
[CAmkES 3.13.1 release](https://docs.sel4.systems/releases/camkes/camkes-3.13.1.html)
is the companion component-framework release for seL4 17.0.0. Cohesix does not
use CAmkES, capDL-generated components, or their Haskell build closure in its
target architecture. A separate CAmkES smoke checkout may test upstream host
compatibility, but it is not part of the pinned Cohesix toolchain, generated
profile evidence, or TCB. The 2026-07-23 macOS smoke configured and compiled
the upstream `adder` example through capDL source generation, then stopped
when the then-unbound BSD `cpio` rejected the upstream GNU-only
`--append --owner=+0:+0` invocation; simulation was not reached. Operational Cohesix
profiles now fail closed unless the pinned GNU tool above wins `PATH`. See
`docs/audit/M26D_SEL4_16_PROVENANCE.md` for the bounded result.

## 3. Select a generated profile intentionally

The source-controlled profile classes have different evidentiary meanings:

| Contract | Intended use | Release/runtime boundary |
| --- | --- | --- |
| `qemu-smp-production` | Four-core QEMU `aarch64/virt`, GICv3, kernel debug/printing disabled | Profile-configuration eligible for release integration; the upstream seL4Test wrapper artifacts remain explicitly non-shipping |
| `qemu-smp-diagnostic` | GICv3 QEMU bring-up and diagnostics | Runtime eligible; never release evidence |
| `pi4-production` | SMP Pi 4 with the recorded operational overlay and VCNT-only timing | Release/runtime eligible only after fresh exact-image Pi acceptance |
| `pi4-diagnostic` | Reopened Pi/CYW43 bring-up with kernel diagnostics | Runtime diagnostic only; never release evidence |
| `bcm2711-proof-eligibility` | Pristine upstream AArch64 BCM2711 verified-configuration compatibility | Neither release nor runtime eligible; not a Cohesix proof or boot claim |

Production root-task bootstrap must not depend on debug-only kernel syscalls.
In particular, a successful capability-creating invocation plus generated
bootinfo bounds is the production authority; `DebugCapIdentify` may strengthen
diagnostics when `KernelDebugBuild=ON`, but its absence is not a failed
capability invariant. Bytes emitted before the production PL011 mapping is
admitted stay in the bounded panic/debug buffer until the real sink is
installed.

The five fresh source-build profiles use isolated `profile-v2` trees:

| Directory | Target profile | Important boundary |
| --- | --- | --- |
| `out/sel4/profile-v2/qemu-smp-production` | QEMU production | Canonical static release-profile contract; not boot proof |
| `out/sel4/profile-v2/qemu-smp-diagnostic` | QEMU diagnostic | Diagnostic/runtime profile only |
| `out/sel4/profile-v2/pi4-production` | Pi 4 production | Static release-profile contract; exact-image Pi proof remains separate |
| `out/sel4/profile-v2/pi4-diagnostic` | Pi 4 diagnostic source-build audit | Fresh-source audit lane only; not an input to the CYW43 exact-image lane |
| `out/sel4/profile-v2/bcm2711-proof-eligibility` | BCM2711 proof eligibility | Upstream configuration compatibility only; not a Cohesix proof |

Repo-managed `seL4/` trees are immutable comparator inputs, not automatically
current profile outputs. A tree is eligible for an SMP+MCS build or evidence
claim only when the selected profile validator accepts its complete source,
configuration, and artifact set. Never relabel a classic-scheduler artifact,
update only its stamp, or use it as MCS evidence. Pi composition never
configures or builds `seL4/build_UBOOT` in place.

These build directories contain generated kernel truth, not vendored seL4
source. The selected directory must match the intended target and root-task
ABI:

```bash
export SEL4_BUILD_DIR="$PWD/out/sel4/profile-v2/qemu-smp-production"
test -f "$SEL4_BUILD_DIR/kernel/autoconf/autoconf.h"
test -d "$SEL4_BUILD_DIR/libsel4/include"
```

Root-task compilation reads generated headers and configuration from this
directory. Do not combine a kernel or elfloader from one profile with headers,
slot layouts, or root-task artifacts from another.

QEMU launchers inspect the selected seL4 configuration and choose matching
machine details, including the GIC revision. An explicit override is valid only
when it agrees with that generated configuration. In seL4 17,
`QEMU_GIC_VERSION=3` is the platform source selector that chooses `gic_v3.c`;
`KernelArmGicV3=ON` or `QEMU_MACHINE=...,gic-version=3` alone is insufficient.
The profile contract validates the source selector, its derived kernel option,
the generated header consumed by the Cohesix launchers, each DTS, and parsed FDT
semantics from both actual QEMU DTBs as one invariant. Each QEMU DTB must
independently contain GICv3 and PSCI `method=hvc` for the non-hypervisor HVF
machine; existence or a detached DTS is not sufficient. The wrapper replaces
only the upstream QEMU AArch64 PSCI SMP driver so an HVC-selected DTB invokes
HVC `CPU_ON`, while SMC-selected platforms retain the upstream SMC conduit. The profile also binds
`cortex-a57`, `virtualization=off`, scalar `-mgeneral-regs-only` elfloader/libcpio
code, and `TIMER_CLOCK_HZ=24000000`, matching `hw.tbfrequency` on the supported
Apple-Silicon host. A 62.5 MHz or SMC QEMU tree is a TCG comparator, not a
runtime-eligible production input. Pi 4 builds require the generated virtual-counter
export and `TIMER_CLOCK_HZ=54000000`; target timeout logic must not substitute
CPU-speed loops or physical-counter access.

Operational QEMU profiles select a 14-bit initial root CNode, while Pi profiles
select 16 bits. QEMU requires its size for compiler-owned retention-anchor
slots at `0x3f00` and above. Pi additionally admits the complete 256-Worker
population: its fixed, per-Worker, and post-construction-reserve inventory is
19,516 slots, which cannot fit a 14-bit CNode and leaves 46,020 slots in the
selected 65,536-slot CNode. A Pi cache reporting 13 or 14 bits, or a QEMU cache
falling back to the upstream 13-bit default, is not a valid Cohesix runtime
profile.

Validate cache, generated JSON, DTS, source provenance and evidence class as
one contract. This command is expected to fail for stale GICv2, old-project or
legacy-domain-schedule trees:

```bash
out/toolchain/sel4-profile-venv/bin/python scripts/sel4_profile.py validate \
  --profile qemu_smp_production \
  --build-dir "$SEL4_BUILD_DIR" \
  --source "$COHESIX_SEL4_PROJECT" \
  --require-source \
  --require-artifacts \
  --for-release \
  --evidence out/audit/qemu-smp-production.json
```

`--for-release` means that the seL4 **profile configuration** is eligible to
enter later Cohesix release integration, and it automatically requires complete
source and artifact proof. The wrapper builds an upstream seL4Test validation
image, not the Cohesix root-task image. Machine evidence therefore reports
`artifact_set_shipping=false` and `cohesix_system_image=false`; a PASS is not a
release publication, boot, or shipping-image W^X result.

## 4. Build the current QEMU profile

The integrated build stages the selected elfloader and kernel, regenerates
manifest outputs, builds the Rust target and host tools, assembles the rootfs,
and launches QEMU. Run it only after the selected generated tree passes its
profile contract:

```bash
./scripts/cohesix-build-run.sh \
  --sel4-build "$SEL4_BUILD_DIR" \
  --out-dir out/cohesix \
  --profile release \
  --root-task-features release-qemu,bootstrap-trace \
  --cargo-target aarch64-unknown-none \
  --transport tcp
```

`release-qemu,bootstrap-trace` is also the script default. The launcher derives
the interrupt-controller version from the selected seL4 generated headers,
requires GICv3, emits `virt,gic-version=3`, and rejects machine/GIC overrides
from environment or forwarded QEMU arguments. The build regenerates the full
compiler-owned Rust, policy, host-integration, implementation-surface, and
QEMU/Pi Python-contract set before compiling selected artifacts.
For a provisioned release, set `COH_RTC_MANIFEST` to its QEMU source manifest
and `COH_RTC_PI4_MANIFEST` to the source manifest used for its Pi image. The
retained Python contracts must match those selected targets before native
testing and packaging. Omitting the Pi override selects the repository's
`configs/root_task_pi4_uboot_aarch64.toml`; an explicit missing path fails the
build.

Use `--no-run` to stage artifacts without claiming a boot. Use `--transport
qemu` when `cohsh` should own QEMU without exposing the guest TCP listener.
See [Quickstart](QUICKSTART.md) for the verified connection flow.

The production wrapper reserves exactly 8 MiB of file-backed space in its
non-shipping seL4Test placeholder rootserver. The resulting elfloader CPIO must
be at least 9 MiB, and that capacity is part of profile validation and the
causal artifact stamp. `scripts/lib/strip_elfloader_modules.py` replaces the
whole placeholder with the boot-minimized Cohesix root task, including the
linker-retained MCS driver archive; it still fails closed if the replacement
does not fit. The reserve is not copied into the staged Cohesix image and does
not relax the separate rootfs CPIO size guard.

The workspace disables incremental compilation and routes Rust invocations
through `scripts/rustc-wrapper.sh` to avoid APFS temporary-directory races.
Those settings live in `.cargo/config.toml`; do not duplicate them in local or
CI commands.

## 5. Validate toolchain and generated alignment

Before attributing a failure to the target, record:

```bash
git rev-parse HEAD
rustc --version --verbose
qemu-system-aarch64 --version | head -n 1
(cd "$COHESIX_SEL4_PROJECT" && repo manifest -r)
shasum -a 256 "$SEL4_BUILD_DIR/kernel/autoconf/autoconf.h"
```

Run repository guards from the workspace root:

```bash
scripts/check-generated.sh
scripts/ci/check_test_plan.sh
cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings
cargo check --workspace
cargo test --workspace
```

Target-specific acceptance remains in the staged Test Plan. A host build proves
neither a QEMU boot nor Pi 4 behavior; retain the command, selected profile,
manifest fingerprint, and evidence directory for each claim.

## 6. Rebuilding seL4 profiles

Kernel-profile regeneration is scoped work, not a routine cleanup step. Follow
the active task in [Build plan](BUILD_PLAN.md). Configure only into a new, empty
tree; the profile tool refuses tracked `seL4/` reference trees, non-empty build
directories, pre-existing completion stamps, and pre-existing declared build
outputs. All profiles disable seL4 binary memoization. Build stamps record the
configure/build boundary and causal freshness of each required output, so a
no-op rebuild, copied artifact, or re-stamp cannot qualify as a fresh build.
Changing the pinned GNU `cpio`, setup script, or profile contract requires
rerunning `toolchain/setup_macos_arm64.sh` and configuring a new empty profile
tree; an older provenance record or configured tree is intentionally rejected.

```bash
out/toolchain/sel4-profile-venv/bin/python scripts/sel4_profile.py configure \
  --profile qemu_smp_production \
  --source "$COHESIX_SEL4_PROJECT" \
  --build-dir out/sel4/profile-v2/qemu-smp-production
out/toolchain/sel4-profile-venv/bin/python scripts/sel4_profile.py build \
  --profile qemu_smp_production \
  --source "$COHESIX_SEL4_PROJECT" \
  --build-dir out/sel4/profile-v2/qemu-smp-production
out/toolchain/sel4-profile-venv/bin/python scripts/sel4_profile.py validate \
  --profile qemu_smp_production \
  --build-dir out/sel4/profile-v2/qemu-smp-production \
  --source "$COHESIX_SEL4_PROJECT" \
  --require-source \
  --require-artifacts \
  --for-release \
  --evidence out/audit/qemu-smp-production.json
```

The repository-managed Pi diagnostic lane validates the tracked artifact tree
directly. Do not proceed to root-task or image composition unless this check
passes for the selected tree:

```bash
.venv/bin/python scripts/sel4_profile.py validate \
  --repo-managed \
  --profile pi4_diagnostic \
  --build-dir seL4/build_UBOOT \
  --require-artifacts \
  --for-runtime \
  --evidence out/audit/pi4-repo-managed-profile.json
```

Before Pi composition is re-enabled, the tracked
`cohesix-profile-build-inputs.json` must have schema
`cohesix-sel4-profile-build-inputs/v2`, status `complete`, profile
`pi4_diagnostic`, and artifact/configuration identities that relocate under
`seL4/build_UBOOT` without any byte change. Validation rejects a dirty tracked
tree, an untracked entry, a changed contract, a missing artifact, or an identity
mismatch. It deliberately does not require the original absolute source,
CMake, or build paths to exist.

`scripts/pi4-image-build.sh` hashes the complete immutable input tree before
and after composition. It rebuilds the tracked baseline elfloader from the
archived object set as a byte-for-byte toolchain oracle, then creates a new
rootserver archive and relinks only in a disposable composition directory.
Final provenance binds the canonical stamp and tree, exact tool identities and
oracle, and the derived rootserver/newc/wrapper bytes. No CMake or Ninja command
runs against `seL4/build_UBOOT`; no source or seL4 build input below `out/` is
consulted. These diagnostic artifacts and their composition are not release,
media, boot, Wi-Fi, TCP, or benchmark proof.

Wrapper AArch64 contracts set `AARCH64=ON`, and every profile binds
`CROSS_COMPILER_PREFIX=aarch64-none-elf-` before upstream `kernel/gcc.cmake`
selects the compiler. The upstream verified-config script derives its
architecture directly from `KernelSel4Arch=aarch64`, so it does not persist the
wrapper-only `AARCH64` cache key. The contract pins GNU bare-metal version
`15.2.1` and target triple `aarch64-none-elf`, preventing an ambient GNU/Linux,
Homebrew, or other compiler from silently changing outputs. Validation checks
the official archive and provenance plus every required compiler-program hash,
generated CMake metadata, and live resolved C/C++/ASM commands. A compiler
change is intentional profile-contract work, not an automatic acceptance.

The aggregate audit resolves every canonical `default_build_dir` from the
contract and requires all five profile source/artifact sets to pass in one
invocation:

```bash
out/toolchain/sel4-profile-venv/bin/python scripts/sel4_profile.py validate --all \
  --require-source --require-artifacts \
  --evidence out/audit/sel4-profile-all.json
```

This command is intentionally fail-closed and requires both complete source
proof and every declared artifact for QEMU production/diagnostic, Pi
production/diagnostic, and BCM2711 proof-eligibility under
`out/sel4/profile-v2/`. Preserved legacy and external exact-image trees cannot
make the aggregate pass. A missing or stale default is a failed closure gate.
Release validation implies `--require-source` and `--require-artifacts`, even
when a caller does not spell out those flags.

For configuration-only diagnosis, relaxation must be explicit and its evidence
is marked accordingly:

```bash
out/toolchain/sel4-profile-venv/bin/python scripts/sel4_profile.py validate \
  --all --diagnostic-relaxed
```

That command cannot establish source, target, or release acceptance. Full evidence binds the
Cohesix commit and dirty-state digest; hashes the contract, validator, wrapper,
CMake cache, generated JSON/headers, every DTS/DTB and target artifact; embeds
the expected/observed configuration values; and records compiler, Python,
packaging-tool, causal-freshness, and parsed-DTB evidence. The wrapper also
stores its configure-time SHA-256 in the CMake cache, so replacing it in place
invalidates the build.

Artifact validation is structural before W^X classification: each declared ELF
must be AArch64 `ET_EXEC`, have a nonzero entry point, contain an executable
`PT_LOAD`, and place the entry point inside executable load memory. A malformed
or non-executable file fails even when its artifact class is non-shipping.

The upstream wrapper's kernel, seL4Test rootserver, elfloader, and QEMU combined
image currently contain RWX ELF `LOAD` segments. The profile records an explicit
artifact-by-artifact non-shipping exception. Any future artifact policy marked
shipping-eligible is fail-closed and rejects RWX rather than inheriting that
exception.

Pi wrapper builds additionally bind the tracked
`scripts/aarch64-objcopy-stdout.sh` compatibility wrapper and require the
source-derived executable
`out/toolchain/u-boot-tools-build/tools/mkimage`. The setup script exports the
contract-pinned official DENX U-Boot 2026.01 archive rather than consuming a
vendored checkout, local dirt, or an ignored ambient binary. The profile fails
when either tool or provenance record is absent, when the Python closure or
locks differ, or when `mkimage -V` is not exactly `mkimage version 2026.01`.
Evidence records the resolved paths, digests, provenance, versions, and
executed `PATH` prefixes. That host-tool record and the upstream uImage remain
non-shipping profile evidence; neither establishes an exact Cohesix Pi image,
board boot, Wi-Fi repeatability, TCP/`cohsh`, or benchmark proof.

The proof-eligibility lane executes the upstream verified-configuration script
from a pristine pinned checkout. It deliberately produces static evidence and
does not publish a Cohesix runtime image. The profile tool forwards the same
`aarch64-none-elf-` compiler prefix into the verified script's inner CMake
configure:

```bash
out/toolchain/sel4-profile-venv/bin/python scripts/sel4_profile.py build \
  --profile bcm2711_proof_eligibility \
  --source "$COHESIX_SEL4_PROJECT" \
  --build-dir out/sel4/profile-v2/bcm2711-proof-eligibility
out/toolchain/sel4-profile-venv/bin/python scripts/sel4_profile.py validate \
  --profile bcm2711_proof_eligibility \
  --build-dir out/sel4/profile-v2/bcm2711-proof-eligibility \
  --source "$COHESIX_SEL4_PROJECT" \
  --require-source \
  --require-artifacts
```

Its required static artifact set is the upstream kernel and its parsed kernel
DTB; neither is a Cohesix runtime or shipping-image claim.

Only publish generated reference outputs after validation and target-specific
review. Do not hand-edit `CMakeCache.txt`, generated headers, generated JSON,
DTS/DTB, kernel or elfloader artifacts. In particular:

- keep `ElfloaderRootserversLast=ON` for the selected seL4 17 candidate profiles;
- keep Pi 4 `IMAGE_START_ADDR=0x10000000` for the U-Boot `bootm` XIP handoff;
- when both settings are active, let the profile wrapper regenerate
  `elfloader/gen_headers/platform_info.h` from the kernel-generated
  `platform_gen.yaml` before elfloader compilation. Upstream emits an empty
  platform header for a fixed image address, but the rootservers-last path
  requires its `memory_region` declaration;
- treat a missing or empty rootservers-last memory map as profile-validation
  failure after a build;
- reject every `KernelDomainSchedule` cache entry, including an empty one;
- require `QEMU_GIC_VERSION=3`, its derived kernel option, generated
  configuration, DTS/DTBs and launcher selection to agree on GICv3 before the
  tree is canonical;
- generate QEMU DTB/PSCI settings from the selected profile rather than copying
  values between QEMU and Pi builds;
- store transient outputs under `out/` and replace tracked reference outputs
  only after profile guards pass;
- use `scripts/lib/strip_elfloader_modules.py` through the integrated harness so
  staged elfloaders do not retain an upstream test rootserver; keep the
  production profile's declared 9 MiB minimum archive capacity and fail rather
  than enlarging a linked elfloader in place.

The detailed image, flash, boot, and current-image evidence procedure is in
[Hardware bring-up](HARDWARE_BRINGUP.md).
