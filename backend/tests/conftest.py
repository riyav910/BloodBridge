"""Shared pytest fixtures resetting the isolated in-memory store and demo dataset."""

from __future__ import annotations

import os

os.environ["BLOODBRIDGE_ENV"] = "test"
os.environ["BLOODBRIDGE_STORAGE_BACKEND"] = "memory"
os.environ["BLOODBRIDGE_SEED_DEMO_DATA"] = "true"

import pytest
from fastapi.testclient import TestClient

from app.common.db import InMemoryTableStore, set_store
from app.common.events import get_event_dispatcher
from app.common.seed import DEMO_PASSWORD, seed_demo_data
from app.main import create_app


@pytest.fixture()
def store() -> InMemoryTableStore:
    mem = InMemoryTableStore()
    set_store(mem)
    get_event_dispatcher().reset_local()
    seed_demo_data(mem)
    return mem


@pytest.fixture()
def client(store: InMemoryTableStore) -> TestClient:
    app = create_app()
    return TestClient(app)


def login_token(client: TestClient, email: str, password: str = DEMO_PASSWORD) -> str:
    resp = client.post("/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["accessToken"]
