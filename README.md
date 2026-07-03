# YouTube Live QA Bot

FastAPI backend plus Telegram adapter for level-one hybrid retrieval over indexed YouTube live question intervals.

## Stack

- FastAPI backend
- PostgreSQL with `pgvector` and `pg_trgm`
- SQLAlchemy + Alembic
- Qwen3-Embedding-0.6B by default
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

## Useful Environment Values

- `EMBEDDING_PROVIDER=qwen` uses `Qwen/Qwen3-Embedding-0.6B`.
- `EMBEDDING_PROVIDER=fake` avoids model downloads for quick tests and development.
- `YOUTUBE_API_KEY` is required for `POST /ingestion/videos`.
- `TELEGRAM_BOT_TOKEN` is required for the Telegram adapter.

## API

- `GET /health`
- `POST /questions/ask`
- `POST /results/{result_id}/feedback`
- `POST /ingestion/videos`
