# Scoring API

HTTP API на стандартной библиотеке Python: проверяет входные данные, рассчитывает
учебную оценку и возвращает интересы клиентов из Redis. Демонстрирует валидацию,
декомпозицию обработчиков, кеширование и поведение при отказе хранилища.

Самостоятельная версия собственного решения заданий OTUS по ООП и тестированию.
[Исходное учебное решение](https://github.com/molodoinatrape/OTUS-Pro/tree/main/homeworks/06_08_API_scoring).
Авторизация и формула оценки учебные; сервис использует вымышленные данные.

## Стек и возможности

Python 3.14, Redis, pytest, unittest, Black, isort и Flake8. Зависимости закреплены
в `uv.lock`.

- `POST /method` с методами `online_score` и `clients_interests`.
- Проверки полей, обязательных пар данных и учебного токена.
- Кеш оценки на 3600 секунд, таймауты и ограниченные повторы Redis-операций.
- Независимый от Redis расчёт при отказе кеша.
- Модульные тесты и HTTP-тесты настоящего локального сервера с Mock хранилища.
- Журнал метаданных без записи тела запроса и контактов.

## Локальный запуск

Нужны Python 3.14 и uv. Для демонстрации также нужен Redis 8. Команды выполняются
из корня проекта. Тесты можно запускать без Redis.

```bash
uv sync --locked
docker compose up -d --wait redis
uv run python seed_interests.py
uv run python api.py
```

В другом терминале, из той же папки:

```bash
uv run python demo.py
```

Ожидаются два ответа с кодом 200: оценка `3.0` и интересы клиентов 1 и 2.
API слушает только `localhost:8080`. Для другого порта: `uv run python api.py -p 8081`,
а demo-клиент принимает `--url http://127.0.0.1:8081/method`.

Compose запускает отдельный Redis на `127.0.0.1:56379` без сохранения на диск.
Остановка: `docker compose stop redis`. Если Docker не используется, запустите
локальный Redis на этом порту или задайте `REDIS_URL` перед запуском seed и API.
Переменная читается из окружения; `.env` автоматически не загружается.

```bash
export REDIS_URL=redis://127.0.0.1:56379/0
```

PowerShell: `$env:REDIS_URL = "redis://127.0.0.1:56379/0"`.
Не используйте Redis с рабочими данными: seed записывает demo-ключи `i:1` и `i:2`.
Контейнерный запуск и пример запросов проверены локально.

Можно запустить API вместе с Redis в контейнерах:

```bash
docker compose --profile api up --build -d
docker compose exec api python seed_interests.py
docker compose exec api python demo.py
```

Порт API публикуется только на `127.0.0.1:8080`.

## Пример API

Оба метода принимают JSON через `POST /method`. Учебный токен - SHA-512 от
`account + login + SALT`; `SALT` находится в `api.py`. `demo.py` строит его сам.

```json
{
  "account": "demo",
  "login": "user",
  "token": "<учебный токен>",
  "method": "online_score",
  "arguments": { "phone": "79990000000", "email": "buyer@example.test" }
}
```

Ответ: `{"response": {"score": 3.0}, "code": 200}`.
Для интересов используйте `method: clients_interests` и `arguments: {"client_ids": [1, 2]}`.
Неверный JSON возвращает 400, неверный токен - 403, неизвестный метод - 404,
ошибки полей - 422. Тело ограничено 64 KiB, чтение клиента - 5 секундами.
Превышение размера возвращает 413, таймаут тела - 408, другой Content-Type - 415.
`X-Request-ID` возвращается клиенту; некорректное значение заменяется новым ID. Недоступность кеша не мешает скорингу; недоступность хранилища
интересов приводит к 500. Отсутствующий ключ интересов возвращает пустой список.

## Проверки

```bash
uv sync --locked
make check
```

Без GNU Make, в том числе из PowerShell:

```bash
uv run isort --check-only api.py scoring.py store.py seed_interests.py demo.py tests
uv run black --check api.py scoring.py store.py seed_interests.py demo.py tests
uv run flake8 api.py scoring.py store.py seed_interests.py demo.py tests
uv run pytest -q
```

Интеграционные тесты работают с настоящим Redis и запускаются отдельно:

```bash
REDIS_TEST_URL=redis://127.0.0.1:56379/15 uv run pytest -m integration
```

Без `REDIS_TEST_URL` пропускаются только пять интеграционных теста. Они создают
уникальные ключи и удаляют только их, не очищая всю базу.

Настройка pytest включает прежний файл `tests/test.py`, поэтому обычная команда
собирает и pytest-, и unittest-тесты. Сервер Redis для тестов не нужен.
Конфигурация GitHub Actions добавлена, но удалённый CI пока не запускался.

## Как читать проект

- `api.py` - поля, запросы, авторизация, обработчики и HTTP-сервер.
- `scoring.py` - формула оценки и получение интересов.
- `store.py` - кеш и повторы сетевых операций.
- `seed_interests.py`, `demo.py` - вымышленные данные и пример запросов.
- [Устройство проекта](docs/architecture.md).
- [Сценарий демонстрации](docs/walkthrough.md).

## Ограничения

Учебная авторизация с публичными константами не подходит для production. Нет HTTPS,
постоянного хранилища пользователей, rate limiting и многопоточного сервера.
Формула не предсказывает реальные финансовые риски. Не передавайте реальные
персональные данные и не открывайте сервер во внешнюю сеть.

## Проверенная версия

[Команды, результаты и границы локальной проверки](docs/verification.md).

Локально проверены 253 тест и 34 subtest-проверки, включая настоящий Redis.
Пример ответов сохранён в [examples/demo-responses.json](examples/demo-responses.json).
