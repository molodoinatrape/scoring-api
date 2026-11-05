import json
import logging
from http.client import HTTPConnection
from http.server import HTTPServer
from threading import Thread

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

import api


@pytest.fixture
def http_connection(store, monkeypatch):
    monkeypatch.setattr(api.MainHTTPHandler, "request_timeout", 0.25)
    server = HTTPServer(("127.0.0.1", 0), api.MainHTTPHandler)
    server.store = store
    worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
    worker.start()
    connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
    try:
        yield connection
    finally:
        connection.close()
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)


def post(connection, body, path="/method"):
    connection.request(
        "POST",
        path,
        body=body.encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with connection.getresponse() as response:
        return response.status, json.loads(response.read())


@pytest.mark.parametrize(
    "cached_value, expected",
    [(None, 3.0), ("0.0", 0.0)],
    ids=["cache_miss", "cached_zero"],
)
def test_http_online_score(
    http_connection, valid_request, redis_client, cached_value, expected
):
    redis_client.get.return_value = cached_value

    status, body = post(http_connection, json.dumps(valid_request))

    assert status == api.OK
    assert body == {"code": api.OK, "response": {"score": expected}}
    redis_client.get.assert_called_once()


def test_http_clients_interests(http_connection, valid_request, redis_client):
    valid_request["method"] = "clients_interests"
    valid_request["arguments"] = {"client_ids": [1, 2]}
    redis_client.get.side_effect = {"i:1": '["books"]'}.get

    status, body = post(http_connection, json.dumps(valid_request))

    assert status == api.OK
    assert body == {"code": api.OK, "response": {"1": ["books"], "2": []}}


@pytest.mark.parametrize(
    "error_type",
    [RedisConnectionError, RedisTimeoutError],
    ids=["connection_error", "timeout"],
)
def test_http_score_when_store_is_unavailable(
    http_connection, valid_request, redis_client, error_type
):
    redis_client.get.side_effect = error_type("offline")
    redis_client.set.side_effect = error_type("offline")

    status, body = post(http_connection, json.dumps(valid_request))

    assert status == api.OK
    assert body == {"code": api.OK, "response": {"score": 3.0}}
    assert redis_client.get.call_count == 2
    assert redis_client.set.call_count == 2


@pytest.mark.parametrize(
    "error_type",
    [RedisConnectionError, RedisTimeoutError],
    ids=["connection_error", "timeout"],
)
def test_http_interests_when_store_is_unavailable(
    http_connection, valid_request, redis_client, error_type
):
    valid_request["method"] = "clients_interests"
    valid_request["arguments"] = {"client_ids": [1]}
    redis_client.get.side_effect = error_type("offline")

    status, body = post(http_connection, json.dumps(valid_request))

    assert status == api.INTERNAL_ERROR
    assert body == {"code": api.INTERNAL_ERROR, "error": "Internal Server Error"}
    assert redis_client.get.call_count == 2


def test_http_rejects_invalid_json(http_connection, redis_client):
    status, body = post(http_connection, "{invalid")

    assert status == api.BAD_REQUEST
    assert body == {"code": api.BAD_REQUEST, "error": "Bad Request"}
    redis_client.get.assert_not_called()
    redis_client.set.assert_not_called()


def test_http_rejects_unknown_path(http_connection, valid_request, redis_client):
    status, body = post(http_connection, json.dumps(valid_request), path="/unknown")

    assert status == api.NOT_FOUND
    assert body == {"code": api.NOT_FOUND, "error": "Not Found"}
    redis_client.get.assert_not_called()
    redis_client.set.assert_not_called()


def test_http_logs_metadata_without_token_or_contacts(
    http_connection, valid_request, caplog
):
    with caplog.at_level(logging.INFO):
        status, _ = post(http_connection, json.dumps(valid_request))

    assert status == api.OK
    assert "status=200" in caplog.text
    assert valid_request["token"] not in caplog.text
    assert valid_request["arguments"]["phone"] not in caplog.text
    assert valid_request["arguments"]["email"] not in caplog.text


def test_request_id_round_trip(http_connection, valid_request):
    body = json.dumps(valid_request)
    http_connection.request(
        "POST",
        "/method",
        body,
        headers={"Content-Type": "application/json", "X-Request-ID": "demo-request-17"},
    )
    with http_connection.getresponse() as response:
        assert response.status == 200
        assert response.getheader("X-Request-ID") == "demo-request-17"
        payload = response.read()
        assert int(response.getheader("Content-Length")) == len(payload)


@pytest.mark.parametrize("value", ["", "bad id", "x" * 129])
def test_invalid_request_id_is_replaced(http_connection, valid_request, value):
    http_connection.request(
        "POST",
        "/method",
        json.dumps(valid_request),
        headers={"Content-Type": "application/json", "X-Request-ID": value},
    )
    with http_connection.getresponse() as response:
        assert response.status == 200
        assert response.getheader("X-Request-ID") != value
        response.read()


@pytest.mark.parametrize("length", ["-1", "abc", "", "1.5"])
def test_invalid_content_length(http_connection, length, redis_client):
    http_connection.putrequest("POST", "/method")
    http_connection.putheader("Content-Length", length)
    http_connection.putheader("Content-Type", "application/json")
    http_connection.endheaders()
    with http_connection.getresponse() as response:
        assert response.status == 400
        response.read()
    redis_client.get.assert_not_called()


def test_duplicate_content_length_is_rejected(http_connection):
    http_connection.putrequest("POST", "/method")
    http_connection.putheader("Content-Length", "0")
    http_connection.putheader("Content-Length", "1")
    http_connection.endheaders()
    with http_connection.getresponse() as response:
        assert response.status == 400
        response.read()


def test_missing_content_length_is_rejected(http_connection):
    http_connection.putrequest("POST", "/method")
    http_connection.endheaders()
    with http_connection.getresponse() as response:
        assert response.status == 400
        response.read()


def test_body_size_limit_is_checked_before_reading(http_connection):
    http_connection.putrequest("POST", "/method")
    http_connection.putheader(
        "Content-Length", str(api.MainHTTPHandler.max_body_bytes + 1)
    )
    http_connection.putheader("Content-Type", "application/json")
    http_connection.endheaders()
    with http_connection.getresponse() as response:
        assert response.status == 413
        response.read()


def test_stalled_body_returns_timeout(http_connection):
    http_connection.putrequest("POST", "/method")
    http_connection.putheader("Content-Length", "10")
    http_connection.putheader("Content-Type", "application/json")
    http_connection.endheaders(b"{")
    with http_connection.getresponse() as response:
        assert response.status == 408
        response.read()


def test_non_json_media_type(http_connection):
    http_connection.request(
        "POST", "/method", "{}", headers={"Content-Type": "text/plain"}
    )
    with http_connection.getresponse() as response:
        assert response.status == 415
        response.read()


@pytest.mark.parametrize("body", ['{"value": NaN}', '{"value": Infinity}'])
def test_nonfinite_json_is_rejected(http_connection, body):
    status, _ = post(http_connection, body)
    assert status == 400


def test_nested_array_is_rejected_as_invalid_request(http_connection):
    status, _ = post(http_connection, "[" * 2000 + "0" + "]" * 2000)
    assert status == 422


def test_invalid_interests_return_generic_error(
    http_connection, valid_request, redis_client
):
    valid_request["method"] = "clients_interests"
    valid_request["arguments"] = {"client_ids": [1]}
    redis_client.get.return_value = '{"unexpected": "private-value"}'

    status, body = post(http_connection, json.dumps(valid_request))

    assert status == 500
    assert body == {"code": 500, "error": "Internal Server Error"}
