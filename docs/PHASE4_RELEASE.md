# Phase 4 prototype verification

The Phase 4 web app, delivery worker and migration `0004_delivery` are deployed together. Google sign-in and project creation were verified on Render. The optional Meet integration completed live consent with the registered test account. The OAuth app remains in Testing, and a real transcript import requires a meeting with an available transcript.

## Shared free-prototype runtime

Set `RUN_DELIVERY_WORKER=true` on the existing Render web service. The existing start command runs migrations, then supervises one web process and one separate delivery-worker process. Both inherit the same secret environment. A child exit stops its peer and fails the service so Render can restart it; shutdown stops both, with a 20-second grace window before forced cleanup. PostgreSQL retains jobs and expired leases recover interrupted work.

This mode keeps the existing free compute plan and needs no copied database credentials or additional hosted service. There are at most six app pool connections (two processes, each with a two-connection pool and one overflow slot), plus temporary migration/admin connections. Do not also run a local worker without budgeting its connections.

Free Render sleeps after inactivity. While asleep, both planning and Meet polling pause. The app displays this limitation; opening it resumes processing. No keep-alive requests are sent. This is an explicit prototype mode, not always-on intake. For unattended processing, disable this mode and deploy the worker separately on suitable compute.

## Run the worker locally (alternative)

For prototype testing, the worker can run on a trusted laptop while the web app runs on Render. It processes persisted jobs from the same Aiven database. Closing the terminal stops processing; queued work stays in PostgreSQL. This is not unattended hosting.

Use the same checked-out release commit as the deployed web app. Set these values in the local ignored `.env` file, never in chat or a committed file:

- `DATABASE_URL`: the same Aiven service URI used by Render.
- `DATABASE_SSL_CA`: the same PEM certificate (dotenv supports a quoted multiline value).
- `DB_POOL_SIZE=2` and `DB_MAX_OVERFLOW=1`.
- `AI_ENABLED=true`, `GEMINI_API_KEY`, and the selected `GEMINI_MODEL`.
- Meet settings from `PHASE4.md` when testing the optional connector. The web app and worker must share the same integration encryption key.

The deployed web app must also have AI enabled before it can queue generation. Do not copy its production Google sign-in secrets to a local worker: that process does not perform sign-in. Keep local `APP_ENV=development`. Apply migrations as part of the matching web release, then run:

```powershell
.\.venv\Scripts\python.exe scripts/delivery_worker.py
```

For a single bounded processing pass, add `--once`. Do not run local migrations from an older/newer branch against the shared database. Ctrl+C stops claiming new jobs. No keep-alive traffic, free-tier workarounds or additional hosted services are required.

## Live release evidence

- Render reported commit `d63dc87658b899592e1615bd356d9caaad6ed79a` live. `/health/ready` returned `ready` against Aiven with migration `0004_delivery` applied.
- The Phase 4 release verification project passed the live Gemini flow. A fictional invoice brief yielded nine requirements. After two clarifications, the worker generated four engineering tasks with acceptance criteria and dependencies. The approved plan reached Published, and all four linked tasks appeared on the board.
- A separate fictional task exercised the live summary call. The response included an unsupported assertion about completed work, so the test confirms provider connectivity, not summary accuracy.
- CI passed 159 tests on PostgreSQL and 150 on SQLite, with nine PostgreSQL-only tests skipped on SQLite.
- Google Meet OAuth was verified with the registered test account. Google Cloud remains in Testing. A real transcript import, live empty-transcript behavior, and live grant revocation were not exercised. No eligible transcript was available for the release check.
