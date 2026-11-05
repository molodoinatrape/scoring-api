"""Расчёт оценки с кешированием и чтение интересов клиентов."""

import json
import math


class InvalidInterestData(ValueError):
    """Хранилище вернуло некорректный список интересов."""


def get_score(
    store,
    phone,
    email,
    birthday=None,
    gender=None,
    first_name=None,
    last_name=None,
) -> float:
    """Читает оценку из кеша или вычисляет и сохраняет её на час."""
    birthday_key = birthday.strftime("%Y%m%d") if birthday else None

    key_parts = [phone, email, birthday_key, gender, first_name, last_name]
    key = "uid:" + json.dumps(key_parts)

    score = store.cache_get(key)

    if score is not None and not isinstance(score, bool):
        try:
            cached_score = float(score)
        except ValueError, TypeError, OverflowError:
            pass
        else:
            if math.isfinite(cached_score) and 0 <= cached_score <= 5:
                return cached_score

    score = 0.0

    if phone:
        score += 1.5

    if email:
        score += 1.5

    if birthday and gender is not None:
        score += 1.5

    if first_name and last_name:
        score += 0.5

    store.cache_set(key, score, 3600)

    return score


def get_interests(store, cid: int) -> list[str]:
    """Читает JSON интересов по ключу i:<cid>. При отсутствии возвращает []."""
    interests = store.get(f"i:{cid}")

    if interests is None:
        return []
    try:
        result = json.loads(interests)
    except (ValueError, TypeError, UnicodeDecodeError) as error:
        raise InvalidInterestData("Некорректные данные интересов.") from error
    if not isinstance(result, list) or not all(
        isinstance(item, str) for item in result
    ):
        raise InvalidInterestData("Ожидается список строк интересов.")
    return result
