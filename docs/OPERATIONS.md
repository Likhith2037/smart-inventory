# Deployment and operations

## Render

Review this source in a branch and push it after tests. Use the existing Django web service with the same PostgreSQL region. Build command:

```sh
pip install -r requirements.txt
```

Start command (Render Linux only, not Windows PowerShell):

```sh
python manage.py migrate --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:$PORT
```

Prefer running migrations in a pre-deploy job where supported. Do not include demo seed or password changes in every startup. Set DJANGO_SECRET_KEY, DJANGO_DEBUG=0, DJANGO_ALLOWED_HOSTS to the service hostname without https://, PUBLIC_BASE_URL to the full https:// URL, and INVENTORY_DB_HOST/PORT/NAME/USER/PASSWORD from the SAME current database credential. Never use the database display name as hostname. Use a supported Python version compatible with the pinned requirements. Test the exact environment before replacing the live service. Production HTTPS is provided by Render; verify forwarded HTTPS and cookies. Run Django's deployment check and review reported settings for your hosting setup.

The old database password and Django secret were exposed in earlier chat screenshots. Replace them in the hosting account, update all consumers, verify connections and retire old credentials. Do not copy any earlier displayed passwords into this package.

## Email, jobs and monitoring

Configure EMAIL_API_KEY and EMAIL_API_SENDER for a verified Resend sender, or EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend plus EMAIL_HOST/PORT/HOST_USER/HOST_PASSWORD/USE_TLS and DEFAULT_FROM_EMAIL. Supply real recipient emails on manager accounts. Console delivery prints development messages and does not send email.

Run a scheduled daily task with the same source/database environment:

```sh
python manage.py run_jobs --digest
```

Run `python manage.py run_jobs` frequently to deliver threshold alerts and retry queued messages, or run `python manage.py run_scheduler` as a continuously running worker. The scheduler uses DIGEST_TIME_ZONE (default Asia/Kolkata), queues the daily digest after 09:00, and processes the outbox. Daily deduplication prevents repeated digest enqueueing. Deploying a web service alone does not start a worker.

Configure SENTRY_DSN if using Sentry and verify a controlled staging error. Request logs include server-generated request IDs and HTTP outcomes. Inspect notification attempts/failed flags using a controlled admin shell; avoid printing mail bodies or secrets. Liveness `/api/health/` checks process response. Readiness `/api/ready/` checks database connection. Readiness failure should trigger investigation without exposing credentials to clients.

## Durable photos

Set INVENTORY_MEDIA_ROOT to a mounted persistent directory, such as `/var/data/inventory-media`, and attach the persistent disk to the web service. Private retrieval still enforces authentication. Back up media separately with database backups. Render free instance local storage is not durable. Multi-instance deployments require shared object storage; this release does not implement that adapter. Verify uploaded photo retrieval after redeployment before marking persistence complete.

## Backup, restore and rollback drill

Use matching PostgreSQL client tools. Store backups privately outside the source repository. On a staging machine with database environment configured:

```sh
pg_dump -Fc -h HOST -p 5432 -U USER -d DATABASE -f inventory.dump
pg_restore --no-owner --no-acl -h RESTORE_HOST -U RESTORE_USER -d EMPTY_RESTORE_DATABASE inventory.dump
```

Supply credentials securely through PGPASSFILE or a password prompt. Replace placeholders from your current database connection info. Back up the full media directory at the same logical point with writes paused. Restore into a separate empty staging database and a separate media directory. Apply the application version matching the dump, verify migrations, login, quantities, movement counts, order state and photo retrieval. Record actual recovery time and counts. Never restore over production to test the procedure.

Before migrations, record deployed commit and take verified backups. For code-only rollback, redeploy the prior known-good commit. For schema changes, assess backward compatibility first. Reversing migrations can lose data; test on a restored staging copy. Restore schema/data/media together only when necessary after deciding how to handle writes since backup. Record recovery time and unresolved writes. No successful restore/rollback drill has been performed in this environment.

## Fault diagnosis

- `gunicorn: command not found`: verify requirements and that Render deployed the commit containing Gunicorn.
- `KeyError: DJANGO_SECRET_KEY`: local .env is missing or Render environment has not been configured.
- Password authentication failed: database username and password must belong to the same current credential. Local and Render databases have different accounts.
- Login 401: reset the Django user password in the intended database; changing DEMO_* variables does not change an existing account.
- Forbidden 403: check role and LocationAssignment, then reauthenticate. Do not bypass permission checks.
- Missing template: verify extracted file paths and the deployed commit.
- Lost photo after deploy: verify durable mount and media path.
- 429 during load testing: observe configured throttle; use dedicated staging and explicitly chosen load-test limits.


## Backup helper

`python scripts/database_backup.py backup --file backups/inventory.dump --media` creates a custom-format PostgreSQL dump and an optional sibling media ZIP without printing credentials. Restore to a separately created empty database with `python scripts/database_backup.py restore --file backups/inventory.dump --database inventory_restore_test --confirm-restore`. The helper refuses the configured source database as a restore target and stops on pg_restore failure. Extract the media ZIP into a separate media directory and validate together. It does not overwrite production or extract media automatically.

The helper reads the same local .env values. PGPASSWORD is passed only in the child environment. An existing backup filename is rejected to preserve the prior backup. Keep backups on a private encrypted destination, pause writes for a consistent database/media point, and inspect an actual test restore before declaring recovery verified.

## Schema upgrade

Migrations 0001–0010 match the uploaded outer project. New 0011 and 0012 are additive. The nested application's alternative 0008/0009 history must never be substituted into that database. If a database was already migrated by the nested application, stop and reconcile on a restored staging copy instead of faking migrations.

CI uses a real PostgreSQL service and Gunicorn with two workers for its browser/load stage. A missing or failed p95 target produces a failing workflow with logs. This package does not contain claimed PostgreSQL throughput measurements or a claimed successful CI run.
