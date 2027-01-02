# Author: Lukas Bower
# Purpose: Reject altered Release B installs and walkthroughs outside frozen budgets.
# Copyright 2026–2027 Lukas Bower
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/ci"))
import provider_m28g_adoption as adoption  # noqa: E402

SOURCE = "a" * 40
PACKAGES = {"macos": {"b" * 64}, "linux": {"c" * 64, "d" * 64}}


def attachment(tmp_path: Path, name: str) -> dict[str, object]:
    path = tmp_path / name
    raw = json.dumps({"name": name, "result": "PASS"}).encode()
    path.write_bytes(raw)
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(),
            "size": len(raw)}


def walkthrough(tmp_path: Path) -> dict[str, object]:
    attachments = {name: attachment(tmp_path, f"{name}.json")
                   for name in adoption.ATTACHMENTS}
    return {
        "schema": adoption.WALKTHROUGH_SCHEMA,
        "source_commit": SOURCE,
        "evaluator": {"kind": "agent", "id": "independent-evaluator-01",
                      "independent": True, "assistance": ["published setup guide"]},
        "installations": {
            host: {"steps": 24, "setup_seconds": 1800,
                   "core_download_bytes": 80 * 1024 * 1024,
                   "interventions": 1,
                   "optional_downloads": [{"name": "model", "bytes": 1000,
                                           "opted_in": True}],
                   "package_sha256": sorted(PACKAGES[host])}
            for host in ("macos", "linux")},
        "first_cuda_seconds": 600,
        "journeys": [{"id": name, "status": "PASS", "original_job_id": f"job-{name}",
                      "native_report": attachments[name]}
                     for name in ("cuda", "peft", "client-composition")],
        "gui_launch": {"macos": ["Finder", "Spotlight", "Dock"],
                       "linux": ["GNOME application grid", "GNOME search"]},
        "doctor": "PASS",
        "lifecycle": {"rollback": "PASS", "uninstall": "PASS",
                      "user_data_retained": True,
                      "external_credentials_retained": True},
        "attachments": attachments,
    }


def test_walkthrough_requires_all_evidence_and_fixed_budgets(tmp_path: Path) -> None:
    record = walkthrough(tmp_path)
    accepted = adoption.validate_walkthrough(record, SOURCE, PACKAGES)
    assert accepted["journey_ids"] == ["client-composition", "cuda", "peft"]
    assert accepted["attachment_count"] == 8
    assert accepted["evaluation_scope"] == "independent"
    for mutation in [
        lambda row: row["installations"]["macos"].update(steps=31),
        lambda row: row["installations"]["linux"].update(core_download_bytes=101 * 1024 * 1024),
        lambda row: row.update(first_cuda_seconds=1201),
        lambda row: row["installations"]["macos"].update(package_sha256=["d" * 64]),
        lambda row: row["evaluator"].update(independent=False),
        lambda row: row["evaluator"].update(independent=0),
        lambda row: row["journeys"][0].update(original_job_id="../new"),
        lambda row: row["gui_launch"].update(macos=["Terminal"]),
        lambda row: row["lifecycle"].update(user_data_retained=False),
        lambda row: row["attachments"].pop("doctor"),
    ]:
        changed = walkthrough(tmp_path)
        mutation(changed)
        with pytest.raises((ValueError, KeyError, TypeError)):
            adoption.validate_walkthrough(changed, SOURCE, PACKAGES)
    changed = walkthrough(tmp_path)
    Path(changed["attachments"]["cuda"]["path"]).write_text("altered")
    with pytest.raises(ValueError, match="attachment changed"):
        adoption.validate_walkthrough(changed, SOURCE, PACKAGES)


def test_owner_walkthrough_is_accepted_without_independence_claim(
    tmp_path: Path,
) -> None:
    record = walkthrough(tmp_path)
    record["evaluator"] = {"kind": "person", "id": "Lukas Bower",
                           "independent": False, "assistance": []}
    accepted = adoption.validate_walkthrough(record, SOURCE, PACKAGES)
    assert accepted["evaluation_scope"] == "owner"
    record["evaluator"]["independent"] = True
    with pytest.raises(ValueError, match="independence"):
        adoption.validate_walkthrough(record, SOURCE, PACKAGES)
    record["evaluator"]["independent"] = False
    record["evaluator"]["kind"] = "agent"
    with pytest.raises(ValueError, match="independence"):
        adoption.validate_walkthrough(record, SOURCE, PACKAGES)


def test_owner_manual_attestation_keeps_measurements_unclaimed() -> None:
    record = {
        "schema": adoption.MANUAL_SCHEMA, "source_commit": SOURCE,
        "evaluator": {"kind": "person", "id": "Lukas Bower",
                      "independent": False},
        "method": "manual", "result": "PASS",
        "scope": sorted(adoption.MANUAL_SCOPE),
        "statement": "I completed the full adoption walkthrough manually and marked it PASS.",
        "package_sha256": {host: sorted(hashes) for host, hashes in PACKAGES.items()},
        "reported_at": "2026-09-28", "measurements": "not-recorded",
    }
    accepted = adoption.validate_manual_attestation(record, SOURCE, PACKAGES)
    assert accepted["evaluation_scope"] == "owner-attested"
    assert accepted["measurement_status"] == "not-recorded"
    assert accepted["native_journey_reverified"] is False
    for change in (
        lambda row: row["scope"].remove("peft"),
        lambda row: row["scope"].__setitem__(0, {}),
        lambda row: row["evaluator"].update(id="unknown"),
        lambda row: row["package_sha256"]["macos"].clear(),
        lambda row: row["package_sha256"]["macos"].__setitem__(0, {}),
        lambda row: row.update(measurements="PASS"),
        lambda row: row.update(source_commit="b" * 40),
    ):
        altered = json.loads(json.dumps(record))
        change(altered)
        with pytest.raises(ValueError):
            adoption.validate_manual_attestation(altered, SOURCE, PACKAGES)


@pytest.mark.parametrize("version", ["1.2.0", "1.2.1", "1.2.2"])
def test_aggregate_binds_release_and_both_installer_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: str,
) -> None:
    root = tmp_path / "qualified-source"
    inventory = root / "configs/generated/implementation_surface_inventory.json"
    inventory.parent.mkdir(parents=True)
    selected = {"schema": "cohesix-implementation-surface-inventory/v1",
                "release": {"version": version}}
    inventory.write_text(json.dumps(selected))
    git = ["git", "-C", str(root), "-c", "core.hooksPath=/dev/null",
           "-c", "user.name=Test", "-c", "user.email=test@example.com",
           "-c", "commit.gpgsign=false"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "commit", "-qm", "Select fixture release"], check=True)
    source = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    other_version = "1.2.1" if version == "1.2.0" else "1.2.0"
    inventory.write_text(json.dumps({**selected, "release": {"version": other_version}}))
    install_files = {}
    for host in ("macos", "linux"):
        path = tmp_path / f"{host}-installer.json"
        path.write_text("{}")
        install_files[host] = path
    release_path = tmp_path / "release.json"
    release_path.write_text("{}")
    packet = walkthrough(tmp_path)
    packet["source_commit"] = source
    walk_path = tmp_path / "walkthrough.json"
    walk_path.write_text(json.dumps(packet))
    reference = tmp_path / "reference.json"
    reference.write_text(json.dumps({
        "schema": adoption.SCHEMA, "source_root": str(root),
        "source_commit": source, "release_result": str(release_path),
        "macos_installer_result": str(install_files["macos"]),
        "linux_installer_result": str(install_files["linux"]),
        "walkthrough": str(walk_path),
    }))

    versions = dict.fromkeys(("release", "macos", "linux"), version)

    def result(path: Path, kind: str) -> dict[str, object]:
        if kind == "release":
            return {"version": versions["release"], "source_commit": source,
                    "checks": ["macos", "linux", "pi4", "macos-installer",
                               "linux-installer"],
                    "qualifications": [{"kind": f"{host}-installer",
                                        "sha256": hashlib.sha256(
                                            install_files[host].read_bytes()).hexdigest()}
                                       for host in ("macos", "linux")], }
        host = path.name.removesuffix("-installer.json")
        return {"host": host, "version": versions[host], "source_commit": source,
                "claim": "native-installer-publisher-and-installed-readback",
                "packages": [{"sha256": digest} for digest in sorted(PACKAGES[host])]}

    monkeypatch.setattr(adoption, "read_result", result)
    assert adoption.run_live("m28g-adoption-live", reference,
                             "mac-apple-m4-macos27", tmp_path / "result") == 0
    summary = json.loads((tmp_path / "result/summary.json").read_text())
    assert summary["result"] == "PASS"
    assert summary["version"] == version
    assert summary["native_outcome_reverified"] is False
    for kind, error in (("release", "exact assembled release result"),
                        ("macos", "macos installed package receipt"),
                        ("linux", "linux installed package receipt")):
        versions[kind] = other_version
        rejected = tmp_path / f"wrong-{kind}-version"
        with pytest.raises(ValueError, match=error):
            adoption.run_live("m28g-adoption-live", reference,
                              "mac-apple-m4-macos27", rejected)
        assert not rejected.exists()
        versions[kind] = version
    packet = {
        "schema": adoption.MANUAL_SCHEMA, "source_commit": source,
        "evaluator": {"kind": "person", "id": "Lukas Bower",
                      "independent": False},
        "method": "manual", "result": "PASS", "scope": sorted(adoption.MANUAL_SCOPE),
        "statement": "I completed the full adoption walkthrough manually and marked it PASS.",
        "package_sha256": {host: sorted(hashes) for host, hashes in PACKAGES.items()},
        "reported_at": "2026-09-28", "measurements": "not-recorded",
    }
    walk_path.write_text(json.dumps(packet))
    assert adoption.run_live("m28g-adoption-live", reference,
                             "mac-apple-m4-macos27", tmp_path / "manual-result") == 0
    manual = json.loads((tmp_path / "manual-result/summary.json").read_text())
    assert manual["proof_class"] == "owner_attested_host"
    assert manual["measurement_status"] == "not-recorded"
    with pytest.raises(ValueError, match="aggregate host"):
        adoption.run_live("m28g-adoption-live", reference,
                          "jetson-orin-nano-jp7", tmp_path / "wrong-host")
    assert not (tmp_path / "wrong-host").exists()
