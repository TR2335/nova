# 2026-12-17
"""
Cache with pluggable eviction policies, TTL, size limits and hit statistics.
Pure Python, no external dependencies.
"""

from collections import OrderedDict, defaultdict
from dataclasses import dataclass
from enum import Enum
from time import time
from typing import Dict, Optional


class EvictionPolicy(str, Enum):
    LRU = "lru"
    LFU = "lfu"
    FIFO = "fifo"


@dataclass
class CacheStats:
    hits: int = 0
    misses: int = 0
    evictions: int = 0
    expirations: int = 0
    inserts: int = 0

    @property
    def total(self) -> int:
        return self.hits + self.misses

    @property
    def hit_rate(self) -> float:
        return self.hits / self.total if self.total else 0.0


class SmartCache:
    """In-memory cache supporting LRU / LFU / FIFO eviction and TTL."""

    def __init__(
        self,
        max_size: int = 128,
        ttl: float = 60.0,
        policy: EvictionPolicy = EvictionPolicy.LRU,
    ) -> None:
        self.max_size = max_size
        self.ttl = ttl
        self.policy = policy
        self._data: Dict[str, tuple[float, object]] = {}
        self._freq: Dict[str, int] = defaultdict(int)
        self._order: "OrderedDict[str, None]" = OrderedDict()
        self.stats = CacheStats()

    def get(self, key: str) -> Optional[object]:
        item = self._data.get(key)
        if item is None:
            self.stats.misses += 1
            return None
        ts, value = item
        if time() - ts > self.ttl:
            self._remove(key)
            self.stats.expirations += 1
            self.stats.misses += 1
            return None
        self.stats.hits += 1
        self._freq[key] += 1
        if self.policy == EvictionPolicy.LRU:
            self._order.move_to_end(key)
        return value

    def put(self, key: str, value: object) -> None:
        if key in self._data:
            self._remove(key)
        self._data[key] = (time(), value)
        self._freq[key] = 0
        self._order[key] = None
        self.stats.inserts += 1
        while len(self._data) > self.max_size:
            victim = self._pick_victim()
            self._remove(victim)
            self.stats.evictions += 1

    def _pick_victim(self) -> str:
        if self.policy == EvictionPolicy.LFU:
            return min(self._data, key=lambda k: self._freq[k])
        # FIFO and LRU both use insertion/access order; LRU moves on get.
        return next(iter(self._order))

    def _remove(self, key: str) -> None:
        self._data.pop(key, None)
        self._freq.pop(key, None)
        self._order.pop(key, None)

    def clear(self) -> None:
        self._data.clear()
        self._freq.clear()
        self._order.clear()

    def size(self) -> int:
        return len(self._data)

    def keys(self):
        return list(self._data)

    def snapshot(self) -> dict:
        return {
            "size": self.size(),
            "policy": self.policy.value,
            "hits": self.stats.hits,
            "misses": self.stats.misses,
            "hit_rate": round(self.stats.hit_rate, 4),
            "evictions": self.stats.evictions,
            "expirations": self.stats.expirations,
        }
