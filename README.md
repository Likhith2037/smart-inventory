# Smart Inventory release candidate

This package consolidates the outer purchasing application from your uploaded ZIP and extends it with account sessions, administration, catalog CRUD, stock operations, reporting, notifications and operational checks. It is a release candidate. External setup and acceptance checks listed in docs/STATUS.md remain pending. The nested incompatible project and old update folders are excluded. Start with START_HERE.md for exact Windows steps.

## Windows setup

Extract to a NEW folder to review before replacing your existing project. Keep your existing database and media backup. In VS Code open the extracted folder containing manage.py. Copy commands only, without the PowerShell prompt or output.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
code .env
```

Set DJANGO_SECRET_KEY to a fresh random secret and fill in your existing PostgreSQL credentials in .env. Generate the secret locally with:

```powershell
.\.venv\Scripts\python.exe -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Paste the result into .env. Keep it private. PostgreSQL must already have the database and login configured. The app does not create PostgreSQL roles. The .env file is loaded automatically at startup, which fixes the repeated missing environment variable error in new terminals. Render environment variables take precedence.

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Open http://127.0.0.1:8000/ and sign in with the superuser. Admin users can create Manager, Storekeeper and Vendor accounts and assign locations. For sample locations/products, temporarily set DEMO_NORTH_PASSWORD and DEMO_SOUTH_PASSWORD in .env to distinct private passwords, run `manage.py seed_demo`, then `manage.py setup_purchasing_demo` for manager/vendor prompts. Remove the demo secrets afterward. Existing demo users keep their current passwords. Reset a forgotten password explicitly using `manage.py changepassword north_storekeeper` against the intended database.

## Pages

- `/` login, catalog, reports and account administration
- `/stock/1/` stock detail, issue and receive (replace 1 with a valid balance ID)
- `/dashboard/` low stock, photo upload and bulk receipts
- `/orders/` forecasts, vendor purchase orders and receiving
- `/api-docs/` endpoint reference; `/api/schema/` generated OpenAPI index
- `/api/health/` process health; `/api/ready/` database readiness

`/api/auth/login/` is a POST endpoint with JSON username/password. Opening its URL performs GET and does not log in. Use the home page for browser login. Browser bearer tokens stay in page memory; reload requires login. Logout revokes that login session server-side. Access tokens expire after 15 minutes. There is no refresh endpoint in this release.

## Tests

```powershell
.\.venv\Scripts\python.exe manage.py test --settings=config.settings_test
```

The isolated suite currently has 48 passing tests and one PostgreSQL-only skip. It uses SQLite and dummy credentials; production secrets are unnecessary. PostgreSQL locking must be tested separately against a disposable PostgreSQL database. See docs/VERIFICATION.md. Gunicorn runs on Render/Linux; Windows development uses runserver.

See docs/OPERATIONS.md for deployment, jobs, durable media, backup and rollback, docs/ARCHITECTURE.md for the request lifecycle and docs/STATUS.md for honest remaining work. No real credentials, database dumps or dependency folders are included.

## Containers and CI

With Docker installed and .env configured, `docker compose up --build` starts PostgreSQL, one-shot migrations, the web process and the scheduler. Database and photos use named volumes. `docker compose exec web python manage.py createsuperuser` creates the administrator. Never use `docker compose down -v` unless intentionally deleting the database and media. The compose stack serves the application locally on port 8000; deploy behind trusted HTTPS for public use. Static Django admin assets require a static-serving proxy; the home portal provides account administration without that dependency.

The GitHub workflow triggers on pull requests and pushes to master/main, uses a disposable PostgreSQL service, installs Chromium, runs the full suite and browser/load checks, and uploads evidence. CI credentials are throwaway test values and have no connection to production. It is supplied for execution in your repository, not reported as already run.
