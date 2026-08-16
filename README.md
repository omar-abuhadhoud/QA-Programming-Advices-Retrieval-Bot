# YouTube Live QA Bot

FastAPI backend plus Telegram adapter for embedding retrieval and reranking over indexed YouTube live question intervals.

## Stack

- FastAPI backend
- PostgreSQL with `pgvector`
- SQLAlchemy + Alembic
- Pinned Qwen3-Embedding-0.6B served by Hugging Face TEI
- Telegram bot as a thin client over the backend API

## Setup

### Docker Setup

1. Create `.env` from the example:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Set `TELEGRAM_BOT_TOKEN` and `API_KEY` in `.env`, then start PostgreSQL,
   TEI, the API, and the Telegram bot:

   ```powershell
   docker compose up --build
   ```

   The API will run at `http://localhost:8000` and apply Alembic migrations on startup.
   The Telegram bot waits for the API health check before it starts polling.
   TEI downloads the pinned model revision into the persistent `tei_cache` volume on its
   first start. Its host port is bound to loopback only.

   TEI accepts up to 16 questions in one client request with a 512-token batch ceiling.
   TEI admits 16 logical inputs concurrently and its CPU backend executes up to 4 in each model
   batch. Tokenization, Rayon model compute, OpenMP, and MKL are each configured for all 16
   logical CPU threads visible to Docker. Docker does not impose a CPU
   or memory limit, so the container can see the CPUs and memory assigned to Docker Desktop,
   although the configured model compute pools remain single-threaded.

   If this upgrades a database containing saved questions, migrations `0005`, `0007`, and `0008`
   intentionally mark incompatible operational embedding contracts as not ready. API startup
   will refuse to proceed until the vectors are rebuilt. Run the migration/re-index sequence
   below before starting the full stack.

   Migration `0009` separates semantic compatibility from runtime configuration. CPU/GPU,
   precision, TEI version, batching, concurrency, and thread changes no longer alter the database
   fingerprint or require re-indexing. Only model-space changes require vector regeneration.

3. To run the admin UI container as well:

   ```powershell
   docker compose --profile admin up --build
   ```

   The admin UI will run at `http://localhost:4200` and proxy API calls to the FastAPI service.

### Local Python Setup

1. Start PostgreSQL and TEI:

   ```powershell
   docker compose up -d postgres tei
   ```

2. Install dependencies:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
   ```

3. Apply migrations:

   ```powershell
   .\.venv\Scripts\python.exe -m alembic upgrade head
   ```

4. Run the API:

   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.api:app --reload
   ```

5. Run the Telegram adapter in another terminal:

   ```powershell
   .\.venv\Scripts\python.exe -m app.telegram_bot
   ```

### Local Admin UI Setup

1. Install Node.js 20 or newer.

2. Install frontend dependencies:

   ```powershell
   cd frontend
   npm install
   ```

   Frontend packages, Angular tooling, and npm cache stay inside the `frontend` folder.

3. Run the Angular dev server:

   ```powershell
   npm start
   ```

   The admin UI will run at `http://localhost:4200`.

## Useful Environment Values

- `TEI_BASE_URL` selects the TEI endpoint only. Model identity, revision, dimension,
  normalization, pooling, dtype, and preprocessing are an immutable application contract.
- `YOUTUBE_API_KEY` is required for `POST /admin/ingestion/videos`.
- `API_KEY` is used for server-to-server backend calls such as the Telegram adapter and should be sent as `X-API-Key`.
- `TELEGRAM_BOT_TOKEN` is required for the Telegram adapter.
- `ASK_USER_RATE_LIMIT_PER_HOUR` limits `POST /questions/ask` per user identity, default `20`.
- `ASK_GLOBAL_RATE_LIMIT_PER_HOUR` limits total `POST /questions/ask` calls, default `1000`.

## Embedding migration and verification

For an existing database, stop the API and run these commands in order:

```powershell
docker compose stop api
docker compose up -d postgres tei
docker compose run --rm api alembic upgrade head
docker compose run --rm api reindex-embeddings
docker compose up -d api
```

The migration deletes historical user-question embeddings and their dependent retrieval and
feedback rows. It keeps saved-question text and regenerates every saved vector atomically in
the new 1024-dimensional Qwen3 space. There is no transformation of legacy vectors.

Run the live three-question semantic smoke test with:

```powershell
docker compose run --rm api evaluate-embeddings
```

See [the embedding contract](docs/embedding-contract.md) for the complete pinned values,
fingerprint guard, preprocessing procedure, and reproducibility caveats.

The Angular admin UI does not send backend secrets. Before exposing the admin UI outside local development, protect it with real authentication or hosting-level access control.

## API

- `GET /health`
- `POST /questions/ask`
- `POST /results/{result_id}/feedback`
- `GET /admin/ingestion/videos`
- `POST /admin/ingestion/videos`
- `PUT /admin/ingestion/videos`
