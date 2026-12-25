import pytest
from fastapi.testclient import TestClient

INITIAL_STATE = {"available": {"A": 5}, "active_ids": []}


def test_duplicate_id_of_active_reservation_returns_409(client: TestClient) -> None:
    created = client.post(
        "/reservations", json={"id": "r1", "sku": "A", "quantity": 2}
    )
    assert created.status_code == 201
    state_before = client.get("/state").json()

    response = client.post(
        "/reservations", json={"id": "r1", "sku": "A", "quantity": 1}
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "duplicate_id"}
    assert client.get("/state").json() == state_before


def test_duplicate_id_after_cancel_returns_409(client: TestClient) -> None:
    assert (
        client.post(
            "/reservations", json={"id": "r1", "sku": "A", "quantity": 5}
        ).status_code
        == 201
    )
    assert client.delete("/reservations/r1").status_code == 204

    response = client.post(
        "/reservations", json={"id": "r1", "sku": "A", "quantity": 1}
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "duplicate_id"}
    assert client.get("/state").json() == INITIAL_STATE


def test_unknown_sku_returns_404_and_keeps_id_free(client: TestClient) -> None:
    response = client.post(
        "/reservations", json={"id": "r1", "sku": "UNKNOWN", "quantity": 1}
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "unknown_sku"}
    assert client.get("/state").json() == INITIAL_STATE

    retry = client.post(
        "/reservations", json={"id": "r1", "sku": "A", "quantity": 1}
    )
    assert retry.status_code == 201
    assert retry.json() == {"id": "r1"}


@pytest.mark.parametrize("quantity", [0, -1, -100])
def test_invalid_quantity_returns_422(
    client: TestClient, quantity: int
) -> None:
    response = client.post(
        "/reservations",
        json={"id": "r1", "sku": "A", "quantity": quantity},
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "invalid_quantity"}
    assert client.get("/state").json() == INITIAL_STATE

    retry = client.post(
        "/reservations", json={"id": "r1", "sku": "A", "quantity": 1}
    )
    assert retry.status_code == 201


def test_insufficient_stock_returns_409_and_keeps_state(
    client: TestClient,
) -> None:
    assert (
        client.post(
            "/reservations", json={"id": "r1", "sku": "A", "quantity": 3}
        ).status_code
        == 201
    )
    state_before = client.get("/state").json()
    assert state_before == {"available": {"A": 2}, "active_ids": ["r1"]}

    response = client.post(
        "/reservations", json={"id": "r2", "sku": "A", "quantity": 3}
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "insufficient_stock"}
    assert client.get("/state").json() == state_before

    retry = client.post(
        "/reservations", json={"id": "r2", "sku": "A", "quantity": 2}
    )
    assert retry.status_code == 201
    assert client.get("/state").json() == {
        "available": {"A": 0},
        "active_ids": ["r1", "r2"],
    }


def test_cancel_never_existed_returns_404_not_active(client: TestClient) -> None:
    response = client.delete("/reservations/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {"detail": "not_active"}
    assert client.get("/state").json() == INITIAL_STATE


def test_cancel_already_cancelled_returns_404_not_active(
    client: TestClient,
) -> None:
    assert (
        client.post(
            "/reservations", json={"id": "closed", "sku": "A", "quantity": 1}
        ).status_code
        == 201
    )
    first_cancel = client.delete("/reservations/closed")
    assert first_cancel.status_code == 204

    second_cancel = client.delete("/reservations/closed")

    assert second_cancel.status_code == 404
    assert second_cancel.json() == {"detail": "not_active"}
    assert client.get("/state").json() == INITIAL_STATE


def test_business_error_check_order_is_strict(client: TestClient) -> None:
    assert (
        client.post(
            "/reservations", json={"id": "r1", "sku": "A", "quantity": 5}
        ).status_code
        == 201
    )
    full_state = {"available": {"A": 0}, "active_ids": ["r1"]}

    duplicate = client.post(
        "/reservations", json={"id": "r1", "sku": "NO_SUCH", "quantity": 0}
    )
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": "duplicate_id"}
    assert client.get("/state").json() == full_state

    unknown = client.post(
        "/reservations", json={"id": "r2", "sku": "NO_SUCH", "quantity": 0}
    )
    assert unknown.status_code == 404
    assert unknown.json() == {"detail": "unknown_sku"}
    assert client.get("/state").json() == full_state

    invalid_quantity = client.post(
        "/reservations", json={"id": "r2", "sku": "A", "quantity": 0}
    )
    assert invalid_quantity.status_code == 422
    assert invalid_quantity.json() == {"detail": "invalid_quantity"}
    assert client.get("/state").json() == full_state

    insufficient = client.post(
        "/reservations", json={"id": "r2", "sku": "A", "quantity": 1}
    )
    assert insufficient.status_code == 409
    assert insufficient.json() == {"detail": "insufficient_stock"}
    assert client.get("/state").json() == full_state

    assert client.delete("/reservations/r1").status_code == 204
    created = client.post(
        "/reservations", json={"id": "r2", "sku": "A", "quantity": 1}
    )
    assert created.status_code == 201


@pytest.mark.parametrize(
    "payload",
    [
        {"sku": "A", "quantity": 1},
        {"id": "r1", "quantity": 1},
        {"id": "r1", "sku": "A"},
    ],
    ids=["missing-id", "missing-sku", "missing-quantity"],
)
def test_missing_required_field_returns_standard_fastapi_422(
    client: TestClient, payload: dict[str, object]
) -> None:
    response = client.post("/reservations", json=payload)

    assert response.status_code == 422
    body = response.json()
    assert isinstance(body["detail"], list)
    assert any(item.get("type") == "missing" for item in body["detail"])
    assert client.get("/state").json() == INITIAL_STATE


def test_malformed_json_returns_standard_fastapi_422(
    client: TestClient,
) -> None:
    response = client.post(
        "/reservations",
        content='{"id": "r1", "sku": "A", "quantity": ',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    body = response.json()
    assert isinstance(body["detail"], list)
    assert body["detail"][0]["type"] == "json_invalid"
    assert client.get("/state").json() == INITIAL_STATE


@pytest.mark.parametrize("bad_id", ["", "r 1", "r1!", "r.1", "кириллица"])
def test_invalid_id_format_returns_standard_fastapi_422(
    client: TestClient, bad_id: str
) -> None:
    response = client.post(
        "/reservations",
        json={"id": bad_id, "sku": "A", "quantity": 1},
    )

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert client.get("/state").json() == INITIAL_STATE


@pytest.mark.parametrize("bad_quantity", ["5", 2.5, True, None])
def test_non_integer_quantity_returns_standard_fastapi_422(
    client: TestClient, bad_quantity: object
) -> None:
    response = client.post(
        "/reservations",
        json={"id": "r1", "sku": "A", "quantity": bad_quantity},
    )

    assert response.status_code == 422
    assert isinstance(response.json()["detail"], list)
    assert client.get("/state").json() == INITIAL_STATE
