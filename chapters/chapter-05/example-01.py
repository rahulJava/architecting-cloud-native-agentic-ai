def guard_autonomy(agent, window):
    sli = metrics.task_success(agent, window)
    unsafe = metrics.unsafe_attempts(agent, window)
    if unsafe > 0 or sli < agent.min_success:
        policy.require_approval(agent, writes=True)
        alerts.notify(agent.owner, "autonomy reduced", sli=sli)
    return policy.current_mode(agent)
