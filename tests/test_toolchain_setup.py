# Author: Lukas Bower
# Purpose: Guard host installers, repository Python setup, and quickstart docs.
# Copyright 2026 Lukas Bower

from __future__ import annotations

import os
import pathlib
import re
import shutil
import subprocess

import pytest


REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
MACOS_SETUP = REPO_ROOT / "toolchain" / "setup_macos_arm64.sh"
LINUX_SETUP = REPO_ROOT / "toolchain" / "setup_linux_arm64.sh"
VENV_SETUP = REPO_ROOT / "toolchain" / "setup_repo_venv.sh"
RELEASE_SETUP = REPO_ROOT / "scripts" / "setup_environment.sh"
RESOURCE_HELPER = REPO_ROOT / "scripts" / "ci" / "test_plan_resources.sh"


def _read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


def _run_help(path: pathlib.Path) -> str:
    completed = subprocess.run(
        ["bash", str(path), "--help"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout


def test_setup_scripts_are_valid_and_help_skips_preflight() -> None:
    scripts = (MACOS_SETUP, LINUX_SETUP, VENV_SETUP, RELEASE_SETUP)
    subprocess.run(
        ["bash", "-n", *(str(path) for path in scripts)],
        cwd=REPO_ROOT,
        check=True,
    )

    assert "macOS 26 or later on Apple Silicon" in _run_help(MACOS_SETUP)
    assert "Ubuntu 22.04, 24.04, or 26.04 ARM64" in _run_help(LINUX_SETUP)
    assert "repository-local .venv" in _run_help(VENV_SETUP)
    assert "runtime dependencies for a Cohesix release bundle" in _run_help(
        RELEASE_SETUP
    )


def test_linux_setup_has_strict_host_and_package_contract() -> None:
    setup = _read(LINUX_SETUP)
    package_block = re.search(r"PACKAGES=\((.*?)\n\)", setup, re.DOTALL)
    assert package_block is not None
    packages = package_block.group(1)

    assert '[[ "$(uname -s)" == "Linux" ]]' in setup
    assert "aarch64|arm64" in setup
    assert "22.04|24.04|26.04" in setup
    assert "qemu-system-arm" in packages
    assert "qemu-system-aarch64" not in packages
    assert "libnvidia-ml-dev" not in packages
    for package in (
        "libfuse3-dev",
        "libssl-dev",
        "libwebkit2gtk-4.1-dev",
        "libjavascriptcoregtk-4.1-dev",
        "libgtk-3-dev",
        "protobuf-compiler",
        "ripgrep",
    ):
        assert package in packages
    assert "python3.11-venv" in setup
    assert "${SETUP_REPO_VENV}" in setup
    assert "required TCG accelerator" in setup


def test_macos_setup_enforces_primary_host_contract() -> None:
    setup = _read(MACOS_SETUP)

    assert '[[ "$(uname -s)" == "Darwin" ]]' in setup
    assert '[[ "$(uname -m)" == "arm64" ]]' in setup
    assert "MACOS_MAJOR >= 26" in setup
    assert "xcode-select -p" in setup
    assert "xcrun --find clang" in setup
    assert "ripgrep" in setup
    assert "${SETUP_REPO_VENV}" in setup
    assert "required HVF accelerator" in setup


def test_macos_setup_help_skips_resource_validation() -> None:
    env = os.environ.copy()
    env["TP_HOST_JOBS"] = "invalid"
    result = subprocess.run(
        ["bash", str(MACOS_SETUP), "--help"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "TP_HOST_JOBS" in result.stdout
    assert "TP_ALLOW_OVERSUBSCRIBE" in result.stdout
    assert "TP_PRESERVE_PARALLEL_ENV" in result.stdout


def _macos_setup_resource_preflight(
    tmp_path: pathlib.Path,
    logical_cpus: int,
    resource_env: dict[str, str],
) -> tuple[subprocess.CompletedProcess[str], pathlib.Path, pathlib.Path]:
    """Run the actual setup only as far as a harmless fake Homebrew update."""
    toolchain = tmp_path / "toolchain"
    toolchain.mkdir()
    setup = toolchain / MACOS_SETUP.name
    shutil.copyfile(MACOS_SETUP, setup)
    helper = tmp_path / "scripts" / "ci" / RESOURCE_HELPER.name
    helper.parent.mkdir(parents=True)
    shutil.copyfile(RESOURCE_HELPER, helper)
    commands = tmp_path / "commands"
    commands.mkdir()
    stubs = {
        "uname": 'if [ "$1" = -s ]; then echo Darwin; else echo arm64; fi\n',
        "sw_vers": "echo 26.0\n",
        "xcode-select": "exit 0\n",
        "xcrun": "exit 0\n",
        "sysctl": f"echo {logical_cpus}\n",
        "brew": (
            'printf "%s\\n" "$*" > "$BREW_CAPTURE"\n'
            'printf "%s\\n" "TP_HOST_JOBS=$TP_HOST_JOBS" '
            '"CARGO_BUILD_JOBS=$CARGO_BUILD_JOBS" '
            '"CMAKE_BUILD_PARALLEL_LEVEL=$CMAKE_BUILD_PARALLEL_LEVEL" '
            '"RAYON_NUM_THREADS=$RAYON_NUM_THREADS" '
            '"RUST_TEST_THREADS=$RUST_TEST_THREADS" '
            '"MAKEFLAGS=$MAKEFLAGS" > "$RESOURCE_CAPTURE"\n'
            "exit 73\n"
        ),
    }
    for name, body in stubs.items():
        command = commands / name
        command.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        command.chmod(0o755)
    env = os.environ.copy()
    for key in (
        "TP_HOST_JOBS",
        "TP_UI_WORKERS",
        "TP_ALLOW_OVERSUBSCRIBE",
        "TP_PRESERVE_PARALLEL_ENV",
        "CARGO_BUILD_JOBS",
        "CMAKE_BUILD_PARALLEL_LEVEL",
        "RAYON_NUM_THREADS",
        "RUST_TEST_THREADS",
        "MAKEFLAGS",
    ):
        env.pop(key, None)
    brew_capture = tmp_path / "brew-command.txt"
    resource_capture = tmp_path / "resource-env.txt"
    env.update(
        PATH=f"{commands}:/usr/bin:/bin",
        BREW_CAPTURE=str(brew_capture),
        RESOURCE_CAPTURE=str(resource_capture),
        **resource_env,
    )
    result = subprocess.run(
        ["bash", str(setup), "--skip-venv"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert not (tmp_path / "out").exists()
    return result, brew_capture, resource_capture


@pytest.mark.parametrize(
    ("logical_cpus", "resource_env", "expected_jobs"),
    [
        (1, {}, "1"),
        (2, {}, "1"),
        (7, {}, "4"),
        (16, {}, "6"),
        (8, {"TP_HOST_JOBS": "2"}, "2"),
        (2, {"TP_HOST_JOBS": "3", "TP_ALLOW_OVERSUBSCRIBE": "1"}, "3"),
    ],
)
def test_macos_setup_exports_validated_resource_caps_before_installation(
    tmp_path: pathlib.Path,
    logical_cpus: int,
    resource_env: dict[str, str],
    expected_jobs: str,
) -> None:
    result, brew_capture, resource_capture = _macos_setup_resource_preflight(
        tmp_path, logical_cpus, resource_env
    )
    assert result.returncode == 73, result.stderr
    assert brew_capture.read_text(encoding="utf-8") == "update\n"
    exported = dict(
        line.split("=", 1)
        for line in resource_capture.read_text(encoding="utf-8").splitlines()
    )
    for name in (
        "TP_HOST_JOBS",
        "CARGO_BUILD_JOBS",
        "CMAKE_BUILD_PARALLEL_LEVEL",
        "RAYON_NUM_THREADS",
        "RUST_TEST_THREADS",
    ):
        assert exported[name] == expected_jobs
    assert exported["MAKEFLAGS"] == f"-j{expected_jobs}"


@pytest.mark.parametrize(
    "jobs",
    [
        "0",
        "-1",
        "65",
        "2.5",
        "invalid",
        "9",
        "18446744073709551616",
        "18446744073709551617",
    ],
)
def test_macos_setup_rejects_invalid_caps_before_installation(
    tmp_path: pathlib.Path, jobs: str
) -> None:
    result, brew_capture, resource_capture = _macos_setup_resource_preflight(
        tmp_path, 8, {"TP_HOST_JOBS": jobs}
    )
    assert result.returncode == 2
    assert "TP_HOST_JOBS" in result.stderr
    assert not brew_capture.exists()
    assert not resource_capture.exists()


@pytest.mark.parametrize("workers", ["18446744073709551616", "18446744073709551617"])
def test_macos_setup_rejects_huge_ui_counts_before_installation(
    tmp_path: pathlib.Path, workers: str
) -> None:
    result, brew_capture, resource_capture = _macos_setup_resource_preflight(
        tmp_path, 8, {"TP_HOST_JOBS": "1", "TP_UI_WORKERS": workers}
    )
    assert result.returncode == 2
    assert "TP_UI_WORKERS" in result.stderr
    assert not brew_capture.exists()
    assert not resource_capture.exists()


def test_macos_setup_retains_explicit_parallel_environment(
    tmp_path: pathlib.Path,
) -> None:
    preserved = {
        "CARGO_BUILD_JOBS": "1",
        "CMAKE_BUILD_PARALLEL_LEVEL": "1",
        "RAYON_NUM_THREADS": "1",
        "RUST_TEST_THREADS": "1",
        "MAKEFLAGS": "-j1",
    }
    result, _, resource_capture = _macos_setup_resource_preflight(
        tmp_path,
        8,
        {"TP_HOST_JOBS": "2", "TP_PRESERVE_PARALLEL_ENV": "1", **preserved},
    )
    assert result.returncode == 73, result.stderr
    exported = dict(
        line.split("=", 1)
        for line in resource_capture.read_text(encoding="utf-8").splitlines()
    )
    assert exported["TP_HOST_JOBS"] == "2"
    assert all(exported[key] == value for key, value in preserved.items())


def test_macos_mkimage_command_uses_validated_job_cap(
    tmp_path: pathlib.Path,
) -> None:
    """Execute the maintained build command against a fake make executable."""
    command = re.search(
        r'(?m)^    "\$\{GNU_MAKE\}"[^\n]*\\\n[^\n]* tools-only$',
        _read(MACOS_SETUP),
    )
    assert command is not None
    make = tmp_path / "gmake"
    capture = tmp_path / "make-arguments.txt"
    make.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$@" > "$MAKE_CAPTURE"\n',
        encoding="utf-8",
    )
    make.chmod(0o755)
    env = os.environ.copy()
    env.update(
        TP_HOST_JOBS="2",
        TP_UI_WORKERS="1",
        TP_ALLOW_OVERSUBSCRIBE="0",
        TP_PRESERVE_PARALLEL_ENV="0",
        GNU_MAKE=str(make),
        UBOOT_SNAPSHOT=str(tmp_path / "snapshot"),
        UBOOT_BUILD=str(tmp_path / "build"),
        MAKE_CAPTURE=str(capture),
    )
    subprocess.run(
        [
            "bash",
            "-c",
            'source "$1"\ntp_detect_logical_cpus() { echo 8; }\n'
            "tp_configure_resource_limits\n" + command.group(0),
            "macos-mkimage-resource-test",
            str(RESOURCE_HELPER),
        ],
        cwd=tmp_path,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert capture.read_text(encoding="utf-8").splitlines() == [
        "-C",
        str(tmp_path / "snapshot"),
        f"O={tmp_path / 'build'}",
        "-j2",
        "tools-only",
    ]


def test_repository_venv_is_locked_bounded_and_shared() -> None:
    setup = _read(VENV_SETUP)
    macos = _read(MACOS_SETUP)
    linux = _read(LINUX_SETUP)

    assert "sys.version_info < (3, 11)" in setup
    assert "--require-hashes" in setup
    assert "--only-binary=:all:" in setup
    assert "--no-build-isolation" in setup
    assert "--no-deps" in setup
    assert '"${REPO_ROOT}/tools/cohesix-py"' in setup
    assert '[[ -L "${VENV_DIR}" ]]' in setup
    assert "integrations" not in setup
    assert "[ml]" not in setup
    assert "setup_repo_venv.sh" in macos
    assert "setup_repo_venv.sh" in linux


def test_release_setup_is_fail_closed_and_uses_runtime_package_names() -> None:
    setup = _read(RELEASE_SETUP)

    assert "24.04)" in setup
    assert "selected JetPack 7.2.1" in setup
    assert "COHESIX_ALLOW_UNSUPPORTED_UBUNTU" not in setup
    assert 'missing+=("qemu-system-arm")' in setup
    assert '[[ "$WITH_QEMU" -eq 1 ]]' in setup
    assert 'missing+=("qemu-system-aarch64")' not in setup
    assert '"libgtk-3-0t64"' in setup
    assert '"libfuse3-3"' in setup
    assert '"libxdo3"' in setup
    assert 'if [[ "$HEADLESS" -eq 0 ]]' in setup
    assert "enable_ubuntu_universe" in setup
    assert "the Linux release bundle requires ARM64" in setup
    assert "the macOS release bundle requires Apple Silicon" in setup
    assert "macOS 26 or later is required" in setup
    assert "qemu_compatible \"$SELECTED_QEMU\" macos-hvf" in setup
    assert "qemu_compatible \"$SELECTED_QEMU\" linux-kvm" in setup
    assert "--check" in setup
    assert "--with-qemu" in _run_help(RELEASE_SETUP)
    assert "--headless" in _run_help(RELEASE_SETUP)
    assert 'wheels=("${BUNDLE_ROOT}"/python/dist/*.whl)' in setup
    assert 'local venv_dir="${BUNDLE_ROOT}/.venv"' in setup
    assert "--no-deps" in setup
    assert "--force-reinstall" in setup
    assert "refusing symlinked release Python environment" in setup
    assert 'runtime_pkgs+=("python3" "python3-venv")' in setup

    inventory = _read(REPO_ROOT / "configs" / "implementation_surfaces.toml")
    release_bundle = _read(REPO_ROOT / "scripts" / "release_bundle.sh")
    assert '"scripts/setup_environment.sh"' in inventory
    assert 'require_file "${ROOT_DIR}/scripts/setup_environment.sh"' in release_bundle


def test_release_host_only_check_does_not_require_qemu(tmp_path: pathlib.Path) -> None:
    """The native host package can be checked without installing a VM runtime."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copyfile(RELEASE_SETUP, scripts / "setup_environment.sh")
    commands = tmp_path / "commands"
    commands.mkdir()
    uname = commands / "uname"
    uname.write_text("#!/bin/sh\nif [ \"$1\" = -s ]; then echo Darwin; else echo arm64; fi\n")
    uname.chmod(0o755)
    sw_vers = commands / "sw_vers"
    sw_vers.write_text("#!/bin/sh\necho 27.0\n")
    sw_vers.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = f"{commands}:/usr/bin:/bin"
    result = subprocess.run(
        ["bash", str(scripts / "setup_environment.sh"), "--check"],
        env=env, cwd=tmp_path, capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "Environment setup complete" in result.stdout
    rejected = subprocess.run(
        ["bash", str(scripts / "setup_environment.sh"), "--check", "--headless"],
        env=env, cwd=tmp_path, capture_output=True, text=True, timeout=10,
    )
    assert rejected.returncode != 0
    assert "--headless is for Ubuntu ARM64" in rejected.stderr


def test_readme_projects_source_setup_and_quickstart_projects_release_setup() -> None:
    readme = _read(REPO_ROOT / "README.md")
    assert "./toolchain/setup_macos_arm64.sh" in readme
    assert "./toolchain/setup_linux_arm64.sh" in readme
    quickstart = _read(REPO_ROOT / "docs" / "QUICKSTART.md")
    assert "./scripts/setup_environment.sh" in quickstart
    assert "./scripts/setup_environment.sh --check" in quickstart
    assert "../README.md#build-the-current-source-tree" in quickstart
    for document in (readme, quickstart):
        assert "source .venv/bin/activate" in document
        assert "host-tool" in document
        assert "diagnostic QEMU" in document
