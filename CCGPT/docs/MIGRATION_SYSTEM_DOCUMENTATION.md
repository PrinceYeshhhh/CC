# Database migration (Alembic)

Database migrations use **Alembic** only. The migration layer is kept simple and predictable.

## Run migrations

```bash
# Upgrade to latest
alembic upgrade head

# Downgrade one revision
alembic downgrade -1

# Current revision
alembic current
```

## Health check (optional)

A single health check script validates that the database is reachable and the Alembic version table is consistent:

```bash
python migration_health_check.py
```

It checks:

- Database connection
- `alembic_version` table exists and current revision is in known migrations
- Alembic package is available
- Database permissions (optional)

No other migration scripts are used. Do not add "war-mode" or chain-validation scripts.
