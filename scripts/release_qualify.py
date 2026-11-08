#!/usr/bin/env python3
# Author: Lukas Bower
# Purpose: Qualify extracted bundles, installed native packages and the distributed Pi SD image before publication.
# Copyright 2026 Lukas Bower

"""Record exact installation checks without promoting them to target acceptance."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import signal
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
from typing import Any

from release_inputs import evidence, verify_payload

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "cohesix-release-qualification/v1"
RELEASE_INVENTORY = "configs/generated/implementation_surface_inventory.json"
NATIVE_INSTALLER_VERSION = re.compile(r"1\.2\.(?:0|[1-9][0-9]*)")
HOST_CHECKS = ["manifest", "archive", "native-tools", "replay", "python", "tcp", "ui"]
PI_CHECKS = ["manifest", "archive", "sd-layout", "media-readback", "fresh-boot", "tcp"]


def digest(path: Path) -> str:
    """Hash a file using the repository's bounded streaming implementation."""
    return evidence.sha256_file(path).removeprefix("sha256:")


def file_record(path: Path) -> dict[str, Any]:
    """Record a file without retaining machine-specific absolute paths."""
    return {"path": path.name, "size": path.stat().st_size, "sha256": digest(path)}


def verify_tested_bytes(bundle: Path, manifest_sha256: str) -> None:
    """Ensure installation checks did not alter the payload they qualified."""
    manifest = bundle / "MANIFEST.sha256"
    if digest(manifest) != manifest_sha256:
        raise ValueError("release manifest changed during qualification")
    for line in manifest.read_text().splitlines():
        expected, relative = line.split("  ", 1)
        path = evidence.safe_relative_file(bundle, relative)
        if digest(path) != expected:
            raise ValueError(
                f"release payload changed during qualification: {relative}"
            )


def read_committed_release_inventory(root: Path, commit: str) -> dict[str, Any]:
    """Read the bounded compiler inventory attached to a checked source commit."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("release inventory requires an exact source commit")
    git = ["git", "--no-replace-objects", "-C", str(root), "cat-file"]
    object_name = f"{commit}:{RELEASE_INVENTORY}"
    try:
        size = int(subprocess.check_output([*git, "-s", object_name], timeout=5,
                                           stderr=subprocess.PIPE))
        if not 0 < size <= 1024 * 1024:
            raise ValueError("committed release inventory exceeds its size bound")
        raw = subprocess.check_output([*git, "blob", object_name], timeout=5,
                                      stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as error:
        raise ValueError("committed release inventory is unavailable") from error
    if len(raw) != size:
        raise ValueError("committed release inventory length changed")
    inventory = json.loads(raw)
    if (
        not isinstance(inventory, dict)
        or inventory.get("schema") != "cohesix-implementation-surface-inventory/v1"
        or not isinstance(inventory.get("release"), dict)
        or not isinstance(inventory["release"].get("version"), str)
    ):
        raise ValueError("committed release inventory has invalid schema or selection")
    return inventory


def inspect_bundle(
    bundle: Path, archive: Path, *, inventory: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare an extracted archive against the compiler's exact file inventory."""
    if inventory is None:
        inventory = evidence.read_json(ROOT / RELEASE_INVENTORY)
    release = inventory["release"]
    version = release["version"]
    suffix = bundle.name.removeprefix(f"Cohesix-{version}-")
    if (
        suffix not in {"MacOS", "linux", "Pi4"}
        or bundle.name != f"Cohesix-{version}-{suffix}"
    ):
        raise ValueError("bundle name does not match the selected release version")
    if archive.name != f"{bundle.name}.tar.gz":
        raise ValueError("archive name differs from the selected bundle")
    key = "expected_pi4_bundle_files" if suffix == "Pi4" else "expected_bundle_files"
    expected = set(release[key])
    entries = list(bundle.rglob("*"))
    if any(path.is_symlink() for path in entries):
        raise ValueError("extracted bundle contains a symlink")
    actual = {path.relative_to(bundle).as_posix() for path in entries if path.is_file()}
    if actual != expected:
        raise ValueError(
            f"bundle file-set drift: missing={expected - actual}, extra={actual - expected}"
        )
    if (bundle / "VERSION.txt").read_text().strip() != version:
        raise ValueError("VERSION.txt differs from the compiler inventory")
    hashes = {name: digest(bundle / name) for name in expected}
    recorded: dict[str, str] = {}
    for line in (bundle / "MANIFEST.sha256").read_text().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if match is None or match[2] in recorded:
            raise ValueError("invalid or duplicate release manifest entry")
        recorded[match[2]] = match[1]
    if recorded != {
        name: value for name, value in hashes.items() if name != "MANIFEST.sha256"
    }:
        raise ValueError("release manifest does not match the extracted bytes")
    archived: dict[str, str] = {}
    with tarfile.open(archive, "r:gz") as handle:
        for member in handle:
            parts = PurePosixPath(member.name).parts
            if not parts or parts[0] != bundle.name or ".." in parts:
                raise ValueError("archive contains an unconfined path")
            if member.isdir():
                continue
            name = PurePosixPath(*parts[1:]).as_posix()
            if not member.isfile() or name in archived:
                raise ValueError("archive contains a link, special file or duplicate")
            stream = handle.extractfile(member)
            if stream is None:
                raise ValueError("archive member cannot be read")
            value = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                value.update(chunk)
            archived[name] = value.hexdigest()
    if archived != hashes:
        raise ValueError("archive differs from the extracted bundle")
    if suffix == "Pi4":
        metadata = evidence.read_json(bundle / "image/cohesix-pi4-sd.json")
        verify_sd_layout(bundle / "image/cohesix-pi4-sd.img", metadata)
        if {row["path"] for row in metadata["files"]} != set(
            release["pi4_stage_files"]
        ):
            raise ValueError(
                "SD image payload inventory differs from compiler selection"
            )
        commit = metadata["boot_identity"]["git_commit"]
        publication = metadata.get("publication")
    else:
        provenance = evidence.read_json(bundle / "BUILD_PROVENANCE.json")
        host = "macos" if suffix == "MacOS" else "linux"
        if (
            provenance.get("schema") != "cohesix-release-build-provenance/v1"
            or provenance.get("host") != host
        ):
            raise ValueError("bundle has invalid native build provenance")
        required = set(release["host_tools"]) | (
            set(release["target_images"]) - {"image/gic-version.txt"}
        ) | set(release.get("generated_configs", [])) | {
            "resources/keys/cas_verification_key.hex",
        }
        if set(provenance["files"]) != required:
            raise ValueError(
                "build provenance does not cover every native tool and guest image"
            )
        verify_payload(bundle, provenance["files"])
        commit = provenance["source_commit"]
        publication = provenance.get("publication")
    publication_fields = {}
    if publication is not None:
        if (
            publication.get("schema") != "cohesix-release-publication/v1"
            or publication.get("qualified_source_commit") != commit
            or publication.get("runtime_sources_unchanged") is not True
            or publication.get("packaging_is_target_acceptance") is not False
            or not re.fullmatch(r"[0-9a-f]{40}", publication.get("publication_commit", ""))
        ):
            raise ValueError("bundle has invalid publication-only provenance")
        publication_fields = {
            "publication_commit": publication["publication_commit"],
            "publication_sha256": hashlib.sha256(evidence.canonical_bytes(publication)).hexdigest(),
        }
    return {
        "bundle": bundle.name,
        "version": version,
        "source_commit": commit,
        **publication_fields,
        "archive": file_record(archive),
        "manifest_sha256": hashes["MANIFEST.sha256"],
    }


def verify_sd_layout(image: Path, metadata: dict[str, Any]) -> None:
    """Verify compact MBR/FAT32 geometry and the full raw-image digest."""
    size = image.stat().st_size
    if (
        metadata.get("schema") != "cohesix-pi4-portable-sd-image/v2"
        or metadata.get("minimum_target_bytes") != size
        or metadata.get("image_size_bytes") != size
        or metadata.get("image_sha256") != digest(image)
        or metadata.get("sector_size_bytes") != 512
    ):
        raise ValueError("SD image identity or capacity metadata is invalid")
    with image.open("rb") as handle:
        mbr = handle.read(512)
        if len(mbr) != 512 or mbr[510:] != b"\x55\xaa" or mbr[450] != 0x0C:
            raise ValueError("SD image is not an MBR FAT32 LBA image")
        start, count = struct.unpack_from("<II", mbr, 454)
        if start != 2048 or (start + count) * 512 != size or any(mbr[462:510]):
            raise ValueError(
                "SD image does not contain exactly the compact boot partition"
            )
        if (
            metadata.get("partition_start_lba") != start
            or metadata.get("partition_sector_count") != count
        ):
            raise ValueError("SD partition metadata differs from the MBR")
        handle.seek(start * 512)
        boot = handle.read(512)
        if boot[82:90] != b"FAT32   " or boot[510:] != b"\x55\xaa":
            raise ValueError("SD boot partition is not FAT32")


def run(
    command: list[str], cwd: Path, log: Path, env: dict[str, str], timeout: int = 300
) -> None:
    """Execute an actual qualification check and retain its output."""
    with log.open("xb") as output:
        result = subprocess.run(
            command,
            cwd=cwd,
            env=env,
            stdout=output,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        )
    if result.returncode:
        raise ValueError(
            f"qualification check failed: {log.name} (exit {result.returncode})"
        )


def tcp_smoke(
    bundle: Path, host: str, port: int, log: Path, env: dict[str, str]
) -> None:
    """Use the packaged authenticated client and its packaged EXPECT script."""
    if not env.get("COH_AUTH_TOKEN") and not env.get("COHSH_AUTH_TOKEN"):
        raise ValueError(
            "configure COH_AUTH_TOKEN or COHSH_AUTH_TOKEN before qualification"
        )
    run(
        [
            str(bundle / "bin/cohsh"),
            "--transport",
            "tcp",
            "--tcp-host",
            host,
            "--tcp-port",
            str(port),
            "--script",
            str(bundle / "scripts/cohsh/boot_v0.coh"),
        ],
        bundle,
        log,
        env,
    )


def stop_process(process: subprocess.Popen[bytes]) -> None:
    """Let the launcher drain its captures before force-stopping its owned group."""
    if process.poll() is None:
        try:
            if process.stdin is None:
                raise ValueError("QEMU launcher has no monitor input")
            # The shipped launcher uses -serial mon:stdio. Its documented
            # escape exits QEMU and lets the shell/capture children drain.
            process.stdin.write(b"\x01x")
            process.stdin.flush()
            process.wait(timeout=10)
        except (BrokenPipeError, OSError, subprocess.TimeoutExpired, ValueError):
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
            raise ValueError("QEMU launcher did not shut down cleanly")


def qualify_host(args: argparse.Namespace, record: dict[str, Any]) -> None:
    """Run native binaries, packaged Python, QEMU TCP and replay presentation."""
    bundle, output = args.bundle, args.output.parent
    if ROOT in bundle.parents or bundle == ROOT:
        raise ValueError("qualify an extraction outside the source checkout")
    kind = "macos" if platform.system() == "Darwin" else "linux"
    suffix = "MacOS" if kind == "macos" else "linux"
    if not bundle.name.endswith(f"-{suffix}") or platform.machine() not in {
        "arm64",
        "aarch64",
    }:
        raise ValueError(
            "host qualification must run on the bundle's native ARM64 host"
        )
    env = os.environ.copy()
    for binary in sorted((bundle / "bin").iterdir()):
        command = [str(binary), "--help"]
        if kind == "linux" and binary.name == "swarmui":
            command = ["xvfb-run", "-a", *command]
        run(command, bundle, output / f"help-{binary.name}.log", env)
    run(
        [
            str(bundle / "bin/cohsh"),
            "--transport",
            "mock",
            "--replay-trace",
            str(bundle / "traces/trace_v0.trace"),
        ],
        bundle,
        output / "replay.log",
        env,
    )
    with tempfile.TemporaryDirectory(prefix="cohesix-release-python-") as directory:
        venv = Path(directory) / "venv"
        run(
            [sys.executable, "-m", "venv", str(venv)],
            bundle,
            output / "python-venv.log",
            env,
        )
        python = str(venv / "bin/python")
        wheels = list((bundle / "python/dist").glob("*.whl"))
        if len(wheels) != 1:
            raise ValueError("release must contain exactly one Python wheel")
        run(
            [
                python,
                "-m",
                "pip",
                "install",
                "--no-index",
                "--no-deps",
                "--force-reinstall",
                str(wheels[0]),
            ],
            Path(directory),
            output / "python-install.log",
            env,
        )
        python_env = {key: value for key, value in env.items() if key != "PYTHONPATH"}
        run(
            [
                python,
                "-I",
                "-c",
                "import cohesix; import importlib.metadata; print(importlib.metadata.version('cohesix'))",
            ],
            Path(directory),
            output / "python-wheel-import.log",
            python_env,
        )
        for target, profile in (
            ("qemu", "cohesix_python_qemu_smp_production.json"),
            ("pi4", "cohesix_python_pi4_production.json"),
        ):
            run(
                [
                    python, "-I", str(ROOT / "scripts/ci/python_wheel_smoke.py"),
                    str(bundle / "configs/generated" / profile), target,
                    str(output / f"python-{target}-smoke.json"),
                    str(Path(directory) / f"mock-{target}"),
                ],
                Path(directory), output / f"python-{target}-smoke.log", python_env,
            )
    # These ports are explicit operator inputs; an occupied port must fail.
    env.update(
        TCP_PORT=str(args.port),
        UDP_PORT=str(args.port + 1),
        SMOKE_PORT=str(args.port + 2),
    )
    for key in list(env):
        if key.startswith("COHESIX_QEMU_") or key in {
            "QEMU_ACCEL",
            "QEMU_CPU",
            "QEMU_SMP",
            "QEMU_SMP_TOPO",
            "QEMU_VIRT",
            "QEMU_MACHINE_EXTRA",
        }:
            env.pop(key)
    with (output / "qemu.log").open("xb") as log:
        process = subprocess.Popen(
            [str(bundle / "qemu/run.sh")],
            cwd=bundle,
            env=env,
            stdin=subprocess.PIPE,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            deadline = time.monotonic() + 180
            while (
                b"[mark] root-console.start.ok"
                not in (output / "qemu.log").read_bytes()
            ):
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise ValueError(
                        "packaged QEMU did not reach root-console readiness"
                    )
                time.sleep(0.1)
            boot_log = (output / "qemu.log").read_bytes()
            native_accel = b"hvf" if kind == "macos" else b"kvm"
            if (
                b"[qemu] Using QEMU accel: " + native_accel not in boot_log
                or b"claim-ineligible" in boot_log
            ):
                raise ValueError("packaged QEMU is outside the native release envelope")
            tcp_smoke(bundle, "127.0.0.1", args.port, output / "tcp.log", env)
        finally:
            stop_process(process)
            if process.stdin is not None:
                process.stdin.close()
    env["SWARMUI_RELEASE_DIR"] = str(bundle)
    env.pop("SWARMUI_UI_ROOT", None)
    run(
        ["npm", "test"],
        ROOT / "tools/swarmui-ui-tests",
        output / "ui.log",
        env,
        timeout=1800,
    )
    verify_tested_bytes(bundle, record["manifest_sha256"])
    record.update(kind=kind, checks=HOST_CHECKS)


def media_readback(args: argparse.Namespace, record: dict[str, Any]) -> None:
    """Read exactly the distributed image prefix from an explicitly selected device."""
    image = args.bundle / "image/cohesix-pi4-sd.img"
    device = args.device
    mode = device.stat().st_mode
    if not (stat.S_ISBLK(mode) or stat.S_ISCHR(mode)) or not str(device).startswith(
        "/dev/"
    ):
        raise ValueError(
            "media readback requires an explicit physical whole-disk device under /dev"
        )
    remaining = image.stat().st_size
    value = hashlib.sha256()
    with device.open("rb", buffering=0) as handle:
        while remaining:
            chunk = handle.read(min(1024 * 1024, remaining))
            if not chunk:
                raise ValueError("media is smaller than the distributed image")
            value.update(chunk)
            remaining -= len(chunk)
    if value.hexdigest() != digest(image):
        raise ValueError("media readback differs from the distributed SD image")
    record.update(
        kind="media",
        checks=["manifest", "archive", "sd-layout", "media-readback"],
        device=str(device),
        image_sha256=value.hexdigest(),
        image_bytes=image.stat().st_size,
    )


def read_result(path: Path, kind: str) -> dict[str, Any]:
    """Verify the immutable output record and every retained evidence attachment."""
    value = evidence.read_json(path)
    if (
        value.get("schema") != SCHEMA
        or value.get("kind") != kind
        or value.get("status") != "pass"
    ):
        raise ValueError(f"missing passing {kind} qualification: {path}")
    identity = value.pop("result_sha256", None)
    if identity != hashlib.sha256(evidence.canonical_bytes(value)).hexdigest():
        raise ValueError("qualification record identity mismatch")
    for row in value["logs"]:
        log = evidence.safe_relative_file(path.parent, row["path"])
        if digest(log) != row["sha256"] or log.stat().st_size != row["size"]:
            raise ValueError("qualification attachment changed")
    return value


def verify_pi_boot(serial: bytes, marker: bytes) -> None:
    """Require one identified physical boot followed by its console-ready line."""
    lines = serial.splitlines()
    ready = b"Cohesix console ready"
    if (
        lines.count(marker) != 1 or lines.count(ready) != 1
        or lines.index(ready) < lines.index(marker)
    ):
        raise ValueError(
            "serial evidence must contain exactly one fresh boot of the released image"
        )


def qualify_pi(args: argparse.Namespace, record: dict[str, Any]) -> None:
    """Join exact media readback, one fresh serial boot and packaged-client TCP."""
    if not args.provisioning_verified:
        raise ValueError(
            "operator must verify initial configuration on the freshly flashed card"
        )
    media = read_result(args.media_result, "media")
    for field in ("bundle", "archive", "manifest_sha256", "source_commit"):
        if media[field] != record[field]:
            raise ValueError("media readback belongs to a different release")
    metadata = evidence.read_json(args.bundle / "image/cohesix-pi4-sd.json")
    marker = metadata["boot_identity"]["build_marker"].encode()
    serial = args.serial_log.read_bytes()
    verify_pi_boot(serial, marker)
    if media.get("image_sha256") != metadata["image_sha256"]:
        raise ValueError(
            "media receipt image digest differs from the distributed image"
        )
    if args.serial_log.stat().st_mtime_ns < media["recorded_at_ns"]:
        raise ValueError("serial evidence predates media verification")
    host_archive = args.host_bundle.with_name(args.host_bundle.name + ".tar.gz")
    host = inspect_bundle(args.host_bundle, host_archive)
    if host["source_commit"] != record["source_commit"]:
        raise ValueError("Pi smoke client belongs to a different source commit")
    output = args.output.parent
    (output / "serial.log").write_bytes(serial)
    (output / "media.json").write_bytes(args.media_result.read_bytes())
    tcp_smoke(
        args.host_bundle, args.host, args.port, output / "tcp.log", os.environ.copy()
    )
    record.update(
        kind="pi4",
        checks=PI_CHECKS,
        provisioning_verified=True,
        host=args.host,
        boot_marker_sha256=hashlib.sha256(marker).hexdigest(),
        media_image_sha256=media["image_sha256"],
    )


def verify_release(args: argparse.Namespace) -> dict[str, Any]:
    """Bind portable archives and both native installer results for stable 1.2.x."""
    results = []
    qualifications = []
    for kind, path in (
        ("macos", args.macos_result),
        ("linux", args.linux_result),
        ("pi4", args.pi4_result),
    ):
        row = read_result(path, kind)
        if row.get("checks") != (PI_CHECKS if kind == "pi4" else HOST_CHECKS):
            raise ValueError(f"{kind} qualification omits required checks")
        suffix = {"macos": "MacOS", "linux": "linux", "pi4": "Pi4"}[kind]
        name = f"Cohesix-{row['version']}-{suffix}.tar.gz"
        if row["archive"]["path"] != name:
            raise ValueError(f"{kind} qualification has the wrong archive name")
        archive = evidence.safe_relative_file(args.releases_dir, name)
        if file_record(archive) != row["archive"]:
            raise ValueError(f"{kind} archive changed after qualification")
        results.append(row)
        qualifications.append({"kind": kind, **file_record(path)})
    if len({(row["version"], row["source_commit"]) for row in results}) != 1:
        raise ValueError("release results do not share a version and source commit")
    if len({(row.get("publication_commit"), row.get("publication_sha256")) for row in results}) != 1:
        raise ValueError("release results do not share publication provenance")
    current = subprocess.check_output(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True
    ).strip()
    inventory = evidence.read_json(ROOT / RELEASE_INVENTORY)
    if (
        results[0].get("publication_commit", results[0]["source_commit"]) != current
        or results[0]["version"] != inventory["release"]["version"]
    ):
        raise ValueError(
            "qualified release differs from the current selected source/version"
        )
    checks = ["macos", "linux", "pi4"]
    version = results[0]["version"]
    if NATIVE_INSTALLER_VERSION.fullmatch(version):
        for host, expected_checks in (
            ("macos", ["publisher", "notarization", "receipt",
                       "installed-readback", "app-signature"]),
            ("linux", ["publisher", "package-control", "dpkg-receipt",
                       "installed-readback"]),
        ):
            path = getattr(args, f"{host}_installer_result", None)
            if path is None:
                raise ValueError(f"Cohesix {version} requires {host} native installer result")
            row = read_result(path, "installer")
            archive = next(result for result in results if result["bundle"].endswith(
                "-MacOS" if host == "macos" else "-linux"))
            if (row.get("host") != host
                    or row.get("version") != archive["version"]
                    or row.get("source_commit") != archive["source_commit"]
                    or row.get("archive_sha256") != archive["archive"]["sha256"]
                    or row.get("checks") != expected_checks
                    or row.get("claim") != "native-installer-publisher-and-installed-readback"):
                raise ValueError(f"{host} native installer differs from the release")
            packages = row.get("packages")
            if not isinstance(packages, list) or len(packages) != (1 if host == "macos" else 2):
                raise ValueError(f"{host} native installer package inventory is invalid")
            for package in packages:
                if not isinstance(package, dict) or set(package) != {"path", "sha256"}:
                    raise ValueError(f"{host} native installer package record is invalid")
                selected = evidence.safe_relative_file(path.parent, package["path"])
                if digest(selected) != package["sha256"]:
                    raise ValueError(f"{host} native installer changed after qualification")
            qualifications.append({"kind": f"{host}-installer", **file_record(path)})
            checks.append(f"{host}-installer")
    return {
        "kind": "release",
        "checks": checks,
        "version": version,
        "source_commit": results[0]["source_commit"],
        **({"publication_commit": current,
            "publication_sha256": results[0]["publication_sha256"]}
           if "publication_commit" in results[0] else {}),
        "archives": [row["archive"] for row in results],
        "qualifications": qualifications,
    }


def main() -> int:
    """Run one qualification phase or validate all completed release records."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("host", "media", "pi4"):
        item = sub.add_parser(command)
        item.add_argument("--bundle", type=Path, required=True)
        item.add_argument("--archive", type=Path, required=True)
        item.add_argument("--output", type=Path, required=True)
        if command in {"host", "pi4"}:
            item.add_argument("--port", type=int, default=31337)
        if command == "media":
            item.add_argument("--device", type=Path, required=True)
        if command == "pi4":
            item.add_argument("--media-result", type=Path, required=True)
            item.add_argument("--serial-log", type=Path, required=True)
            item.add_argument("--host-bundle", type=Path, required=True)
            item.add_argument("--host", required=True)
            item.add_argument("--provisioning-verified", action="store_true")
    verify = sub.add_parser("verify")
    for host in ("macos", "linux", "pi4"):
        verify.add_argument(f"--{host}-result", type=Path, required=True)
    for host in ("macos", "linux"):
        verify.add_argument(f"--{host}-installer-result", type=Path)
    verify.add_argument("--releases-dir", type=Path, required=True)
    verify.add_argument("--output", type=Path, required=True)
    installer = sub.add_parser("installer")
    installer.add_argument("--reference-config", type=Path, required=True)
    installer.add_argument("--installer-manifest", type=Path, required=True)
    installer.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output = args.output.absolute()
    try:
        if getattr(args, "port", 31337) not in range(1, 65534):
            raise ValueError("port must be between 1 and 65533")
        if args.output.exists() or args.output.is_symlink():
            raise ValueError("qualification output already exists")
        if (args.command != "installer" and args.output.parent.exists()
                and any(args.output.parent.iterdir())):
            raise ValueError("use a fresh empty qualification output directory")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        if args.command == "installer":
            sys.path.insert(0, str(ROOT / "scripts/install"))
            from qualify_native_install import qualify

            record = qualify(args.reference_config, args.installer_manifest)
        elif args.command == "verify":
            record = verify_release(args)
        else:
            args.bundle = args.bundle.resolve(strict=True)
            args.archive = args.archive.resolve(strict=True)
            if args.command == "pi4":
                args.host_bundle = args.host_bundle.resolve(strict=True)
            record = inspect_bundle(args.bundle, args.archive)
            {"host": qualify_host, "media": media_readback, "pi4": qualify_pi}[
                args.command
            ](args, record)
        record.update(
            schema=SCHEMA,
            status="pass",
            recorded_at_ns=time.time_ns(),
            claim=("native-installer-publisher-and-installed-readback"
                   if args.command == "installer" else "release-installation-smoke"),
            replaces_m26e_acceptance=False,
            logs=[] if args.command == "installer" else [
                file_record(path)
                for path in sorted(args.output.parent.iterdir())
                if path.is_file()
            ],
        )
        record["result_sha256"] = hashlib.sha256(
            evidence.canonical_bytes(record)
        ).hexdigest()
        evidence.atomic_write_json(args.output, record)
        print(f"release qualification {record['kind']}: PASS ({args.output})")
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        tarfile.TarError,
        evidence.EvidenceError,
        subprocess.SubprocessError,
    ) as error:
        print(f"release-qualification: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
