# YouTube Live QA Bot

FastAPI backend plus Telegram adapter for level-one hybrid retrieval over indexed YouTube live question intervals.

## Stack

- FastAPI backend
- PostgreSQL with `pgvector` and `pg_trgm`
- SQLAlchemy + Alembic
- OpenRouter embeddings by default
- Telegram bot as a thin client over the backend API

## Setup

### Docker Setup

1. Create `.env` from the example:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Start PostgreSQL and the API:

   ```powershell
   docker compose up --build
   ```

   The API will run at `http://localhost:8000` and apply Alembic migrations on startup.

3. To also run the Telegram adapter:

   ```powershell
   docker compose --profile bot up --build
   ```

4. To run the admin UI container:

   ```powershell
   docker compose --profile admin up --build
   ```

   The admin UI will run at `http://localhost:4200` and proxy API calls to the FastAPI service.

### Local Python Setup

1. Start PostgreSQL:

   ```powershell
   docker compose up -d postgres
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

- `EMBEDDING_PROVIDER=openrouter` uses the configured OpenRouter embedding model.
- `EMBEDDING_PROVIDER=fake` uses deterministic local vectors for quick tests and development.
- `YOUTUBE_API_KEY` is required for `POST /admin/ingestion/videos`.
- `API_KEY` is used for server-to-server backend calls such as the Telegram adapter and should be sent as `X-API-Key`.
- `TELEGRAM_BOT_TOKEN` is required for the Telegram adapter.
- `ASK_USER_RATE_LIMIT_PER_HOUR` limits `POST /questions/ask` per user identity, default `20`.
- `ASK_GLOBAL_RATE_LIMIT_PER_HOUR` limits total `POST /questions/ask` calls, default `1000`.

The Angular admin UI does not send backend secrets. Before exposing the admin UI outside local development, protect it with real authentication or hosting-level access control.

## API

- `GET /health`
- `POST /questions/ask`
- `POST /results/{result_id}/feedback`
- `GET /admin/ingestion/videos`
- `POST /admin/ingestion/videos`
- `PUT /admin/ingestion/videos`
