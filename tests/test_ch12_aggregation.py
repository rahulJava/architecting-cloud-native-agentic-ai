"""Ch12 aggregation: extract book handle_turn block, EXECUTE its verbatim
aggregation if/elif block over all 156 draft+0..3-action sequences.
Per-action mapping transcribed from book branches and cross-checked
against the extracted text. Actual execution of extracted aggregation code."""
import itertools, re, sys, textwrap
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
HERE = Path(__file__).parent
code = (HERE.parent / "chapters/chapter-12/example-01.py").read_text()
print(f"extracted {len(code.splitlines())} lines from Ch12 handle_turn")
# book code is NOT standalone-runnable: undefined names
for name in ["sessions", "events", "agent", "approvals", "tools"]:
    print(f"  undefined-in-snippet: {name}: {'present' if name in code else 'absent'}")

# --- verbatim aggregation block extraction ---
start = code.index("    if not outcomes:")
end = code.index("    # Turn completion")
agg_src = textwrap.dedent(code[start:end])
print("--- verbatim aggregation block executed below ---")
print(agg_src)

@dataclass
class TaskOutcome:
    # Mirrors book Sec 12.4: per-action outcomes carry an
    # operation_id; the turn aggregate leaves it None.
    status: str; verified: bool; operation_id: str | None = None

def aggregate_book(outcomes):
    ns = {"outcomes": outcomes, "TaskOutcome": TaskOutcome}
    exec(agg_src, ns)
    return ns["aggregate"]

# per-action mapping exactly as book branches:
# SUCCEEDED+verified -> SUCCEEDED/True; UNKNOWN or SUCCEEDED-unverified -> UNKNOWN;
# REJECTED/TRANSIENT_FAILURE -> FAILED; else ValueError
def map_action(kind, operation_id="op-test"):
    status, verified = {
        "verified_success": ("SUCCEEDED", True),
        "unverified_success": ("SUCCEEDED", False),
        "unknown": ("UNKNOWN", False),
        "rejection": ("REJECTED", False),
        "transient_failure": ("TRANSIENT_FAILURE", False),
    }[kind]
    if status == "SUCCEEDED" and verified: return TaskOutcome("SUCCEEDED", True, operation_id)
    elif status in ("UNKNOWN", "SUCCEEDED"): return TaskOutcome("UNKNOWN", False, operation_id)
    elif status in ("REJECTED", "TRANSIENT_FAILURE"): return TaskOutcome("FAILED", False, operation_id)
    else: raise ValueError(status)

# cross-check mapping branches exist verbatim in extracted code
for frag in ['result.status == "SUCCEEDED" and result.verified',
             'result.status in ("UNKNOWN", "SUCCEEDED")',
             'result.status in ("REJECTED", "TRANSIENT_FAILURE")',
             'raise ValueError',
             # adapter copies idempotency key into operation_id on
             # every outcome incl. timeout; correlation is tracing only
             'operation_id=call.idempotency_key',
             'correlation_id=call.trace_id',
             'except TimeoutError',
             'result = await execute_tool(tools, plan)',
             'operation_id: str | None = None']:
    assert frag in code, frag
print("per-action branch strings verified present in extracted book code")

KINDS = ["verified_success", "unverified_success", "unknown", "rejection", "transient_failure"]
seqs = [()] + [s for n in (1, 2, 3) for s in itertools.product(KINDS, repeat=n)]
print(f"sequences (draft + 0..3 actions): {len(seqs)}  (1+5+25+125={1+5+25+125})")
assert len(seqs) == 156

def oracle(kinds):
    """Independent statement of the rules in the task/book prose."""
    outs = [map_action(k, f"op-{i}") for i, k in enumerate(kinds)]
    assert [o.operation_id for o in outs] == [f"op-{i}" for i in range(len(kinds))]
    if not outs: return ("ABANDONED", False)
    if any(o.status == "UNKNOWN" for o in outs): return ("UNKNOWN", False)
    if all(o.status == "FAILED" for o in outs): return ("FAILED", False)
    if any(o.status == "FAILED" for o in outs): return ("PARTIAL", False)
    return ("SUCCEEDED", True)

counts = Counter(); mismatches = []
for kinds in seqs:
    agg = aggregate_book(
        [map_action(k, f"op-{i}") for i, k in enumerate(kinds)])
    assert agg.operation_id is None, (kinds, agg)
    counts[agg.status] += 1
    if (agg.status, agg.verified) != oracle(kinds):
        mismatches.append((kinds, agg, oracle(kinds)))
    # invariants, checked on every sequence
    outs = [map_action(k, f"op-{i}") for i, k in enumerate(kinds)]
    assert [o.operation_id for o in outs] == [f"op-{i}" for i in range(len(kinds))]
    if agg.status == "SUCCEEDED":
        assert kinds and all(k == "verified_success" for k in kinds) and agg.verified
    if agg.status == "PARTIAL":
        assert any(o.status == "SUCCEEDED" for o in outs) and any(o.status == "FAILED" for o in outs)
        assert not any(o.status == "UNKNOWN" for o in outs) and not agg.verified
    if agg.status == "FAILED":
        assert kinds and all(o.status == "FAILED" for o in outs)
    if agg.status == "ABANDONED":
        assert kinds == ()
    # later success never hides uncertainty/failure
    if kinds and kinds[-1] == "verified_success" and any(k != "verified_success" for k in kinds[:-1]):
        assert agg.status != "SUCCEEDED", kinds

print("aggregate distribution over 156:", dict(sorted(counts.items())))
print(f"mismatches vs independent oracle: {len(mismatches)}")
for m in mismatches: print("  MISMATCH", m)
# spot examples
for kinds in [(), ("verified_success",), ("rejection", "transient_failure"),
              ("verified_success", "rejection"), ("unknown", "verified_success"),
              ("unverified_success",), ("verified_success", "unverified_success"),
              ("rejection", "verified_success"), ("verified_success", "verified_success")]:
    agg = aggregate_book([map_action(k) for k in kinds])
    print(f"  draft+{kinds} -> {agg.status} verified={agg.verified}")
print("NOTE: draft updates append no outcome, so draft-alone and empty turn both -> ABANDONED;")
print("      book code cannot distinguish 'draft only' from 'nothing happened'.")
sys.exit(1 if mismatches else 0)
