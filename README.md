# AI Job Scout

![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688)
![Azure Container Apps](https://img.shields.io/badge/Azure-Container%20Apps-0078D4)
![License](https://img.shields.io/badge/License-MIT-lightgrey)

> **North Star:** Build a small product and operate it properly.

Paste a job posting before you apply. AI Job Scout tells you whether its stated
**language or visa conditions** block you, and quotes the sentence that says so.
When it cannot tell, it says so instead of guessing.

**Live:** <https://ca-ai-jobscout-dev.kindbay-14c42b35.eastasia.azurecontainerapps.io>
The first request can be slow: the server sleeps when nobody is using it.

## What it does

| Verdict | Meaning |
| --- | --- |
| No stated blocker | Nothing in the text about language or visa stops you applying |
| Check before applying | Something is missing or unclear: read the quoted sentences |
| A requirement is not met | A stated condition does not match what you entered |

It does not collect or recommend postings, give a score, require an account or
save what you paste.

### Why fixed rules and no AI model

The public check runs on fixed rules (`app/judge/`). The same input always gives
the same answer, every finding points to a sentence in the posting, and there is
no model key or per-request model cost. The price is that indirect wording can
be missed.

## Limits

- Rules can miss or misread wording. Read the posting too.
- “Fluent” without a level is counted as met from C1.
- Language levels have only been checked with English and German postings.
- Years of experience are pointed out but not compared. Skills and salary are not checked.
- It is not a hiring chance or a visa decision.

**Validation so far:** automated tests, plus a pre-check on 34 sentences taken
from search snippets of public postings, with no false “No stated blocker”.
Checking whole real postings has **not been done yet**.

## How it runs

```mermaid
flowchart LR
    User --> ACA["Azure Container Apps<br/>0–1 replica"]
    ACA --> App["FastAPI: /check and the static Next.js screen"]
    Actions["GitHub Actions (manual)"] -- OIDC --> ACR["Azure Container Registry"]
    ACR -- managed identity --> ACA
```

One Docker image serves both the API and the screen. The old job collection and
scoring API (`/jobs`, `/analysis`, `/recommendations`) has no authentication and
is off unless `LEGACY_API_ENABLED=true`.

## Security Model

- **Input:** the posting is limited to 20,000 characters. The application logs
  only the verdict, not the text.
- **Deployment:** GitHub Actions signs in with short-lived OIDC, only from the
  `production` Environment. No Azure client secret is stored.
- **Separate identities:** one pushes the image and updates the app, another
  pulls the image. The app's runtime identity is separate again.
- **Secrets:** the public check needs no provider key.

Details of the identity design are in the
[security architecture](docs/phase2-security-architecture.md).

## Cost

Azure for Students credit, no paid subscription.

| Item | Note |
| --- | --- |
| Container Apps | Scales to zero when idle |
| Container Registry (Basic) | Billed while it exists, about US$5 per month |
| Budget alert | ₩10,000 per month, email at 80% and 100%. It warns; it does not stop spending |

## Deploy

1. Merge to `main` and wait for `required-ci` to pass.
2. In GitHub, open **Actions → Production deployment → Run workflow**.

The workflow builds the image, changes only the image of the existing Container
App and checks `/health`. It needs the registry and role assignments to exist:
see the [operations guide](docs/operations.md#deploying).

## Run locally

With Docker:

```bash
cp .env.example .env
docker compose up --build
```

The screen is at <http://localhost:8000>.

Without Docker:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
# in another terminal
cd web && npm install && npm run dev   # http://localhost:3000
```

Tests: `pytest -q`

## History

The project began as a job collection and scoring application. Its v2.0.0
release focused on operating it on Azure, with runtime evidence:
[Cloud Operations Edition](docs/v2-cloud-operations.md) ·
[release notes](RELEASE_NOTES.md) ·
[scoring rules](docs/scoring-system.md).
An unreleased [Terraform addendum](infra/terraform/) is also kept.

## License

[MIT](LICENSE)
