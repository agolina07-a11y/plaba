import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize("reservation_id", ["r_1", "R-1", "123"])
def test_allowed_id_characters_are_accepted(
    client: TestClient, reservation_id: str
) -> None:
    response = client.post(
        "/reservations",
        json={"id": reservation_id, "sku": "A", "quantity": 1},
    )

    assert response.status_code == 201
    assert response.json() == {"id": reservation_id}
