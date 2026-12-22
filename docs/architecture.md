# BloodBridge – System Architecture

BloodBridge is an AWS-native, serverless, event-driven emergency blood donor coordination network connecting **patient attendants**, **licensed blood banks/hospitals**, **medical verifiers**, **voluntary donors**, and **platform administrators**.

## Clinical Safety Boundary

> BloodBridge facilitates **discovery and coordination only**. It does **not** independently determine medical eligibility, certify transfusion compatibility, or facilitate unregulated blood collection. Final screening, serology, cross-matching, and transfusion decisions remain strictly with licensed blood banks and authorised medical professionals.

## Event-Driven AWS Serverless Flow

```mermaid
flowchart LR
    Web["React + TypeScript + Tailwind\n(S3 + CloudFront OAC)"] --> APIGW["API Gateway REST\n(Throttling + CORS)"]
    APIGW --> Auth["Amazon Cognito\n(5 RBAC Groups)"]
    APIGW --> API["Lambda: ApiFunction\n(FastAPI + Mangum)"]
    API --> DDB["DynamoDB Single Table\n(PK/SK + GSI1–GSI5 + TTL + KMS)"]
    API --> S3Docs["Private S3 Bucket\n(Licence Docs + KMS)"]
    API --> EB["Amazon EventBridge\n(BloodRequestVerified)"]
    EB --> MatchFn["Lambda: MatchingWorker\n(Two-stage + Ranking)"]
    MatchFn --> DDB
    MatchFn --> SQS["Amazon SQS + DLQ\n(Controlled Batches)"]
    SQS --> NotifFn["Lambda: NotificationWorker\n(Idempotent Delivery)"]
    NotifFn --> SES["Amazon SES / SNS"]
    Sched["EventBridge Schedule\n(rate 15 minutes)"] --> ExpFn["Lambda: ExpiryScheduler"]
    ExpFn --> DDB
```

## Key Engineering Decisions

1. **DynamoDB Single-Table Design over RDS**: Avoids always-running DB instances and keeps MVP costs in the \$5–25/month target range while supporting all core access patterns via GSI1–GSI5.
2. **EventBridge + SQS + DLQ over Direct Lambda Chaining**: Absorbs emergency burst traffic without blocking requester API calls, enforces retries and partial-batch failure reporting, and isolates failures cleanly into a 14-day dead-letter queue.
3. **Two-Stage Matching Engine**:
   - **Stage 1 (Hard Filter)**: Active consent, availability, active account status, component-specific preliminary rules (RBC, Plasma inverted ABO, Platelets RhD-negative guard, Whole Blood identical), geohash proximity cells, and absence of conflicting active coordination locks.
   - **Stage 2 (Deterministic Operational Ranking)**: `Score = wP·P + wA·A + wD·D + wF·F` (preference/exact group, availability confidence, distance decay, freshness of availability update).
   - **Stage 3 (Controlled Notification Batching)**: Bounded batches prevent alert fatigue and broadcast spam.
   - **Stage 4 (Race-Condition Guard)**: Conditional DynamoDB `UpdateItem` prevents simultaneous donor double-booking.
4. **Privacy-by-Design**: Exact donor coordinates, names, emails, and phone numbers are never returned to requesters or plotted directly on maps (clusters are aggregated to ~5 km geohash cell centres).
