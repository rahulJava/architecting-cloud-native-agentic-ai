// Illustrative pseudocode only: two bounded, permission- and
// time-filtered lookups. Every node AND every relationship traversed
// passes tenant, visibility, classification, and validity checks at
// the requested time, $as_of. A restricted relationship yields no
// path at all, even when both endpoint nodes are visible.
// Lookup 1: S-481 depends on D-9; policy P-17 governs D-9.
MATCH (s:Service {id: "S-481"})-[r1:DEPENDS_ON]->(d)
      -[r2:GOVERNED_BY]->(p)
WHERE s.tenant = $tenant AND d.tenant = $tenant
  AND p.tenant = $tenant
  AND r1.tenant = $tenant AND r2.tenant = $tenant
  AND s.classification <= $clearance
  AND d.classification <= $clearance
  AND p.classification <= $clearance
  AND r1.classification <= $clearance
  AND r2.classification <= $clearance
  AND $operator IN s.visible_to AND $operator IN d.visible_to
  AND $operator IN p.visible_to
  AND $operator IN r1.visible_to AND $operator IN r2.visible_to
  AND s.valid_from <= $as_of
  AND (s.valid_to IS NULL OR s.valid_to > $as_of)
  AND d.valid_from <= $as_of
  AND (d.valid_to IS NULL OR d.valid_to > $as_of)
  AND p.valid_from <= $as_of
  AND (p.valid_to IS NULL OR p.valid_to > $as_of)
  AND r1.valid_from <= $as_of
  AND (r1.valid_to IS NULL OR r1.valid_to > $as_of)
  AND r2.valid_from <= $as_of
  AND (r2.valid_to IS NULL OR r2.valid_to > $as_of)
RETURN s.id, type(r1), d.id, type(r2), p.id,
       r1.source AS provenance_1, r2.source AS provenance_2
LIMIT 25

// Lookup 2: S-481 uses runbook R-118; R-118 supersedes R-112.
// The superseded runbook is returned as history, never as current.
MATCH (s:Service {id: "S-481"})-[r1:MITIGATED_BY]->(cur)
      -[r2:SUPERSEDES]->(old)
WHERE s.tenant = $tenant AND cur.tenant = $tenant
  AND old.tenant = $tenant
  AND r1.tenant = $tenant AND r2.tenant = $tenant
  AND s.classification <= $clearance
  AND cur.classification <= $clearance
  AND old.classification <= $clearance
  AND r1.classification <= $clearance
  AND r2.classification <= $clearance
  AND $operator IN s.visible_to AND $operator IN cur.visible_to
  AND $operator IN old.visible_to
  AND $operator IN r1.visible_to AND $operator IN r2.visible_to
  AND s.valid_from <= $as_of
  AND (s.valid_to IS NULL OR s.valid_to > $as_of)
  AND cur.valid_from <= $as_of
  AND (cur.valid_to IS NULL OR cur.valid_to > $as_of)
  // The superseded node is history: it must have existed by $as_of,
  // but its currency has ended, so no valid_to check applies to it.
  AND old.valid_from <= $as_of
  AND r1.valid_from <= $as_of
  AND (r1.valid_to IS NULL OR r1.valid_to > $as_of)
  // The SUPERSEDES edge itself must be in effect at $as_of, end
  // exclusive: before it begins, or at/after it ends, this lookup
  // returns no history row.
  AND r2.valid_from <= $as_of
  AND (r2.valid_to IS NULL OR r2.valid_to > $as_of)
RETURN s.id, type(r1), cur.id, type(r2), old.id,
       'current' AS cur_role, 'superseded_history' AS old_role,
       r1.source AS provenance_1, r2.source AS provenance_2
LIMIT 25
