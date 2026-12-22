# BloodBridge — Intelligent Emergency Blood Donor Coordination Network

An AWS-powered, event-driven coordination platform connecting verified emergency blood requests with licensed blood banks and consent-based voluntary donor networks through component-specific preliminary screening, geospatial geohash matching, and auditable serverless workflows.

> **Clinical Safety Boundary:** BloodBridge helps **discover and coordinate** potential donors and verified blood-bank availability. It does **not** independently determine medical eligibility, certify blood compatibility, or facilitate unregulated blood collection. Final screening, cross-matching, and transfusion decisions remain strictly with licensed blood banks and authorised medical professionals.

## Core Capabilities

- **5 Distinct User Roles:** Patient Attendant (Requester), Voluntary Donor, Blood Bank / Hospital, Medical Verifier (clinical approval authority), and Platform Administrator.
- **Two-Stage Matching Engine:**
  - *Stage 1 (Hard Filters):* Explicit opt-in consent, availability toggle, active status, component-specific preliminary rules (`RBC`, `PLATELETS`, inverted-ABO `PLASMA`, strict `WHOLE_BLOOD`), geohash cell radius matching, and active reservation checks.
  - *Stage 2 (Deterministic Operational Ranking):* Weighted score across preference/exact-group bonus, availability confidence, distance decay, and freshness timestamp.
  - *Stage 3 (Controlled Batching):* Bounded notification batches via EventBridge/SQS/SES with automatic withdrawal when fulfilled/cancelled/expired.
  - *Stage 4 (Race-Condition Guard):* Conditional DynamoDB reservation locks prevent simultaneous donor double-booking.
- **Privacy-Preserving Geospatial Map:** Clearly separates verified licensed blood banks from aggregated (~5 km) geohash donor clusters. Exact donor coordinates and PII are never exposed to requesters.
- **Single-Table DynamoDB Architecture:** PK/SK + GSI1–GSI5 + TTL + Streams + KMS encryption + immutable audit events.
- **Cost-Conscious AWS SAM IaC:** Pure serverless stack targeting ~\$5–25/month at MVP traffic with AWS Budgets alerts and 14-day CloudWatch log retention.

## Repository Structure

```text
BloodBridge/
├── frontend/               # React + TypeScript + Tailwind + TanStack Query + Recharts
├── backend/                # FastAPI + Mangum + Pydantic + Pytest + Moto
│   ├── app/
│   │   ├── auth/           # Registration, login, JWT & demo role accounts
│   │   ├── users/          # Profile, explicit consents, deactivation requests
│   │   ├── donors/         # Profile, availability, preferences, notifications, responses
│   │   ├── requests/       # Lifecycle FSM, duplicate detection, verification, PII-safe matches
│   │   ├── institutions/   # Onboarding, freshness-aware inventory, responses
│   │   ├── matching/       # Two-stage engine & search expansion
│   │   ├── notifications/  # Idempotent SQS/SES service & automatic withdrawal
│   │   ├── geospatial/     # Verified banks + coarsened geohash clusters
│   │   ├── analytics/      # Admin KPIs, licence governance & audit logs
│   │   └── common/         # DynamoDB single-table store, EventBridge, geohash, rules, seed
│   └── tests/              # Unit, concurrency, API RBAC, and Moto DynamoDB integration tests
├── infrastructure/         # AWS SAM template.yaml, parameters, PowerShell deploy script
├── docs/                   # architecture.md, api.md, database.md, deployment.md
└── .github/workflows/      # OIDC CI/CD pipelines (staging & production)
```

## Quick Start

See [docs/deployment.md](docs/deployment.md) for full local and AWS deployment steps.

- **Architecture:** [docs/architecture.md](docs/architecture.md)
- **Database Schema:** [docs/database.md](docs/database.md)
- **REST API Reference:** [docs/api.md](docs/api.md)

## Local Demo Credentials (Synthetic Data Only)

Password for all seeded accounts: `Password@123`

| Role | Email |
| --- | --- |
| Patient Attendant (Requester) | `requester@bloodbridge.org` |
| Voluntary Donor (O-) | `donor@bloodbridge.org` |
| Blood Bank Operations | `bank@bloodbridge.org` |
| Medical Verifier | `verifier@bloodbridge.org` |
| Platform Administrator | `admin@bloodbridge.org` |
