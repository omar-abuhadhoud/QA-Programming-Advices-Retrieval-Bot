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
  *)
    exec "$@"
    ;;
esac

