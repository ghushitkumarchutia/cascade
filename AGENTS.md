# Working on Cascade

## Resume a session

1. Read this file, the [session rules](docs/Cascade-Phase-1-File-Contracts.md#session-rules), [progress](docs/progress.md) and [approved decisions](docs/decisions.md) after every resume or context reset.
2. Read the requested day in the [Phase 1 development plan](docs/Cascade-Phase-1-Development-Plan.md#10-daily-plan) and the [Phase 1 file contracts](docs/Cascade-Phase-1-File-Contracts.md). The plan defines product behavior, limits and acceptance. The register defines paths, interfaces, direct dependencies, ownership and timing. Use the original plan for historical dependency research only. Current explicit user instructions govern.
3. Inspect the working tree, staged and unstaged changes, relevant implementation and tests. Search each exact repository path in the register. Apply its first row and subsequent edits through the requested day only.
4. Resume at the first unfinished row. Preserve existing work on a resumed Create. Edit only the assigned behavior, generate locks with their tools and leave later rows for their assigned day. Reuse existing functions and keep private helpers local.

## Protect the design

- One Python codebase serves FastAPI and one worker. `api` validates the wire contract, `auth` authorizes the caller, `reviews` coordinates use cases and commits, and `db` owns SQL. Keep provider I/O outside transactions.
- `sources` collects evidence through the structural `SnapshotReader` interface. Only `engine` decides access, using immutable facts and an explicit time. React renders server decisions. Keep browser paths separate from `/api/v1`.
- Use the named imports and explicit inheritance in each row. Prefer functions and typed data. Avoid package re-exports, import-time I/O, generic repositories and duplicate policy logic.
- Isolate demo visitors and synthetic fixtures from approved Workspace installations. Enforce ownership at disclosure. Preserve evidence gaps and the distinction between prediction agreement and rule outcomes.
- Get explicit approval before changing a boundary or adding a tracked path, dependency, feature, route, table, base class or provider operation beyond the contracts. Record exact conflicts and continue independent rows. Log approved deviations in `docs/decisions.md` and update both Phase 1 documents together.

## Finish the session

Run the day's named checks and affected regressions from [setup and checks](docs/Cascade-Phase-1-Development-Plan.md#9-setup-and-checks) as their entry points become available. Use locked installs and a dedicated disposable test database. Review `git diff --check`, `git status --short` and the contents of untracked changes.

Append one row to `docs/progress.md` with the day, completed paths, last completed path, commands and observed outcomes, blockers and next unfinished row. Leave unverified checks open. Keep credentials, raw responses and real Workspace data out of Git, logs and uploads. Never push, deploy or change permissions automatically.
