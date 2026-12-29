from dataclasses import dataclass

@dataclass(frozen=True)
class TaskOutcome:
    status: str
    verified: bool
    # Per-action outcomes carry that action's operation ID. The
    # turn-level aggregate is not an action and has none, so the
    # field is optional and defaults to None rather than borrowing
    # one action's ID, or the turn's correlation ID, as its own.
    operation_id: str | None = None

@dataclass(frozen=True)
class ToolResult:
    status: str
    verified: bool
    operation_id: str     # copied from the call's idempotency key
    correlation_id: str   # tracing only; shared by a whole turn

async def execute_tool(tools, plan):
    """Adapter mirroring the Chapter 11 ToolAdapter contract.

    plan.call is the Chapter 11 ToolCall. Whatever the tool returns,
    and even if it times out and returns nothing, the result carries
    operation_id copied from call.idempotency_key, so every action
    outcome can be reconciled downstream by that ID. The correlation
    ID is copied from the trace ID and is for tracing only.
    """
    call = plan.call
    try:
        result = await tools.execute(plan)
    except TimeoutError:
        # Dispatched, outcome unconfirmed: UNKNOWN, never FAILED.
        return ToolResult("UNKNOWN", False,
                          operation_id=call.idempotency_key,
                          correlation_id=call.trace_id)
    return ToolResult(result.status, result.verified,
                      operation_id=call.idempotency_key,
                      correlation_id=call.trace_id)

async def handle_turn(session, user_input, user):
    turn = await sessions.append_turn(session.id, user_input, user.id)
    await events.emit(session.id, "acknowledged", turn.id)

    outcomes = []  # one entry per action; never overwritten
    async for update in agent.run(session, turn, user):
        if update.kind == "draft":
            await events.emit(session.id, "provisional", update.payload)
        elif update.kind == "action":
            plan = await approvals.require(update.plan, user)
            result = await execute_tool(tools, plan)  # adapter sets operation_id
            # "Committed" is a claim about verified state, not about the
            # call returning. Only emit it after the tool confirms success.
            # Same Status vocabulary as the Java ToolResult in Chapter 11.
            if result.status == "SUCCEEDED" and result.verified:
                outcomes.append(TaskOutcome("SUCCEEDED", True,
                                        result.operation_id))
                await events.emit(session.id, "committed", result)
            elif result.status in ("UNKNOWN", "SUCCEEDED"):
                # UNKNOWN, or success claimed but not verified: neither may
                # be reported as committed or as failed. Reconcile first.
                outcomes.append(TaskOutcome("UNKNOWN", False,
                                            result.operation_id))
                await events.emit(session.id, "outcome_unknown", result)
            elif result.status in ("REJECTED", "TRANSIENT_FAILURE"):
                # Both are confirmed non-execution: no effect was applied.
                outcomes.append(TaskOutcome("FAILED", False,
                                            result.operation_id))
                await events.emit(session.id, "action_failed", result)
            else:
                raise ValueError(f"unknown tool status: {result.status!r}")
    # Aggregate without overwriting: a later success must not erase
    # an earlier unknown or failed action in the same turn. The
    # aggregate takes no operation_id (None): it summarizes the turn,
    # while each entry in outcomes keeps its own action's ID.
    if not outcomes:
        aggregate = TaskOutcome("ABANDONED", False)
    elif any(o.status == "UNKNOWN" for o in outcomes):
        aggregate = TaskOutcome("UNKNOWN", False)
    elif all(o.status == "FAILED" for o in outcomes):
        aggregate = TaskOutcome("FAILED", False)
    elif any(o.status == "FAILED" for o in outcomes):
        # PARTIAL requires at least one verified success and one failure.
        aggregate = TaskOutcome("PARTIAL", False)
    else:
        aggregate = TaskOutcome("SUCCEEDED", True)
    # Turn completion != task success. Emit both, separately.
    await events.emit(session.id, "turn_complete", turn.id)
    await events.emit(session.id, "task_outcome", {
        "turn_id": turn.id, "status": aggregate.status,
        "verified": aggregate.verified,
        "actions": [{"status": o.status, "verified": o.verified,
                     "operation_id": o.operation_id}
                    for o in outcomes]})
