# BloodBridge – DynamoDB Single-Table Design

All operational entities share a single DynamoDB table (`bloodbridge-{env}-main`) with `PAY_PER_REQUEST` billing, KMS encryption at rest, Point-in-Time Recovery (PITR), DynamoDB Streams (`NEW_AND_OLD_IMAGES`), and TTL enabled on attribute `ttl`.

## Primary Key Patterns

| Entity | PK | SK | Notes |
| --- | --- | --- | --- |
| User | `USER#{userId}` | `PROFILE` | Role, status, city, institutionId |
| Email Lookup | `EMAIL#{email}` | `LOOKUP` | Unique email lookup for local auth |
| Donor Profile | `USER#{donorId}` | `DONOR` | Self-reported bloodGroup, geohash cell, radius, availability, reservation lock |
| Consent Record | `USER#{userId}` | `CONSENT#{PURPOSE}` | Explicit opt-in timestamp and revocation timestamp |
| Blood Request | `REQUEST#{requestId}` | `META` | Full lifecycle status, quantity, urgency, flags |
| Donor Match | `REQUEST#{requestId}` | `MATCH#DONOR#{donorId}` | Operational score, breakdown, matchStatus |
| Institution Response | `REQUEST#{requestId}` | `INST_RESPONSE#{institutionId}` | Verified stock availability confirmation |
| Notification | `USER#{donorId}` | `NOTIFICATION#{notificationId}` | Deterministic ID for idempotent retries |
| Institution | `INSTITUTION#{institutionId}` | `PROFILE` | Licence ref, verification status, private doc key |
| Inventory Item | `INSTITUTION#{institutionId}` | `STOCK#{BG_TOKEN}#{COMPONENT}` | `availableUnits`, `updatedAt` freshness marker |
| Idempotency Key | `IDEMP#{scope}` | `KEY#{userId}:{key}` | Cached response with 24h TTL |
| Audit Event | `AUDIT#{resourceType}#{resourceId}` | `TS#{iso}#{eventId}` | Immutable actor/action/metadata record |

## Global Secondary Indexes (GSI1–GSI5)

| Index | Partition Key | Sort Key | Access Pattern |
| --- | --- | --- | --- |
| `GSI1` | `DONOR#{BG_TOKEN}#CELL#{geohash5}` | `{AVAILABLE\|UNAVAILABLE}#USER#{donorId}` | Proximity + blood-group donor discovery |
| `GSI2` | `REQUEST#STATUS#{status}` | `{createdAt}#{requestId}` | Verification & active request queues |
| `GSI3` | `INSTITUTION#{verificationStatus}` | `{CITY}#{institutionId}` | Nearby approved blood bank discovery |
| `GSI4` | `USER#{requesterId}` | `{createdAt}#{requestId}` | Requester history & duplicate detection |
| `GSI5` | `REQUEST#{requestId}` | `{matchStatus}#{donorId}` | Match status breakdown per request |

## Conditional Write Race-Condition Guard

When a donor accepts a coordination alert, `reserve_donor()` executes an atomic conditional update on `USER#{donorId} / DONOR` requiring `attribute_not_exists(activeCoordinationRequestId)` OR matching the same `requestId` OR expired lock timestamp. Concurrent competing requests cleanly receive `409 DONOR_ALREADY_RESERVED`.
