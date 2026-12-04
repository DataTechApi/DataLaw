# Migration Runbook

This runbook defines the operational process for database migrations in the
DataLaw backend.

## Preconditions

- A pull request has passed the backend CI gates, including `alembic upgrade
  head`, `alembic check`, integration tests and the backup restore validation.
- The backend VM has Docker and access to the PostgreSQL database configured in
  `backend/.env`.
- The backend deployment is the only active deployment for the production
  database. GitHub Actions serializes this job and Alembic acquires a database
  advisory lock before changing the schema.

## Deployment process

The backend deploy job performs the following sequence:

1. Synchronize the locked Python dependencies with `uv sync`.
2. Record the current Alembic revision and create a PostgreSQL custom-format
   dump in `/home/azureuser/backups/datalaw/postgres`.
3. Restore that dump to an isolated PostgreSQL 18 container and verify that its
   Alembic revision matches the recorded revision.
4. Apply `alembic upgrade head`. Migration execution has a 15-second lock
   timeout, a 30-minute statement timeout and a transaction advisory lock.
5. Verify that the database revision equals the sole Alembic head.
6. Keep the seven most recent pre-migration dumps after a successful upgrade.
7. Install the versioned systemd unit and execute the incremental backend job.
   The deployment succeeds only when the unit reports `active (exited)`,
   `Result=success` and exit status `0`.

The job and its SSH command have a 30-minute and 40-minute timeout,
respectively. Any failure stops the deployment before the backend job starts.

## Recovery process

Use the latest validated dump when database restoration is required. Restore it
only into the intended database after approval of the incident owner, then
check the Alembic revision and run the normal deployment process.

For a schema or application defect, prefer a new corrective migration and a
new deployment. Do not use `alembic downgrade` as the routine production
rollback procedure.

### Legacy database recovery

For a database restored at revision `20260921_01`, first validate its backup
and confirm that no other deployment is running. From `backend/`, run:

```bash
./infra/repair_legacy_bronze_v1.sh
```

The command validates the legacy revision and Bronze records, prepares the
required process identity fields, updates the recorded revision atomically and
continues the normal upgrade to the current head. It stops without changing
the database when the revision, payload identity or record uniqueness is not
valid for the procedure.

## Operational evidence

For each production deployment, retain the GitHub Actions run URL, the backup
filename, the Alembic revision before and after migration, and the final
systemd result. Backup files are local to the backend VM and are retained only
for the seven most recent successful deployments.
