# Architecture and request lifecycle

```mermaid
flowchart TD
 B[Browser portal] --> M[Request ID, CORS, logging]
 M --> A[JWT session authentication]
 A --> P[Role and location checks]
 P --> V[Validation and API views]
 V --> S[Transactional stock and purchase services]
 S --> D[(PostgreSQL)]
 S --> F[Private product media]
 D --> Q[Notification outbox]
 Q --> W[Scheduled worker]
 W --> E[Email provider]
 V --> R[PDF and Excel generation]
 V --> C[Cached currency provider]
```

Django routes requests through middleware to DRF views. Authentication validates the signed JWT, its expiration, password revocation claim and persisted login session. Permissions enforce role and assigned locations. The serializer validates input before mutations. Stock services lock products and balances in an ordered transaction; stock quantity, movement, audit and alert outbox persist together. Permission errors return 403; invalid requests 400; insufficient stock or stale updates return 409; throttling returns 429. Responses use JSON except binary image/report downloads.

Admin has global scope. Managers manage catalog/reports/dashboard for assigned locations. Storekeepers read and move stock in assigned locations. Vendors operate their permitted purchasing workflow. Products shared across locations require permission for all affected locations on edits. Archiving preserves history; permanent deletion permits only unused empty products.

Stock requests can carry an Idempotency-Key UUID. Repeating the same reference reuses its movement; mismatched payloads conflict. Browser movement forms send keys. Legacy clients without keys can create repeated movements when retrying, so they should adopt keys. Product version checks apply when a version is supplied; new portal edits supply it. Legacy callers omitting version retain last-write behavior.

Data includes Product, Location, StockBalance, StockMovement, LocationAssignment, receipt imports, purchase orders, AuthSession, AuditEvent, Notification, RateBucket, ExternalSnapshot and StockOperation. Foreign keys and migrations preserve relationships. AuthSession state permits logout to revoke copied access tokens for that session. No token refresh route is exposed.

The worker claims queued emails with a lease and retries transient failures with bounded backoff. The HTTP email provider receives a stable idempotency key. SMTP can deliver twice after an ambiguous timeout; monitor and accept this limitation or use the idempotent provider. Audit retention and rate/session cleanup require an operational retention policy for long-lived deployments.
