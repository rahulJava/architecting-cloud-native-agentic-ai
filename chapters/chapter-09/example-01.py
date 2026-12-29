def assess_sentinel_evidence(screenshot, approval_scan, voice_note, principal):
    chart = vision.extract_chart(screenshot)       # service, region, values
    approval = documents.extract(approval_scan)    # change id, window
    transcript = speech.transcribe(voice_note)     # per-segment confidence
    facts = [chart, approval, transcript]
    if any(f.confidence < 0.8 for f in facts):
        return escalate("low perception confidence", facts)
    # Cross-modal agreement is checked, not assumed. If the screenshot
    # and the voice note name different regions or services, neither
    # wins by fluency: the conflict goes back for clarification and
    # no proposal is built on contested evidence.
    if transcript.region != chart.region or transcript.service != chart.service:
        return ask_clarification(
            f"region/service conflict: screenshot says "
            f"{chart.service}/{chart.region}, voice note says "
            f"{transcript.service}/{transcript.region}", facts)
    incident = lookup_incident(service=chart.service,
                               region=chart.region,
                               principal=principal)  # authorized read
    if incident is None or incident.change_id != approval.change_id:
        return ask_clarification("evidence does not match incident")
    if chart.captured_at < incident.started_at:
        return ask_clarification("screenshot predates the incident")
    return propose(chart, approval, transcript, incident,
                   cite_evidence=True)
