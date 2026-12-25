from fastapi.testclient import TestClient


def test_initial_state_returns_200_and_expected_body(client: TestClient) -> None:
    response = client.get("/state")

    assert response.status_code == 200
    assert response.json() == {"available": {"A": 5}, "active_ids": []}


def test_create_reservation_returns_201_and_updates_state(
    client: TestClient,
) -> None:
    response = client.post(
        "/reservations",
        json={"id": "r1", "sku": "A", "quantity": 5},
    )

    assert response.status_code == 201
    assert response.json() == {"id": "r1"}
    assert client.get("/state").json() == {
        "available": {"A": 0},
        "active_ids": ["r1"],
    }


def test_partial_reservation_decreases_available_stock(
    client: TestClient,
) -> None:
    first = client.post(
        "/reservations",
        json={"id": "rB", "sku": "A", "quantity": 1},
    )
    second = client.post(
        "/reservations",
        json={"id": "rA", "sku": "A", "quantity": 2},
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert client.get("/state").json() == {
        "available": {"A": 2},
        "active_ids": ["rA", "rB"],
    }


def test_delete_reservation_returns_204_with_empty_body_and_restores_stock(
    client: TestClient,
) -> None:
    created = client.post(
        "/reservations",
        json={"id": "r1", "sku": "A", "quantity": 3},
    )
    assert created.status_code == 201

    response = client.delete("/reservations/r1")

    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/state").json() == {
        "available": {"A": 5},
        "active_ids": [],
    }


def test_delete_one_of_two_reservations_keeps_the_other(
    client: TestClient,
) -> None:
    assert (
        client.post(
            "/reservations", json={"id": "r1", "sku": "A", "quantity": 2}
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/reservations", json={"id": "r2", "sku": "A", "quantity": 3}
        ).status_code
        == 201
    )

    response = client.delete("/reservations/r1")

    assert response.status_code == 204
    assert response.content == b""
    assert client.get("/state").json() == {
        "available": {"A": 2},
        "active_ids": ["r2"],
    }
