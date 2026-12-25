"""Limit repeated failed logins.

Each attempt is counted before the password is checked, so parallel
requests can't slip past the limit. A successful login gives it back.

State is held in memory, so it is per process and resets on restart.
Use a shared store (such as Redis) if you run several workers.
"""
from threading import Lock
from time import monotonic

MAX_ACCOUNT_FAILURES = 5  # per client and account
MAX_CLIENT_FAILURES = 20  # per client, across all accounts
WINDOW_SECONDS = 15 * 60
SWEEP_SECONDS = 60

_attempts: dict[tuple[str, ...], list[float]] = {}
_next_sweep = 0.0
_lock = Lock()


def _keys(client: str, account: str):
    return ("account", client, account), ("client", client)


def _sweep(now: float) -> None:
    """Drop entries that have expired, so memory doesn't keep growing."""
    global _next_sweep

    if now < _next_sweep:
        return

    _next_sweep = now + SWEEP_SECONDS
    cutoff = now - WINDOW_SECONDS

    for key in [k for k, times in _attempts.items() if times[-1] <= cutoff]:
        del _attempts[key]


def acquire(client: str, account: str) -> float | None:
    """Count one attempt. Return its ticket, or None if blocked."""
    account_key, client_key = _keys(client, account)
    limits = (
        (account_key, MAX_ACCOUNT_FAILURES),
        (client_key, MAX_CLIENT_FAILURES),
    )

    with _lock:
        now = monotonic()
        _sweep(now)
        cutoff = now - WINDOW_SECONDS
        recent = {
            key: [t for t in _attempts.get(key, []) if t > cutoff]
            for key, _ in limits
        }

        if any(len(recent[key]) >= limit for key, limit in limits):
            return None

        for key, _ in limits:
            _attempts[key] = recent[key] + [now]

        return now


def succeed(client: str, account: str, ticket: float) -> None:
    """Clear the account's failures and refund the client's attempt."""
    account_key, client_key = _keys(client, account)

    with _lock:
        _attempts.pop(account_key, None)
        times = _attempts.get(client_key, [])

        if ticket in times:
            times.remove(ticket)

        if not times:
            _attempts.pop(client_key, None)


def clear() -> None:
    """Forget everything (used between tests)."""
    global _next_sweep

    with _lock:
        _attempts.clear()
        _next_sweep = 0.0
