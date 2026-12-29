def retrieve(query, user, as_of, max_staleness):
    # Hard filters are evaluated INSIDE each index, before that index
    # truncates to k. So k=50 means the 50 best candidates that already
    # pass tenant, ACL, and freshness -- not the 50 best overall, with
    # stale or unauthorized ones removed afterwards. An index that
    # cannot make that guarantee must over-fetch in batches until it
    # has enough eligible candidates or the eligible set is exhausted;
    # it must never slice first and filter second.
    filters = {"tenant": user.tenant, "acl": user.groups,
               "valid_at": as_of,
               "updated_after": as_of - max_staleness,
               "superseded": False}
    lexical = bm25.search(query, filters, k=50)
    dense = vectors.search(embed(query), filters, k=50)
    candidates = merge(lexical, dense)
    # Defence in depth, not the primary control: recheck freshness on
    # the merged pool before the reranker's top-k cut, in case a source
    # changed between indexing and query time.
    fresh = [c for c in candidates
             if c.fresh_enough(as_of, max_staleness)]
    ranked = reranker.rank(query, fresh)[:8]
    return [with_provenance(c) for c in ranked]
