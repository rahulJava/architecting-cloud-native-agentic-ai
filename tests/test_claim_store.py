"""Extract Ch4 Sec4.13 claim-store code VERBATIM from book listing and test it.
Actual execution of book code (not a stand-in)."""
import re, sys, threading
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from extracted_claim_store import FencingClaimStore, ClaimState

class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t
    def advance(self, s): self.t += s

results = []
def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(f"{'PASS' if cond else 'FAIL'}  {name}  {detail}")

# 1 stale owner fenced
c = Clock(); s = FencingClaimStore(c)
a = s.try_claim("k1", "alice", 10); c.advance(11)
b = s.try_claim("k1", "bob", 10)
check("1 stale owner fenced (complete/renew/mark_unknown/mark_reconciled all fail)",
      b is not None and b.fencing_token == a.fencing_token + 1
      and not s.complete("k1", "alice", a.fencing_token, "x")
      and not s.renew("k1", "alice", a.fencing_token, 10)
      and not s.mark_unknown("k1", "alice", a.fencing_token)
      and not s.mark_reconciled("k1", "alice", a.fencing_token, True, "x"),
      f"tokens {a.fencing_token}->{b.fencing_token}")

# 2 expired reconciler
c = Clock(); s = FencingClaimStore(c)
a = s.try_claim("k", "alice", 10); s.mark_unknown("k", "alice", a.fencing_token)
c.advance(11); b = s.try_claim("k", "bob", 10)
c.advance(11)  # bob's reconciliation lease expires before verdict
late = s.mark_reconciled("k", "bob", b.fencing_token, True, "done")
d = s.try_claim("k", "carol", 10)
ok = d is not None and d.fencing_token == b.fencing_token + 1 and d.requires_reconciliation \
     and s.mark_reconciled("k", "carol", d.fencing_token, True, "done") \
     and s.get("k").state is ClaimState.COMPLETED
check("2 expired reconciler verdict fails; fresh higher-token takeover reconciles",
      late is False and ok, f"tokens {a.fencing_token},{b.fencing_token},{d.fencing_token if d else None}")

# 3 monotonic tokens across release/reclaim cycles, never reset
c = Clock(); s = FencingClaimStore(c); tokens = []
cur = s.try_claim("k", "w0", 10); tokens.append(cur.fencing_token)
for i in range(1, 6):
    s.mark_unknown("k", f"w{i-1}", cur.fencing_token); c.advance(11)
    cur = s.try_claim("k", f"w{i}", 10); tokens.append(cur.fencing_token)
    assert s.mark_reconciled("k", f"w{i}", cur.fencing_token, False)  # RELEASED
    cur = s.try_claim("k", f"w{i}", 10); tokens.append(cur.fencing_token)
check("3 monotonic tokens, never reset", tokens == sorted(tokens) and len(set(tokens)) == len(tokens),
      f"tokens={tokens}")

# 4 live UNKNOWN no takeover
c = Clock(); s = FencingClaimStore(c)
a = s.try_claim("k", "alice", 100); s.mark_unknown("k", "alice", a.fencing_token)
check("4 live UNKNOWN cannot be taken over", s.try_claim("k", "bob", 10) is None)
c.advance(101); b = s.try_claim("k", "bob", 10)
check("4b expired UNKNOWN takeover only with requires_reconciliation",
      b is not None and b.requires_reconciliation is True)

# 5 takeover requires reconciliation (ordinary complete barred)
check("5 takeover cannot complete() before reconciliation",
      not s.complete("k", "bob", b.fencing_token, "x")
      and s.mark_reconciled("k", "bob", b.fencing_token, True, "verified")
      and s.get("k").state is ClaimState.COMPLETED and s.get("k").result == "verified")

# 6 concurrent first claims: exactly one winner
s = FencingClaimStore(); barrier = threading.Barrier(32); wins = []
def race_first(i):
    barrier.wait(); r = s.try_claim("hot", f"w{i}", 60)
    if r is not None: wins.append(r)
ts = [threading.Thread(target=race_first, args=(i,)) for i in range(32)]
[t.start() for t in ts]; [t.join() for t in ts]
check("6 concurrent first claims (32 threads): exactly one wins, token=1",
      len(wins) == 1 and wins[0].fencing_token == 1, f"winners={len(wins)}")

# 7 completed never reclaimable / overwritable, even after expiry
c = Clock(); s = FencingClaimStore(c)
a = s.try_claim("k", "alice", 10); s.complete("k", "alice", a.fencing_token, "result-1")
c.advance(10000)
check("7 completed never reclaimable, verdict cannot overwrite",
      s.try_claim("k", "bob", 10) is None
      and not s.mark_reconciled("k", "alice", a.fencing_token, False)
      and s.get("k").state is ClaimState.COMPLETED and s.get("k").result == "result-1")

# 8+9+11+12 released flow
c = Clock(); s = FencingClaimStore(c)
a = s.try_claim("k", "alice", 1000); s.mark_unknown("k", "alice", a.fencing_token)
# alice herself reconciles while live: not applied -> RELEASED
assert s.mark_reconciled("k", "alice", a.fencing_token, False)
check("8 repeated reconciliation verdict on RELEASED row fails",
      not s.mark_reconciled("k", "alice", a.fencing_token, True, "x")
      and not s.mark_reconciled("k", "alice", a.fencing_token, False)
      and s.get("k").state is ClaimState.RELEASED)
# 9 immediate retry: clock NOT advanced, old lease (1000s) still nominally live
b = s.try_claim("k", "bob", 10)
check("9 immediate retry after verified RELEASED (no lease wait)",
      b is not None and b.fencing_token == a.fencing_token + 1 and b.requires_reconciliation is False,
      f"tokens {a.fencing_token}->{b.fencing_token if b else None}")
check("11 old owner fenced after released-retry takeover",
      not s.complete("k", "alice", a.fencing_token, "x")
      and not s.renew("k", "alice", a.fencing_token, 10)
      and not s.mark_unknown("k", "alice", a.fencing_token)
      and not s.mark_reconciled("k", "alice", a.fencing_token, True, "x"))
check("12 new owner completes normally",
      s.complete("k", "bob", b.fencing_token, "retry-result")
      and s.get("k").state is ClaimState.COMPLETED and s.get("k").result == "retry-result")

# 10 sixteen workers race a RELEASED claim: exactly one, next token
c = Clock(); s = FencingClaimStore(c)
a = s.try_claim("k", "alice", 1000); s.mark_unknown("k", "alice", a.fencing_token)
s.mark_reconciled("k", "alice", a.fencing_token, False)  # RELEASED, token a
barrier = threading.Barrier(16); wins = []
def race_released(i):
    barrier.wait(); r = s.try_claim("k", f"w{i}", 60)
    if r is not None: wins.append(r)
ts = [threading.Thread(target=race_released, args=(i,)) for i in range(16)]
[t.start() for t in ts]; [t.join() for t in ts]
check("10 16 workers race RELEASED claim: exactly one gets next token",
      len(wins) == 1 and wins[0].fencing_token == a.fencing_token + 1
      and wins[0].requires_reconciliation is False,
      f"winners={len(wins)} token={wins[0].fencing_token if wins else None} (released token {a.fencing_token})")
if wins:
    w = wins[0]
    check("10b race winner completes; losers/old owner fenced",
          s.complete("k", w.owner, w.fencing_token, "ok")
          and not s.complete("k", "alice", a.fencing_token, "x"))

# extra probes (beyond book's nine)
c = Clock(); s = FencingClaimStore(c)
a = s.try_claim("k", "alice", 10); c.advance(11)
check("X1 expired ordinary CLAIMED takeover requires reconciliation",
      (lambda b: b is not None and b.requires_reconciliation)(s.try_claim("k", "bob", 10)))
c = Clock(); s = FencingClaimStore(c)
a = s.try_claim("k", "alice", 10)
check("X2 ordinary execution cannot use mark_reconciled",
      not s.mark_reconciled("k", "alice", a.fencing_token, True, "x"))
c.advance(11)
check("X3 complete/renew/mark_unknown after own lease expiry all fail",
      not s.complete("k", "alice", a.fencing_token, "x")
      and not s.renew("k", "alice", a.fencing_token, 10)
      and not s.mark_unknown("k", "alice", a.fencing_token))
try:
    s.try_claim("z", "alice", 0); raised = False
except ValueError: raised = True
check("X4 try_claim lease_seconds<=0 raises ValueError", raised)
c = Clock(); s = FencingClaimStore(c)
a = s.try_claim("k", "alice", 10)
neg = s.renew("k", "alice", a.fencing_token, -100)
check("X5 PROBE renew(negative lease) rejected?", neg is False,
      f"renew(-100) returned {neg}, expires_at now {s.get('k').expires_at} vs clock {c.t} "
      f"({'BUG: lease moved into past, returns True' if neg else 'ok'})")
snap = s.get("k"); snap.owner = "mallory"
check("X6 get() returns copy (mutating snapshot does not corrupt store)",
      s.get("k").owner == "alice")

fails = [r for r in results if not r[1]]
print(f"\n{len(results)-len(fails)}/{len(results)} checks passed; failures: {[f[0] for f in fails]}")
sys.exit(1 if fails else 0)
