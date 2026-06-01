#!/bin/bash
set -e

echo "🚀 Starting Santa's Draw..."

echo "🔍 Validating configuration via Settings..."
if ! CONFIG_OUTPUT=$(python -m app.config.check); then
  echo "❌ Configuration validation failed — see errors above"
  exit 1
fi
eval "$CONFIG_OUTPUT"
echo "✅ Configuration validated!"

wait_for_postgres() {
  echo "⏳ Waiting for PostgreSQL at $POSTGRES_HOST:$POSTGRES_PORT..."
  until PGPASSWORD="$POSTGRES_PASSWORD" psql -h "$POSTGRES_HOST" -p "$POSTGRES_PORT" -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c '\q' 2>/dev/null; do
    sleep 1
  done
  echo "✅ PostgreSQL is ready!"
}

wait_for_redis() {
  echo "⏳ Waiting for Redis at $REDIS_HOST:$REDIS_PORT..."
  until redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping >/dev/null 2>&1; do
    sleep 1
  done
  echo "✅ Redis is ready!"
}

wait_for_rabbitmq() {
  echo "⏳ Waiting for RabbitMQ at $RABBITMQ_HOST:$RABBITMQ_PORT..."
  until nc -z "$RABBITMQ_HOST" "$RABBITMQ_PORT" 2>/dev/null; do
    sleep 1
  done
  echo "✅ RabbitMQ is ready!"
}

run_migrations() {
  if [ "$SKIP_MIGRATIONS" != "true" ]; then
    echo "🔧 Running database migrations..."
    alembic upgrade head
    echo "✅ Migrations completed!"
  else
    echo "⏭️ Skipping migrations (SKIP_MIGRATIONS=true)"
  fi
}

wait_for_postgres
wait_for_redis
wait_for_rabbitmq

if [ "$1" = "uvicorn" ]; then
  run_migrations
  echo "🎄 Starting API server..."
elif [[ "$*" == *"celery"*"worker"* ]]; then
  echo "🎄 Starting Celery Worker..."
elif [[ "$*" == *"celery"*"beat"* ]]; then
  echo "🎄 Starting Celery Beat..."
elif [[ "$*" == *"celery"*"flower"* ]]; then
  echo "🎄 Starting Celery Flower..."
fi

exec "$@"
