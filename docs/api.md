# BloodBridge – REST API Contract (`/v1`)

Interactive OpenAPI documentation is served automatically at `/docs` when running the FastAPI backend locally.

All errors follow the standardised envelope:
```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable description",
    "correlation_id": "corr_...",
    "details": {}
  }
}
```

## Endpoints

### Authentication & Users
- `POST /v1/auth/register` — Register a requester, donor, or institution account (blocks self-registered admins)
- `POST /v1/auth/login` — Authenticate and receive JWT bearer token
- `GET /v1/auth/demo-accounts` — List synthetic local evaluation accounts
- `GET /v1/users/me` / `PATCH /v1/users/me` — Read/update current profile
- `GET /v1/users/me/consents` / `PATCH /v1/users/me/consents` — Manage explicit DPDP-aligned consents
- `POST /v1/users/me/deactivation-request` — Record account deactivation and immediately pause donor outreach

### Donors
- `POST /v1/donors/profile` / `GET /v1/donors/profile` — Upsert/read donor profile
- `PATCH /v1/donors/availability` — Toggle emergency availability
- `PATCH /v1/donors/preferences` — Update radius, channels, or approximate location
- `GET /v1/donors/notifications` — List targeted verified alerts
- `POST /v1/donors/responses` — Accept or decline (acquires/releases atomic donor coordination lock)
- `GET /v1/donors/history` — View past responses

### Emergency Requests
- `POST /v1/requests` — Create request (supports `Idempotency-Key` header + automatic duplicate flagging)
- `GET /v1/requests` / `GET /v1/requests/{id}` / `PATCH /v1/requests/{id}`
- `POST /v1/requests/{id}/verify` — Clinical verifier workflow (`start_review`, `approve`, `reject`, `mark_coordination`, `partially_fulfill`, `fulfill`)
- `POST /v1/requests/{id}/cancel` — Cancel and withdraw outstanding notifications
- `GET /v1/requests/{id}/matches` — Anonymised match list (`donorAlias` only for requesters) + compatibility policy metadata

### Matching Engine (Verifier / Institution / Admin)
- `POST /v1/matching/{requestId}/run` — Trigger two-stage matching workflow
- `GET /v1/matching/{requestId}/status` — Breakdown by match status
- `POST /v1/matching/{requestId}/expand` — Expand radius and notify next batch
- `POST /v1/matching/{requestId}/close` — Stop outreach & withdraw pending alerts

### Institutions & Inventory
- `POST /v1/institutions/register` — Submit new institution + licence reference (starts `PENDING`)
- `GET /v1/institutions/nearby` — Search verified blood banks sorted by Haversine distance
- `GET /v1/institutions/{id}` — Details + freshness-aware component inventory
- `POST /v1/institutions/inventory` / `PATCH /v1/institutions/inventory/{id}`
- `POST /v1/institutions/requests/{requestId}/respond`

### Geospatial, Notifications & Admin
- `GET /v1/geospatial/overview` — Verified blood banks + ~5 km geohash donor clusters
- `GET /v1/notifications/event-log` — Inspect local EventBridge/SQS/SES events
- `GET /v1/admin/institutions/pending`, `GET /v1/admin/institutions`
- `POST /v1/admin/institutions/{id}/approve`, `POST /v1/admin/institutions/{id}/suspend`
- `GET /v1/admin/requests/flagged`
- `GET /v1/admin/analytics`
- `GET /v1/admin/audit-events`
