# Assignment checklist and evidence

Reviewed source: the outer Django project in the supplied smart-inventory(1).zip. The ZIP also contained a separate nested Django application and an old update folder. Those incompatible copies, their databases, environments and Git history are excluded. Migrations 0001–0010 of the outer project are preserved; 0011 adds accounts/outbox/audit/idempotency tables and product version, and 0012 adds indexes.

| Area | Implemented in this package | Verification / remaining work |
|---|---|---|
| REST APIs and validation | Scoped product/stock/purchasing APIs, field validation, error status codes, image/CSV upload, rate limiting, pagination, OpenAPI/manual reference | Isolated API tests passed |
| Authentication | JWT expiry, persisted sessions, logout revocation, password reset and session invalidation | Tests passed; configure email for delivered reset links |
| Permissions | Admin global control, Manager assigned management, Storekeeper standard User access, Vendor order response | Denied role/location tests passed |
| Security | Password hashing, secrets from environment, CSRF on cookie admin, escaped UI/PDF, ORM, spreadsheet formula prevention, allowlisted CORS, audit logs | Tests passed; hosting HTTPS/security review pending |
| Database | Relationships, constraints, transactions, migrations, stock locking, movement history, indexes | SQLite tests passed; PostgreSQL concurrency run pending |
| Files | Validated/reencoded photos, private retrieval, atomic CSV receipts and delivery reference replay | Tests passed; Docker named media volume supplied, Render disk still needs attachment |
| Frontend | Login, home dashboard, browser catalog CRUD, search/location/sort, issue/receive, purchasing, upload and form errors, responsive CSS | HTTP pages passed; Playwright/mobile visual acceptance pending |
| Events and jobs | Transactional low-stock outbox, deduplicated daily digest, worker leases, bounded retry/backoff, CSV bulk receipts | Queue/retry/locmem tests passed; real email/scheduler setup pending |
| Reporting | Scoped PDF and Excel exports, filter support, safe text/formula handling | Exports verified; sample reports included |
| Integration | Live Frankfurter currency adapter, one-hour cache, stale fallback | Mocked fresh/cache/outage tests passed; live host network check pending |
| Chatbot | Read-only fixed-command assistant for low stock, SKU, product count and assigned locations | Permission/injection tests passed; no generative model calls |
| Purchasing | 30-day historical demand estimate, seven-day demand, suggested reorder quantities and vendor order lifecycle | Existing purchasing tests retained and passed |
| Testing | Unit/API suite, real-browser runner, concurrent issue test, 10k-row load seeder and load runner | 49 tests discovered: 48 passed, 1 PostgreSQL test skipped; no browser/PG performance success claimed |
| DevOps | Environment examples, single clean source tree, Docker compose, GitHub pull request/push CI, Windows startup | CI/config supplied; workflow/deployment/review must run in user's hosting accounts |
| Monitoring | Structured request IDs, transaction audit, health/readiness, optional Sentry | Local health/audit tests passed; live Sentry setup pending |
| Recovery | PostgreSQL backup/restore helper, media backup, separate restore target, rollback/diagnosis runbook | Actual restore/rollback drill pending |
| Mentor change | Editable per-location reorder threshold added as an enhancement | Mentor has not supplied/confirmed a distinct requested change |
| Handover | Setup guide, architecture, API docs, operations, test evidence, demo script, AI usage notes, retrospective draft | Actual demo recording and mentor sign-off pending |

Core code and repeatable tools are delivered. Environment-dependent acceptance and human deliverables remain explicit tasks; they cannot be completed by changing source alone.
