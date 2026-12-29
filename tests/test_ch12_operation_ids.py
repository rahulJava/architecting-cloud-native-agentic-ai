"""Ch11-12 operation-ID scenario: EXECUTE the book Sec 12.4 code block
(extracted verbatim from book listing) with fake sessions/events/agent/
approvals/tools injected for the names the snippet leaves undefined.

Scenario required by review: two actions time out (UNKNOWN) and a later
action succeeds verified, all under one trace/correlation ID. The adapter
(execute_tool, in the extracted code) must copy each call's idempotency key
into result.operation_id on every outcome including the timeouts, so the
turn retains three distinct operation IDs, emits exactly one committed
event, and aggregates to UNKNOWN. The successful tool deliberately returns
a wrong operation_id to prove the adapter, not the tool, owns the field.

The Java ToolAdapter in Sec 11.5 is the same contract stated in Java; it is
not executed here and no claim is made that it was.
"""
import asyncio
import re
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).parent
code = (HERE.parent / "chapters/chapter-12/example-01.py").read_text()
for frag in ["operation_id=call.idempotency_key",
             "correlation_id=call.trace_id",
             "except TimeoutError",
             "operation_id: str | None = None"]:
    assert frag in code, frag
print(f"extracted {len(code.splitlines())} lines from Ch12 code block")

TRACE = "trace-turn-1"  # one correlation/trace ID for the whole turn
CALLS = [SimpleNamespace(idempotency_key=f"op-{i}", trace_id=TRACE)
         for i in (1, 2, 3)]


class FakeSessions:
    async def append_turn(self, session_id, user_input, user_id):
        return SimpleNamespace(id="turn-1")


class FakeEvents:
    def __init__(self):
        self.emitted = []

    async def emit(self, session_id, kind, payload):
        self.emitted.append((kind, payload))


class FakeAgent:
    async def run(self, session, turn, user):
        for call in CALLS:
            yield SimpleNamespace(kind="action",
                                  plan=SimpleNamespace(call=call))


class FakeApprovals:
    async def require(self, plan, user):
        return plan


class FakeTools:
    """First two calls time out after dispatch; third succeeds verified
    but returns a bogus operation_id the adapter must overwrite."""

    def __init__(self):
        self.n = 0

    async def execute(self, plan):
        self.n += 1
        if self.n <= 2:
            raise TimeoutError("confirmation lost after dispatch")
        return SimpleNamespace(status="SUCCEEDED", verified=True,
                               operation_id="WRONG-ID-FROM-TOOL",
                               correlation_id="WRONG-TRACE-FROM-TOOL")


events = FakeEvents()
ns = {"sessions": FakeSessions(), "events": events, "agent": FakeAgent(),
      "approvals": FakeApprovals(), "tools": FakeTools()}
exec(code, ns)  # defines TaskOutcome, ToolResult, execute_tool, handle_turn
asyncio.run(ns["handle_turn"](SimpleNamespace(id="sess-1"), "fix it",
                              SimpleNamespace(id="user-1")))

kinds = [k for k, _ in events.emitted]
print("events:", kinds)
outcome = dict(events.emitted)["task_outcome"]
print("task_outcome:", outcome)

checks = []
def check(name, cond, detail=""):
    checks.append(cond)
    print(f"{'PASS' if cond else 'FAIL'}  {name}  {detail}")

check("exactly one committed event", kinds.count("committed") == 1, str(kinds))
check("two outcome_unknown events", kinds.count("outcome_unknown") == 2)
check("turn aggregates to UNKNOWN (later success does not hide unknowns)",
      outcome["status"] == "UNKNOWN" and outcome["verified"] is False)
check("three action outcomes retained in order",
      [a["status"] for a in outcome["actions"]] ==
      ["UNKNOWN", "UNKNOWN", "SUCCEEDED"], str(outcome["actions"]))
check("three distinct operation IDs retained, from idempotency keys",
      [a["operation_id"] for a in outcome["actions"]] ==
      ["op-1", "op-2", "op-3"], str(outcome["actions"]))
# correlation ID: same trace on every per-action result payload, tracing only
payloads = [p for k, p in events.emitted
            if k in ("outcome_unknown", "committed")]
check("all three results share the one correlation/trace ID",
      [p.correlation_id for p in payloads] == [TRACE] * 3,
      str([p.correlation_id for p in payloads]))
check("timeout results carry their operation IDs (not None, not trace)",
      [p.operation_id for p in payloads] == ["op-1", "op-2", "op-3"])
check("aggregate TaskOutcome operation_id defaults to None",
      ns["TaskOutcome"]("UNKNOWN", False).operation_id is None)

print(f"\n{sum(checks)}/{len(checks)} operation-ID checks passed")
sys.exit(0 if all(checks) else 1)
