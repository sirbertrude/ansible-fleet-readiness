"""Run the playbook in a clean directory without touching any user report."""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(inventory, *args, expected_success=True):
    cmd = ["ansible-playbook", "-i", f"inventory/{inventory}.yml", "readiness.yml", *args]
    result = subprocess.run(cmd, cwd=work, text=True, capture_output=True, timeout=90)
    if (result.returncode == 0) != expected_success:
        raise RuntimeError(result.stdout + result.stderr)
    return result.stdout


with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    for item in ("inventory", "roles", "templates"):
        shutil.copytree(ROOT / item, work / item)
    shutil.copy2(ROOT / "readiness.yml", work)
    report = work / "reports/readiness.json"
    run("demo", "--syntax-check")
    preview = run("demo", "--check")
    assert "missing_reboot_status" in preview and not report.exists()
    first = run("demo")
    assert "admin-01" not in first and "app-07" not in first
    assert report.stat().st_mode & 0o777 == 0o600
    assert report.parent.stat().st_mode & 0o777 == 0o700
    data = json.loads(report.read_text())
    assert data == json.loads((ROOT / "examples/readiness.json").read_text())
    assert set(data) == {f"app-{i:02d}" for i in range(1, 7)}
    expected = [[], ["low_disk"], ["reboot_pending"], ["missing_reboot_status"],
                [], ["low_disk", "reboot_pending"]]
    for host, reasons in zip(sorted(data), expected):
        assert data[host]["reasons"] == reasons
        assert data[host]["status"] == ("HOLD" if reasons else "READY")
    before = report.read_bytes()
    second = run("demo")
    assert before == report.read_bytes()
    assert len(re.findall(r"changed=0\b", second)) == 7, second
    print("PASS: scope, preview, permissions, six decisions, repeat run with zero changes")
    run("demo", "-e", '{"minimum_free_mib":2049}')
    assert json.loads(report.read_text())["app-05"]["reasons"] == ["low_disk"]
    run("demo", "-e", '{"minimum_free_mib":-1}', expected_success=False)
    run("demo", "-e", '{"sample":{"free_mib":"4096","reboot_pending":"false"}}')
    assert all(r["reasons"] == ["missing_disk", "missing_reboot_status"]
               for r in json.loads(report.read_text()).values())
    run("demo", "-e", '{"sample":{}}')
    assert all(r["status"] == "HOLD" for r in json.loads(report.read_text()).values())
    print("PASS: threshold override, invalid policy, wrong types, missing evidence")
    run("local")
    local = json.loads(report.read_text())["local-test"]
    assert local["mode"] == "observed"
    assert isinstance(local["free_mib"], int) and isinstance(local["reboot_pending"], bool)
    print("PASS: live local Debian/Ubuntu collector")
