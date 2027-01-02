# Web platform

Next.js + TypeScript frontend over the FastAPI backend (`uv run arag serve`,
decision 010). It holds no evaluation logic: every number comes from the API, and no
page writes questions or relevance labels by itself.

## Run it locally

```bash
make install-api && make serve      # backend on http://127.0.0.1:8000
make web-install && make web        # frontend on http://localhost:3000
```

The browser calls this app's `/api/*`; the Next.js server forwards those requests to
`ARAG_API_URL` (see `.env.example`), read at request time, so one build works locally
and in Docker and the browser needs no CORS. `NEXT_PUBLIC_API_BASE` makes the browser
call a backend directly instead.

## Pages

| Page | Path | What it does |
|---|---|---|
| Retrieval Playground | `/` | one question, several methods side by side: scores, rank changes against a reference method, extraction flags, whether the labelled evidence was retrieved; Arabic shown right to left |
| Experiment Lab | `/lab` | copy a config, change chunking, methods, embedding models and reranker, save it as a new config (decision 019), run it and follow its stage |
| Datasets | `/datasets` | the benchmark's documents, read-only, with a link to each page of the PDF; collections, PDF upload with source, license and date, ingestion, pages with quality flags, chunks; a person writes questions and ticks answering passages (for a collection or the benchmark) |
| Reports | `/reports` | overview; two systems from one run or two compared per category with intervals (charts, table); every failure by cause; Markdown/CSV export |
| Runs | `/runs`, `/runs/{id}` | finished runs with every method's main score and interval; a run's metrics with intervals, its summary (original text one click away) and its config as written |

Datasets reads `?config=` or `?collection=`, `?doc=` and `?page=` from the URL and keeps them there.
The playground lists a config's labelled questions to pick from, and reads `?q=`, `?relevant=` (passage ids) and `?config=` from the URL.

Reports keeps a person's choices in the URL: `?a=` and `?b=` (run ids), `?system_a=`, `?system_b=`, `?metric=`, `?failure_system=` and `?group_by=` (`confirmed` or `suggested`). Only run A is written before a choice is made; the rest follow the defaults.

## Checks

```bash
npm run lint        # ESLint, no warnings allowed
npm run typecheck   # tsc, strict
npm test            # Vitest + Testing Library
npm run build       # production build
```

`make web-check` runs the first three; CI runs all four.
