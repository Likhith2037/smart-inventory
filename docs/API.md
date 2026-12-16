# API contract and examples

Open `/api-docs/` for the full method/role/body table and `/api/schema/` for OpenAPI 3 request schemas. `docs/evidence/openapi.json` is the generated snapshot for this package. Always terminate routes with the displayed trailing slash. Binary report filenames have no trailing slash.

## Authentication and sessions

POST `/api/auth/login/` JSON `{"username":"your-account","password":"your-password"}`. Success 200 returns access and refresh strings. Send `Authorization: Bearer <access>` with exactly one space. Access expires after 15 minutes. The refresh value has no exposed exchange route in this release; log in again. POST `/api/auth/logout/` with the access token revokes that login session immediately. Other independent logins remain active. GET `/api/auth/me/` returns username, roles and admin boolean. Password reset request is public, generic and queues email. Reset confirmation takes uid, token and password, is single-use, and revokes all sessions.

PowerShell example (copy commands, not prompts):

```powershell
$inventoryCredential = Get-Credential -Message "Inventory username and password"
$inventoryBody = @{ username = $inventoryCredential.UserName; password = $inventoryCredential.GetNetworkCredential().Password } | ConvertTo-Json
$inventoryTokens = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/auth/login/" -ContentType "application/json" -Body $inventoryBody -ErrorAction Stop
$inventoryHeaders = @{ Authorization = "Bearer $($inventoryTokens.access)" }
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/stock/?search=note&ordering=quantity" -Headers $inventoryHeaders -ErrorAction Stop | ConvertTo-Json -Depth 5
```

## Catalog and stock

GET `/api/stock/` lists active assigned balances, 20 per page. Filters: search (name/SKU), location (code), low_stock=true and ordering (product__name, -product__name, quantity, -quantity). Pagination response: count, next, previous, results. Product catalog GET `/api/products/` is 10 per page, search name/SKU and ordering name/sku/id with optional minus prefix. Manager POST creates `{name,sku,location}` with zero stock. Manager PATCH `/api/products/{product_id}/` takes name and optional current version. Portal sends version and stale updates return 409; legacy omission retains last-write behavior.

Stock detail GET `/api/stock/{balance_id}/` returns product, sku, location, quantity, private image URL and last 20 movements. POST issues/ or receipts/ takes quantity, a positive JSON integer. Success 201 returns remaining quantity and movement ID. Add a UUID Idempotency-Key header to avoid duplicate movements on retries. Repeating an identical reference returns the original movement with current quantity; reusing it for another request conflicts. Manager PATCH threshold/ takes `{reorder_threshold: whole number >= 0}` at an assigned location.

Manager POST product archive/ requires zero quantities at every carrying location and preserves history. Manager DELETE product delete/ requires all balances zero with no movements or purchase orders. Shared product edits require every carrying location to be assigned to the manager. Admin bypasses location scope.

## Files, reports and purchasing

Multipart POST `/api/products/image/` takes sku and image (valid JPEG/PNG, at most 2 MB, each dimension at most 2048 pixels). Stored images are reencoded JPEGs with randomized names. Private GET `/api/products/{id}/image/` enforces current access. Multipart POST `/api/stock/receipt-imports/` takes reference and file. UTF-8 CSV header is `sku,location,quantity`, at most 128 KB and 200 rows. Entire batch rolls back on invalid/denied rows. Identical reference/file replay is safe.

Manager GET `/api/reports/stock.pdf` or `stock.xlsx` accepts search/location/low_stock filters. Returns private downloads of active assigned balances. Excel user strings cannot become spreadsheet formulas. PDF text is escaped.

Forecast GET `/api/forecasts/` calculates seven-day expected demand from a 30-day issue average, subtracts existing and incoming stock and includes reorder threshold. This is a historical estimate, not a trained model. Purchase order POST `{reference: UUID,balance_id,vendor: username,quantity}` is manager-only and requires an active assigned vendor. Vendor can accept/decline its own order; assigned manager can cancel or receive accepted order. POST actions/ takes `{action}`. Repeated receive changes stock once. List is scoped and paginated.

## Integrations, administration and failures

Manager GET currency/ under `/api/integrations/` retrieves USD/INR from Frankfurter, caches one hour, and marks stale values on outage. No cache plus outage returns 503. POST `/api/chat/` takes question; supported commands are show low stock, stock of YOUR-SKU, how many products and my locations. Responses are deterministic, read-only and restricted to current assignments. No external AI provider or account is required.

Admin GET/POST `/api/admin/users/` manages username/email/password/roles/location IDs/active. Saving replaces grants and revokes sessions. Storekeeper is the standard User inventory role. Admin audit GET is paginated. Liveness `/api/health/` and database readiness `/api/ready/` are public. OpenAPI is public documentation.

Errors use detail or field-name arrays. 400 invalid input; 401 missing/expired/revoked credentials; 403 role/location denied; 404 missing or scoped-away record; 409 stock/history/version/reference/state conflict; 429 rate limit, with Retry-After; 503 external data or database unavailable. Responses carry X-Request-ID. Throttle defaults are ten auth requests per minute per address and 120 API requests per minute per authenticated user, shared through PostgreSQL. CORS is disabled for external origins unless explicitly configured. Browser bearer authentication uses no cookies; Django admin uses CSRF middleware.
