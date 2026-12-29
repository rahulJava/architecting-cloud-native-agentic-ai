public AgentResult run(Task task) {
    Budget budget = budgets.reserve(task.tenantId(), task.maxCost());
    WorkflowState state = store.loadOrCreate(task.id());
    while (!state.isComplete() && state.steps() < MAX_STEPS) {
        ModelDecision decision = modelGateway.decide(state, budget);
        ToolResult result = toolGateway.executeAuthorized(
            task.principal(), decision.toolCall(), state.idempotencyKey());
        state = store.appendStep(state, decision, result);
    }
    return AgentResult.from(state);
}
