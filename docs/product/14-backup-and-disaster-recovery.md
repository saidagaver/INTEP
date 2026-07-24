# 14. Backup and Disaster Recovery

## Automated Backup/Restore Tooling — Implemented, Validated

`scripts/backup.py` and `scripts/restore.py` provide a backup/restore
procedure for the database and archived evidence. This has been
verified with an automated round-trip test
(`scripts/verify_backup_restore.py`): a backup is taken, restored into a
fresh location, and its contents are compared against the original —
including a **negative test** that confirms a deliberately tampered
backup is detected and rejected rather than silently restored.

## Migration-Based Schema Evolution — Implemented, Validated

The schema is defined exclusively through versioned, ordered migration
files (`migrations/0001` through `0007`). The migration runner applies
any pending migrations automatically at application startup
(`composition_root.build_container(run_migrations=True)`), on both the
SQLite and PostgreSQL backends. `schema.sql`/`schema_postgres.sql` are
generated snapshots for reference and are not themselves applied.

## Recovery Point / Recovery Time

The platform's backup tooling determines the mechanics of a backup and
restore; the actual **Recovery Point Objective (RPO)** and **Recovery
Time Objective (RTO)** for a given deployment are governed by how
frequently the deploying organization schedules backups and where they
are stored (see below) — these are operational/infrastructure decisions,
not values the platform enforces itself.

## What Is Customer-Provided

- **Backup scheduling** (a cron job, Kubernetes CronJob, or managed
  database provider's automated backup feature) that invokes the
  provided backup tooling or the database's own backup mechanism (e.g.
  PostgreSQL's `pg_dump`/continuous archiving/point-in-time recovery)
  on a defined cadence.
- **Off-site/geographically redundant backup storage.** The platform
  writes backups to a local path; shipping them to durable, redundant
  storage (object storage with versioning, a secondary datacenter, etc.)
  is an infrastructure responsibility.
- **A tested disaster-recovery runbook** for the deploying organization's
  specific infrastructure (failover procedures, DNS/traffic cutover,
  restore-time SLAs) — the platform provides the restore mechanism and
  its verification, not an organization-specific DR plan.
- **High-availability database infrastructure** (e.g. PostgreSQL
  streaming replication, a managed database service with automated
  failover) — see [16-scalability-and-high-availability.md](16-scalability-and-high-availability.md).

## Related Documentation

- [`docs/STAGING_DEPLOYMENT_RUNBOOK.md`](../STAGING_DEPLOYMENT_RUNBOOK.md)
  — a staging deployment runbook, useful as a starting template for a
  production runbook.
