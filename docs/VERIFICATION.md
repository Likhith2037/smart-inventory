# Verification and reproducible checks

## Actual checks performed

49 tests discovered: 48 passed and one PostgreSQL-only concurrency test skipped. The raw output is test-results.txt. `makemigrations --check --dry-run --settings=config.settings_test` reported no changes. Python AST and inline JavaScript syntax checks passed. Compose/CI YAML parses. The clean HTTP smoke started Django with an isolated file-backed SQLite database and verified the home/dashboard/orders/stock/docs pages, login, PDF/Excel exports, assistant and logout token replay (401). Evidence is under evidence/http-smoke.txt. The browser launch attempt failed because Chromium is not installed; browser-attempt.txt records that limitation. No browser or PostgreSQL success is claimed.

## Isolated tests

`python manage.py test --settings=config.settings_test` uses in-memory SQLite and dummy credentials. Production secrets and PostgreSQL are unnecessary. It covers the existing purchasing, photo, CSV and stock behavior plus account/reset/logout/session/permission/report/cache/outbox/idempotency/threshold cases.

## PostgreSQL acceptance

Use a dedicated PostgreSQL test environment and a user allowed to create test databases. Set normal DB environment variables, then `python manage.py test --settings=config.settings_ci --noinput`. Django creates a test database. The concurrency case starts independent request clients/threads issuing six each from seven available: expect one 201, one 409, one movement, and final quantity one. SQLite cannot establish row-lock behavior.

## Browser acceptance

Install requirements-dev.txt and `python -m playwright install chromium`. Start a disposable instance on port 8001 and seed demo users. Set E2E_BASE_URL, E2E_BALANCE_ID, E2E_USERNAME, E2E_PASSWORD, E2E_DENIED_USERNAME and E2E_DENIED_PASSWORD. Optionally provide E2E_MANAGER_USERNAME/PASSWORD for browser catalog CRUD. Run `python scripts/browser_e2e.py`. It issues one unit, reloads to verify persistence, checks a denied location, verifies logout revocation and performs manager create/rename/delete at a 390px viewport. It changes stock and must use disposable data. Manually inspect layout and error states too.

## Performance acceptance

Use `python manage.py seed_load` only on a disposable PostgreSQL environment to create 10,000 synthetic LOAD balances. Give the load account Admin or an assignment/role covering LOAD. Set LOAD_USERNAME/PASSWORD, then run `python scripts/load_test.py --base http://127.0.0.1:8001 --balance LOAD_BALANCE_ID --output load-results.json`. Choose an actual LOAD balance, not production stock. It warms up and measures list/detail/receipt operations with 20 concurrent users, saves mean/median/p95/throughput/error counts and exits nonzero if errors occur or p95 is at least 500ms. Use dedicated CI settings to disable the normal throttle during the synthetic test, or record deliberately chosen staging limits. Run Gunicorn rather than development runserver for deployment comparisons.

The supplied .github/workflows/ci.yml runs PostgreSQL tests, browser checks and synthetic performance checks and uploads the logs. It has not been executed from this workspace. Record the workflow run URL, commit, runtime/DB versions, host resources, data size and results. Do not claim the p95 target is met until measured.

## Operational acceptance

Send a real reset and threshold email, simulate provider outage, inspect retries and deduplication; redeploy and retrieve a photo; restore the database and media into a separate target and record counts/recovery time; test rollback compatibility; verify HTTPS and Sentry. Complete the demo and mentor change. The included sample report files use synthetic data only.
