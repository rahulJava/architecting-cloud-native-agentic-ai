// Escalate only when the pattern is meaningful; let streams count.
// The windowed aggregate is a KTable keyed by Windowed<String>, not a
// stream of accounts, so convert and re-key before publishing.
KTable<Windowed<String>, IncidentWindow> incidents = stream.groupByKey()
    .windowedBy(TimeWindows.ofSizeWithNoGrace(Duration.ofMinutes(5)))
    .aggregate(IncidentWindow::empty, IncidentWindow::add);

incidents.toStream()
    .filter((windowed, window) -> window.errorEvents() >= 25
            && window.distinctDependents() > 1)
    // Carry the full trigger identity through re-keying: service,
    // region, and window start. Dropping region or window start here
    // would collapse distinct investigations into one.
    .selectKey((windowed, window) -> window.serviceId() + "|"
            + window.region() + "|" + windowed.window().start())
    .to("agent-incidents", Produced.with(Serdes.String(), incidentSerde));
