def retrieve(query, principal, filters, as_of, max_staleness, k=8):
    # principal: authenticated caller; tenant, groups, clearance come
    # from the identity system, never from the request.
    rewritten = rewrite_standalone(query)          # preserve identifiers verbatim
    # Trusted fields are applied LAST; reserved keys are rejected.
    # Caller filters can never override tenant, ACL, or clearance.
    reserved = {"tenant_id", "acl", "classification",
                "valid_at", "updated_after", "superseded"}
    if reserved & filters.keys():
        raise ValueError("filters may not set reserved security fields")
    hard = {**filters,
            "tenant_id": principal.tenant_id,
            "acl": principal.groups,
            "classification_max": principal.clearance,
            # Freshness is a hard filter inside the index, applied
            # before the k=50 truncation in each index, so stale or
            # superseded chunks cannot fill the candidate budget and
            # push fresh evidence below the cut. An index unable to
            # filter before truncating must over-fetch until it has
            # enough eligible candidates, never slice then filter.
            "valid_at": as_of,
            "updated_after": as_of - max_staleness,
            "superseded": False}
    dense = vector_index.search(embed(rewritten), filter=hard, k=50)
    lexical = bm25_index.search(rewritten, filter=hard, k=50)
    # Recheck on the merged pool, before the [:40] truncation.
    candidates = [c for c in reciprocal_rank_fusion(dense, lexical)
                  if c.fresh_enough(as_of, max_staleness)][:40]
    reranked = cross_encoder.rerank(rewritten, candidates)
    return [c for c in reranked if c.score >= MIN_SCORE][:k]
