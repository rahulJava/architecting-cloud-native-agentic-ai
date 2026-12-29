dashboard = Dashboard(
    title="Platform health",
    sections=[
        Section("Customer impact", panels=[
            success_rate(by=["region", "journey"]),
            latency_percentiles([50, 95, 99]),
            slo_burn_rate(window="1h"),
        ]),
        Section("Scope", panels=[
            affected_service_region_and_comparison_region(),
            success_rate(by=["region", "service", "model_version"]),
            change_annotations(),  # deploys, flags, index rebuilds
        ]),
        Section("Diagnosis", panels=[
            dependency_errors(),
            queue_age(),
            retrieval_index_lag(),
        ]),
        Section("Agent quality", panels=[
            task_success_rate(by=["task_type", "model_version"]),
            override_and_correction_rate(),
            abstention_and_escalation_rate(),
            cost_per_successful_task(),
            guardrail_interventions(by=["type"]),
            retrieval_freshness_and_citation_validity(),
        ]),
    ],
    freshness_required_seconds=60,
)
