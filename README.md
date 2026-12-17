# Ansible fleet readiness

Which machines need attention before the next patch window? This playbook checks available space on the root filesystem and the Debian/Ubuntu reboot marker, then writes a JSON report on the controller. It never installs updates, restarts services or reboots machines.

I use inventory groups to decide which systems are in scope. A workstation used to administer other hosts should stay out of routine maintenance even if someone accidentally adds it to the managed group. The sample inventory includes that mistake so the test suite can catch a regression.

## Example report

All names and measurements in the [demo inventory](inventory/demo.yml) and [sample JSON](examples/readiness.json) are synthetic.

| Host | Free MiB | Reboot marker | Result | Reason |
|---|---:|---|---|---|
| app-01 | 8192 | Absent | READY | Both checks passed |
| app-02 | 2047 | Absent | HOLD | Below the minimum |
| app-03 | 2048 | Present | HOLD | Prior reboot pending |
| app-04 | 2048 | Unknown | HOLD | Missing observation |
| app-05 | 2048 | Absent | READY | Exactly at the minimum |
| app-06 | 100 | Present | HOLD | Both issues reported |

The control-only host and the host in both groups are excluded from the assessment and report.

## Run the demo

Use a Linux controller with Python 3.12 and a virtual environment. The demo uses Ansible's local connection and invented measurements. No cloud credentials or separate servers are needed.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ansible-playbook -i inventory/demo.yml readiness.yml --check
ansible-playbook -i inventory/demo.yml readiness.yml
cat reports/readiness.json
```

Repeat the last playbook command with unchanged inputs to see zero changes. To try a higher minimum, append `-e '{"minimum_free_mib":4096}'` to the playbook command.

## Try real readings locally

On Debian or Ubuntu, preview the current machine with:

```bash
ansible-playbook -i inventory/local.yml readiness.yml --check
```

The collector uses Ansible facts, `df -Pk /` and a file existence check. In check mode it still reads the filesystem but skips writing the report. Omit `--check` to replace the controller's latest report. The report directory and file are owner-only and git-ignored. Keep private inventories outside the repository or under `private/`.

## Decisions and limits

- [The playbook](readiness.yml) targets `managed:!control`. The second play runs on localhost to avoid concurrent report writes.
- [The role](roles/readiness/tasks/main.yml) uses a configurable minimum of 2,048 MiB. Treat it as a sample policy. Actual package size, separate boot partitions, inodes and backup freshness need their own checks.
- Missing or malformed readings result in HOLD. Missing assessments also default to HOLD. A missing reboot marker only means the marker was absent.
- READY means these two checks passed. Approval for a maintenance window remains a human decision.
- A successful play can contain HOLD decisions. Check the report itself. Discard results after a failed run or a preview because an older report may still exist. Run both plays together without `--limit`.

## Continuous integration

[GitHub Actions](.github/workflows/verify.yml) runs the same test command on pushes and pull requests:

```bash
python tests/verify.py
```

The suite uses an isolated temporary directory. It checks syntax, inventory exclusions, check mode, file permissions, sample output, repeated runs, invalid inputs, threshold changes and actual local collection. No live report is uploaded.
