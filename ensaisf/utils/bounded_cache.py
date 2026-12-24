from __future__ import annotations


def remember(cache: dict, key, value, max_items: int) -> None:
    """Store a value, discarding the oldest entries beyond ``max_items``."""
    cache.pop(key, None)
    cache[key] = value
    while len(cache) > max_items:
        del cache[next(iter(cache))]
