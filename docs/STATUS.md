# Release status

See REQUIREMENTS.md for the complete checklist. The source consolidates the uploaded outer purchasing application into one compatible project, adds the missing account/catalog/report/job/integration features, and fixes the home page. The basic chatbot uses deterministic read-only commands with authorization on every request. It is not a live LLM integration.

Actual local evidence: 49 tests discovered, 48 passed, one PostgreSQL-only concurrency case skipped. Migration drift check reported no changes. Python and embedded JavaScript syntax checks passed. Real HTTP startup, home/dashboard/orders/stock routes, login, exports, stock assistant and logout token replay succeeded against an isolated SQLite database. Sample PDF/Excel and OpenAPI output are included under evidence/.

Remaining acceptance:

1. Run the included GitHub CI or staging scripts with PostgreSQL and Playwright. Record concurrency, mobile/browser and 10k-row performance results. The packaging environment has no PostgreSQL server or Chromium executable.
2. Configure the real email sender and run scheduler/worker; verify notification and reset delivery, outage and retry behavior.
3. Attach a persistent Render media disk or use the supplied Docker named volume on persistent hosting. Verify photos survive a redeploy. Multi-instance object storage is not implemented.
4. Run and time a separate staging database/media restore and a code/schema rollback drill. Configure Sentry and verify a controlled staging error. Check live currency and HTTPS.
5. Obtain the specific mentor change and confirm acceptance; record the actual demo video and final retrospective; complete PR review and deploy this revision.

The original ZIP contains private .env/database files and an entire environment. None are redistributed. Use your own local .env and back up the current database before migration. Credentials shown in earlier chat screenshots should be rotated in the provider account.
