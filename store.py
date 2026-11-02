"""Доступ к Redis для кеша оценок и интересов клиентов."""

import redis


class Store:
    """Обёртка клиента Redis с повторами сетевых операций."""

    def __init__(self, client, retries=2):
        self.client = client
        self.retries = retries

    def get(self, key):
        return self._call_with_retries(self.client.get, key)

    def cache_get(self, key):
        try:
            return self.get(key)
        except redis.exceptions.ConnectionError, redis.exceptions.TimeoutError:
            return None

    def cache_set(self, key, value, ttl):
        try:
            return self._call_with_retries(self.client.set, key, value, ex=ttl)
        except redis.exceptions.ConnectionError, redis.exceptions.TimeoutError:
            return None

    def _call_with_retries(self, operation, *args, **kwargs):
        """Повторяет вызов при ошибке соединения или таймауте Redis."""
        for attempt in range(self.retries + 1):
            try:
                return operation(*args, **kwargs)
            except redis.exceptions.ConnectionError, redis.exceptions.TimeoutError:
                if attempt == self.retries:
                    raise
        return None
