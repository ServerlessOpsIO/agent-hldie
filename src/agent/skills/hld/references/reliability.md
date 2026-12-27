# Stage: reliability

File: `05-reliability.md`: how the system behaves when dependencies, infrastructure or
traffic fail.

## Sections

- `reliability`: reliability as a whole.
- `availability`: availability expectations, SLAs and SLOs.
- `failure_modes`: the ways it can fail and how each is mitigated: retries, graceful
  failure, dependency failure, capacity and scaling limits.
- `backups`: what is backed up, how often, how it is restored, and how restores are tested.
- `dr`: the disaster recovery strategy, with its RTOs and RPOs.

## Questions to ask, one at a time

- How available must it be? Are there SLAs or SLOs?
- What happens when each dependency is slow or down?
- Where are retries needed, and where must it fail gracefully?
- What is backed up, how often, and has a restore been tried?
- If the region or account were lost, how long to recover, and how much data could be lost?
