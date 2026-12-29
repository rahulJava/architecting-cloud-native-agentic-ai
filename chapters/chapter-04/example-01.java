record RunBudget(int maxSteps, Duration deadline, long maxTokens) {}

StepResult execute(RunId run, ToolCall call, RunBudget budget) {
    policy.authorize(run, call);              // server-side, never model-trusted
    var key = idempotencyKey(run, call);
    // Claim the key atomically BEFORE any side effect. A check-then-act
    // sequence (exists, execute, record) still duplicates work if the
    // process crashes between executing and recording.
    Claim claim = ledger.claim(key, call);    // insert-if-absent, unique key
    if (!claim.acquired()) return ledger.awaitResult(key);
    try {
        // The downstream tool must honor the same key, so a retry after
        // an unknown outcome is deduplicated where the effect happens.
        var result = sandbox.invoke(call.withIdempotencyKey(key), timeoutFor(call));
        ledger.complete(key, result);
        return result;
    } catch (UnknownOutcome e) {
        ledger.markUnknown(key);              // reconcile, never blind-retry
        throw e;
    }
}
