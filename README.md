# Migration audit

Compare two frozen local directory trees before accepting a migration. This Python 3.10+ reference records relative paths, sizes, SHA-256 digests and limited read-only SQLite checks. It never contacts a server, changes a cloud resource or reads a live service through an API. All examples are synthetic. [中文快速上手](README.zh-CN.md)

## Try the offline rehearsal

```sh
python demo.py
python -m unittest -v
```

The demo builds two temporary trees, creates a small SQLite database and copies it unchanged. The comparison should show one missing `archives/history.txt`, one changed `schedule.txt`, one added `notes.txt` and no SQLite warnings. The demo exits successfully when it observes these deliberate differences. The actual comparison command returns 1 when it finds differences.

## Collect and compare evidence

Prepare two **frozen, local copies** of the same logical subtree, with matching relative paths. Keep the output manifests outside both trees. For example, if the input directories are called `source-copy` and `target-copy`, use the following commands.

```sh
python audit.py snapshot source-copy before.manifest.json
python audit.py snapshot target-copy after.manifest.json
python audit.py compare before.manifest.json after.manifest.json
```

The command named `snapshot` creates a manifest of existing files. It does not copy files, freeze writers, take a disk snapshot or create a backup. Each destination must be new. Each input must contain at least one regular file. Symbolic links, reparse points and special files are rejected. Hidden files are included. Use only trusted local directory trees. Isolate each logical workload before comparing a consolidated destination.

| Result | Interpretation |
| --- | --- |
| `missing` | A source path has no target counterpart. Investigate before rollback options expire. |
| `changed` | Size or digest differs at the same relative path. Review intended transformations separately. |
| `added` | A path exists only on the target. Check whether startup generated it or another workload supplied it. |
| `source_warnings`, `target_warnings` | Database or sidecar findings require review even when every byte matches. |

Exit code 0 means no findings for the selected operation. Code 1 indicates findings and code 2 indicates an invalid input or failed operation. An interrupted manifest write can leave a partial file. Discard that output and use a fresh name. Treat manifests as private evidence because filenames and content digests can disclose information.

### SQLite and live-data limits

- Files with a SQLite header or the suffix `.db`, `.sqlite` or `.sqlite3` receive a read-only `PRAGMA quick_check(1)` using a URI with `mode=ro` and `immutable=1`. The tool creates no SQLite journals and performs no repair. Empty or unreadable candidates receive a warning. Other database formats with a matching suffix may also be flagged.
- **Never point this scanner at an active database.** The immutable connection assumes the file cannot change. If a corresponding `-wal`, `-shm` or `-journal` exists, the tool skips the database check and flags the sidecar. An isolated main file might already be missing committed WAL changes. A clean check cannot detect that loss. Preserve the original set and obtain a consistent, standalone export through the application's backup process. Do not delete sidecars to force a passing result.
- Matching hashes establish byte equality for the files enumerated. Those checks cannot establish whether the original inventory was complete, whether a queue was drained or whether a channel can log in. SQLite quick checks do not validate business records or foreign-key relationships. The scanner excludes empty directories, ownership, permissions, extended attributes and environment configuration. The per-file change check cannot establish a single consistent instant across a tree.
- The manifest is unsigned. Preserve a trusted copy separately, record the capture time and freeze boundary externally, and compare counts and time ranges through application-level reports. Two logically equivalent exports may have different SQLite bytes.

## Checklist A · Moving a 4 GB workload to an 8 GB instance

This rehearsal assumes a replacement host with twice the memory and the same logical workload. It also applies to staging a restore before an in-place resize. Choose a maintenance window and nominate the person responsible for deciding whether to roll back.

### Before the move

- [ ] Record expected memory, CPU architecture, storage mounts, free space, application versions, service dependencies, time zone and baseline memory pressure. Check that the larger host can mount the required volumes and run the existing workloads.
- [ ] Inventory all persistent roots, database files, attachment stores, archived history, queue state, channel bindings, timer definitions and runtime settings. Document credential dependencies through references maintained separately from the manifests.
- [ ] Record the current static IP association and routing plan, including inbound callbacks, DNS records, allowed outbound addresses and any separate service endpoints. Decide which association will move and how to restore it if required.
- [ ] Pause schedules and inbound consumers, drain or record pending operations and stop writers at a known boundary. Record the last accepted event for each channel. Preserve application-consistent backups and snapshots of every relevant volume. Verify a restore in isolation.
- [ ] Capture a baseline manifest per frozen root. Record application counts, earliest and latest history dates, attachment totals, pending deliveries and the last successful run of each timer.

### Restore, switch and validate

- [ ] Restore onto the 8 GB target while keeping consumers, timers and outbound delivery disabled. Confirm available memory, service memory limits, storage access, ownership, clock and time zone. Review expected configuration differences individually.
- [ ] Compare frozen target roots to the baseline before services rewrite files. Resolve every unexpected difference. Check the source and destination SQLite warnings and independently verify the restored application can read representative older and newer records.
- [ ] Keep the old writer stopped. Apply the planned static IP or routing change through the authorized operating process. Confirm inbound reachability and the intended outbound identity without enabling duplicate consumers.
- [ ] Activate one channel at a time. Check account ownership, conversation mappings, recent history, last processed events, attachment access and queue boundaries. Verify a controlled test message cannot appear twice.
- [ ] Restore schedules individually. Reconcile last run, next run, time zone, missed intervals and any catch-up behavior. Check that only one scheduler owns each job. Compare memory pressure, restart counts, queue lag and error rates with the recorded baseline.

### Rollback gate

- [ ] Roll back if essential state is missing, the target cannot serve an expected route, or duplicate processing appears. Pause the new writers and timers first. Preserve post-cutover changes and reconcile them before restoring an older copy. Reverse the static IP or routing change, resume only the selected source services and verify the event boundary. Retain both sets of evidence until the owner accepts the outcome.

## Checklist B · Consolidating separate EC2 workloads

A consolidation combines multiple independent inventories. Keep their identities and rollback boundaries distinct even when they share one target machine.

1. **Map each source separately.** Record a synthetic workload label, source root, target namespace, database, channel set, history coverage, timer owner and rollback unit. Check for collisions in ports, filenames, service names, scheduled jobs and shared state. Budget aggregate peak memory, disk growth and restore space.
2. **Preserve independent recovery points.** Freeze sources at documented boundaries and retain snapshots and application-level backups per workload. Establish a separate baseline manifest for each source. Confirm the destination namespaces cannot overwrite one another.
3. **Reconcile historical archives explicitly.** Compare known conversation lists, monthly record counts, oldest and newest timestamps, attachment indexes and archived directories against an independent historical inventory. If an archive is absent on both machines, a manifest comparison can still pass. Record the gap, affected period, last trusted backup and recovery owner. Restore from verified copies where available. Mark unresolved history as missing and obtain explicit acceptance before declaring coverage complete.
4. **Stage one workload at a time.** Compare each target subtree against its own baseline. Validate account separation and queue ownership while disabled. If data must be merged, retain the original manifests and record transformation rules plus before-and-after logical counts. A hash mismatch alone cannot validate a merge.
5. **Plan routing separately.** Map each old static IP, callback and allowlist to its intended target. Check which routes can change independently. Avoid assuming one address can replace every source endpoint. Confirm one active consumer per channel and one scheduler per timer after each switch.
6. **Retain a selective rollback.** Stop the affected target workload, preserve its new events, reconcile the delta and restore its previous route and writer without disturbing already validated workloads. Resolve shared dependencies first if a selective rollback is impossible. Keep source backups and snapshots until the agreed observation period and archive reconciliation are complete.

These checklists are generalized planning aids. The program performs only local file comparison and limited SQLite health checks. It cannot execute, approve or certify a migration.

## Related work

[Project directory and development notes](https://github.com/ethanShen1017/engineering-projects) · [MIT license](LICENSE)
