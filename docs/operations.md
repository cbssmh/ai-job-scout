# Operations

This document describes local and Docker Compose operations plus the current
Azure runtime security boundary. Detailed Azure deployment evidence remains in
the Phase 1 and Phase 2 records.

## Local Backend

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

FastAPI docs:

```text
http://localhost:8000/docs
```

## Docker Compose

Validate the compose file:

```bash
docker compose config
```

Start the API and web client:

```bash
docker compose up --build -d
```

Services:

- API: `http://localhost:8000`
- Web client: `http://localhost:3000`

Stop services:

```bash
docker compose down
```

## Environment Variables

The current `.env.example` documents both supported providers and uses only
non-working placeholders. Local development loads an ignored `.env` through
`python-dotenv` and Docker Compose:

```env
PROVIDER_ANALYSIS_ENABLED=false
LLM_PROVIDER=nvidia
NVIDIA_API_KEY=your_nvidia_api_key_here
NVIDIA_BASE_URL=https://integrate.api.nvidia.com/v1
NVIDIA_MODEL=z-ai/glm-5.3-flash
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL=gpt-4.1-mini
```

Never commit the local `.env` or copy it into Azure. The Azure runtime obtains
the NVIDIA credential through Key Vault and managed identity instead.

`PROVIDER_ANALYSIS_ENABLED` is an explicit operational feature state. It
defaults to `false`; a provider credential being present does not enable
analysis. Keep the production value `false` until a provider/model and its
production endpoint complete a separate approval process.

The Next.js client can optionally use:

```env
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

## Health Endpoints

```bash
curl http://localhost:8000/health
curl http://localhost:8000/health/db
```

Expected healthy responses:

```json
{"status":"ok","service":"ai-job-scout-api"}
```

```json
{"status":"ok","database":"connected"}
```

The root `/` endpoint only returns a service message.

## Database

The backend uses SQLite:

```text
jobs.db
```

`app/db/database.py` builds the URL as:

```text
sqlite:///jobs.db
```

relative to the repository root. Tables are created at app startup through `Base.metadata.create_all(bind=engine)`. There are no Alembic migrations in the current project.

## Tests

```bash
pytest -q
```

If the shell cannot find `pytest`:

```bash
.venv/bin/pytest -q
```

Current tests cover health endpoints, scoring, recommendation building, location parsing, job update/re-analysis lifecycle, LLM fallback behavior with fake clients, and a service-level backend workflow from job storage through response schema validation.

## Continuous Integration

GitHub Actions is configured in `.github/workflows/test.yml`.

Triggers:

- pull requests
- pushes to `main`

Commands:

```bash
python -m pip install -r requirements.txt
pytest -q
docker compose config
```

The workflow does not require API secrets because tests use fake or monkeypatched LLM clients and do not call OpenAI.

## LLM Provider Setting

Provider-backed analysis is currently fail-closed. With
`PROVIDER_ANALYSIS_ENABLED=false`, `POST /analysis/run` returns HTTP 503 with
this stable, non-secret response before database selection, provider client
construction, credential use, provider calls, fallback generation, or analysis
persistence:

```json
{
  "detail": {
    "code": "provider_analysis_unavailable",
    "message": "Provider-backed analysis is currently unavailable."
  }
}
```

Read-only endpoints, including `GET /jobs/`, `GET /analysis/`, and health
checks, remain available. This feature state is not authentication,
authorization, rate limiting, fallback, or provider error handling.

The application supports `nvidia` and `openai` through the OpenAI-compatible
client. Current defaults are defined in `app/config.py`; provider credentials
remain environment variables at the application boundary.

Both provider clients use an explicit 30-second timeout and zero automatic
transport retries. Analysis batch limits are restricted to 1 through 20. One
process accepts only one active analysis request; an overlapping request
receives HTTP 409 before provider work.

For Azure, `NVIDIA_API_KEY` is mapped to the Container Apps secret
`nvidia-api-key`, which is backed by a versionless Key Vault reference and the
Container App system identity. No local `.env` file is used by Azure.

Only after a provider/model is approved, explicitly enable analysis and set the
selected provider and corresponding credential in the ignored `.env`. For
example, a test environment using NVIDIA would use:

```text
PROVIDER_ANALYSIS_ENABLED=true
LLM_PROVIDER=nvidia
NVIDIA_API_KEY=<local credential>
```

## LLM Fallback Behavior

When provider analysis is explicitly enabled, `analyze_job_text()` catches
exceptions from the configured model call and JSON parsing. On failure inside
that block it calls `analyze_job_text_rule_based()`, which extracts a limited
set of role, technology, experience, language, and visa signals with string
matching. Missing provider configuration is validated before the fallback
block and therefore appears as a structured retryable batch failure.

The fallback summary includes the exception type:

```text
LLM fallback reason: <ExceptionType>
```

Fallback rows are exposed as `degraded_fallback`, remain eligible for a later
intentional analysis request, and are separated from provider-success rows in
the batch response. The response also reports failed jobs and remaining work.

The approved access policy requires operator-only access to `POST /jobs/` and
`POST /analysis/run`. Authentication and authorization are not yet enforced;
their mechanism is intentionally deferred. These Phase 2B controls are locally
verified; this runbook does not claim they are deployed to Azure. Analysis
ownership is process-local, so cross-process and cross-replica duplicate work
is not prevented. SQLite remains replica-local in the current cloud
architecture, and neither rate limiting nor durable/shared persistence is
implemented.

## Common Checks

API does not start:

```bash
.venv/bin/python -m pip show fastapi uvicorn
.venv/bin/python -c "from app.main import app; print(app.title)"
```

Database health fails:

```bash
ls -l jobs.db
curl http://localhost:8000/health/db
```

Docker web client waits for API:

```bash
docker compose ps
docker compose logs -f api
docker compose logs -f web
```

Recommendation results are empty:

These routes exist only with `LEGACY_API_ENABLED=true`.

```bash
curl http://localhost:8000/jobs/
curl http://localhost:8000/analysis/
```

Jobs must have analysis rows before `/recommendations/run` can return ranked results.

## Logs

Local API logs are written to standard output by Uvicorn and Python logging. The logging format is configured in `app/logging_config.py`:

```text
timestamp level [logger] message
```

Docker logs:

```bash
docker compose logs -f api
docker compose logs -f web
```

Never log environment-variable values, authorization headers, Key Vault secret
values, partial credentials, encoded values, or credential hashes.

## Deploying

Deployment is manual: **Actions → Production deployment → Run workflow** on
`main`, after `required-ci` has passed.

It expects:

- resource group `rg-ai-jobscout-dev` with Container App `ca-ai-jobscout-dev`
  (maximum replicas 1);
- registry `aijobscoutms2026` (Basic, admin user disabled);
- `AcrPush` on the registry for the deployer identity, and `AcrPull` for the
  Container Apps environment identity;
- the `PROD_*` variables in the GitHub `production` Environment.

If the registry is deleted to save cost, recreate it and both role assignments
before deploying. The running app also pulls its image from it, so it may fail
to start from zero while the registry is missing.

## Azure Runtime Security

The values below were verified for v2.0.0 in 2026-07 and have not been
re-verified since.

Verified Azure runtime at that time:

- Container App revision `ca-ai-jobscout-dev--0000011`
- Active, Healthy, Provisioned; one replica
- 100% traffic on revision `0000011`
- HTTPS `/health` returns HTTP 200 with the unchanged response
- Container App system identity reads `kv-ai-jobscout-dev` through `Key Vault
  Secrets User`
- `NVIDIA_API_KEY` references the Key Vault-backed Container Apps secret
  `nvidia-api-key`
- GitHub OIDC deployment, environment ACR pull, and runtime secret read use
  separate identities

Use the [Phase 2 Secret Rotation
Runbook](phase2-secret-rotation-runbook.md) for a real credential change. Live
rotation has not yet been tested and requires a distinct valid replacement
credential.

## Azure Runtime Observability

Application telemetry is stored through `appi-ai-jobscout-dev` in the existing
Log Analytics workspace `workspacergaijobscoutdeva4e1`. The final Container App
template contains the `APPLICATIONINSIGHTS_CONNECTION_STRING` setting, but its
value must never be printed, copied into documentation, or committed.

Use workspace queries for operational investigation:

```kusto
AppRequests
| where TimeGenerated >= ago(30m)
| project TimeGenerated, Name, ResultCode, DurationMs, Success, OperationId, Id
| order by TimeGenerated desc
```

```kusto
AppExceptions
| where TimeGenerated >= ago(30m)
| project TimeGenerated, ExceptionType, OuterMessage, OperationId, ParentId
| order by TimeGenerated desc
```

Join an exception to a request by matching `OperationId`; the exception
`ParentId` should identify the originating request `Id`. Public HTTPS protocol
and response-body verification remain separate because Application Insights
records the internal ingress-to-container URL scheme.

See [Phase 3 Runtime Evidence](phase3-runtime-evidence.md) for reproducible CLI
queries and validated examples. No alert or dashboard is part of the Phase 3
operating model.

## Data Reset

For local development only, stop the app and remove the SQLite file:

```bash
rm jobs.db
```

Then recreate data by inserting jobs through the API, running the seed script, or fetching jobs:

```bash
python scripts/seed_jobs.py
python scripts/fetch_greenhouse_jobs.py
```

Do not use this reset approach for a real shared database.

## Current Operating Scope

The repository supports local development, Docker Compose demonstration, CI,
automated Azure deployment, and Azure-native runtime secret management. It does
not include user authentication, a managed database, backup/restore automation,
or alerting. Essential Azure request observability is implemented through
Application Insights. Phase 2 live rotation remains deferred; Phase 3 is PASS.
