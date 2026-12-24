# AI Job Scout web screen

One page: paste a job posting, choose your languages and visa need, and get a
verdict with the quoted sentences. It calls `POST /check`.

`npm run build` writes static files to `web/out`. The API serves them at `/`,
so the Docker image is one container for both.

## Run locally

```bash
uvicorn app.main:app --reload    # repository root
cd web && npm install && npm run dev
```

Open http://localhost:3000. Set `NEXT_PUBLIC_API_BASE_URL` if the API is not on
port 8000.
