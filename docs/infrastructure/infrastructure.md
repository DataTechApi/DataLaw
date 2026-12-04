# Infrastructure Guide — DataLaw

This guide describes what the repository defines. Open points are listed in the [handover risk register](../handover/README.md#risk-register).

## Overview

```text
GitHub (main) ──► GitHub Actions ──┬──► Frontend VM: Spring Boot JAR, port 8080
                                   └──► Backend VM: Python pipelines (uv)

Public sources (DataJud, BNP) ──► Backend VM ──► PostgreSQL ◄── Frontend VM
```

| Component | Technology | Location |
|---|---|---|
| Web application | Java 21, Spring Boot 4.1.1, Thymeleaf | Azure VM, `/home/azureuser/frontend` |
| Data pipelines | Python 3.12, uv | Azure VM, `/home/azureuser/backend` |
| Database | PostgreSQL 18 locally and in CI | Production location to confirm (risk R2) |
| CI/CD | GitHub Actions | `.github/workflows/deploy.yml` |

## Infrastructure files

| File | Purpose |
|---|---|
| `.github/workflows/deploy.yml` | Tests and deploy |
| `backend/infra/setup_vm.sh` | Installs base packages, Docker and uv on an Ubuntu VM |
| `backend/start.sh` | Syncs dependencies and runs the backend entry point |
| `backend/infra/migrate_with_backup.sh` | Validates a local backup and applies Alembic migrations |
| `docs/infrastructure/migration-runbook.md` | Production migration and recovery process |
| `docker-compose.yaml` | Local PostgreSQL only |

The workflow installs the versioned systemd unit `datalaw-backend.service` on each backend deploy.

## Local environment

Prerequisites: Git, Docker, uv and JDK 21.

### Guided script (Windows)

`scripts/datalaw-local.ps1` walks through every local step. Without parameters it opens a menu:

```powershell
.\scripts\datalaw-local.ps1
```

| Option | `-Acao` | What it does |
|---|---|---|
| 1 | `preparar` | Starts PostgreSQL, installs backend dependencies and applies migrations |
| 2 | `status` | Shows processes, courts, decisions with a result, precedents, curated theses, last DataJud loads and Gold tables |
| 3 | `ingerir` | Downloads more data from DataJud for a court (`-Tribunal tjsp`, `stj` or `tst`; `-Modo incremental`, `completa` or `retomar` with `-RunId`), then updates Silver and Gold |
| 4 | `brutos` | Reprocesses the raw files already in `backend/data/raw`, without calling the API, then rebuilds Gold |
| 5 | `gold` | Rebuilds every Gold table |
| 6 | `app` | Starts the web application (`-Porta`, default 8080) |
| 7 | `testes` | Runs backend lint and tests, including integration tests, and frontend tests |

Notes:

- The script always sets `DATABASE_URL` to the local Docker database for its session, so it never writes to a shared database.
- Ingestion needs a DataJud public API key. The script uses `DATAJUD_API_KEY` from the session or from `backend/.env`, or asks for it without echoing.
- An incremental load requires a completed historical load for that court; the script switches to a full load when there is none.
- A full load searches closed cases since March 2026 and can take a long time. If it stops, run it again with `-Modo retomar -RunId <id from the log>`.
- TST is labor justice and is outside the project's civil law scope.
- If PowerShell blocks the script, run it with `powershell -ExecutionPolicy Bypass -File .\scripts\datalaw-local.ps1`.
- The same script also runs on Linux with PowerShell 7 (`pwsh ./scripts/datalaw-local.ps1`); it then calls `./mvnw` instead of `mvnw.cmd`.

### Guided script (Linux)

`scripts/datalaw-local.sh` is the Bash equivalent, tested target Linux Mint and Ubuntu. Without parameters it opens a menu:

```bash
bash scripts/datalaw-local.sh
```

| Option | Action | What it does |
|---|---|---|
| 1 | `instalar` | Installs Docker, Docker Compose, JDK 21 and uv with `apt` (asks for `sudo`); log out and back in afterwards to use Docker without `sudo` |
| 2 | `preparar` | Starts PostgreSQL, installs backend dependencies and applies migrations |
| 3 | `restaurar [file]` | Loads a database backup made with `pg_dump -Fc` (default `datalaw.dump` at the repository root) |
| 4 | `status` | Shows processes, curated theses, collected e-SAJ rulings and analysed rulings per topic |
| 5 | `ingerir [tjsp\|stj\|tst] [incremental\|completa\|retomar] [RUN_ID]` | Downloads more DataJud (CNJ) processes, then rebuilds Gold; uses `DATAJUD_API_KEY` from the session or `backend/.env`, or asks for it without echoing |
| 6 | `brutos` | Reprocesses the raw files already in `backend/data/raw`, without calling the API, then rebuilds Gold |
| 7 | `gold` | Rebuilds every Gold table |
| 8 | `coletar "Topic" [pages]` | Collects public TJSP first-instance rulings from e-SAJ for a topic, then analyses them |
| 9 | `analisar` | Re-runs the structured analysis of the collected rulings |
| 10 | `app [port]` | Starts the web application (default port 8080) |

Moving the demo data to another machine:

```bash
docker exec datalaw_db pg_dump -U datalaw -d datalaw_db -Fc -f /tmp/datalaw.dump
docker cp datalaw_db:/tmp/datalaw.dump ./datalaw.dump
```

Copy the repository folder (with `datalaw.dump`, which Git ignores) to the other machine and run `bash scripts/datalaw-local.sh restaurar`. Shell scripts and `frontend/mvnw` keep LF line endings through `.gitattributes`; the Linux script makes `mvnw` executable before using it.

### Manual steps

```bash
docker compose up -d
```

```bash
cd backend
uv sync --all-groups
uv run alembic upgrade head
```

Create `backend/.env`:

```env
DATAJUD_API_KEY=cDZHYzlZa0JadVREZDJCendQbXY6SkJlTzNjLV9TRENyQk1RdnFKZGRQdw==
DATABASE_URL=postgresql+psycopg://datalaw:datalaw@localhost:5432/datalaw_db
```

Run the frontend with Spring environment variables, since `application.properties` is not versioned:

```bash
cd frontend
SPRING_DATASOURCE_URL=jdbc:postgresql://localhost:5432/datalaw_db SPRING_DATASOURCE_USERNAME=datalaw SPRING_DATASOURCE_PASSWORD=datalaw ./mvnw spring-boot:run
```

The local credentials are for development only.

## CI/CD pipeline

| Event | Backend tests | Frontend deploy | Backend deploy |
|---|---|---|---|
| Pull request to `main` | Runs | No | No |
| Push to `main`, tests pass | Runs | Runs | Runs |
| Push to `main`, tests fail | Fails | Blocked | Blocked |
| Push to another branch | No | No | No |

**`test` job:** starts PostgreSQL 18, then runs lint, format check, unit tests, migrations, Alembic metadata validation, a backup restore validation and integration tests for the backend.

**`build-and-deploy-frontend` job:** runs `./mvnw test`, builds the JAR, renames the previous JAR with a timestamp, copies the new one and restarts `datalaw.service`.

**`deploy-backend` job:** serializes production backend deploys, copies `backend/`, synchronizes dependencies, validates a local PostgreSQL backup by restoring it in an isolated container, applies migrations and executes `datalaw-backend.service` as a one-shot incremental job. See the [Migration Runbook](migration-runbook.md) for the complete process.

The two deploy jobs are independent, so one can succeed while the other fails. Frontend test failures happen only here, after the merge.

## Configuration and secrets

**GitHub Actions secrets**

| Secret | Purpose |
|---|---|
| `AZURE_VM_HOST` | Backend VM host |
| `AZURE_VM_USER` | Backend VM SSH user |
| `AZURE_VM_SSH_KEY` | Backend VM private key |
| `AZURE_FRONTEND_VM_HOST` | Frontend VM host |
| `AZURE_FRONTEND_VM_USER` | Frontend VM SSH user |
| `AZURE_FRONTEND_VM_SSH_KEY` | Frontend VM private key |
| `DATAJUD_API_KEY` | DataJud API key |

**Runtime configuration**

| Setting | Component | Where |
|---|---|---|
| `DATABASE_URL` | Backend | `.env` on the VM |
| `DATAJUD_API_KEY` | Backend | `.env` on the VM |
| `LOG_LEVEL` | Backend | systemd unit |
| Datasource settings | Frontend | Not versioned; the location on the VM must be confirmed (risk R1) |
| `SERVER_PORT` | Frontend | systemd unit |

Rotate all secrets at handover. Never store them in the repository.

## Operations runbook

**Check services**

```bash
sudo systemctl status datalaw.service
sudo systemctl status datalaw-backend.service
```

**Run the pipeline manually** (in `/home/azureuser/backend`)

| Command | Effect |
|---|---|
| `uv run python -m data_law.main` | Incremental ingestion |
| `uv run task full-ingest` | Historical ingestion |
| `uv run task bronze-load` | Reprocess raw files into Bronze |
| `uv run task silver-load` | Update Silver |
| `uv run task gold-load` | Rebuild every Gold table |
| `uv run task gold-load -- --name topic_results` | Rebuild one Gold table |

Run `gold-load` after ingestion. The incremental load requires a completed historical load.

**Roll back the frontend**

```bash
cd /home/azureuser/frontend
ls -1t datalaw_backup_*.jar
cp datalaw_backup_YYYYMMDDHHMMSS.jar datalaw.jar
sudo systemctl restart datalaw.service
```

**Roll back the backend:** revert the commit in a pull request and merge it, which deploys the previous code.

**Database recovery:** follow the [Migration Runbook](migration-runbook.md). It defines backup validation, restoration and corrective migration procedures.

**Provision a new VM**

1. Create an Ubuntu VM and allow SSH from GitHub Actions.
2. Run `backend/infra/setup_vm.sh`, then log out and back in.
3. For the frontend VM, install JDK 21. The setup script does not install Java.
4. Create the runtime configuration.
5. Update the GitHub secrets.
6. Deploy through a merge to `main`.
