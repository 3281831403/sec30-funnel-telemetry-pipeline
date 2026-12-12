"""Bounded store for assembled funnel lines.

Keys are the triple a caller asks with.  A stored line is never handed out by
reference: the store keeps its own copy and every read returns a fresh one, so
a caller that rewrites what it received cannot poison a later answer.  A
capacity of zero keeps nothing.
"""

from __future__ import annotations


class Store:
    """A small least-recently-used store with a resident cap."""

    def __init__(self, capacity=4):
        self.capacity = int(capacity)
        self._data = {}
        self.hits = 0
        self.misses = 0

    def get(self, key):
        if key in self._data:
            self.hits += 1
            value = self._data.pop(key)
            self._data[key] = value
            return [dict(point) for point in value]
        self.misses += 1
        return None

    def put(self, key, points):
        if key in self._data:
            self._data.pop(key)
        elif self.capacity <= 0:
            return
        elif len(self._data) >= self.capacity:
            oldest = next(iter(self._data))
            del self._data[oldest]
        self._data[key] = [dict(point) for point in points]

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return list(self._data)

    def __len__(self):
        return len(self._data)
