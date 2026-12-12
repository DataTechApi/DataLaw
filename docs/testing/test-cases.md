<div align="center">

# TEST CASES
### DataLaw — Automated Test Documentation
#### Sprint 3

</div>

<p align="center">
  <a href="#memo-overview">Overview</a> •
  <a href="#arrow_forward-how-to-run">How to Run</a> •
  <a href="#dart-test-strategy">Test Strategy</a> •
  <a href="#arrows_counterclockwise-test-flow">Test Flow</a> •
  <a href="#bar_chart-coverage-summary">Coverage</a> •
  <a href="#test_tube-backend-test-cases">Backend Test Cases</a> •
  <a href="#test_tube-frontend-test-cases">Frontend Test Cases</a> •
  <a href="#robot-continuous-integration">CI</a> •
  <a href="#clipboard-execution-report">Execution Report</a>
</p>

<br>

<h1 id="memo-overview">📝 Overview</h1>

<p align="justify">
This document describes the automated test strategy of DataLaw and lists every test case currently implemented. Each test case shows the scenario being exercised and the expected result, so it can be reviewed without reading the test code. It supports the requirements <b>RNF05 — Unit/integration tests</b> and <b>RNF06 — Functional tests</b>, and the backlog items <b>SCRUM-127</b> (Sprint 2 tests: SCRUM-129 to SCRUM-136) and <b>SCRUM-163</b> (Sprint 3 test documentation). Requirement-to-test links are kept in the <a href="../requirements/traceability.md">traceability matrix</a>.
</p>

| Area | Framework | Test cases | Executions | Result |
|---|---|---|---|---|
| Backend (`backend/tests`) | pytest | 158 | 272 (parametrized) | Latest check (2026-11-19): 267 passed; 5 integration tests not run |
| Frontend (`frontend/src/test`) | JUnit 5, Mockito, Spring MockMvc | 42 | 42 | 42 passed |
| **Total** | | **200** | **314** | **309 passed; 5 integration tests not run in the latest check** |

<p align="justify">
The five PostgreSQL integration tests (<code>TC-BRZ-014</code>, <code>TC-GLD-012</code> to <code>TC-GLD-014</code> and <code>TC-GLD-016</code>) belong to the full suite but were excluded from the latest check with <code>-m "not integration"</code>. They are skipped when the <code>DATABASE_URL</code> environment variable is not set. Use a disposable local or CI PostgreSQL database for them.
</p>

## **Test Levels**

| Level | Status | Description |
|---|---|---|
| Unit | Implemented | Functions, methods, services and controllers tested in isolation with fakes and mocks. No database, network or Docker required. |
| Integration | Partial | Five tests run against a real PostgreSQL database (the local Docker Compose database or the CI service container): the Bronze upsert (`TC-BRZ-014`) and the Gold indicator recipes (`TC-GLD-012` to `TC-GLD-014`, `TC-GLD-016`). Still planned: the older Gold recipes, `ProcessoRepository` native queries and the tribunal filter of the Silver sync. |
| End-to-end | Not planned for Sprint 3 | Raw files → Bronze → Silver → Gold → dashboard. |

<br>

<h1 id="arrow_forward-how-to-run">▶️ How to Run</h1>

## **Backend**

| Goal | Command (inside `backend/`) |
|---|---|
| Full suite (regression) | `uv run task test` |
| Unit tests only | `uv run pytest -m "not integration"` |
| Integration tests only | See [Integration tests locally](#integration-tests-locally) below |
| One file or one test | `uv run pytest tests/ingestion/test_bronze.py -v` |
| Lint and formatting | `uv run ruff check src tests` and `uv run ruff format --check src tests` |

> **Windows:** if Windows App Control blocks the executables created in `.venv` (`os error 4551`), run the suite with the system Python in a separate environment:
> `$env:UV_PROJECT_ENVIRONMENT="$HOME\datalaw-venv"` and then `uv run --python <path-to-system-python.exe> --all-groups python -m pytest`.

With the coverage report (installs `pytest-cov` only for this execution):

```bash
uv run --with pytest-cov pytest --cov=data_law --cov-branch --cov-report=term-missing
```

## **Frontend**

```bash
cd frontend
./mvnw test
```

With the JaCoCo coverage report (the plugin is called from the command line, so `pom.xml` does not need to change):

```bash
./mvnw org.jacoco:jacoco-maven-plugin:0.8.14:prepare-agent test org.jacoco:jacoco-maven-plugin:0.8.14:report
```

The report is generated at `frontend/target/site/jacoco/index.html`. On Windows PowerShell use `.\mvnw.cmd` instead of `./mvnw`.

## **Integration tests locally**

The integration tests use the same local environment described in [DevOps — Ambiente Local de Desenvolvimento](../architecture/Devops.md#ambiente-local-de-desenvolvimento):

1. Start the local PostgreSQL 18 from the repository root: `docker compose up -d` (container `datalaw_db`).
2. In `backend/.env`, set `DATABASE_URL=postgresql+psycopg://datalaw:<password>@localhost:5432/datalaw_db`.
3. Create the schemas and tables: `uv run alembic upgrade head` (inside `backend/`).
4. Run the tests: `uv run pytest -m integration`.

> **Warning:** the integration test writes and deletes rows in `bronze.datajud_extract`. Run it only against the local Docker database or the CI service container, never with a `DATABASE_URL` pointing to a shared or production database.

<br>

<h1 id="dart-test-strategy">🎯 Test Strategy</h1>

## **Unit of Test**

<p align="justify">
The smallest unit analyzed is the <b>function</b> in Python and the <b>method</b> in Java. It is the smallest piece of code with verifiable behavior: inputs, processing and an observable output. When a unit test fails, it points to the exact function that broke. Larger units, such as a whole service with every external dependency replaced by test doubles (for example <code>DataJudIngestionService.run_full()</code>), are also tested at the unit level.
</p>

## **Why Unit Tests First**

- **Independence from the environment:** unit tests run without Docker, PostgreSQL or a configured `.env`, so they never write to a database by accident and run the same way on any machine.
- **Speed:** the whole unit suite runs in seconds, so it can run on every change and work as the regression suite.
- **Precision:** a failure identifies the function that broke instead of a whole pipeline.
- **Where the logic lives:** most business rules are small, deterministic functions (response validation, date windows, type conversion, change detection by hash).

## **Scenarios per Unit**

| Scenario | Purpose | Example |
|---|---|---|
| Positive (happy path) | Valid input produces the expected output | 2026-09-15 minus 6 months → 2026-03-15 (`TC-ING-020`) |
| Negative | Invalid input or failure is handled safely | DataJud timeout stops the run and the checkpoint is not saved (`TC-ING-009`) |
| Edge case | Valid input at the limit, where bugs usually hide | 2026-08-31 minus 6 months → 2026-02-28, and 2028-02-29 in a leap year (`TC-ING-020`) |

## **Practices**

- **Isolation:** external dependencies are replaced by test doubles — in-memory fake sessions and engines for PostgreSQL, `monkeypatch`/`unittest.mock` for the DataJud and BNP HTTP APIs, `tmp_path` for raw files, and `@MockitoBean` / `@Mock` for Spring beans.
- **Determinism:** dates are fixed or computed relative to `now`, and no test depends on execution order or on data stored in a real database.
- **Parametrization:** a single test case may run several times with different inputs (`@pytest.mark.parametrize`). The number of inputs is shown in the **Inputs** column.
- **Naming:** test names describe the behavior being verified (`test_<unit>_<expected_behavior>` in Python, descriptive method names in Java).
- **Markers:** tests that need PostgreSQL are marked with `@pytest.mark.integration` and skip automatically when no database is configured.
- **Regression:** there is no separate regression suite. Every existing test is part of it, and the full suite runs before each push and on every Pull Request to `main`.
- **Validating a new test:** a new test must fail when the code it covers is broken on purpose, and pass again when the change is reverted.

<details>
  <summary><b>Test Case ID Convention</b></summary>

Every test case is identified as `TC-<AREA>-<NUMBER>`.

| Prefix | Area |
|---|---|
| `TC-INF` | Database infrastructure (ORM mappings, sessions) |
| `TC-SMK` | Test suite smoke check |
| `TC-BRZ` | Bronze layer (raw files and upsert) |
| `TC-ING` | DataJud ingestion service and helpers |
| `TC-API` | DataJud HTTP client |
| `TC-STO` | Raw file storage |
| `TC-JUR` | Jurisprudence and precedents (BNP API) |
| `TC-ANA` | Structured decision analysis (curated load and screen) |
| `TC-CLI` | Command-line entry point |
| `TC-SLV` | Silver layer transformations |
| `TC-SYN` | Bronze → Silver synchronization |
| `TC-GLD` | Gold recipe registry and recipes |
| `TC-GMT` | Gold materializer |
| `TC-WH` | Analytical warehouse queries |
| `TC-FE-CTL` | Frontend controller and view |
| `TC-FE-SVC` | Frontend service |

</details>

<br>

<h1 id="arrows_counterclockwise-test-flow">🔄 Test Flow</h1>

<p align="justify">
This section describes the whole testing process: <b>what</b> is done, <b>who</b> does it, <b>when</b>, <b>where</b> and <b>why</b>. It exists because DataLaw will be maintained by the client's team and because a merge to <code>main</code> deploys to production with no manual step. Since nothing stands between the merge and production, the tests must be written together with the code and must stop an error before the merge. A process that is not written down, or that does not say who does each step and when, is not followed, and the regressions of Sprint 2 and Sprint 3 (see the <a href="#clipboard-execution-report">Execution Report</a>) happened for that reason.
</p>

## **Roles**

| Role | Who in the project | What this role does in the test process |
|---|---|---|
| Product Owner | Cauê Gandini | Owns the backlog item and its Jira task with the client, and writes the task description with the team. Confirms the business rules. **Reviews and approves the Pull Requests**, and approves the functionality at the end (Definition of Done). The Product Owner defines *what* the software must do; he does **not** write or design the tests. |
| Scrum Master | Jackson Moraes | Makes sure the steps and gates below are followed by the team. Removes blockers. At the sprint review, checks that the Definition of Done items about tests were met. |
| Developer (author) | Cleber Kirch, Davi Gramacho, Pablo Lima (all three, with no single test owner) | Each developer reads the task description, **designs the test scenarios** (positive, negative and edge cases), writes the function **and its unit test**, runs the local checks, commits and opens the Pull Request. Each one also adds the test cases of the task to this document and the traceability matrix, and fixes whatever the CI or the review reports. At the end of each sprint the developers measure the coverage and update the Coverage Summary and the Execution Report together. |
| Reviewer | Product Owner (Cauê Gandini) | Applies the review checklist to each Pull Request, including "are success and failure cases tested?", and approves or rejects it. |
| CI (GitHub Actions) | Automatic, `.github/workflows/deploy.yml` | Runs lint, formatting, unit tests, migrations, integration tests and the frontend build and tests in a clean environment. Blocks the deploy when something fails. |
| Client team | Receives the project at handover | Takes over every role above. The same steps apply, and the owners of each area are defined in [Code Governance](../governance/code-governance.md#ownership). |

### Who writes the tests, and why it is not the Product Owner

<p align="justify">
The tests are written by the <b>developers</b>, never by the Product Owner. The Product Owner writes the task description, which says <i>what</i> the software must do. The developer decides <i>how to verify it</i>: which inputs, which expected outputs and which negative and edge cases become test cases, and writes them as code. If the tests were derived and written by the person who wrote the task description, the same person would define the requirement and check it, and nobody would check the requirement itself. Keeping the two apart gives two independent views of the same rule: the description from the business side and the tests from the technical side. A difference between them shows up as a failing test or as a question to the Product Owner before the merge.
</p>

| Question | Answer |
|---|---|
| Who defines what the software must do? | The Product Owner, in the Jira task description |
| Who decides which scenarios are tested? | The developer of the task |
| Who writes the test code? | The developer of the task |
| Who runs the tests? | The developer locally and the CI on every Pull Request |
| Who checks that the tests exist and cover success and failure? | The reviewer of the Pull Request (the Product Owner), using the checklist; the Product Owner checks coverage of the rule, he does not write the tests |
| Who approves the result? | The Product Owner, against the task description |

## **Overview**

```text
Jira task description ─▶ branch ─▶ function + unit test ─▶ validate the test ─▶ local regression + lint
        (PO + team)       (dev)            (dev)                 (dev)                  (dev)
                                                                                           │
   approval by the PO ◀─  merge and deploy ◀─ review ◀─ CI (PR to main) ◀─ commit + Pull Request
          (PO)           (CI, automatic)       (PO)     (automatic)              (dev)
                                  a failure in the CI or in the review goes back to the developer
```

## **Step by step**

| # | Step | When | Who | Where | Why | Evidence |
|---|---|---|---|---|---|---|
| 0 | **Task ready:** the Jira task has a description with the context, the expected behavior (inputs and outputs) and what is out of scope, plus the Definition of Ready checklist (business rules defined, data available) | Before the developer starts the task: at backlog refinement or sprint planning | Product Owner with the team | Jira (`SCRUM-n`) | A test cannot be written for a behavior nobody described. The description is where the test scenarios come from. The task description, and not a checklist written at the end, is where the process starts; the result is checked against it at review and approval (steps 7 and 9) | Jira task |
| 1 | **Create a branch** from `main` for the task | When the developer starts the task | Developer (author) | Git | Unfinished work stays apart from `main`, which is what goes to production | Branch name with the task ID |
| 2 | **Write the function and its unit test** (Arrange-Act-Assert, with a positive, a negative and an edge-case scenario taken from the task description, and external dependencies replaced by test doubles) | During the task, in the same commit as the function | Developer (author) | `backend/tests`, `frontend/src/test` | The author knows the rule best right after writing it. The test is the executable description of what the function must do, and it travels with the code to the client's team | Test file in the commit |
| 3 | **Validate the new test:** it passes with the correct code and fails when that code is broken on purpose | Right after writing the test | Developer (author) | Local machine | A test that never fails proves nothing | Local result |
| 4 | **Run the regression suite and the lint locally:** `uv run task test` (and `./mvnw test` when the frontend changes), `uv run ruff check src tests`, `uv run ruff format --check src tests`. Update any fake that imitates a function whose signature changed | Before **every** push | Developer (author) | Local machine, inside `backend/` and `frontend/` | Finds the break in seconds, before another person or the CI spends time on it. The CI does not run on pushes to sprint branches (see the limitations below), so this step is the only check before a Pull Request exists | Local result |
| 5 | **Commit** with the task ID (`SCRUM-n :test_tube: test: ...`) and **open a Pull Request** to `main` that names the task and the requirement, describes the change and says how it was tested | When steps 2 to 4 pass | Developer (author) | Git and GitHub | Traceability: from the requirement to the task, the commit and the test | Commit and Pull Request |
| 6 | **CI** runs two jobs in parallel. `test` (backend): lint → formatting → unit tests → `alembic upgrade head` → `alembic check` → backup restore validation → integration tests against a PostgreSQL service container. `test-frontend`: `./mvnw -B verify` | Automatically, when the Pull Request is opened and on each new push to it | CI (GitHub Actions) | Clean environment, `.github/workflows/deploy.yml` | A clean environment finds what only worked on the author's machine. The steps run from the cheapest to the most expensive, so a failure appears as early as possible | Pull Request checks |
| 7 | **Review** with the checklist in [Code Governance](../governance/code-governance.md#review-checklist): does what the task description says, success and failure cases are tested, code stays in its layer, SQL inputs are bound, no confidential data, safe migration, safe for production | After the CI is green | Reviewer: the Product Owner | Pull Request | The CI only catches what is automated. A person checks the rest, including whether the tests make sense. A Pull Request without tests for changed behavior is not approved | Approval in the Pull Request |
| 8 | **Merge and deploy:** the merge runs the CI again on `main` and, if both test jobs pass, deploys backend and frontend | After approval and green CI | Developer (author) merges; deploy by CI | GitHub Actions and the VMs | There is no manual step after the merge, so the gate before it must be strict | Run on `main` |
| 9 | **Approval:** the Product Owner approves the functionality and, for an indicator, confirms it against the client's reference number | After the merge, before the item is closed | Product Owner | Jira and the running application | The Definition of Done requires the approval of the Product Owner | Jira status |
| 10 | **Update the documentation:** new test cases and coverage in this document, and the traceability matrix, in the same Pull Request as the change | In the Pull Request of the task (step 5). The execution report is updated whenever the suite is run for a check | Developers: each one for the test cases of the task; all together for coverage and the execution report | `docs/testing/test-cases.md`, `docs/requirements/traceability.md` | The client's team and its AI tools read the documentation, so it must match the code | Updated files |

## **When each check runs**

| Check | On the developer's machine (step 4) | On a Pull Request to `main` (step 6) | On a push to `main` (step 8) |
|---|---|---|---|
| Lint and formatting | Yes | Yes | Yes |
| Backend unit tests | Yes | Yes | Yes |
| Migrations (`alembic upgrade head`) | When there is a database | Yes | Yes |
| Backend integration tests | When there is a local database | Yes | Yes |
| Frontend build and tests | When the frontend changes | Yes | Yes |
| Type check (`mypy src`) | Manual | No | No |
| Coverage | Manual | No | No |
| Deploy | No | No | Only if all tests pass |

## **When something fails**

| Where it fails | What happens | Who acts | What they do |
|---|---|---|---|
| Local checks (steps 2 to 4) | The developer does not push | Developer (author) | Fixes the code or the test and runs the checks again |
| CI on the Pull Request (step 6) | The Pull Request cannot be merged and no deploy starts | Developer (author) | Reads the failing step in the run, fixes it and pushes again. The CI runs again on the same Pull Request |
| Review (step 7) | The Pull Request is not approved | Product Owner (reviewer) and the author | The Product Owner lists what is missing, the author fixes it |
| CI on `main` (step 8) | The deploy jobs do not run | Developer (author) of the merged change | Fixes it in a new Pull Request. The failed run is kept as evidence in the Execution Report |
| A bug is found after the deploy | A defect, not a test failure | Developer who fixes it | First writes a test that reproduces the bug and fails, then fixes the code. The test joins the regression suite |

## **Why the flow is like this**

- **The client's team inherits the code.** The tests are delivered with the code and describe what each function must do, so the next team can change it safely.
- **A merge deploys to production.** The checks must happen before the merge, because nothing checks afterwards.
- **The test is written with the function.** The author knows the rule best at that moment, and a test written later is forgotten or never written. In Sprint 2 and Sprint 3 the regressions were caused by changes whose tests or fakes were not updated together with the code.
- **The task description starts the flow.** It tells the developer what to build and what to test, and it is what the reviewer and the Product Owner compare the result with.
- **Local first, CI second, review third.** Each stage is slower and more expensive than the one before it, so errors should be found at the earliest and cheapest stage.

## **Known limitations**

| Limitation | Consequence | How the process covers it |
|---|---|---|
| The CI does not run on pushes to sprint branches, only on Pull Requests to `main` and on pushes to `main` | A break can stay unnoticed until the Pull Request (it happened on 2026-11-05, with 11 failing tests) | Step 4: the suite runs locally before every push |
| Branch protection (required checks and approval) is **recommended** in [Code Governance](../governance/code-governance.md#pull-requests), not enforced by a file in the repository | Someone with permission could merge without a review | The client's team must enable it in GitHub at handover |
| Type check and coverage are manual | They can be forgotten | The developers measure coverage at the end of each sprint and record it in the Coverage Summary |
| Roles after handover are "to be defined by the client" | The steps have no named person for the client's team | The client assigns the roles above to its people at handover |

<br>

<h1 id="bar_chart-coverage-summary">📊 Coverage Summary</h1>

| Area | Tool | Coverage | Measured on |
|---|---|---|---|
| Backend | pytest-cov (statements + branches) | **91%** — 1,279 statements, 294 branches | 2026-11-06, `sprint3` at `018b353` (before the Sprint 3 indicators; to be measured again) |
| Frontend | JaCoCo | **82%** instructions · **73%** lines · **100%** branches | 2026-10-22 (before the Sprint 3 indicators; to be measured again) |

<p align="justify">
Backend coverage went from 98% in Sprint 2 to 91% because the resumable multi-tribunal ingestion (SCRUM-162) added about 400 statements to <code>ingestion/ingestion.py</code>, and only part of them is exercised by the current tests. Coverage shows which code was executed, not which behavior was verified, so it complements the scenario review above.
</p>

<details>
  <summary><b>Backend coverage by module</b></summary>

| Backend module | Coverage |
|---|---|
| `transformation/silver.py` | 99% |
| `ingestion/bronze.py` | 98% |
| `transformation/gold.py` | 97% |
| `ingestion/jurisprudencia.py` | 94% |
| `main.py` | 91% |
| `ingestion/ingestion.py` | 77% |
| `warehouse/postgres.py`, `ingestion/storage.py`, `infra/database/*`, Gold recipes | 100% |

</details>

<details>
  <summary><b>Frontend coverage by class</b></summary>

| Frontend class | Line coverage | Note |
|---|---|---|
| `ProcessoController` | 100% | All 4 branches covered |
| `ProcessoService` | 100% | |
| `DatalawApplication` | 33% | `main` requires a database (integration level) |
| `Processo` | 0% | Getters and setters only |
| `ProcessoDTOResponse` | 0% | Single-line record |

All classes that contain logic are fully covered in the frontend.

</details>

<br>

<h1 id="test_tube-backend-test-cases">🧪 Backend Test Cases</h1>

<p align="justify">
Python test suite located in <code>backend/tests</code>, executed with pytest. The <b>Inputs</b> column shows how many times a parametrized test case runs.
</p>

<details>
  <summary><b>Database Infrastructure</b> (7 test cases)</summary>

**Files:** `tests/infra/database/model/bronze/test_bronze_process.py`, `tests/infra/database/test_session.py`, `tests/test_smoke.py`  

| ID | Test | Scenario | Expected Result | Inputs |
|---|---|---|---|---|
| TC-INF-001 | `test_datajud_extract_mapping` | Inspect the `BronzeDataJudExtract` ORM table | Table `bronze.datajud_extract` with the expected columns, UUID primary key with default, `JSONB` payload and 64-char hash | 1 |
| TC-INF-002 | `test_ingestion_state_mapping` | Inspect the ingestion checkpoint ORM table | Table `bronze.datajud_ingestion_state` with the expected columns and `tribunal_alias` as primary key | 1 |
| TC-INF-003 | `test_create_session_factory_uses_given_settings` | Build a session factory from explicit settings | `sessionmaker` bound to the configured URL with `expire_on_commit=False`, without connecting | 1 |
| TC-INF-004 | `test_create_session_factory_reads_database_url_from_environment` | Build a session factory with `DATABASE_URL` set in the environment | The engine uses the URL from the environment | 1 |
| TC-INF-005 | `test_precedent_direction_mapping` | Inspect the `SilverPrecedentDirection` ORM table | Table `silver.precedente_direcao` with the expected columns, required direction and curator, cascading foreign key and one direction per precedent | 1 |
| TC-INF-006 | `test_precedent_direction_accepts_only_known_directions` | Inspect the check constraint | Only `autor`, `reu` and `indefinida` are accepted | 1 |
| TC-SMK-001 | `test_smoke` | Run the test suite bootstrap | pytest discovers and runs tests | 1 |

</details>

<details>
  <summary><b>Bronze Layer</b> (14 test cases)</summary>

**File:** `tests/ingestion/test_bronze.py`  

| ID | Test | Scenario | Expected Result | Inputs |
|---|---|---|---|---|
| TC-BRZ-001 | `test_payload_hash_is_stable_for_key_order` | Hash two payloads with the same content in different key order | Identical hashes | 1 |
| TC-BRZ-002 | `test_process_raw_file_builds_one_upsert_per_process` | Process a raw file with two processes, one new and one unchanged | One upsert per process, `changed=1`, `unchanged=1`, single transaction | 1 |
| TC-BRZ-003 | `test_invalid_process_without_datajud_id_stops_file_processing` | Read a file whose process has no `id` | `BronzeProcessingError` mentioning `_source.id` | 1 |
| TC-BRZ-004 | `test_read_process_payloads_reads_gzip_files` | Read a `.json.gz` raw page | Process payloads are returned | 1 |
| TC-BRZ-005 | `test_read_process_payloads_rejects_malformed_responses` | Read invalid JSON, non-object document, missing `hits.hits`, hit without `_source`, blank or numeric `id` | `BronzeProcessingError` with a specific message for each case | 8 |
| TC-BRZ-006 | `test_metadata_for_file_resolves_tribunal_case_insensitively` | Resolve tribunal metadata from a `TJSP/` folder | Alias `api_publica_tjsp` and acronym `TJSP` | 1 |
| TC-BRZ-007 | `test_metadata_for_file_rejects_unknown_layouts` | File directly under the raw folder, or under an unmapped tribunal | `BronzeProcessingError` | 2 |
| TC-BRZ-008 | `test_metadata_for_file_rejects_files_outside_raw_directory` | File outside the raw directory | `BronzeProcessingError` "Arquivo fora de" | 1 |
| TC-BRZ-009 | `test_process_raw_file_keeps_only_included_processes` | Process a file with `included_datajud_ids` selecting one of three processes | Only the selected process is upserted, with the given extraction timestamp | 1 |
| TC-BRZ-010 | `test_process_raw_file_without_selected_processes_changes_nothing` | Process a file with an empty selection | Nothing is written, totals are zero | 1 |
| TC-BRZ-011 | `test_process_raw_directory_processes_json_files_in_lexical_order` | Directory with `.json`, `.json.gz` and unrelated files | JSON files processed in lexical order, one session each; other files ignored | 1 |
| TC-BRZ-012 | `test_process_raw_directory_stops_at_first_invalid_file` | First file is invalid | Processing stops with an error and nothing is written | 1 |
| TC-BRZ-013 | `test_bronze_main_processes_files_and_syncs_silver` | Run the Bronze command-line entry point | Files are processed, Silver is synchronized and a summary is printed | 1 |
| TC-BRZ-014 | `test_postgres_merge_updates_only_changed_process` | **Integration:** upsert the same process three times against PostgreSQL | Inserted, then unchanged, then updated only when the payload changes (skipped without `DATABASE_URL`) | 1 |

</details>

<details>
  <summary><b>DataJud Ingestion</b> (28 test cases)</summary>

**Files:** `tests/ingestion/test_incremental_ingestion.py`, `tests/ingestion/test_ingestion_helpers.py`, `tests/ingestion/test_ingestion.py`  

| ID | Test | Scenario | Expected Result | Inputs |
|---|---|---|---|---|
| TC-ING-001 | `test_full_load_persists_only_completion_in_the_same_movement` | Historical load with one real completion and one false positive | Only the process with a completion movement in the window is persisted; date filter starts on 2026-03-01; a page smaller than the page size ends the window with a single request | 1 |
| TC-ING-002 | `test_incremental_load_updates_known_process_and_new_completion` | Incremental load with a known process and a new completion | Both are persisted; filter on `@timestamp`; checkpoint advances | 1 |
| TC-ING-003 | `test_incremental_load_requires_a_completed_historical_load` | Incremental load without a checkpoint | `InitialIngestionRequiredError` asking for `full-ingest` | 1 |
| TC-ING-004 | `test_full_load_logs_progress_and_summary` | Run a historical load with logging enabled | Start, completed Bronze page, Bronze extraction summary, checkpoint and final summary are logged | 1 |
| TC-ING-005 | `test_service_rejects_unknown_tribunal` | Create the service for an unmapped tribunal | `ValueError` "Tribunal não configurado" | 1 |
| TC-ING-006 | `test_service_rejects_non_positive_page_size` | Create the service with page size 0 or negative | `ValueError` | 2 |
| TC-ING-007 | `test_page_without_selected_processes_is_saved_but_not_persisted` | Page whose processes have no completion | Page counted, nothing persisted, checkpoint saved | 1 |
| TC-ING-008 | `test_full_load_runs_silver_sync_and_reports_its_totals` | Historical load with Silver sync configured | Report contains the Silver totals | 1 |
| TC-ING-009 | `test_full_load_stops_when_datajud_times_out` | DataJud returns `timed_out=true` | `DataJudIngestionError` and no checkpoint saved | 1 |
| TC-ING-010 | `test_full_page_without_sort_cursor_stops_pagination` | Full page without the `sort` cursor | `DataJudIngestionError` and no checkpoint saved | 1 |
| TC-ING-011 | `test_incremental_load_keeps_naive_checkpoint_as_utc` | Checkpoint stored without timezone | Treated as UTC when building the query window | 1 |
| TC-ING-012 | `test_response_hits_returns_hit_list` | Valid DataJud response | Hit list returned | 1 |
| TC-ING-013 | `test_response_hits_rejects_invalid_responses` | Timed-out response, missing or malformed `hits.hits` | `DataJudIngestionError` | 5 |
| TC-ING-014 | `test_source_payloads_rejects_hits_without_valid_source` | Hit without `_source`, or with a blank/numeric `id` | `DataJudIngestionError` identifying the hit position | 4 |
| TC-ING-015 | `test_source_payloads_returns_sources_in_order` | Valid hits | Sources returned in the original order | 1 |
| TC-ING-016 | `test_last_sort_value_requires_two_part_cursor` | Missing, non-list or wrong-size `sort` | `DataJudIngestionError` about the pagination cursor | 4 |
| TC-ING-017 | `test_last_sort_value_returns_cursor` | Valid two-part `sort` | Cursor returned | 1 |
| TC-ING-018 | `test_has_completion_in_window_ignores_invalid_or_outside_movements` | No movements, invalid items, non-completion codes, invalid dates, dates outside the window | Returns `False` | 9 |
| TC-ING-019 | `test_has_completion_in_window_accepts_completion_inside_window` | Completion code (22/246) inside the window, with or without timezone | Returns `True` | 4 |
| TC-ING-020 | `test_subtract_calendar_months_clamps_to_month_end` | Subtract months across years, from the 31st, in leap years and zero months | Correct date, clamped to the last day of the month | 5 |
| TC-ING-021 | `test_as_utc_assumes_utc_for_naive_values` | Datetime without timezone | Same instant with UTC timezone | 1 |
| TC-ING-022 | `test_as_utc_converts_aware_values` | Datetime in UTC-3 | Converted to UTC | 1 |
| TC-ING-023 | `test_ingestion_report_counts_unchanged_processes` | Report with persisted and changed totals | `unchanged = persisted − changed` | 1 |
| TC-ING-024 | `test_monthly_windows_use_distinct_raw_page_numbers` | Historical run split into monthly windows (March and April) | One request per window; raw pages numbered `page-000001` and `page-000002` without overwriting each other | 1 |
| TC-ING-025 | `test_resume_reprocesses_saved_raw_page_without_a_new_request` | Run interrupted while persisting a saved raw page, then resumed by `run_id` | Saved page is reprocessed from disk; no new DataJud request; process persisted | 1 |
| TC-API-001 | `test_ingest_returns_json_and_calls_correct_url` | Call the DataJud client | Reused HTTP session with the API key header; POST to `/<tribunal>/_search` with 90 s timeout; JSON returned | 1 |
| TC-API-002 | `test_ingest_retries_after_failure_and_then_succeeds` | First request fails with a network error | Request is retried and succeeds | 1 |
| TC-API-003 | `test_close_closes_the_http_session` | Close the DataJud client | Underlying HTTP session is closed | 1 |

</details>

<details>
  <summary><b>Raw Storage</b> (2 test cases)</summary>

**File:** `tests/ingestion/test_storage.py`  

| ID | Test | Scenario | Expected Result | Inputs |
|---|---|---|---|---|
| TC-STO-001 | `test_save_raw_response_writes_a_partitioned_gzip_file` | Save a response page | File written at `tjsp/ingestion_date=.../run_id=.../page-000001.json.gz` with the same content | 1 |
| TC-STO-002 | `test_save_raw_response_removes_partial_file_when_serialization_fails` | Payload that cannot be serialized | Error raised and no partial file left behind | 1 |

</details>

<details>
  <summary><b>Structured Decision Analysis</b> (backend and frontend)</summary>

**Files:** `tests/infra/database/model/silver/test_analise_decisao.py`, `tests/ingestion/test_analise_decisao.py`, `AnaliseDecisaoServiceTest.java`, `AnaliseDecisaoControllerTest.java`

| ID | Test | Scenario | Expected Result |
|---|---|---|---|
| TC-ANA-001 | `test_decision_analysis_mapping` | ORM mapping of `silver.analise_decisao` | Columns, JSONB types, nullability and unique `numero_processo` |
| TC-ANA-002 | `test_decision_analysis_accepts_only_known_results` | Result constraint | Only `procedente`, `improcedente` and `parcial` |
| TC-ANA-003 | `test_validate_*` | Valid entry, empty foundations, missing required field, unknown result, non-list theses | Row built, or `ValueError` naming the problem |
| TC-ANA-004 | `test_load_upserts_every_entry_and_commits` | JSON with two analyses | Two upserts and one commit |
| TC-ANA-005 | `test_load_validates_before_touching_the_database` | JSON with an invalid result | `ValueError`, nothing written |
| TC-ANA-006 | `test_bundled_seed_file_is_valid` | Shipped `analises.json` | Every entry passes validation |
| TC-ANA-007 | `AnaliseDecisaoServiceTest` | Analysis found, grouped foundations, empty category, unformatted number, not found, blank number | Built record, 20-digit number formatted before the query, empty result without querying |
| TC-ANA-008 | `AnaliseDecisaoControllerTest` | No number, registered process, process without analysis | Form only; theses, understanding, result and grounds shown; "not registered" notice |

</details>

<details>
  <summary><b>Jurisprudence and Precedents (BNP)</b> (18 test cases)</summary>

**File:** `tests/ingestion/test_jurisprudencia.py`  

| ID | Test | Scenario | Expected Result | Inputs |
|---|---|---|---|---|
| TC-JUR-001 | `test_clean_html_removes_tags_entities_and_extra_whitespace` | `None`, empty text, HTML tags, escaped entities and line breaks | Plain text with single spaces (`""` for empty input) | 4 |
| TC-JUR-002 | `test_source_hash_uses_only_key_fields_and_is_order_independent` | Hash precedents with extra fields and different key order | Hash depends only on the key fields | 1 |
| TC-JUR-003 | `test_sanitize_term_drops_short_tokens_generic_prefix_and_limits_size` | Subject names with the generic prefix "Direito", punctuation, short words and many words | Prefix and short tokens removed, punctuation stripped, at most four words (e.g. "DIREITO DO CONSUMIDOR" → "CONSUMIDOR") | 7 |
| TC-JUR-004 | `test_buscar_skips_request_for_blank_term` | Empty or blank search term | No HTTP request; empty list | 2 |
| TC-JUR-005 | `test_buscar_sends_filter_payload_and_returns_results` | Valid search term | POST with the BNP filter payload; results returned | 1 |
| TC-JUR-006 | `test_buscar_uses_given_courts_and_types` | Search with explicit courts and precedent types | Payload uses the given filters | 1 |
| TC-JUR-007 | `test_buscar_returns_empty_list_for_non_200_status` | BNP returns a non-200 status | Empty list, warning logged | 1 |
| TC-JUR-008 | `test_buscar_returns_empty_list_on_network_error` | Network failure | Empty list, no exception | 1 |
| TC-JUR-009 | `test_buscar_returns_empty_list_when_body_has_no_results` | Response without `resultados` | Empty list | 1 |
| TC-JUR-010 | `test_fetch_skips_search_when_sanitized_term_is_empty` | Subject name that becomes empty after sanitization | No search; returns 0 | 1 |
| TC-JUR-011 | `test_fetch_returns_zero_without_opening_session_when_no_results` | BNP returns no results | Returns 0 without opening a database session | 1 |
| TC-JUR-012 | `test_fetch_persists_precedent_with_cleaned_text` | BNP returns a precedent with HTML | Precedent saved in Silver with cleaned thesis and question | 1 |
| TC-JUR-013 | `test_fetch_skips_precedent_already_saved` | Precedent with an existing source hash | Not inserted again | 1 |
| TC-JUR-014 | `test_fetch_skips_precedent_without_thesis_or_question` | Precedent without thesis and question | Ignored | 1 |
| TC-JUR-015 | `test_fetch_truncates_title_to_250_characters` | Very long question text | Title truncated to 250 characters | 1 |
| TC-JUR-016 | `test_fetch_uses_fallbacks_for_missing_fields` | Precedents without number, court, question or id | Identifier falls back to the BNP id or "Precedente", court to `CNJ`, title to "<identifier> - <subject>" and summary to the thesis | 1 |
| TC-JUR-017 | `test_sync_all_active_subjects_fetches_each_frequent_subject` | Subjects with at least 30 processes | One BNP lookup per subject; totals reported | 1 |
| TC-JUR-018 | `test_sync_all_active_subjects_with_no_subjects` | No qualifying subjects | No lookup; zero totals | 1 |

</details>

<details>
  <summary><b>Command-Line Entry Point</b> (6 test cases)</summary>

**File:** `tests/test_main.py`  

| ID | Test | Scenario | Expected Result | Inputs |
|---|---|---|---|---|
| TC-CLI-001 | `test_main_runs_incremental_ingestion_by_default` | Run `data_law.main` without arguments | Incremental ingestion runs and the summary is printed | 1 |
| TC-CLI-002 | `test_main_runs_full_ingestion_with_flag` | Run with `--full` | Historical ingestion runs | 1 |
| TC-CLI-003 | `test_main_wires_silver_sync_to_the_same_session_factory` | Trigger the configured Silver sync | Silver sync uses the same session factory as the ingestion | 1 |
| TC-CLI-004 | `test_main_logs_and_reraises_ingestion_errors` | Ingestion raises an error | Error logged and re-raised; no summary printed | 1 |
| TC-CLI-005 | `test_configure_logging_uses_log_level_from_environment` | `LOG_LEVEL=debug` | Logging configured with level `DEBUG` | 1 |
| TC-CLI-006 | `test_main_resumes_the_requested_run_and_closes_the_client` | Run with `--tribunal tjsp --resume <run_id>` | The requested run is resumed for the given tribunal and the DataJud client is closed | 1 |

</details>

<details>
  <summary><b>Silver Layer Transformations</b> (24 test cases)</summary>

**Files:** `tests/transformation/test_silver.py`, `tests/transformation/test_gold.py` (subject extraction)  

| ID | Test | Scenario | Expected Result | Inputs |
|---|---|---|---|---|
| TC-SLV-001 | `test_string_strips_text_and_converts_numbers` | Text with spaces, blank or empty text, numbers, booleans, lists and `None` | Trimmed text, numbers as text, `None` for blank values and other types | 8 |
| TC-SLV-002 | `test_integer_accepts_only_integers_and_numeric_strings` | Integers, numeric strings (with spaces), decimals, booleans, invalid text and `None` | Integer for integers and numeric strings, `None` otherwise | 9 |
| TC-SLV-003 | `test_mapping_returns_same_dict` | Dictionary input | Same dictionary | 1 |
| TC-SLV-004 | `test_mapping_returns_empty_dict_for_non_dict` | `None`, list, text, number | Empty dictionary | 4 |
| TC-SLV-005 | `test_canonical_hash_ignores_key_order_and_keeps_unicode` | Same object with different key order and accents | Same SHA-256 hash | 1 |
| TC-SLV-006 | `test_canonical_hash_rejects_nan` | Object containing `NaN` | `ValueError` | 1 |
| TC-SLV-007 | `test_assign_sets_every_value_on_instance` | Assign a dictionary to an object | Every attribute updated | 1 |
| TC-SLV-008 | `test_parse_process_date_accepts_datajud_formats` | `YYYYMMDDHHMMSS`, `YYYYMMDD` and ISO dates | Correct `date` | 5 |
| TC-SLV-009 | `test_parse_process_date_ignores_missing_values_without_warning` | `None`, blank or non-text values | `None` and no warning | 4 |
| TC-SLV-010 | `test_parse_process_date_warns_once_on_invalid_value` | Invalid dates | `None` and exactly one warning | 5 |
| TC-SLV-011 | `test_parse_timestamp_normalizes_to_utc` | Timestamps with `Z`, offsets or no timezone | UTC `datetime` | 5 |
| TC-SLV-012 | `test_parse_timestamp_ignores_missing_values_without_warning` | `None`, blank or non-text values | `None` and no warning | 5 |
| TC-SLV-013 | `test_parse_timestamp_warns_on_invalid_value` | Invalid timestamps | `None` and one warning | 3 |
| TC-SLV-014 | `test_process_values_maps_datajud_payload` | Complete DataJud payload | Every Silver process column filled from the payload and the Bronze extract | 1 |
| TC-SLV-015 | `test_process_values_tolerates_missing_and_malformed_fields` | Payload with missing and malformed fields | `None` for those columns and warnings for invalid dates | 1 |
| TC-SLV-016 | `test_movement_values_maps_fields` | Valid movement | Code, name, UTC date, court and complements mapped | 1 |
| TC-SLV-017 | `test_movement_values_without_movements` | Payload without `movimentos` | Empty list, no warning | 1 |
| TC-SLV-018 | `test_movement_values_rejects_non_list` | `movimentos` is not a list | Empty list and warning | 1 |
| TC-SLV-019 | `test_movement_values_skips_duplicates_and_invalid_items` | Duplicated and invalid movements | Duplicates removed, invalid items ignored with warning | 1 |
| TC-SLV-020 | `test_subject_values_without_subjects` | Payload without `assuntos` | Empty list, no warning | 1 |
| TC-SLV-021 | `test_subject_values_rejects_non_list` | `assuntos` is not a list | Empty list and warning | 1 |
| TC-SLV-022 | `test_subject_values_accepts_only_boolean_principal` | `principal` with boolean and non-boolean values | Only booleans kept; others become `None` | 1 |
| TC-SLV-023 | `test_subject_extraction_and_canonical_hashing` | Subjects with duplicates, numeric-string code and an invalid item | Two unique subjects, code converted, one warning, canonical hash | 1 |
| TC-SLV-024 | `test_pending_bronze_ids_filters_by_tribunal_when_requested` | Look up pending Bronze extracts for `STJ` | Query filters `bronze.datajud_extract.tribunal_sigla` by the given tribunal | 1 |

</details>

<details>
  <summary><b>Bronze → Silver Synchronization</b> (13 test cases)</summary>

**File:** `tests/transformation/test_silver_sync.py`  

| ID | Test | Scenario | Expected Result | Inputs |
|---|---|---|---|---|
| TC-SYN-001 | `test_rejects_non_positive_batch_size` | Batch size 0 | `ValueError` | 1 |
| TC-SYN-002 | `test_returns_empty_report_when_nothing_is_pending` | No pending Bronze extracts | Report with zero totals | 1 |
| TC-SYN-003 | `test_inserts_new_process_with_movements_and_subjects` | New Bronze extract | Process, movements and subjects inserted in Silver | 1 |
| TC-SYN-004 | `test_skips_process_whose_payload_hash_did_not_change` | Extract already synchronized with the same hash | Process not rewritten | 1 |
| TC-SYN-005 | `test_updates_changed_process_and_replaces_stale_children` | Extract with a new payload | Process updated; removed movements and subjects deleted | 1 |
| TC-SYN-006 | `test_removes_all_children_when_payload_has_none` | New payload without movements and subjects | All children deleted | 1 |
| TC-SYN-007 | `test_ignores_extract_that_no_longer_exists` | Pending extract deleted before processing | Skipped without error | 1 |
| TC-SYN-008 | `test_counts_and_prints_warnings` | Payload with invalid fields | Warnings printed and counted in the report | 1 |
| TC-SYN-009 | `test_processes_every_pending_batch` | More pending extracts than the batch size | All batches processed | 1 |
| TC-SYN-010 | `test_pending_bronze_ids_selects_missing_or_changed_extracts` | Mix of new, changed and synchronized extracts | Only new or changed extracts selected | 1 |
| TC-SYN-011 | `test_searches_precedents_for_each_new_subject` | New subjects inserted | One precedent lookup per new subject | 1 |
| TC-SYN-012 | `test_skips_precedent_search_for_subject_without_code_or_name` | Subject without code or name | No precedent lookup | 1 |
| TC-SYN-013 | `test_precedent_search_failure_does_not_stop_sync` | Precedent lookup raises an error | Synchronization continues | 1 |

</details>

<details>
  <summary><b>Gold Recipe Registry and Recipes</b> (16 test cases)</summary>

**File:** `tests/transformation/test_gold.py`  

| ID | Test | Scenario | Expected Result | Inputs |
|---|---|---|---|---|
| TC-GLD-001 | `test_registry_registers_sql_and_polars_recipes` | Register SQL and Polars recipes | Both available by name | 1 |
| TC-GLD-002 | `test_registry_rejects_duplicate_and_missing_names` | Register a duplicated name, select an unknown name | `GoldConfigurationError` ("duplicada" / "nao encontrada") | 1 |
| TC-GLD-003 | `test_registry_accepts_readonly_cte_from_silver` | Read-only query with CTEs over `silver` | Accepted | 1 |
| TC-GLD-004 | `test_registry_rejects_non_readonly_or_non_silver_sql` | DML, DDL or tables outside `silver` | `GoldConfigurationError` | 5 |
| TC-GLD-005 | `test_polars_output_requires_valid_nonempty_columns` | DataFrame without columns or with invalid names | `GoldExecutionError` | 1 |
| TC-GLD-006 | `test_success_by_class_recipe_is_registered` | Load project recipes | `process_results` registered as a SQL recipe over Silver | 1 |
| TC-GLD-007 | `test_success_by_topic_recipe_is_registered` | Load project recipes | `topic_results` registered as SQL, reading processes, subjects and movements, with the weighted success rate and the `COUNT(*) >= 30` threshold | 1 |
| TC-GLD-008 | `test_topic_precedents_recipe_is_registered` | Load project recipes | `topic_precedents` registered | 1 |
| TC-GLD-009 | `test_topic_party_results_recipe_is_registered` | Load project recipes | `topic_party_results` registered as SQL with the plaintiff and defendant percentages and the half weight of `221` | 1 |
| TC-GLD-010 | `test_topic_adherence_recipe_is_registered` | Load project recipes | `topic_adherence` registered as SQL, reading `silver.precedente_direcao` and using only `autor` and `reu` directions | 1 |
| TC-GLD-011 | `test_gold_recipes_exclude_confidential_cases` | Inspect every project recipe | Each one filters `COALESCE(p.nivel_sigilo, 0) = 0` | 6 |
| TC-GLD-012 | `test_topic_party_results_splits_results_between_plaintiff_and_defendant` | **Integration:** 6 × `219`, 2 × `221`, 2 × `220`, one case without a merit result and one confidential case | 11 closed cases, 10 with a result, 70% for the plaintiff and 30% for the defendant | 1 |
| TC-GLD-013 | `test_topic_adherence_classifies_by_thesis_direction` | **Integration:** same cases with a plaintiff thesis, a defendant thesis, an `indefinida` thesis and an uncurated thesis | Only the two curated theses appear; plaintiff thesis 6/2/2 = 70%, defendant thesis 2/2/6 = 30%; confidential case excluded | 1 |
| TC-GLD-015 | `test_topic_adherence_evidence_recipe_is_registered` | Load project recipes | `topic_adherence_evidence` registered as SQL, reading `silver.precedente_direcao`, selecting the case number and classification, only for decisions with a result | 1 |
| TC-GLD-016 | `test_topic_adherence_evidence_matches_the_index` | **Integration:** same scenario with a plaintiff thesis and an uncurated thesis | 10 evidence rows, all for the curated thesis, with the same aderente/parcial/não aderente counts as `topic_adherence`; case number, movement name and date filled; confidential case excluded | 1 |
| TC-GLD-014 | `test_topic_adherence_is_null_without_decisions_with_a_result` | **Integration:** a curated thesis and a case without a merit result | Index is `NULL`, not 0 | 1 |

</details>

<details>
  <summary><b>Gold Materializer</b> (23 test cases)</summary>

**File:** `tests/transformation/test_gold_materializer.py`  

| ID | Test | Scenario | Expected Result | Inputs |
|---|---|---|---|---|
| TC-GMT-001 | `test_materialization_rejects_invalid_configuration` | Unsupported refresh mode, SQL without query, Polars without transform, unknown engine | `GoldConfigurationError` | 6 |
| TC-GMT-002 | `test_materialization_rejects_invalid_table_name` | Uppercase letter, leading digit, hyphen, empty name, 64-character name | `GoldConfigurationError` | 5 |
| TC-GMT-003 | `test_sql_recipe_rejects_unsafe_or_invalid_query` | Empty or blank query, invalid syntax, two statements, `UPDATE`, data-modifying CTEs (`INSERT`/`UPDATE`), joins or subqueries on `gold`/`public` | `GoldConfigurationError` with a specific message | 9 |
| TC-GMT-004 | `test_sql_recipe_accepts_query_without_tables` | Constant `SELECT` | Accepted | 1 |
| TC-GMT-005 | `test_sql_recipe_creates_new_table_from_staging` | First run of a SQL recipe | Staging table created and renamed to the target; row count reported | 1 |
| TC-GMT-006 | `test_sql_recipe_swaps_existing_table_and_drops_old_copy` | Target table already exists | Old table renamed and dropped after the swap | 1 |
| TC-GMT-007 | `test_polars_recipe_writes_dataframe_to_staging` | Polars recipe returning a DataFrame | DataFrame written to staging and swapped | 1 |
| TC-GMT-008 | `test_polars_recipe_accepts_lazy_frame` | Polars recipe returning a LazyFrame | Collected and written | 1 |
| TC-GMT-009 | `test_polars_recipe_must_return_a_frame` | Transform returns `None`, a list or a dictionary | `GoldExecutionError` | 3 |
| TC-GMT-010 | `test_polars_recipe_with_invalid_columns_writes_nothing` | DataFrame without columns, or with uppercase or space in a column name | `GoldExecutionError` and no table written | 3 |
| TC-GMT-011 | `test_polars_frame_with_duplicate_columns_is_rejected` | Frame with duplicated column names | `GoldExecutionError` "duplicadas" | 1 |
| TC-GMT-012 | `test_context_reads_silver_with_polars` | Read a Silver query through the context | `polars.read_database` called with the connection | 1 |
| TC-GMT-013 | `test_context_rejects_reading_outside_silver` | Read a query outside `silver` | `GoldConfigurationError` | 1 |
| TC-GMT-014 | `test_each_recipe_runs_in_its_own_transaction` | Run several recipes | One transaction per recipe | 1 |
| TC-GMT-015 | `test_failed_recipe_keeps_previous_table_and_earlier_results` | Second recipe fails | Its transaction is rolled back; previous table and earlier recipes preserved | 1 |
| TC-GMT-016 | `test_run_by_name_only_materializes_selected_recipe` | Run with a recipe name | Only that recipe runs | 1 |
| TC-GMT-017 | `test_run_with_unknown_name_fails_before_touching_database` | Run with an unknown name | Error raised before any statement | 1 |
| TC-GMT-018 | `test_materializer_uses_default_registry` | Create the materializer without a registry | Default registry used | 1 |
| TC-GMT-019 | `test_materializer_creates_engine_from_settings` | Create the materializer without an engine | Engine created from `DATABASE_URL` | 1 |
| TC-GMT-020 | `test_identifier_helpers_quote_and_validate` | Quote and qualify identifiers | Quoted `"gold"."name"`; invalid names rejected | 1 |
| TC-GMT-021 | `test_temporary_names_are_unique_valid_identifiers` | Generate temporary table names | Unique and valid PostgreSQL identifiers | 1 |
| TC-GMT-022 | `test_main_runs_materializer_and_prints_report` | Run the Gold command with `--name` | Selected recipe materialized; report printed | 1 |
| TC-GMT-023 | `test_main_without_name_runs_every_recipe` | Run the Gold command without arguments | Every registered recipe materialized | 1 |

</details>

<details>
  <summary><b>Analytical Warehouse</b> (7 test cases)</summary>

**File:** `tests/warehouse/test_postgres.py`  

| ID | Test | Scenario | Expected Result | Inputs |
|---|---|---|---|---|
| TC-WH-001 | `test_validate_limit_rejects_non_positive_values` | Limit 0 or negative | `ValueError` | 2 |
| TC-WH-002 | `test_validate_limit_accepts_positive_values` | Limit 1 | Accepted | 1 |
| TC-WH-003 | `test_warehouse_uses_default_session_factory` | Create the warehouse without a session factory | Default factory used | 1 |
| TC-WH-004 | `test_list_processes_maps_rows_to_summaries` | List processes of a tribunal | Rows mapped to `ProcessSummary`; SQL filters by tribunal, orders `DESC NULLS LAST` and applies the limit | 1 |
| TC-WH-005 | `test_list_processes_rejects_invalid_limit_before_querying` | List with limit 0 | `ValueError` and no query executed | 1 |
| TC-WH-006 | `test_count_processes_by_class_maps_rows_to_counts` | Count processes by class | Rows mapped to `ProcessCountByClass`; SQL uses `coalesce(..., 'Não informada')`, `GROUP BY` and the limit | 1 |
| TC-WH-007 | `test_count_processes_by_class_rejects_invalid_limit` | Count with a negative limit | `ValueError` and no query executed | 1 |

</details>

<br>

<h1 id="test_tube-frontend-test-cases">🧪 Frontend Test Cases</h1>

<p align="justify">
Java test suite located in <code>frontend/src/test</code>, executed with JUnit 5. Controller tests use <code>@WebMvcTest</code> and render the Thymeleaf template; service tests use Mockito.
</p>

<details>
  <summary><b>Controller and View</b> (19 test cases)</summary>

**File:** `frontend/src/test/java/com/datatech/datalaw/controller/ProcessoControllerTest.java`  
**Type:** `@WebMvcTest` with `ProcessoService` mocked; the Thymeleaf template is rendered.  

| ID | Test | Scenario | Expected Result |
|---|---|---|---|
| TC-FE-CTL-001 | `raizSemFiltroUsaClasseVaziaERenderizaPagina` | `GET /` without filters | Status 200, view `orgaos-julgadores`, empty filters, lists in the model, title "Visão Geral dos Processos" |
| TC-FE-CTL-002 | `filtroPorClasseRepassaClasseAoServicoEMostraTitulo` | `GET /processos/orgaos-julgadores?classeNome=Execução Fiscal` | Class passed to the service; court shown on the page |
| TC-FE-CTL-003 | `paginaRenderizaSemDados` | Filter with no data | Status 200 and the page is rendered |
| TC-FE-CTL-004 | `filtroPorTemaEClasseRepassaAmbosAoServicoEMostraTitulo` | Filter by subject and class | Both filters passed to the service; title "Tema: … · Classe: …" |
| TC-FE-CTL-005 | `taxaSucessoRetornaJsonComTaxa` | `GET /processos/taxa-sucesso?classeNome=…` | JSON `{"taxa": 62.5}` |
| TC-FE-CTL-006 | `taxaSucessoSemClasseRetornaBadRequest` | Success rate without `classeNome` | Status 400 and the service is not called |
| TC-FE-CTL-007 | `taxaSucessoTemaRetornaJsonComTaxaEPrecedentes` | `GET /processos/taxa-sucesso-tema?assuntoNome=Dano Moral` | JSON with the rate and the list of precedents |
| TC-FE-CTL-008 | `taxaSucessoTemaSemAssuntoRetornaBadRequest` | Subject success rate without `assuntoNome` | Status 400 and the service is not called |
| TC-FE-CTL-009 | `temaSelecionadoMostraAdesaoPoloOrgaosETeses` | Dashboard with a topic and indicators | Main thesis, index, plaintiff and defendant percentages, judging body, theses and update date rendered |
| TC-FE-CTL-010 | `temaSemDadosMostraDadosInsuficientesENuncaZero` | Dashboard with a topic without data | "Dados insuficientes" and "no curated thesis" shown; no "0,0%" |
| TC-FE-CTL-011 | `semTemaNaoCalculaIndicadores` | Dashboard filtered only by class | Indicators not calculated and not rendered |
| TC-FE-CTL-012 | `indicadoresTemaRetornaJson` | `GET /processos/indicadores-tema?assuntoNome=Dano Moral` | JSON with adherence, party view and judging bodies |
| TC-FE-CTL-013 | `indicadoresTemaSemAssuntoRetornaBadRequest` | Indicators without `assuntoNome` | Status 400 and the service is not called |
| TC-FE-CTL-014 | `taxaSucessoSemDadosRetornaNuloENaoZero` | Subject success rate without data | JSON `taxa` is `null` |
| TC-FE-CTL-015 | `teseSelecionadaERepassadaParaAsEvidencias` | Dashboard with `teseId` | The selected thesis is passed to the service and the initial section is evidence |
| TC-FE-CTL-016 | `exploradorPreservaClasseAoSelecionarTemaETese` | Topic and class filters with a curated thesis | Topic and evidence links preserve collection filters and selected topic; interpretation limit is rendered |
| TC-FE-CTL-017 | `exploradorDisponibilizaNomesContagensETaxasSemGraficos` | Loaded topic, class and body groups without a selected topic | Names and counts have accessible links/buttons; rate actions do not depend on canvas; empty analysis prompts selection |
| TC-FE-CTL-018 | `selecionarTemaNaoRestringeAListaDoAcervo` | `temaSelecionado=Dano Moral` with no collection search | Collection queries retain empty filters, other topics remain available, and return actions are rendered |
| TC-FE-CTL-019 | `buscaDoAcervoESelecaoDoTemaSaoIndependentes` | Search `Dano` with selected topic `Dano Moral` | Lists use the search while indicators use the selected topic |

These tests render the server template with mocked service data. They do not
execute browser JavaScript. Tab switching, local filtering, pagination, rate
requests, repeated returns to topics and responsive layout require browser
verification in addition to this suite.

</details>

<details>
  <summary><b>Service</b> (23 test cases)</summary>

**File:** `frontend/src/test/java/com/datatech/datalaw/service/ProcessoServiceTest.java`  
**Type:** Mockito unit test with `ProcessoRepository` mocked.  

| ID | Test | Scenario | Expected Result |
|---|---|---|---|
| TC-FE-SVC-001 | `quantidadePorOrgaoJulgadorRepassaFiltroDeClasseEAssunto` | Count processes by court with class and subject filters | Repository called with both filters; same list returned |
| TC-FE-SVC-002 | `quantidadePorClasseRetornaResultadoDoRepositorio` | Count processes by class | Repository result returned |
| TC-FE-SVC-003 | `quantidadePorAssuntoRetornaResultadoDoRepositorio` | Count processes by subject | Repository result returned |
| TC-FE-SVC-004 | `taxaSucessoPorClasseRetornaValorDoRepositorio` | Success rate by class | Repository value returned |
| TC-FE-SVC-005 | `taxaSucessoPorAssuntoRetornaValorDoRepositorio` | Success rate by subject | Repository value returned |
| TC-FE-SVC-006 | `precedentesPorAssuntoRetornaResultadoDoRepositorio` | Precedents by subject | Repository result returned |
| TC-FE-SVC-007 | `percentualPonderaParciaisPelaMetade` | 6/2/10, 2/2/10 and 1/0/3 | 70.0, 30.0 and 33.33 |
| TC-FE-SVC-008 | `percentualSemDecisoesEhNuloENaoZero` | No decisions or closed cases | Percentage and coverage are `null` |
| TC-FE-SVC-009 | `confiabilidadeDependeDaAmostraMinima` | 0, 29 and 30 decisions | Insufficient, low and adequate |
| TC-FE-SVC-010 | `resultadoPorPoloDivideProcedenciaEImprocedencia` | 60 × `219`, 20 × `221`, 20 × `220` | 70% plaintiff, 30% defendant, adequate reliability, time in São Paulo time zone |
| TC-FE-SVC-011 | `resultadoPorPoloSemDecisoesMostraDadosInsuficientes` | Topic without decisions with a result | Percentages `null`, insufficient reliability |
| TC-FE-SVC-012 | `indicadorAdesaoCalculaIndiceCoberturaEConfiabilidade` | Thesis with 6/2/2 and 20 closed cases | Index 70%, coverage 50%, low reliability, thesis name and direction |
| TC-FE-SVC-013 | `indicadorAdesaoSemTeseCuradaFicaSemIndice` | Topic without curated theses | No thesis, index and coverage `null` |
| TC-FE-SVC-014 | `tesePrincipalPrefereAmostraConfiavelETesesOpostasNaoSaoSomadas` | Small thesis, plaintiff thesis and defendant thesis | Main thesis is the plaintiff one with the larger sample (92.86%); judging bodies queried only for it |
| TC-FE-SVC-015 | `temaSemTeseCuradaNaoConsultaOrgaos` | Topic without curated theses | No judging body query; empty comparison |
| TC-FE-SVC-016 | `adesaoPorOrgaoOrdenaPeloIndiceELimitaAQuinze` | 22 judging bodies | Sorted by index and limited to 15 |
| TC-FE-SVC-017 | `adesaoPorTeseUsaTituloQuandoNaoHaIdentificador` | Precedent without identifier | Title used as name; direction and index kept |
| TC-FE-SVC-018 | `evidenciasDaTesePrincipalConferemComOIndice` | Main thesis with 28 decisions and two listed | Thesis, direction and totals filled; totals match the index; CNJ number formatted; date in São Paulo time; classifications mapped |
| TC-FE-SVC-019 | `evidenciasUsamATeseSelecionadaQuandoPertenceAoTema` | `teseId` of the defendant thesis | Evidence shows that thesis while the index card keeps the main thesis |
| TC-FE-SVC-020 | `teseDesconhecidaVoltaParaATesePrincipal` | `teseId` not in the topic | Evidence falls back to the main thesis |
| TC-FE-SVC-021 | `evidenciasDivergentesDoIndiceSaoSinalizadas` | Evidence totals differ from the index | `conferemComIndice` is false |
| TC-FE-SVC-022 | `temaSemTeseCuradaNaoTemEvidencias` | Topic without curated theses | No evidence section data |
| TC-FE-SVC-023 | `numeroCnjEhFormatado` | 20-digit number, short value and `null` | CNJ mask applied only to 20-digit numbers |

</details>

<br>

<h1 id="robot-continuous-integration">🤖 Continuous Integration</h1>

<p align="justify">
Since SCRUM-137 the automated tests are part of the GitHub Actions pipeline (<code>.github/workflows/deploy.yml</code>). The deploy jobs depend on the <code>test</code> and <code>test-frontend</code> jobs (<code>needs: [test, test-frontend]</code>), so no backend or frontend deploy happens when the backend or the frontend tests fail. Pipeline details are described in <a href="../architecture/Devops.md">DevOps</a>.
</p>

| Job | Step | Command | Runs on |
|---|---|---|---|
| `test` | Lint | `uv run ruff check src tests` | Pull Request and push to `main` |
| `test` | Formatting | `uv run ruff format --check src tests` | Pull Request and push to `main` |
| `test` | Unit tests | `uv run pytest -m "not integration"` | Pull Request and push to `main` |
| `test` | Migrations | `uv run alembic upgrade head` | Pull Request and push to `main` |
| `test` | Integration tests | `uv run pytest -m integration` | Pull Request and push to `main` |
| `test-frontend` | Build and frontend tests | `./mvnw -B verify` | Pull Request and push to `main` (in parallel with `test`) |

<p align="justify">
In CI, the <code>test</code> job declares a PostgreSQL 18 service container (<code>services: postgres</code>), with the same image and credentials as the local Docker Compose database. The job waits for the <code>pg_isready</code> health check, and <code>DATABASE_URL</code> points to this container at <code>localhost:5432</code>. The container exists only during the run, so the integration test never touches a shared or production database.
</p>

**Current limitations**

- The pipeline does not run on pushes to sprint branches (`sprint3`); tests run only when a Pull Request to `main` is opened. The regression suite must therefore be run locally before each push.
- Coverage is measured manually; it is not calculated by the pipeline.

<br>

<h1 id="clipboard-execution-report">📋 Execution Report</h1>

| Date | Branch / commit | Where | Backend | Frontend | Notes |
|---|---|---|---|---|---|
| 2026-10-22 | `sprint2` | Local (Linux container, Python 3.12) | 251 passed, 1 skipped | 14 passed | Baseline for SCRUM-136 |
| 2026-10-29 | `sprint2` / `98b8ce5` | CI, Pull Request (run `40963430591`) | ❌ Unit tests failed | Not run | Regression: `main.py` started calling the real `GoldMaterializer`, so `TC-CLI-003` depended on a database; deploy blocked |
| 2026-10-29 | `sprint2` / `1f30b82` | CI, Pull Request (run `40973453429`) | ✅ Passed | Not run | Fix: `FakeGoldMaterializer` isolates the CLI unit tests from the database |
| 2026-10-29 | `main` / `3e12214` | CI, push after merge of PR #10 (run `40976164745`) | ✅ Passed | ✅ Passed | Backend and frontend deployed |
| 2026-11-05 | `sprint3` / `ffde0e1` | Local (Python 3.13) | ❌ 11 failed, 245 passed, 1 skipped | Not run | Regression: `_pending_bronze_ids` gained `tribunal_sigla`, but the fake in `test_silver_sync.py` kept the old signature (`TC-SYN-*`). Not detected by CI, which does not run on `sprint3` |
| 2026-11-06 | `sprint3` / `018b353` | Local (Python 3.13) | ✅ 256 passed, 1 skipped | Not run | Production code adjusted to keep the old call when no tribunal is given; the tribunal filter of the Silver sync remains untested |
| 2026-11-13 | `sprint3` / `9131043` + local changes | Local (Python 3.13, JDK 21, Docker PostgreSQL 18) | ✅ 269 passed | ✅ 31 passed | Sprint 3 indicators (US3.2, US3.3, US3.6); integration tests ran against the local database |
| 2026-11-13 | `sprint3` / `9131043` + local changes | Local (Python 3.13, JDK 21, Docker PostgreSQL 18) | ✅ 272 passed | ✅ 38 passed | Evidence of the index (US3.4) |
| 2026-11-19 | `sprint3` / `fe937d1` | Local (Python 3.13, JDK 25, no database) | ✅ 267 passed, 5 integration tests not run | ✅ 42 passed | Check after the topic explorer (SCRUM-140); unit suite run with `-m "not integration"` |

<br>

<p align="center">
© 2026 — DataTech / DataLaw Project</p>
<p align="center">
Developed in the educational context of Fatec São Paulo, in partnership with Xertica.
</p>
