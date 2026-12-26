"""Rebuild a committed checkout from the exact release archive without upstream access."""

import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

root = Path(__file__).resolve().parents[1]


# Written by hand or kept from the BigQuery run. Everything else in exports/ is generated.
NOT_GENERATED = [
    "exports/cloud/README.md",
    "exports/cloud/*-schema.json",
    "exports/cloud/platform-verification.json",
    "exports/cloud/power-query-import.m",
    "exports/cloud/spatial-result.txt",
    "exports/cloud/verified-spatial-reconciliation.sql",
]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generated_files():
    """Every published data file that the code writes."""
    tracked = subprocess.check_output(
        ["git", "ls-files", "exports", "site/data"], cwd=root, text=True
    ).splitlines()
    return [
        name for name in tracked if not any(Path(name).match(kept) for kept in NOT_GENERATED)
    ] + ["evidence/sensitivity.json"]


release_info = json.loads((root / "evidence/release.json").read_text())
release = root / "release/transport-inputs-8c293a52745057c4.tar.gz"
if sha(release) != "62661bb1f4116e86be3249173d263aded3a21d110a592fd0f47a2d1ed6e65a55":
    raise ValueError("release archive hash mismatch")
with tempfile.TemporaryDirectory(prefix="transport-clean-rebuild-") as td:
    temp = Path(td)
    target = temp / "checkout"
    target.mkdir()
    code = temp / "code.tar"
    with code.open("wb") as stream:
        subprocess.run(["git", "archive", "HEAD"], cwd=root, check=True, stdout=stream)
    for archive in (code, release):
        with tarfile.open(archive) as tf:
            tf.extractall(target, filter="data")
    # The rebuild has to write these itself: a copy left in place would always match.
    published = generated_files()
    for name in published:
        (target / name).unlink()
    env = dict(os.environ, PYTHONPATH=str(target / "src"))
    commands = [
        ["-m", "transport.acquire", (target / "evidence/snapshot-path.txt").read_text().strip()],
        ["-m", "transport.pipeline", "freeze"],
        ["-m", "transport.pipeline", "evaluate"],
        ["-m", "transport.map_layers"],
        ["-m", "transport.roads"],
        ["-m", "transport.cloud_export"],
        ["-m", "transport.sensitivity"],
        ["-m", "transport.exports"],
    ]
    executions = []
    for args in commands:
        started = time.monotonic()
        result = subprocess.run(
            [sys.executable, *args],
            cwd=target,
            env=env,
            text=True,
            capture_output=True,
            timeout=120,
        )
        executions.append(
            {
                "command": "python " + " ".join(args),
                "exit_code": result.returncode,
                "seconds": round(time.monotonic() - started, 3),
            }
        )
        if result.returncode:
            raise RuntimeError(result.stdout + "\n" + result.stderr)
    same = sha(target / "evidence/results.json") == sha(root / "evidence/results.json")
    if not same:
        raise ValueError("rebuilt result differs from historical result")
    compared = {
        name: (target / name).is_file() and sha(root / name) == sha(target / name)
        for name in published
    }
    if not all(compared.values()):
        raise ValueError(f"published files differ: {[n for n, ok in compared.items() if not ok]}")
    report = {
        "status": "passed",
        "recorded_utc": datetime.now(UTC).isoformat(),
        "code_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True
        ).strip(),
        "snapshot_id": "8c293a52745057c4",
        "release_sha256": sha(release),
        "result_sha256": sha(target / "evidence/results.json"),
        "same_as_recorded": same,
        "files_identical": compared,
        "commands": executions,
        "scope": "Fresh code extraction and frozen data archive, existing pinned runtime reused; no upstream network calls. Raw hashes, curated data, frozen settings and results checked for equality. The original download was a single pass.",
    }
    (root / "evidence/reproducibility.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
