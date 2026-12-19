#!/usr/bin/env sh
set -e

case "$1" in
  api)
    alembic upgrade head
    exec uvicorn backend.api.main:app --host 0.0.0.0 --port 8000
    ;;
  bot)
    exec python -m backend.telegram_bot
    ;;
  reindex-embeddings)
    alembic upgrade head
    exec python -m backend.cli.reindex_embeddings
    ;;
  evaluate-embeddings)
    exec python -m backend.cli.evaluate_embeddings
    ;;
  *)
    exec "$@"
    ;;
esac
