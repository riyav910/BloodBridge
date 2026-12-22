"""Single-table DynamoDB repository with GSI1–GSI5, conditional writes, and audit log.

Two implementations share the same repository contract:
1. `InMemoryTableStore` — thread-safe local store mimicking DynamoDB PK/SK, GSI1–GSI5,
   and conditional reservation guards for zero-dependency development & quick demos.
2. `DynamoDBTableStore` — production boto3 adapter targeting AWS DynamoDB, DynamoDB Local,
   or Moto test fixtures.
"""

from __future__ import annotations

import copy
import threading
import uuid
from abc import ABC, abstractmethod
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from app.common.config import Settings, get_settings
from app.common.exceptions import ConflictError
from app.common.models import utc_now_iso


def _to_dynamodb(value: Any) -> Any:
    """Recursively convert floats to Decimal for DynamoDB compatibility."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _to_dynamodb(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_to_dynamodb(v) for v in value]
    return value


def _from_dynamodb(value: Any) -> Any:
    """Recursively convert Decimals back to int/float for Pydantic/JSON compatibility."""
    if isinstance(value, Decimal):
        return int(value) if value % 1 == 0 else float(value)
    if isinstance(value, dict):
        return {k: _from_dynamodb(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_from_dynamodb(v) for v in value]
    return value


class TableStore(ABC):
    """Abstract single-table store exposing BloodBridge's DynamoDB access patterns."""

    @abstractmethod
    def get_item(self, pk: str, sk: str) -> dict[str, Any] | None: ...

    @abstractmethod
    def put_item(self, item: dict[str, Any], condition_not_exists: bool = False) -> dict[str, Any]: ...

    @abstractmethod
    def delete_item(self, pk: str, sk: str) -> None: ...

    @abstractmethod
    def query_pk(self, pk: str, sk_prefix: str | None = None, limit: int = 100) -> list[dict[str, Any]]: ...

    @abstractmethod
    def query_gsi(
        self,
        index_name: str,
        pk_attr: str,
        pk_value: str,
        sk_attr: str | None = None,
        sk_prefix: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    def scan_entity(self, entity_type: str, limit: int = 500) -> list[dict[str, Any]]: ...

    @abstractmethod
    def reserve_donor(
        self,
        donor_id: str,
        request_id: str,
        ttl_minutes: int = 120,
    ) -> dict[str, Any]:
        """Atomically acquire a temporary coordination lock on a donor record.

        Raises ConflictError if the donor already has an unexpired active coordination.
        This is a coordination lock only — NOT a medical eligibility determination.
        """

    @abstractmethod
    def release_donor(self, donor_id: str, request_id: str | None = None) -> dict[str, Any] | None:
        """Release a donor's coordination lock if currently held by `request_id` (or unconditionally)."""

    @abstractmethod
    def check_idempotency(self, scope: str, key: str, payload: dict[str, Any]) -> dict[str, Any] | None: ...

    @abstractmethod
    def save_idempotency(self, scope: str, key: str, response: dict[str, Any], ttl_hours: int = 24) -> None: ...

    def record_audit_event(
        self,
        actor_id: str,
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: str,
        metadata: dict[str, Any] | None = None,
        correlation_id: str | None = None,
    ) -> dict[str, Any]:
        event_id = f"evt_{uuid.uuid4().hex[:12]}"
        timestamp = utc_now_iso()
        item = {
            "PK": f"AUDIT#{resource_type}#{resource_id}",
            "SK": f"TS#{timestamp}#{event_id}",
            "entityType": "AuditEvent",
            "eventId": event_id,
            "actorId": actor_id,
            "actorRole": actor_role,
            "action": action,
            "resourceType": resource_type,
            "resourceId": resource_id,
            "timestamp": timestamp,
            "correlationId": correlation_id,
            "metadata": metadata or {},
        }
        return self.put_item(item)


class InMemoryTableStore(TableStore):
    """Thread-safe in-memory single-table simulator mirroring DynamoDB semantics."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._items: dict[tuple[str, str], dict[str, Any]] = {}

    def get_item(self, pk: str, sk: str) -> dict[str, Any] | None:
        with self._lock:
            item = self._items.get((pk, sk))
            return copy.deepcopy(item) if item is not None else None

    def put_item(self, item: dict[str, Any], condition_not_exists: bool = False) -> dict[str, Any]:
        key = (item["PK"], item["SK"])
        with self._lock:
            if condition_not_exists and key in self._items:
                raise ConflictError(
                    message=f"Item already exists for key {key[0]} / {key[1]}.",
                    code="CONDITIONAL_CHECK_FAILED",
                )
            stored = copy.deepcopy(item)
            self._items[key] = stored
            return copy.deepcopy(stored)

    def delete_item(self, pk: str, sk: str) -> None:
        with self._lock:
            self._items.pop((pk, sk), None)

    def query_pk(self, pk: str, sk_prefix: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            matches = [
                copy.deepcopy(item)
                for (item_pk, item_sk), item in self._items.items()
                if item_pk == pk and (sk_prefix is None or item_sk.startswith(sk_prefix))
            ]
        matches.sort(key=lambda x: x["SK"])
        return matches[:limit]

    def query_gsi(
        self,
        index_name: str,
        pk_attr: str,
        pk_value: str,
        sk_attr: str | None = None,
        sk_prefix: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        with self._lock:
            matches = [
                copy.deepcopy(item)
                for item in self._items.values()
                if item.get(pk_attr) == pk_value
                and (
                    sk_attr is None
                    or sk_prefix is None
                    or str(item.get(sk_attr, "")).startswith(sk_prefix)
                )
            ]
        if sk_attr:
            matches.sort(key=lambda x: str(x.get(sk_attr, "")))
        return matches[:limit]

    def scan_entity(self, entity_type: str, limit: int = 500) -> list[dict[str, Any]]:
        with self._lock:
            matches = [
                copy.deepcopy(item)
                for item in self._items.values()
                if item.get("entityType") == entity_type
            ]
        return matches[:limit]

    def reserve_donor(
        self,
        donor_id: str,
        request_id: str,
        ttl_minutes: int = 120,
    ) -> dict[str, Any]:
        key = (f"USER#{donor_id}", "DONOR")
        now = datetime.now(UTC)
        expires_at = (now + timedelta(minutes=ttl_minutes)).isoformat()
        with self._lock:
            donor = self._items.get(key)
            if donor is None:
                raise ConflictError("Donor profile not found for reservation.", code="DONOR_NOT_FOUND")
            active_req = donor.get("activeCoordinationRequestId")
            active_exp = donor.get("activeCoordinationExpiresAt")
            if active_req and active_req != request_id:
                is_expired = False
                if active_exp:
                    try:
                        is_expired = datetime.fromisoformat(active_exp) <= now
                    except ValueError:
                        is_expired = True
                if not is_expired:
                    raise ConflictError(
                        message=f"Donor is currently coordinating with request {active_req}.",
                        code="DONOR_ALREADY_RESERVED",
                    )
            donor["activeCoordinationRequestId"] = request_id
            donor["activeCoordinationExpiresAt"] = expires_at
            donor["updatedAt"] = now.isoformat()
            return copy.deepcopy(donor)

    def release_donor(self, donor_id: str, request_id: str | None = None) -> dict[str, Any] | None:
        key = (f"USER#{donor_id}", "DONOR")
        with self._lock:
            donor = self._items.get(key)
            if donor is None:
                return None
            if request_id is None or donor.get("activeCoordinationRequestId") == request_id:
                donor.pop("activeCoordinationRequestId", None)
                donor.pop("activeCoordinationExpiresAt", None)
                donor["updatedAt"] = utc_now_iso()
            return copy.deepcopy(donor)

    def check_idempotency(self, scope: str, key: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        record = self.get_item(f"IDEMP#{scope}", f"KEY#{key}")
        if not record:
            return None
        expires_at = record.get("expiresAt")
        if expires_at and datetime.fromisoformat(expires_at) <= datetime.now(UTC):
            self.delete_item(f"IDEMP#{scope}", f"KEY#{key}")
            return None
        return record.get("response")

    def save_idempotency(self, scope: str, key: str, response: dict[str, Any], ttl_hours: int = 24) -> None:
        now = datetime.now(UTC)
        self.put_item(
            {
                "PK": f"IDEMP#{scope}",
                "SK": f"KEY#{key}",
                "entityType": "IdempotencyKey",
                "response": response,
                "createdAt": now.isoformat(),
                "expiresAt": (now + timedelta(hours=ttl_hours)).isoformat(),
                "ttl": int((now + timedelta(hours=ttl_hours)).timestamp()),
            }
        )

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


class DynamoDBTableStore(TableStore):
    """AWS DynamoDB single-table adapter supporting Moto and DynamoDB Local."""

    def __init__(self, settings: Settings | None = None) -> None:
        cfg = settings or get_settings()
        kwargs: dict[str, Any] = {"region_name": cfg.aws_region}
        if cfg.dynamodb_endpoint_url:
            kwargs["endpoint_url"] = cfg.dynamodb_endpoint_url
        self._resource = boto3.resource("dynamodb", **kwargs)
        self._table = self._resource.Table(cfg.dynamodb_table_name)

    def get_item(self, pk: str, sk: str) -> dict[str, Any] | None:
        resp = self._table.get_item(Key={"PK": pk, "SK": sk})
        item = resp.get("Item")
        return _from_dynamodb(item) if item else None

    def put_item(self, item: dict[str, Any], condition_not_exists: bool = False) -> dict[str, Any]:
        kwargs: dict[str, Any] = {"Item": _to_dynamodb(item)}
        if condition_not_exists:
            kwargs["ConditionExpression"] = "attribute_not_exists(PK) AND attribute_not_exists(SK)"
        try:
            self._table.put_item(**kwargs)
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ConflictError(
                    message=f"Item already exists for key {item['PK']} / {item['SK']}.",
                    code="CONDITIONAL_CHECK_FAILED",
                ) from exc
            raise
        return item

    def delete_item(self, pk: str, sk: str) -> None:
        self._table.delete_item(Key={"PK": pk, "SK": sk})

    def query_pk(self, pk: str, sk_prefix: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        key_expr = Key("PK").eq(pk)
        if sk_prefix:
            key_expr = key_expr & Key("SK").begins_with(sk_prefix)
        resp = self._table.query(KeyConditionExpression=key_expr, Limit=limit)
        return [_from_dynamodb(item) for item in resp.get("Items", [])]

    def query_gsi(
        self,
        index_name: str,
        pk_attr: str,
        pk_value: str,
        sk_attr: str | None = None,
        sk_prefix: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        key_expr = Key(pk_attr).eq(pk_value)
        if sk_attr and sk_prefix:
            key_expr = key_expr & Key(sk_attr).begins_with(sk_prefix)
        resp = self._table.query(IndexName=index_name, KeyConditionExpression=key_expr, Limit=limit)
        return [_from_dynamodb(item) for item in resp.get("Items", [])]

    def scan_entity(self, entity_type: str, limit: int = 500) -> list[dict[str, Any]]:
        from boto3.dynamodb.conditions import Attr

        resp = self._table.scan(FilterExpression=Attr("entityType").eq(entity_type), Limit=limit)
        items = [_from_dynamodb(item) for item in resp.get("Items", [])]
        while "LastEvaluatedKey" in resp and len(items) < limit:
            resp = self._table.scan(
                FilterExpression=Attr("entityType").eq(entity_type),
                ExclusiveStartKey=resp["LastEvaluatedKey"],
                Limit=limit - len(items),
            )
            items.extend(_from_dynamodb(item) for item in resp.get("Items", []))
        return items[:limit]

    def reserve_donor(
        self,
        donor_id: str,
        request_id: str,
        ttl_minutes: int = 120,
    ) -> dict[str, Any]:
        now = datetime.now(UTC)
        now_iso = now.isoformat()
        expires_at = (now + timedelta(minutes=ttl_minutes)).isoformat()
        try:
            resp = self._table.update_item(
                Key={"PK": f"USER#{donor_id}", "SK": "DONOR"},
                UpdateExpression=(
                    "SET activeCoordinationRequestId = :req, "
                    "activeCoordinationExpiresAt = :exp, updatedAt = :now"
                ),
                ConditionExpression=(
                    "attribute_exists(PK) AND ("
                    "attribute_not_exists(activeCoordinationRequestId) "
                    "OR activeCoordinationRequestId = :req "
                    "OR activeCoordinationExpiresAt <= :now"
                    ")"
                ),
                ExpressionAttributeValues={
                    ":req": request_id,
                    ":exp": expires_at,
                    ":now": now_iso,
                },
                ReturnValues="ALL_NEW",
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise ConflictError(
                    message="Donor is currently coordinating with another active request.",
                    code="DONOR_ALREADY_RESERVED",
                ) from exc
            raise
        return _from_dynamodb(resp["Attributes"])

    def release_donor(self, donor_id: str, request_id: str | None = None) -> dict[str, Any] | None:
        kwargs: dict[str, Any] = {
            "Key": {"PK": f"USER#{donor_id}", "SK": "DONOR"},
            "UpdateExpression": (
                "REMOVE activeCoordinationRequestId, activeCoordinationExpiresAt SET updatedAt = :now"
            ),
            "ExpressionAttributeValues": {":now": utc_now_iso()},
            "ReturnValues": "ALL_NEW",
        }
        if request_id is not None:
            kwargs["ConditionExpression"] = "activeCoordinationRequestId = :req"
            kwargs["ExpressionAttributeValues"][":req"] = request_id
        try:
            resp = self._table.update_item(**kwargs)
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return self.get_item(f"USER#{donor_id}", "DONOR")
            raise
        return _from_dynamodb(resp.get("Attributes"))

    def check_idempotency(self, scope: str, key: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        record = self.get_item(f"IDEMP#{scope}", f"KEY#{key}")
        if not record:
            return None
        expires_at = record.get("expiresAt")
        if expires_at and datetime.fromisoformat(expires_at) <= datetime.now(UTC):
            self.delete_item(f"IDEMP#{scope}", f"KEY#{key}")
            return None
        return record.get("response")

    def save_idempotency(self, scope: str, key: str, response: dict[str, Any], ttl_hours: int = 24) -> None:
        now = datetime.now(UTC)
        self.put_item(
            {
                "PK": f"IDEMP#{scope}",
                "SK": f"KEY#{key}",
                "entityType": "IdempotencyKey",
                "response": response,
                "createdAt": now.isoformat(),
                "expiresAt": (now + timedelta(hours=ttl_hours)).isoformat(),
                "ttl": int((now + timedelta(hours=ttl_hours)).timestamp()),
            }
        )


_STORE_INSTANCE: TableStore | None = None
_STORE_LOCK = threading.Lock()


def get_store() -> TableStore:
    global _STORE_INSTANCE
    if _STORE_INSTANCE is None:
        with _STORE_LOCK:
            if _STORE_INSTANCE is None:
                settings = get_settings()
                if settings.storage_backend == "dynamodb":
                    _STORE_INSTANCE = DynamoDBTableStore(settings)
                else:
                    _STORE_INSTANCE = InMemoryTableStore()
    return _STORE_INSTANCE


def set_store(store: TableStore) -> None:
    global _STORE_INSTANCE
    _STORE_INSTANCE = store
