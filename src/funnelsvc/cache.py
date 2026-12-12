"""Bounded store for assembled funnel lines.

Keys are the triple a caller asks with.  A stored line is never handed out by
reference: the store keeps its own copy and every read returns a fresh one, so
a caller that rewrites what it received cannot poison a later answer.  A
capacity of zero keeps nothing.
"""

from __future__ import annotations

from collections import OrderedDict


class Store:
    """A small least-recently-used store with a resident cap."""

    def __init__(self, capacity=4):
        self.capacity = int(capacity)
        self._data = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key):
        if key in self._data:
            self.hits += 1
            self._data.move_to_end(key)
            return [dict(point) for point in self._data[key]]
        self.misses += 1
        return None

    def put(self, key, points):
        if self.capacity <= 0:
            return
        if key in self._data:
            self._data.move_to_end(key)
        else:
            while len(self._data) >= self.capacity:
                self._data.popitem(last=False)
        self._data[key] = [dict(point) for point in points]

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return list(self._data)
