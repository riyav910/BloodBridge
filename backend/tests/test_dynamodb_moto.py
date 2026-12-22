"""Moto-backed DynamoDB single-table integration test verifying real boto3 key/GSI schemas."""

from __future__ import annotations

import boto3
import pytest
from moto import mock_aws

from app.common.config import Settings
from app.common.db import DynamoDBTableStore
from app.common.exceptions import ConflictError
from app.common.seed import seed_demo_data


def _create_bloodbridge_table(dynamodb_client, table_name: str) -> None:
    dynamodb_client.create_table(
        TableName=table_name,
        KeySchema=[
            {"AttributeName": "PK", "KeyType": "HASH"},
            {"AttributeName": "SK", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "PK", "AttributeType": "S"},
            {"AttributeName": "SK", "AttributeType": "S"},
            {"AttributeName": "GSI1PK", "AttributeType": "S"},
            {"AttributeName": "GSI1SK", "AttributeType": "S"},
            {"AttributeName": "GSI2PK", "AttributeType": "S"},
            {"AttributeName": "GSI2SK", "AttributeType": "S"},
            {"AttributeName": "GSI3PK", "AttributeType": "S"},
            {"AttributeName": "GSI3SK", "AttributeType": "S"},
            {"AttributeName": "GSI4PK", "AttributeType": "S"},
            {"AttributeName": "GSI4SK", "AttributeType": "S"},
            {"AttributeName": "GSI5PK", "AttributeType": "S"},
            {"AttributeName": "GSI5SK", "AttributeType": "S"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": f"GSI{i}",
                "KeySchema": [
                    {"AttributeName": f"GSI{i}PK", "KeyType": "HASH"},
                    {"AttributeName": f"GSI{i}SK", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            }
            for i in range(1, 6)
        ],
        BillingMode="PAY_PER_REQUEST",
    )


def test_dynamodb_single_table_queries_and_conditional_lock() -> None:
    with mock_aws():
        client = boto3.client("dynamodb", region_name="ap-south-1")
        _create_bloodbridge_table(client, "bloodbridge-test")

        settings = Settings(
            env="test",
            storage_backend="dynamodb",
            dynamodb_table_name="bloodbridge-test",
            aws_region="ap-south-1",
        )
        store = DynamoDBTableStore(settings)
        seed_demo_data(store)

        # Verify GSI3 institution query
        approved_insts = store.query_gsi("GSI3", "GSI3PK", "INSTITUTION#APPROVED")
        assert len(approved_insts) == 3

        # Verify GSI4 requester history query
        req_history = store.query_gsi("GSI4", "GSI4PK", "USER#u_req_01")
        assert len(req_history) >= 3

        # Verify DynamoDB ConditionExpression reservation guard
        store.reserve_donor("u_donor_01", "req_A", ttl_minutes=60)
        with pytest.raises(ConflictError) as exc_info:
            store.reserve_donor("u_donor_01", "req_B", ttl_minutes=60)
        assert exc_info.value.code == "DONOR_ALREADY_RESERVED"

        # Releasing by wrong request must NOT drop req_A's lock
        store.release_donor("u_donor_01", request_id="req_B")
        donor = store.get_item("USER#u_donor_01", "DONOR")
        assert donor is not None and donor["activeCoordinationRequestId"] == "req_A"

        # Releasing by owner clears lock
        store.release_donor("u_donor_01", request_id="req_A")
        donor_after = store.get_item("USER#u_donor_01", "DONOR")
        assert donor_after is not None and "activeCoordinationRequestId" not in donor_after
