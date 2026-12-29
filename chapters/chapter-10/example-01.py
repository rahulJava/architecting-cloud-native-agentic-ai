def graph_context(request, user):
    entities = resolve_entities(request.text, tenant=user.tenant)
    evidence = []
    for entity in entities:
        paths = traverse(
            start=entity.id,
            relations=request.relevant_relations,
            max_depth=2,
            max_fanout=25,
            visible_to=user,
            valid_at=request.as_of,
        )
        evidence.extend(to_cited_statements(paths))
    # Same visibility rules as graph traversal: tenant alone would let
    # documents leak what the graph correctly hid.
    documents = vector_search(
        request.text,
        filter={"tenant_id": user.tenant, "acl": user.groups,
                "classification_max": user.clearance,
                "valid_at": request.as_of}, limit=5)
    return merge_and_deduplicate(evidence, documents)
