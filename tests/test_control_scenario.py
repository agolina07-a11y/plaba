from fastapi.testclient import TestClient


def test_control_scenario_last_box(client: TestClient) -> None:
    r1 = client.post(
        "/reservations", json={"id": "r1", "sku": "A", "quantity": 5}
    )
    assert r1.status_code == 201
    assert r1.json() == {"id": "r1"}
    assert client.get("/state").json() == {
        "available": {"A": 0},
        "active_ids": ["r1"],
    }

    r2_failed = client.post(
        "/reservations", json={"id": "r2", "sku": "A", "quantity": 1}
    )
    assert r2_failed.status_code == 409
    assert r2_failed.json() == {"detail": "insufficient_stock"}
    assert client.get("/state").json() == {
        "available": {"A": 0},
        "active_ids": ["r1"],
    }

    cancelled = client.delete("/reservations/r1")
    assert cancelled.status_code == 204
    assert cancelled.content == b""
    assert client.get("/state").json() == {
        "available": {"A": 5},
        "active_ids": [],
    }

    r2_retry = client.post(
        "/reservations", json={"id": "r2", "sku": "A", "quantity": 1}
    )
    assert r2_retry.status_code == 201
    assert r2_retry.json() == {"id": "r2"}
    assert client.get("/state").json() == {
        "available": {"A": 4},
        "active_ids": ["r2"],
    }
