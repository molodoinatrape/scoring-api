import json
import os
import time
from uuid import uuid4

import pytest
import redis

from scoring import InvalidInterestData, get_interests, get_score
from store import Store

pytestmark = pytest.mark.integration


@pytest.fixture
def redis_data():
    url = os.environ.get("REDIS_TEST_URL")
    if not url:
        pytest.skip("Set REDIS_TEST_URL to run Redis integration tests")
    client = redis.Redis.from_url(url, decode_responses=True)
    client.ping()
    keys = []
    try:
        yield client, keys
    finally:
        if keys:
            client.delete(*keys)
        client.close()


def test_real_redis_cache_expires(redis_data):
    client, keys = redis_data
    key = f"test:{uuid4()}"
    keys.append(key)
    store = Store(client)

    store.cache_set(key, "0", ttl=10)
    assert store.cache_get(key) == "0"
    assert 0 < client.ttl(key) <= 10
    client.pexpire(key, 20)
    deadline = time.monotonic() + 2
    while store.cache_get(key) is not None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert store.cache_get(key) is None


def test_real_redis_scoring_uses_cached_zero(redis_data):
    client, keys = redis_data
    phone = "79990000000"
    email = f"test-{uuid4()}@example.test"
    key = "uid:" + json.dumps([phone, email, None, None, None, None])
    keys.append(key)
    store = Store(client)

    assert get_score(store, phone, email) == 3.0
    assert 0 < client.ttl(key) <= 3600
    client.set(key, "0.0", ex=60)
    assert get_score(store, phone, email) == 0.0


def test_real_redis_interests_validate_json(redis_data):
    client, keys = redis_data
    client_id = uuid4().int
    key = f"i:{client_id}"
    keys.append(key)
    store = Store(client)

    assert get_interests(store, client_id) == []
    client.set(key, json.dumps(["books", "music"]))
    assert get_interests(store, client_id) == ["books", "music"]
    client.set(key, '{"unexpected":true}')
    with pytest.raises(InvalidInterestData):
        get_interests(store, client_id)


@pytest.mark.parametrize("kind", ["list", "invalid_utf8"])
def test_real_redis_broken_cache_entry_is_replaced(redis_data, kind):
    client, keys = redis_data
    phone = "79990000000"
    email = f"test-{uuid4()}@example.test"
    key = "uid:" + json.dumps([phone, email, None, None, None, None])
    keys.append(key)
    if kind == "list":
        client.rpush(key, "wrong-type")
    else:
        client.set(key, b"\xff")

    assert get_score(Store(client), phone, email) == 3.0
    assert client.get(key) == "3.0"
