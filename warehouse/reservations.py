"""Short-lived grid reservations backed by Django's cache framework.

The default cache backend is local memory, so reservations live in the
backend process — which is fine for the single-process ``runserver --noreload``
setup used by this assignment. Point ``CACHES`` at Redis/Memcached later to
share reservations across workers without changing any calling code.
"""

import math
import os
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.core.cache import cache
from django.utils import timezone

from warehouse.models import User

# 60 seconds by default; override with WAREHOUSE_RESERVATION_TTL.
RESERVATION_TTL_SECONDS = int(os.environ.get("WAREHOUSE_RESERVATION_TTL", "60"))

_CACHE_KEY_PREFIX = "warehouse:reservation:"

# Per-cell locks make check-then-act sequences atomic within this process.
_Locks = dict[str, threading.RLock]
_grid_locks: _Locks = {}
_grid_locks_guard = threading.Lock()


@contextmanager
def grid_lock(grid_id: str):
    """Serialize reservation checks and DB operations for one grid cell."""
    key = _key(grid_id)
    with _grid_locks_guard:
        lock = _grid_locks.setdefault(key, threading.RLock())
    with lock:
        yield


@dataclass(frozen=True)
class Reservation:
    username: str
    user_id: int
    expires_at: datetime

    @property
    def seconds_left(self) -> int:
        remaining = (self.expires_at - timezone.now()).total_seconds()
        return max(0, math.ceil(remaining))


class ReservationConflict(Exception):
    """Raised when a location is already reserved by somebody else."""

    def __init__(self, reservation: Reservation):
        self.reservation = reservation
        super().__init__(f"Location is reserved by {reservation.username}.")


def _key(grid_id: str) -> str:
    return f"{_CACHE_KEY_PREFIX}{grid_id.strip().upper()}"


def _make_value(user: User, ttl: int) -> dict:
    return {
        "username": user.username,
        "user_id": user.id,
        "expires_at": (timezone.now() + timedelta(seconds=ttl)).isoformat(),
    }


def _to_reservation(value: dict) -> Reservation:
    return Reservation(
        username=value["username"],
        user_id=value["user_id"],
        expires_at=datetime.fromisoformat(value["expires_at"]),
    )


def reserve(
    grid_id: str, user: User, ttl: int = RESERVATION_TTL_SECONDS
) -> Reservation:
    """Acquire or refresh a reservation. Raises if another user holds it."""
    with grid_lock(grid_id):
        key, value = _key(grid_id), _make_value(user, ttl)

        # add() is atomic in both LocMemCache and Redis, so two users racing
        # for the same cell cannot both "win" the reservation.
        if cache.add(key, value, ttl):
            return _to_reservation(value)

        current = cache.get(key)
        if current is None:  # expired in the tiny gap between add() and get()
            cache.set(key, value, ttl)
            return _to_reservation(value)
        if current["user_id"] == user.id:
            cache.set(key, value, ttl)  # same user: extend the lease
            return _to_reservation(value)
        raise ReservationConflict(_to_reservation(current))


def get(grid_id: str) -> Reservation | None:
    """Return the active reservation for a grid cell, if any."""
    with grid_lock(grid_id):
        value = cache.get(_key(grid_id))
        return _to_reservation(value) if value else None


def held_by_other(grid_id: str, user_id: int) -> Reservation | None:
    """Return the conflicting reservation when somebody else holds the cell."""
    reservation = get(grid_id)
    if reservation and reservation.user_id != user_id:
        return reservation
    return None


def release(grid_id: str, user_id: int) -> bool:
    """Release a reservation, but only if it belongs to ``user_id``."""
    with grid_lock(grid_id):
        reservation = get(grid_id)
        if reservation and reservation.user_id == user_id:
            cache.delete(_key(grid_id))
            return True
        return False


def clear(grid_id: str) -> None:
    """Unconditionally drop a reservation (used after a successful operation)."""
    with grid_lock(grid_id):
        cache.delete(_key(grid_id))


def clear_all() -> None:
    """Test helper: drop all cached reservations."""
    cache.clear()
