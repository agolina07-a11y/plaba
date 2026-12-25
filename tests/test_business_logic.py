import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import (
    BusinessError,
    ReservationService,
    create_app,
    load_config,
)


@pytest.fixture
def service() -> ReservationService:
    return ReservationService({"stock": {"A": 5}})


def test_service_initial_state(service: ReservationService) -> None:
    assert service.get_state() == {"available": {"A": 5}, "active_ids": []}


def test_service_create_and_cancel_directly(service: ReservationService) -> None:
    created = service.create_reservation("r1", "A", 5)
    assert created == {"id": "r1"}
    assert service.get_state() == {
        "available": {"A": 0},
        "active_ids": ["r1"],
    }

    service.cancel_reservation("r1")
    assert service.get_state() == {"available": {"A": 5}, "active_ids": []}

    with pytest.raises(BusinessError) as error:
        service.create_reservation("r1", "A", 1)
    assert error.value.status_code == 409
    assert error.value.code == "duplicate_id"


@pytest.mark.parametrize(
    ("reservation_id", "sku", "quantity", "status_code", "code"),
    [
        ("r1", "UNKNOWN", 1, 404, "unknown_sku"),
        ("r1", "A", 0, 422, "invalid_quantity"),
        ("r1", "A", -5, 422, "invalid_quantity"),
        ("r1", "A", 6, 409, "insufficient_stock"),
    ],
)
def test_service_rejections_have_expected_status_and_code(
    service: ReservationService,
    reservation_id: str,
    sku: str,
    quantity: int,
    status_code: int,
    code: str,
) -> None:
    with pytest.raises(BusinessError) as error:
        service.create_reservation(reservation_id, sku, quantity)

    assert error.value.status_code == status_code
    assert error.value.code == code
    assert service.get_state() == {"available": {"A": 5}, "active_ids": []}


def test_service_cancel_unknown_raises_not_active(
    service: ReservationService,
) -> None:
    with pytest.raises(BusinessError) as error:
        service.cancel_reservation("missing")

    assert error.value.status_code == 404
    assert error.value.code == "not_active"


def test_service_sorts_active_ids_and_keeps_state_copy(
    service: ReservationService,
) -> None:
    service.create_reservation("r2", "A", 1)
    service.create_reservation("r1", "A", 1)
    service.create_reservation("r10", "A", 1)

    state = service.get_state()
    assert state["active_ids"] == ["r1", "r10", "r2"]
    assert state["available"] == {"A": 2}

    state["available"]["A"] = 999
    state["active_ids"].append("hack")
    assert service.get_state() == {
        "available": {"A": 2},
        "active_ids": ["r1", "r10", "r2"],
    }


def test_default_config_is_examples_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("APP_CONFIG", raising=False)
    assert load_config() == {"stock": {"A": 5}}


def test_app_config_environment_variable_is_used(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    custom_config = tmp_path / "custom.json"
    custom_config.write_text(
        json.dumps({"stock": {"B": 2, "C": 0}}), encoding="utf-8"
    )
    monkeypatch.setenv("APP_CONFIG", str(custom_config))

    config = load_config()
    assert config == {"stock": {"B": 2, "C": 0}}

    custom_app = create_app(config)
    with TestClient(custom_app) as custom_client:
        assert custom_client.get("/state").json() == {
            "available": {"B": 2, "C": 0},
            "active_ids": [],
        }
