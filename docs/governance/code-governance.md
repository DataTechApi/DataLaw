# Code Governance — DataLaw

These rules define how code enters `main`. Since a merge to `main` deploys to production, they also protect production.

Rules marked **Recommended** are not enforced by files in the repository. The client's team should adopt them in GitHub settings at handover.

## Branching

| Branch | Purpose |
|---|---|
| `main` | Production. Every push triggers a deploy |
| `sprintN` | Integration branch used so far, one per sprint |
| `feature/SCRUM-n-short-name` | **Recommended** for the client's team, for short-lived work |

Workflow:
1. Create a branch from `main`.
2. Commit small changes linked to a task.
3. Open a pull request to `main`.
4. Wait for checks and approval.
5. Merge. The deploy starts automatically.

Never push directly to `main`.

## Commits

Format, in lowercase except for the task ID:

```text
SCRUM-n :emoji: type(scope): short description
```

| Type | Use |
|---|---|
| `feat` | New functionality |
| `fix` | Bug fix |
| `hotfix` | Urgent production fix |
| `refactor` | Code change without behavior change |
| `perf` | Performance improvement |
| `test` | Tests |
| `docs` | Documentation |
| `style` | Formatting only |
| `chore` | Maintenance |
| `build` | Build or external dependencies |
| `ci` | CI/CD |
| `revert` | Reverting a commit |

The README lists the emoji for each type.

## Pull requests

Every pull request must:

- name the task and the requirement it implements;
- describe the change and how it was tested;
- include tests for changed behavior;
- include a migration for schema changes;

**Recommended branch protection for `main`:**

- require a pull request and at least one approval;
- require the `Testes Backend (CI)` and `Testes Frontend (CI)` checks;
- block force pushes and branch deletion.

## Who tests and when

The full process (steps, roles, places and reasons) is in the [Test Flow](../testing/test-cases.md#arrows_counterclockwise-test-flow). In short:

| What | Who | When |
|---|---|---|
| Describe the task: context, expected behavior, what is out of scope, Definition of Ready | Product Owner with the team | Before the developer starts the task |
| Write the function and its unit test, run the suite and the lint locally | Developer (author) | During the task, in the same commit, before every push |
| Run the CI checks | CI (GitHub Actions) | On every Pull Request to `main` and on every push to `main` |
| Check that the change does what the task description says and that success and failure cases are tested | Product Owner (reviewer) | During the Pull Request review |
| Approve the functionality | Product Owner | After the merge, before the item is closed |
| Keep the test documentation, coverage and execution report up to date | The developers: each one for the test cases of their task, all together for coverage and the execution report | In the Pull Request of the task, and at the end of each sprint |

The tests are written by the **developers**, not by the Product Owner: the Product Owner defines what the software must do (the task description), and the developer decides the scenarios and writes the tests. The **task description** is the input of the test process: the test scenarios come from it. The reviewer and the Product Owner compare the result with it at review and at approval.

## Review checklist

- Does the change meet the acceptance criteria?
- Are success and failure cases tested?
- Does the code stay within its layer?
- Are SQL inputs bound as parameters?
- Does any screen or indicator expose confidential or personal data?
- Could the migration lose data or lock a large table?
- Is the change safe for production, given that the merge deploys it?

## Quality gates

| Check | Command | Runs in CI on PRs |
|---|---|---|
| Lint | `uv run ruff check src tests` | Yes |
| Format | `uv run ruff format --check src tests` | Yes |
| Backend unit tests | `uv run pytest -m "not integration"` | Yes |
| Migrations | `uv run alembic upgrade head` | Yes |
| Alembic metadata | `uv run alembic check` | Yes |
| Migration backup validation | `./infra/migrate_with_backup.sh --verify-only` | Yes |
| Backend integration tests | `uv run pytest -m "integration"` | Yes |
| Type check | `uv run mypy src` | No, run manually |
| Frontend build and tests | `./mvnw -B verify` | Yes |

## Definition of Done

An item is done when:

- the code is reviewed and merged;
- automated tests pass;
- the acceptance criteria are met;
- the indicator matches the client's reference number, when applicable;
- the Product Owner approves it.

## Data rules

- Never commit `.env`, `application.properties`, keys or production data.
- Do not expose names of parties, CPF, RG or addresses.
- Never run tests with the production `DATABASE_URL`. The integration test writes to and deletes from the database.

## Dependencies

- Python dependencies are locked in `backend/uv.lock`. Change them with `uv add` or `uv remove`, and commit the lock file.
- Java dependencies are defined in `frontend/pom.xml`.
- Review dependency updates in pull requests like any other change.

## Ownership

| Area | Path | Owner |
|---|---|---|
| Pipelines | `backend/` | To be defined by the client |
| Web application | `frontend/` | To be defined by the client |
| CI/CD and infrastructure | `.github/`, `backend/infra/`, `docker-compose.yaml` | To be defined by the client |
| Requirements | `docs/requirements/` | To be defined by the client |
