# Programming Advices Q&A Retrieval Bot

Find the moment in a YouTube Q&A where your programming question is answered.

This project makes long Programming Advices Q&A recordings searchable. Send a question through Telegram or the API and receive relevant questions from indexed videos, each with a link that opens YouTube at the matching timestamp.

A learner asking how to start learning programming can find related discussions across imported videos without browsing every recording. Semantic matching allows the question to be phrased differently from the original video description.

## Features

- **Search by meaning:** Qwen3 embeddings find similar questions, then a separate reranker scores their relevance.
- **Go directly to the answer:** Results include the original question, video title, and timestamped YouTube link.
- **Ask through Telegram:** The bot returns a ranked list of links, requesting three results by default.
- **Import videos through an admin UI:** Paste a YouTube URL to index timestamped questions from its description.
- **Refresh indexed content:** The update API synchronizes changed descriptions, adding and removing intervals while preserving unchanged ones.
- **Process Arabic and English text:** Shared preprocessing includes Arabic letter normalization and diacritic removal.
- **Filter weak matches:** Results must pass the configured reranker relevance threshold.

The searchable content comes from timestamped questions in video descriptions. The application retrieves recorded answers; it does not transcribe audio, search full video transcripts, or generate written answers. A fresh installation needs videos imported before it can return matches.

## How it works

```mermaid
flowchart TD
    A[Admin UI or ingestion API] --> B[YouTube Data API]
    B --> C[Parse timestamped questions]
    C --> D[Qwen3 embeddings via TEI]
    D --> E[(PostgreSQL with pgvector)]
    F[Telegram or API question] --> G[Qwen3 query embedding via TEI]
    G --> H[Cosine similarity search]
    E --> H
    H --> I[Qwen3 reranker via DeepInfra]
    I --> J[Relevance threshold]
    J --> K[Ranked YouTube timestamp links]
```

During ingestion, the backend fetches a video's title and description, extracts question intervals, and stores their 1024-dimensional embeddings. During retrieval, it selects up to 30 candidates by cosine similarity, reranks them, and returns the requested number of accepted results. The default reranker threshold is `0.2`; when no result passes, the user receives a no-match message.

## Stack

| Component | Technology |
| --- | --- |
| Backend | Python 3.11+, FastAPI, Pydantic |
| Database | PostgreSQL 16, pgvector, SQLAlchemy, Alembic |
| Embeddings | `Qwen/Qwen3-Embedding-0.6B`, served locally by Hugging Face Text Embeddings Inference (TEI) |
| Reranking | `Qwen/Qwen3-Reranker-0.6B`, hosted on DeepInfra |
| Telegram adapter | `python-telegram-bot`, using long polling |
| Admin UI | Angular 20, served by Nginx in Docker |
| Service orchestration | Docker Compose |

## Quick start

### Prerequisites

- Docker with Compose and NVIDIA GPU access configured.
- A compatible NVIDIA GPU. The supplied Compose configuration uses CUDA, FP16, and an explicit TEI Ampere binary configured for an RTX 3080 Laptop GPU. Other hardware may require changes to the TEI service.
- A YouTube Data API key for importing videos.
- A DeepInfra API key for the default reranking pipeline.
- A Telegram bot token if you want to use the Telegram adapter.

Commands below use PowerShell and run from the repository root unless stated otherwise.

### 1. Configure the environment

Copy the example if you do not already have a `.env` file:

```powershell
Copy-Item .env.example .env
```

Set these values in `.env`:

| Variable | Purpose |
| --- | --- |
| `API_KEY` | Choose a secret for `/questions/ask`; the Telegram adapter sends the same value. |
| `YOUTUBE_API_KEY` | Fetch video metadata and descriptions for ingestion and updates. |
| `DEEPINFRA_API_KEY` | Authenticate requests to the default reranker. |
| `TELEGRAM_BOT_TOKEN` | Authenticate your Telegram bot; needed when running `telegram-bot`. |

### 2. Start the services

Start the API, database, embedding server, Telegram bot, and admin UI:

```powershell
docker compose --profile admin up --build -d
```

To use the API and admin UI without Telegram:

```powershell
docker compose --profile admin up --build -d admin-ui
```

Compose starts the UI's backend dependencies automatically. The API applies database migrations on startup and checks the embedding service before accepting traffic. TEI downloads the pinned model revision on its first start, so initial startup can take several minutes.

| Service | Local address |
| --- | --- |
| Admin UI | http://localhost:4200 |
| Interactive API documentation | http://localhost:8000/docs |
| API health | http://localhost:8000/health |
| TEI health | http://localhost:8080/health |

Database data and downloaded model files persist in the `postgres_data` and `tei_cache` Docker volumes.

### 3. Import a video

Open the admin UI, paste a YouTube URL, and submit it. Its description should contain timestamped questions, for example:

```text
00:00 مقدمة
02:15 كيف أبدأ تعلم البرمجة؟
10:30 When should I start learning databases?
23:45 How can I practice problem solving?
```

The parser supports `MM:SS` and `HH:MM:SS`. Each interval ends one second before the next timestamp; the final interval has no known end. Entries labeled exactly `مقدمة` or `خاتمة` after normalization are excluded from indexing.

Alternatively, import through the API, replacing `VIDEO_ID` with your video's ID:

```powershell
$videoBody = @{ video_url = "https://www.youtube.com/watch?v=VIDEO_ID" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/admin/ingestion/videos" -ContentType "application/json" -Body $videoBody
```

Importing an existing video returns `409`. Use `PUT` on the same endpoint with the same body to refresh its description and intervals. Updating a video that has not been imported returns `404`.

### 4. Ask a question

Open your Telegram bot, send `/start`, then send a programming question. Matching results link directly to their video timestamps.

To ask through the API, replace the key below with your configured `API_KEY`:

```powershell
$headers = @{ "X-API-Key" = "YOUR_API_KEY" }
$questionBody = @{
    user = @{ source = "api"; external_user_id = "demo-user" }
    question = "How should I start learning programming?"
    limit = 3
} | ConvertTo-Json -Depth 3

Invoke-RestMethod -Method Post -Uri "http://localhost:8000/questions/ask" -Headers $headers -ContentType "application/json" -Body $questionBody
```

The response contains `results` and an optional `message`. Each result includes its rank, original question, video title and ID, interval start/end, and timestamped URL. The requested `limit` can be from 1 to 10; fewer results may pass the relevance threshold.

## API reference

| Method | Endpoint | Purpose | Authentication |
| --- | --- | --- | --- |
| `GET` | `/health` | Service health and current time | None |
| `POST` | `/questions/ask` | Retrieve matching intervals | `X-API-Key` |
| `GET` | `/admin/ingestion/videos` | List imported videos | None currently |
| `POST` | `/admin/ingestion/videos` | Import a video | None currently |
| `PUT` | `/admin/ingestion/videos` | Refresh an imported video | None currently |

See `/docs` on the running API for request and response schemas.

**Deployment note:** Admin endpoints currently have no authentication, and Compose publishes the API and database ports. Before exposing the service publicly, restrict those ports and protect both the admin UI and admin API with authentication or network access controls. Setting `API_KEY` only protects `/questions/ask`.

## Local development

Start PostgreSQL and TEI:

```powershell
docker compose up -d postgres tei
```

Create a Python environment, install dependencies, apply migrations, and run the API:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn backend.api.main:app --reload
```

The database and TEI URLs in `.env.example` point to the locally published Docker ports. Compose overrides them for container-to-container connections.

Run the Telegram adapter in another terminal:

```powershell
.\.venv\Scripts\python.exe -m backend.telegram_bot
```

For the admin UI, use a Node.js version compatible with the Angular dependencies in [frontend/package.json](frontend/package.json), then run:

```powershell
cd frontend
npm install
npm start
```

The development UI runs at `http://localhost:4200` and proxies `/api` requests to the backend on port `8000`.

## Configuration

See [.env.example](.env.example) for the example configuration and [backend/core/config.py](backend/core/config.py) for application defaults.

| Variable | Default | Purpose |
| --- | --- | --- |
| `TEI_BASE_URL` | `http://localhost:8080` | Local embedding service endpoint. |
| `RERANKER_PROVIDER` | `deepinfra` | Provider used by the default retrieval pipeline. |
| `RERANKER_MODEL_NAME` | `Qwen/Qwen3-Reranker-0.6B` | Model used to score candidates. |
| `RERANKER_CANDIDATE_LIMIT` | `30` | Number of semantic candidates sent for reranking. |
| `RERANKER_SCORE_THRESHOLD` | `0.2` | Minimum accepted reranker score. |
| `RETRIEVAL_LIMIT` | `3` | Number of results requested by the Telegram adapter. |
| `BACKEND_BASE_URL` | `http://localhost:8000` | API address used by the Telegram adapter. |
| `LOG_LEVEL` | `INFO` | Global logging level; subsystem overrides are available. |

`OPENROUTER_API_KEY` and `LLM_CLASSIFIER_*` configure a classifier module included in the repository. The current `/questions/ask` path does not call that classifier, so OpenRouter is not required for the retrieval flow described here.

Embedding model identity, revision, normalization, and dimensions are pinned in source. See the [embedding contract](docs/embedding-contract.md) before changing the embedding stack.

## Tests and maintenance

Run the Python test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Live TEI integration tests are skipped by default. To include them with the pinned TEI service running:

```powershell
$env:RUN_TEI_SMOKE_TEST = "1"
.\.venv\Scripts\python.exe -m pytest
Remove-Item Env:RUN_TEI_SMOKE_TEST
```

Regenerate all saved question embeddings atomically:

```powershell
docker compose up -d postgres tei
docker compose run --rm api reindex-embeddings
```

Run the standalone live semantic smoke test:

```powershell
docker compose run --rm api evaluate-embeddings
```

Inspect startup or provider failures:

```powershell
docker compose ps
docker compose logs --tail 100 api tei telegram-bot
```

If ingestion imports zero questions, check that the description contains timestamped text. If retrieval returns no matches, confirm videos were imported and review the reranker logs. API startup failures can indicate an unavailable or incompatible TEI service, or saved intervals with missing embeddings.

## Repository layout

```text
backend/
  api/                      FastAPI layer: app setup, routers, dependencies, request/response schemas
  business/                 Business logic: questions, retrieval, reranking, embeddings, ingestion
  data_access/              Data access: models, session, repositories (all SQL), Alembic migrations
  core/                     Configuration, logging, password hashing, embedding contract
  integrations/             Adapters for external services (transcription), chosen in settings
  telegram_bot.py           Telegram polling and result formatting
  cli/                      Embedding reindex and evaluation commands
angular-interface/          Angular chat interface for users (demo data, not connected yet)
frontend/                   Angular administration interface
tests/                      Python unit and integration tests
docs/embedding-contract.md  Model compatibility and runtime details
scripts/                    Docker entrypoint
docker-compose.yml          Local service stack
```
