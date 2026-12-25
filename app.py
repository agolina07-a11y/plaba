

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "examples" / "config.json"


class BusinessError(Exception):
    """Бизнес-отказ с HTTP-статусом и кодом ошибки."""

    def __init__(self, status_code: int, code: str) -> None:
        super().__init__(code)
        self.status_code = status_code
        self.code = code


class ReservationCreate(BaseModel):
    """Тело запроса POST /reservations."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    sku: str
    quantity: int = Field(strict=True)


class ReservationService:
    """Бизнес-логика резервов; состояние хранится в памяти процесса."""

    def __init__(self, config: dict[str, Any]) -> None:
        stock = config.get("stock")
        if not isinstance(stock, dict):
            raise ValueError("В конфиге ожидается объект 'stock'")

        self._initial_stock: dict[str, int] = {
            str(sku): int(quantity) for sku, quantity in stock.items()
        }
        self._available: dict[str, int] = dict(self._initial_stock)
        self._active: dict[str, tuple[str, int]] = {}
        self._used_ids: set[str] = set()

    def get_state(self) -> dict[str, Any]:
        """Вернуть доступные остатки и отсортированные ID активных резервов."""
        return {
            "available": dict(self._available),
            "active_ids": sorted(self._active),
        }

    def create_reservation(
        self, reservation_id: str, sku: str, quantity: int
    ) -> dict[str, str]:
        """Создать резерв, уменьшив доступный остаток."""
        if reservation_id in self._used_ids:
            raise BusinessError(409, "duplicate_id")
        if sku not in self._initial_stock:
            raise BusinessError(404, "unknown_sku")
        if quantity < 1:
            raise BusinessError(422, "invalid_quantity")
        if self._available[sku] < quantity:
            raise BusinessError(409, "insufficient_stock")

        self._available[sku] -= quantity
        self._active[reservation_id] = (sku, quantity)
        self._used_ids.add(reservation_id)
        return {"id": reservation_id}

    def cancel_reservation(self, reservation_id: str) -> None:
        """Закрыть активный резерв и вернуть товар в доступный остаток."""
        reservation = self._active.get(reservation_id)
        if reservation is None:
            raise BusinessError(404, "not_active")

        sku, quantity = reservation
        del self._active[reservation_id]
        self._available[sku] += quantity


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Прочитать начальные данные из APP_CONFIG или examples/config.json."""
    if path is None:
        configured_path = os.environ.get("APP_CONFIG")
        config_path = (
            Path(configured_path) if configured_path else DEFAULT_CONFIG_PATH
        )
    else:
        config_path = Path(path)

    with config_path.open("r", encoding="utf-8") as config_file:
        data = json.load(config_file)

    if not isinstance(data, dict):
        raise ValueError("Начальные данные должны быть JSON-объектом")
    return data


def _business_error_handler(
    _request: Request, exc: BusinessError
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.code},
    )


def create_app(config: dict[str, Any] | None = None) -> FastAPI:
    """Собрать FastAPI-приложение с экземпляром бизнес-логики."""
    application = FastAPI(
        title="Последняя коробка",
        version="1.0.0",
        description="REST API резервов товаров (вариант 1).",
    )
    application.state.service = ReservationService(
        config if config is not None else load_config()
    )
    application.add_exception_handler(BusinessError, _business_error_handler)

    @application.get("/state")
    def get_state(request: Request) -> dict[str, Any]:
        service: ReservationService = request.app.state.service
        return service.get_state()

    @application.post("/reservations", status_code=201)
    def create_reservation(
        payload: ReservationCreate, request: Request
    ) -> dict[str, str]:
        service: ReservationService = request.app.state.service
        return service.create_reservation(
            payload.id, payload.sku, payload.quantity
        )

    @application.delete("/reservations/{reservation_id}", status_code=204)
    def cancel_reservation(reservation_id: str, request: Request) -> Response:
        service: ReservationService = request.app.state.service
        service.cancel_reservation(reservation_id)
        return Response(status_code=204)

    return application


app = create_app()
