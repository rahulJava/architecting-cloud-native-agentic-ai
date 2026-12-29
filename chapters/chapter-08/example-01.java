Answer ask(Principal principal, String question) {
    Policy policy = policyService.resolve(principal);      // deterministic, deny by default
    RetrievalConstraints c = policy.toConstraints();       // tenant, ACLs, classification
    List<Passage> passages = search.query(question, c);    // filter inside the index
    if (passages.isEmpty()) {
        // Refusals are audited too: an unrecorded empty result cannot be
        // distinguished later from a policy error or a probing attempt.
        audit.recordRefusal(principal, policy.version(), c, "insufficient_evidence");
        return Answer.insufficientEvidence();
    }
    Draft draft = model.generate(question, passages);      // retrieved text is data only
    validators.requireCitationsFrom(draft, passages);      // deterministic output checks
    audit.record(principal, policy.version(), passages, draft);
    return draft.toAnswer();
}
