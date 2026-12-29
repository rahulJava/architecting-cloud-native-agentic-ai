def retrieve(query, principal, max_age_seconds):
    hits = index.hybrid_search(
        query=query,
        filters={"tenant": principal.tenant, "acl": principal.groups},
        top_k=20,
    )
    fresh = [h for h in hits if age(h.updated_at) <= max_age_seconds]
    return rerank(fresh, query)[:5]  # each hit carries source + version
