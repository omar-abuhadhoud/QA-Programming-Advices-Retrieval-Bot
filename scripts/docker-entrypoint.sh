#!/usr/bin/env sh
set -e

case "$1" in
  api)
    alembic upgrade head
    exec uvicorn app.api:app --host 0.0.0.0 --port 8000
    ;;
  bot)
    exec python -m app.telegram_bot
    ;;
  reindex-embeddings)
    alembic upgrade head
    exec python -m app.cli.reindex_embeddings
    ;;
  evaluate-embeddings)
    exec python -m app.cli.evaluate_embeddings
    ;;
  *)
    exec "$@"
    ;;
esac
