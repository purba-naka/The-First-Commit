from __future__ import annotations

import hashlib
from collections.abc import Iterable

_MASK = (1 << 64) - 1


class SplitMix64:
    def __init__(self, state: int):
        self.state = state & _MASK

    @classmethod
    def from_seed(cls, seed: int, stream: str) -> SplitMix64:
        digest = hashlib.sha256(f"{seed}:{stream}".encode()).digest()
        return cls(int.from_bytes(digest[:8], "big"))

    @classmethod
    def from_hex(cls, text: str) -> SplitMix64:
        return cls(int(text, 16))

    @property
    def hex(self) -> str:
        return f"{self.state:016x}"

    def next(self) -> int:
        self.state = (self.state + 0x9E3779B97F4A7C15) & _MASK
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK
        return z ^ (z >> 31)

    def shuffled[T](self, items: Iterable[T]) -> list[T]:
        out = list(items)
        for i in range(len(out) - 1, 0, -1):
            j = self.next() % (i + 1)
            out[i], out[j] = out[j], out[i]
        return out
