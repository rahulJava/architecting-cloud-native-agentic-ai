public record ToolCall(
    String idempotencyKey,
    String traceId,
    String toolName,
    Map<String, Object> arguments,
    Instant deadline,
    RiskLevel risk) {}

public interface AgentTool {
    ToolSchema schema();
    ToolResult execute(ToolCall call, CallerIdentity caller);
}

public enum Status {
    SUCCEEDED,          // effect applied; see verified for proof
    REJECTED,           // refused before any effect; safe to revise
    TRANSIENT_FAILURE,  // failed before dispatch; safe to retry
    UNKNOWN             // dispatched, outcome unconfirmed; reconcile first
}

public record ToolResult(
    Status status,
    boolean verified,           // downstream state checked, not just returned
    Map<String, Object> data,   // structured, not prose only
    String errorCode,
    boolean retryable,          // true only for TRANSIENT_FAILURE
    String operationId,         // copied from ToolCall.idempotencyKey
    String correlationId) {}    // tracing only; never reconciles an action

// ToolTimeoutException is an unchecked transport timeout. The
// adapter is the only path from a ToolCall to a ToolResult. It
// copies the call's idempotency key into operationId on EVERY outcome,
// including a timeout, so an unconfirmed action can always be
// reconciled by that ID downstream. Tools return REJECTED or
// TRANSIENT_FAILURE for confirmed non-execution; they do not throw
// for it. A timeout after dispatch proves neither execution nor
// non-execution, so it becomes UNKNOWN, never FAILED.
public final class ToolAdapter {
    private final AgentTool tool;
    public ToolAdapter(AgentTool tool) { this.tool = tool; }

    public ToolResult execute(ToolCall call, CallerIdentity caller) {
        try {
            ToolResult r = tool.execute(call, caller);
            return new ToolResult(r.status(), r.verified(), r.data(),
                    r.errorCode(), r.retryable(),
                    call.idempotencyKey(),  // operationId
                    call.traceId());        // correlationId, tracing only
        } catch (ToolTimeoutException e) {
            return new ToolResult(Status.UNKNOWN, false, Map.of(),
                    "TIMEOUT_UNCONFIRMED", false,
                    call.idempotencyKey(), call.traceId());
        }
    }
}
