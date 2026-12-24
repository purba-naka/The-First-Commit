from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager

_BLOCKED = frozenset(
    {
        "socket.connect",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
        "socket.sendto",
        "socket.sendmsg",
    }
)
_depth = 0
_allowed = 0
_installed = False


class NetworkBlocked(RuntimeError):
    pass


def _hook(name: str, args: tuple) -> None:
    if _depth and not _allowed and name in _BLOCKED:
        raise NetworkBlocked(f"mode offline menolak {name}")


@contextmanager
def online() -> Iterator[None]:
    global _allowed
    _allowed += 1
    try:
        yield
    finally:
        _allowed -= 1


@contextmanager
def offline() -> Iterator[None]:
    global _depth, _installed
    if not _installed:
        sys.addaudithook(_hook)
        _installed = True
    _depth += 1
    try:
        yield
    finally:
        _depth -= 1
