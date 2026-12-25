from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app import ReservationService, app


@pytest.fixture
def client() -> Iterator[TestClient]:
    previous_service = app.state.service
    app.state.service = ReservationService({"stock": {"A": 5}})
    with TestClient(app) as test_client:
        yield test_client
    app.state.service = previous_service
