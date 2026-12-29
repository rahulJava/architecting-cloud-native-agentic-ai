def propose_action(alert, hypothesis, runbook):
    action = runbook.bind(
        target=alert.service,
        region=alert.region,
        max_instances=2,
        # The operation ID must name the full target. Omitting region,
            # service, or parameters lets two regions share one ID, so
            # the second region's action is deduplicated away as a retry.
            operation_id=hashlib.sha256(
                f"{alert.id}:{alert.service}:{alert.region}:"
                f"{runbook.version}:max_instances=2".encode()
            ).hexdigest(),
    )
    decision = policy.evaluate(action, evidence=hypothesis.evidence)
    if decision.requires_approval:
        return approval_queue.submit(action, decision.reasons)
    if not decision.allowed:
        return ActionRejected(decision.reasons)
    return executor.run_idempotent(action)
