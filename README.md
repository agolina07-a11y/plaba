# Вариант 1. «Последняя коробка»

Сервис магазина настольных игр «Третий ход»: резервирует товар, отменяет
активные резервы и показывает доступные остатки.

## Установка

Нужен Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

## Запуск

Из корня репозитория:

```bash
python -m uvicorn app:app
```

По умолчанию используется `examples/config.json`:

```json
{"stock":{"A":5}}
```

Другой файл начальных данных можно передать через `APP_CONFIG`:

```bash
APP_CONFIG=/path/to/config.json python -m uvicorn app:app
```

Swagger UI: <http://127.0.0.1:8000/docs>.

## Тесты и линтер

```bash
python -m pytest -q
ruff check ..
```

## API

| Метод | Маршрут | Успешный ответ |
|---|---|---|
| `POST` | `/reservations` | `201`, `{"id":"r1"}` |
| `DELETE` | `/reservations/{id}` | `204`, пустое тело |
| `GET` | `/state` | `200`, `{"available":{...},"active_ids":[...]}` |

Тело `POST /reservations`: `{"id":"r1","sku":"A","quantity":5}`.

Бизнес-ошибки возвращают `{"detail":"код_ошибки"}`:

- `409 duplicate_id` — ID уже использовался в успешном резерве;
- `404 unknown_sku` — артикула нет в начальных данных;
- `422 invalid_quantity` — количество меньше 1;
- `409 insufficient_stock` — не хватает доступного остатка;
- `404 not_active` — активного резерва с таким ID нет.

Проверки при создании идут в порядке: `duplicate_id`, `unknown_sku`,
`invalid_quantity`, `insufficient_stock`. Отклонённый запрос не меняет
состояние и не занимает ID.

## Демонстрация

Запросы выполняются последовательно на свежем запуске с
`examples/config.json`.

### Начальное состояние

```bash
curl -s http://127.0.0.1:8000/state
```

```json
{"available":{"A":5},"active_ids":[]}
```

### Резерв и отмена

```bash
curl -i -X POST http://127.0.0.1:8000/reservations \
  -H 'Content-Type: application/json' \
  -d '{"id":"r1","sku":"A","quantity":5}'
```

```http
HTTP/1.1 201 Created
content-type: application/json

{"id":"r1"}
```

```bash
curl -s http://127.0.0.1:8000/state
```

```json
{"available":{"A":0},"active_ids":["r1"]}
```

```bash
curl -i -X DELETE http://127.0.0.1:8000/reservations/r1
```

```http
HTTP/1.1 204 No Content

```

```bash
curl -s http://127.0.0.1:8000/state
```

```json
{"available":{"A":5},"active_ids":[]}
```

### Контрольный сценарий

```bash
# Все 5 единиц под r1 -> 201 {"id":"r1"}
curl -i -X POST http://127.0.0.1:8000/reservations \
  -H 'Content-Type: application/json' \
  -d '{"id":"r1","sku":"A","quantity":5}'

# Ещё одна единица под r2 -> 409 {"detail":"insufficient_stock"}
curl -i -X POST http://127.0.0.1:8000/reservations \
  -H 'Content-Type: application/json' \
  -d '{"id":"r2","sku":"A","quantity":1}'

# Состояние после отказа -> {"available":{"A":0},"active_ids":["r1"]}
curl -s http://127.0.0.1:8000/state

# Отмена r1 -> 204 с пустым телом
curl -i -X DELETE http://127.0.0.1:8000/reservations/r1

# Повтор с тем же r2 -> 201 {"id":"r2"}
curl -i -X POST http://127.0.0.1:8000/reservations \
  -H 'Content-Type: application/json' \
  -d '{"id":"r2","sku":"A","quantity":1}'

# Итоговое состояние -> {"available":{"A":4},"active_ids":["r2"]}
curl -s http://127.0.0.1:8000/state
```

### Ошибки и валидация

```bash
# Повторный ID -> 409 duplicate_id
curl -i -X POST http://127.0.0.1:8000/reservations \
  -H 'Content-Type: application/json' \
  -d '{"id":"r1","sku":"A","quantity":1}'

# Неизвестный артикул -> 404 unknown_sku
curl -i -X POST http://127.0.0.1:8000/reservations \
  -H 'Content-Type: application/json' \
  -d '{"id":"r3","sku":"Z","quantity":1}'

# Количество меньше 1 -> 422 invalid_quantity
curl -i -X POST http://127.0.0.1:8000/reservations \
  -H 'Content-Type: application/json' \
  -d '{"id":"r3","sku":"A","quantity":0}'

# Нехватка остатка -> 409 insufficient_stock
curl -i -X POST http://127.0.0.1:8000/reservations \
  -H 'Content-Type: application/json' \
  -d '{"id":"r3","sku":"A","quantity":100}'

# Отмена несуществующего резерва -> 404 not_active
curl -i -X DELETE http://127.0.0.1:8000/reservations/unknown

# Без обязательного поля -> стандартный 422 FastAPI
curl -i -X POST http://127.0.0.1:8000/reservations \
  -H 'Content-Type: application/json' \
  -d '{"sku":"A","quantity":1}'

# Некорректный JSON -> стандартный 422 FastAPI
curl -i -X POST http://127.0.0.1:8000/reservations \
  -H 'Content-Type: application/json' \
  -d '{"id":'
```

## GitHub Actions

Workflow `.github/workflows/ci.yml` запускается на `push` и `pull_request`,
устанавливает Python 3.12 и зависимости из `requirements-dev.txt`, затем
выполняет `python -m pytest -q` и `ruff check ..`.

Запуски из PR #1:

- [упавший запуск](https://github.com/agolina07-a11y/plaba/actions/runs/51805417519) — тест ожидал статус 200 вместо 201;
- [успешный запуск после исправления](https://github.com/agolina07-a11y/plaba/actions/runs/51805492556).

## Структура

```text
app.py                      # бизнес-логика и FastAPI-приложение
examples/config.json        # начальные данные
requirements-dev.txt        # зависимости
ruff.toml                   # настройка Ruff
tests/                      # HTTP-тесты, сценарий и тесты класса
.github/workflows/ci.yml    # CI: pytest и Ruff
```
