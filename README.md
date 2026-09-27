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

   TEI runs Qwen3 on the NVIDIA GPU in FP16 using the pinned CUDA image. Ingestion sends up to
   128 questions per client request; TEI dynamically packs up to 128 requests and 16,384 tokens
   into a GPU inference batch. It admits 512 logical inputs and uses 16 tokenizer workers to keep
   the GPU fed. A lone interactive query runs immediately, while concurrent queries are dynamically
   batched by TEI.

   The initial migration creates the complete Qwen3-compatible schema. Runtime identity is pinned
   in application source and verified directly against TEI. API startup refuses to proceed while
   any saved question is missing its embedding.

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
  normalization, pooling, instruction, and preprocessing define stored-vector compatibility;
  hardware, precision, input limits, batching, and concurrency are runtime settings.
- `YOUTUBE_API_KEY` is required for `POST /admin/ingestion/videos`.
- `API_KEY` is used for server-to-server backend calls such as the Telegram adapter and should be sent as `X-API-Key`.
- `TELEGRAM_BOT_TOKEN` is required for the Telegram adapter.

## Embedding maintenance and verification

To regenerate saved question embeddings, run:

```powershell
docker compose up -d postgres tei
docker compose run --rm api reindex-embeddings
```

Re-indexing regenerates every saved video-question vector atomically in the 1024-dimensional
Qwen3 space. Incoming question vectors are used for retrieval and are not stored.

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
- `GET /admin/ingestion/videos`
- `POST /admin/ingestion/videos`
- `PUT /admin/ingestion/videos`
