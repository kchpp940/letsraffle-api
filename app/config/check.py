import shlex
import sys
from urllib.parse import urlparse


def _shell_escape(value):
    return shlex.quote(str(value))


def check():
    try:
        from app.config import settings
    except Exception as e:
        print(f"Configuration validation failed: {e}", file=sys.stderr)
        sys.exit(1)

    errors = []

    pg_host = settings.postgres_host
    pg_port = settings.postgres_port
    pg_user = settings.postgres_user
    pg_password = settings.postgres_password
    pg_db = settings.postgres_db

    if not all([pg_host, pg_port, pg_user, pg_password, pg_db]):
        errors.append(
            "Missing PostgreSQL configuration: "
            "POSTGRES_HOST, POSTGRES_PORT, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB are all required"
        )

    broker_url = settings.celery_broker_url
    backend_url = settings.celery_result_backend

    if not broker_url:
        errors.append("Missing CELERY_BROKER_URL configuration")
    if not backend_url:
        errors.append("Missing CELERY_RESULT_BACKEND configuration")

    if errors:
        for err in errors:
            print(err, file=sys.stderr)
        sys.exit(1)

    try:
        parsed_broker = urlparse(broker_url)
        rabbit_host = parsed_broker.hostname or "rabbitmq"
        rabbit_port = parsed_broker.port or 5672
    except Exception as e:
        print(f"Failed to parse CELERY_BROKER_URL: {e}", file=sys.stderr)
        sys.exit(1)

    try:
        parsed_backend = urlparse(backend_url)
        redis_host = parsed_backend.hostname or "redis"
        redis_port = parsed_backend.port or 6379
    except Exception as e:
        print(f"Failed to parse CELERY_RESULT_BACKEND: {e}", file=sys.stderr)
        sys.exit(1)

    lines = [
        f"POSTGRES_HOST={_shell_escape(pg_host)}",
        f"POSTGRES_PORT={pg_port}",
        f"POSTGRES_USER={_shell_escape(pg_user)}",
        f"POSTGRES_DB={_shell_escape(pg_db)}",
        f"RABBITMQ_HOST={_shell_escape(rabbit_host)}",
        f"RABBITMQ_PORT={rabbit_port}",
        f"REDIS_HOST={_shell_escape(redis_host)}",
        f"REDIS_PORT={redis_port}",
    ]
    print("\n".join(lines))


if __name__ == "__main__":
    check()
