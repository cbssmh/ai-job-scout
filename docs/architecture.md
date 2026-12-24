# Architecture

AI Job Scout is a local-first FastAPI backend for collecting software engineering job postings, extracting structured signals from raw descriptions, and returning explainable job recommendations. The current design favors simple module boundaries over infrastructure breadth.

## System Context

```mermaid
flowchart LR
    A["Greenhouse board API"] --> B["scripts/fetch_greenhouse_jobs.py"]
    B --> C["app.crawler.greenhouse.fetch_greenhouse_jobs"]
    C --> D["app.services.job_service.upsert_job"]
    D --> E[("SQLite jobs table")]
    E --> F["POST /analysis/run"]
    F --> Q{"PROVIDER_ANALYSIS_ENABLED?"}
    Q -- "false" --> R["HTTP 503; no provider or repository work"]
    Q -- "true" --> G["app.services.recommend_service.analyze_all_jobs"]
    G --> H["app.agents.job_analyst.analyze_job_text"]
    H --> I[("SQLite job_analysis table")]
    I --> J["POST /recommendations/run"]
    J --> K["RecommendationScorer"]
    K --> L["RecommendationBuilder"]
    L --> M["Next.js web client"]
```

The API can also receive jobs directly through `POST /jobs/`, which calls `create_job()` instead of the crawler script.

## Main Data Flow

1. `fetch_greenhouse_jobs()` requests Greenhouse jobs with `content=true` and keeps titles matching engineering-related keywords.
2. `scripts/fetch_greenhouse_jobs.py` converts each item into a `JobCreate` payload.
3. `upsert_job()` stores a new row or updates an existing row by URL and content hash.
4. `POST /analysis/run` first checks the explicit
   `PROVIDER_ANALYSIS_ENABLED` operational state. It defaults to `false`. When
   disabled, the route returns a stable HTTP 503 before database selection,
   provider client construction, credential use, fallback, or persistence.
5. When explicitly enabled, the route accepts a limit from 1 through 20 and
   selects active, updated, or explicitly degraded jobs eligible for analysis.
6. `analyze_job_text()` asks the selected OpenAI-compatible provider for
   structured JSON. Provider selection and feature availability are separate;
   an API key does not enable the feature.
7. If a configured model call, JSON parsing, or required-field validation fails,
   `analyze_job_text_rule_based()` returns a simpler deterministic analysis. The
   result is exposed as `degraded_fallback` and remains eligible for a later
   intentional analysis request. Missing provider configuration fails before
   that fallback block.
8. `AnalysisRepository.save_analysis()` writes `JobAnalysis`, sets
   `last_analyzed_at`, and restores updated jobs to `ACTIVE`.
9. The analysis response separates provider-completed, degraded, and failed
   jobs and reports how much eligible work remains. Earlier per-job commits are
   preserved when a later unexpected failure stops the batch.
10. `POST /recommendations/run` loads analyzed jobs, builds
   `RecommendationContext`, scores each job, and returns sorted recommendation
   dictionaries.

## API, Service, Repository, Domain Flow

```text
app/api/routes_recommendations.py
  -> app/services/recommend_service.py
  -> app/repository/recommendation_repository.py
  -> app/domain/recommendation_models.py
  -> app/scoring/recommendation_scorer.py
  -> app/recommendation/recommendation_builder.py
```

Routes stay thin and mainly handle request models and dependency injection. Services own workflow decisions. Repositories isolate SQLAlchemy queries and persistence. Domain dataclasses carry scoring inputs and outputs. The scorer owns ranking policy. The builder converts internal scoring results into API response dictionaries.

## Raw Job vs Job Analysis

`Job` stores source data and lifecycle metadata:

- source, title, company, location, URL
- raw description text
- content hash
- status, first/last seen timestamps, last analyzed timestamp

`JobAnalysis` stores derived fields:

- role
- tech stack
- experience level
- language requirement
- visa sponsorship
- summary

The separation makes re-analysis possible without losing the original posting. When `upsert_job()` detects changed content for the same URL, it marks the job as `UPDATED`, clears `last_analyzed_at`, and deletes the existing analysis row so the next analysis batch creates a fresh derived result.

## LLM vs Deterministic Scoring

The LLM is responsible for extraction only. `app/agents/job_analyst.py` asks for structured fields from unstructured job text.

Scoring is deterministic. `RecommendationScorer.score()` calculates:

```text
skill_score + language_bonus + visa_bonus + location_bonus
```

and caps the result at `100`. This keeps recommendation ranking independent from model wording variance after extraction.

## Job Registration, Change Detection, and Re-analysis

`create_job()` inserts a job directly and commits immediately. `upsert_job()` supports crawler-style repeated ingestion:

- New URL: insert as `ACTIVE`.
- Same URL and same content hash: update `last_seen_at`; reactivate if it was `CLOSED`.
- Same URL and changed content hash: update fields, mark `UPDATED`, set `last_analyzed_at` to `None`, delete stale `JobAnalysis`.

`AnalysisRepository.get_jobs_without_analysis()` selects `ACTIVE` or `UPDATED` jobs when analysis is missing, the job is updated, or `last_analyzed_at` is empty.

## Transaction and Commit Responsibility

The current code commits inside repository/service functions:

- `create_job()` commits job inserts.
- `upsert_job()` commits created, unchanged, and updated paths.
- `AnalysisRepository.save_analysis()` commits analysis writes and job status changes.

`analyze_all_jobs()` rolls back the failing job, continues with the next one, and
returns a structured partial or failed outcome while preserving per-job commits.
Three failures in a row stop the batch. A posting that cannot be scored stays in
the recommendation list, marked as needing a check.

Known limit: the API runs as one process with one SQLite file, so losing either
stops the whole service.
There is no external unit-of-work abstraction yet.

## External API Failure Behavior

Feature availability is checked before external-provider failure handling.
With `PROVIDER_ANALYSIS_ENABLED=false`, `POST /analysis/run` returns HTTP 503
without entering the database dependency or analysis service. No provider
client is constructed, no credential is used, no provider request or
rule-based fallback occurs, and no job or analysis lifecycle state changes.
Read-only/public endpoints remain available.

Greenhouse requests use `requests.get(..., timeout=15)` and `raise_for_status()`. Callers should expect network and HTTP exceptions.

Model-call, response-parsing, and JSON-decoding failures are contained inside
`analyze_job_text()` and trigger `analyze_job_text_rule_based()`. Provider
configuration is built before that exception handler, so a missing credential
becomes a structured retryable batch failure rather than entering the fallback.
The fallback summary includes the exception type for failures that occur inside
the handled model-call block. Provider clients use a 30-second timeout and zero
automatic transport retries.

Only one analysis request may own provider execution in a process. A competing
request receives HTTP 409 before provider work. This is deliberately a
process-local boundary. Cross-process and cross-replica duplicate work is not
prevented.

## Azure Runtime Security

The Phase 2 Azure deployment uses a dedicated Key Vault, a Container App
system-assigned managed identity, Azure RBAC, and a Container Apps Key Vault
secret reference. The runtime path is:

```text
Key Vault nvidia-api-key
  -> Container App system identity with Key Vault Secrets User
  -> Container Apps Key Vault-backed secret nvidia-api-key
  -> NVIDIA_API_KEY environment secretRef
  -> existing app/config.py environment-variable contract
```

The GitHub OIDC deployment identity, Container Apps Environment ACR-pull
identity, and Container App runtime identity remain separate. The implemented
design and evidence are documented in
[`phase2-security-architecture.md`](phase2-security-architecture.md) and
[`phase2-runtime-evidence.md`](phase2-runtime-evidence.md).

## Azure Runtime Observability

Phase 3 adds one workspace-based Application Insights resource linked to the
existing Log Analytics workspace. `app/telemetry.py` initializes the Azure
Monitor OpenTelemetry distribution before FastAPI is imported when
`APPLICATIONINSIGHTS_CONNECTION_STRING` is present. Requests, result codes,
durations, exceptions, correlation, and automatically available dependencies
are collected without route- or business-layer telemetry calls.

The final verified runtime is revision `ca-ai-jobscout-dev--0000011`, using
image `phase3-observability-20260719-01`. The architecture decision and runtime
proof are documented in
[`phase3-observability-architecture.md`](phase3-observability-architecture.md)
and [`phase3-runtime-evidence.md`](phase3-runtime-evidence.md).

## Clients

The Next.js app under `web/` is the only client. It fetches jobs and runs recommendations through `web/src/lib/api.ts`. Docker Compose starts it with the API.

## Current Limitations

- SQLite is configured as a local repository-root `jobs.db` file and remains
  replica-local in the current cloud architecture.
- Durable/shared persistence is not implemented.
- `Base.metadata.create_all()` is used instead of migrations.
- There is no authentication or authorization.
- Provider-backed analysis intentionally defaults to disabled until a
  provider/model and supported production endpoint pass a separate approval
  process.
- Policy designates `POST /jobs/` and `POST /analysis/run` as operator-only,
  but enforcement mechanism selection remains deferred.
- Rate limiting is not implemented.
- Phase 2B application controls are locally verified; this document does not
  claim they are deployed to Azure.
- There is no background worker; analysis runs synchronously through the API request.
- Next.js behavior is not covered by automated tests.
- Greenhouse API failures and successful OpenAI response shape variations are not fully covered by current tests.
- Crawled descriptions are stored whole, but the LLM receives only the first
  32,000 characters (the raw text, HTML included). Visa or language conditions
  written after that point can be missed by the LLM analysis. The rule-based
  fallback reads the whole text. `POST /jobs/` still rejects longer descriptions.

## Future Production Work

Before using this beyond local/demo scope, the project would still need
migrations, managed database configuration, authentication, broader CI checks,
backup/restore procedures, and a clear runbook for external API failures.
Deployment automation, Azure runtime secret management, and essential request
observability are implemented; meaningful live secret rotation remains
deferred until a distinct replacement credential exists.
