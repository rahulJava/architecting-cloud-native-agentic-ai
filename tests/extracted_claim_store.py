from __future__ import annotations
import threading, time
from dataclasses import dataclass, replace
from enum import Enum
from typing import Any, Callable

class ClaimState(Enum):
    CLAIMED = "claimed"; COMPLETED = "completed"
    UNKNOWN = "unknown"; RELEASED = "released"

@dataclass
class Claim:
    key: str; owner: str; fencing_token: int; expires_at: float
    state: ClaimState = ClaimState.CLAIMED
    result: Any = None
    requires_reconciliation: bool = False

class FencingClaimStore:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock, self._lock = clock, threading.Lock()
        self._claims: dict[str, Claim] = {}

    def try_claim(self, key: str, owner: str, lease_seconds: float) -> Claim | None:
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive")
        now = self._clock()
        with self._lock:
            cur = self._claims.get(key)
            requires_reconciliation = False
            if cur is not None:
                if cur.state is ClaimState.COMPLETED:
                    return None  # terminal: never reclaim or overwrite
                if cur.state is ClaimState.RELEASED:
                    # Reconciliation proved the effect was NOT applied, so
                    # the step is retryable at once under a higher token.
                    # RELEASED is evidence, not a terminal failure.
                    pass
                elif cur.expires_at > now:
                    return None  # live owner/reconciler holds the step
                else:
                    # An expired CLAIMED or UNKNOWN row may be taken over
                    # only for reconciliation; never blindly re-executed.
                    requires_reconciliation = True
            claim = Claim(key, owner, 1 if cur is None else cur.fencing_token + 1,
                          now + lease_seconds,
                          requires_reconciliation=requires_reconciliation)
            self._claims[key] = claim
            return replace(claim)

    def _owned(self, key: str, owner: str, token: int) -> Claim | None:
        cur = self._claims.get(key)
        if cur is None or cur.owner != owner or cur.fencing_token != token:
            return None  # stale worker, fenced out
        return cur

    def renew(self, key: str, owner: str, token: int, lease_seconds: float) -> bool:
        with self._lock:
            cur = self._owned(key, owner, token)
            if cur is None or cur.state is not ClaimState.CLAIMED:
                return False
            if lease_seconds <= 0:
                return False  # a non-positive lease extends nothing
            if cur.expires_at <= self._clock():
                return False  # expired leases are re-claimed, never revived
            cur.expires_at = self._clock() + lease_seconds
            return True

    def mark_reconciled(self, key: str, owner: str, token: int,
                        applied: bool, result: Any = None) -> bool:
        with self._lock:
            cur = self._owned(key, owner, token)
            if cur is None or cur.expires_at <= self._clock():
                return False  # expired authority cannot record a verdict
            if cur.state not in (ClaimState.UNKNOWN, ClaimState.CLAIMED):
                return False  # no verdict may overwrite COMPLETED or RELEASED
            if cur.state is ClaimState.CLAIMED and not cur.requires_reconciliation:
                return False  # ordinary execution must use complete()
            if applied:
                cur.state, cur.result = ClaimState.COMPLETED, result
            else:
                cur.state, cur.result = ClaimState.RELEASED, None
            cur.requires_reconciliation = False
            return True

    def complete(self, key: str, owner: str, token: int, result: Any) -> bool:
        with self._lock:
            cur = self._owned(key, owner, token)
            if cur is None or cur.state is not ClaimState.CLAIMED:
                return False
            if cur.requires_reconciliation or cur.expires_at <= self._clock():
                return False  # reconcile downstream; do not assert success late
            cur.state, cur.result = ClaimState.COMPLETED, result
            return True

    def mark_unknown(self, key: str, owner: str, token: int) -> bool:
        with self._lock:
            cur = self._owned(key, owner, token)
            if cur is None or cur.state is not ClaimState.CLAIMED:
                return False
            if cur.expires_at <= self._clock():
                return False  # a stale worker cannot move the state
            cur.state = ClaimState.UNKNOWN
            cur.requires_reconciliation = True
            return True

    def get(self, key: str) -> Claim | None:
        with self._lock:
            cur = self._claims.get(key)
            return replace(cur) if cur is not None else None
