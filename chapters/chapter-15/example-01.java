public AgentResult proposeNextStep(TaskContext context) {
    var scoped = contextAssembler.build(context, DataPolicy.MINIMAL);
    var proposal = agent.run(scoped, tools.readOnly());
    validator.requireGrounded(proposal, scoped.sources());
    if (proposal.requiresWrite()) {
        return approvals.request(proposal, context.user());
    }
    return AgentResult.draft(proposal);
}
