// HumanTwin KG v5 - 12 read-only example queries.
// Run them all with:  python run_queries.py   (results are saved to results/query_results.json)
// Each block starts with a "// Qnn |" line: id | what it shows | expected outcome.
// These queries read the graph only. None of them creates, changes or deletes data.

// Q01 | Food identity: an ordinary food name resolves to a FoodOn term | at least 1 row
MATCH (a:Alias)-[r:FOOD_ALIAS]->(f:Food)
WHERE a.key = 'rice'
RETURN f.id, f.name, r.priority, r.mapping_scope
ORDER BY r.priority;

// Q02 | Food identity: an Arabic name reaches the same FoodOn term through a team-curated alias | 1 row
MATCH (a:Alias)-[r:FOOD_ALIAS]->(f:Food)
WHERE a.key = 'أرز'
RETURN f.id, f.name, r.priority, r.mapping_scope;

// Q03 | Ingredient to allergen: tahini is mapped to the Sesame group (team-curated, FDA reference) | 1 row
MATCH (f:Food {id:'FOODON_00003855'})-[r:HAS_ALLERGEN]->(a:Allergen)
RETURN f.name, a.name, r.source_url, r.review_status;

// Q04 | All explicit allergen mappings, with source link and review status | 14 rows
MATCH (f:Food)-[r:HAS_ALLERGEN]->(a:Allergen)
RETURN a.name, f.id, f.name, r.review_status
ORDER BY a.name, f.name;

// Q05 | Food-drug study evidence: grapefruit + simvastatin, human, not quarantined | 2 rows
MATCH (f:Food)-[:FOOD_STUDY]->(s:Study)-[:STUDY_DRUG]->(d:Drug)
WHERE lower(f.name) = 'grapefruit' AND lower(d.name) = 'simvastatin'
  AND s.human = true AND s.quarantined = false
RETURN s.id, s.properties
ORDER BY s.id;

// Q06 | Nothing found: rice + simvastatin has no human-study record (a query result, never "safe") | 0 rows
MATCH (f:Food)-[:FOOD_STUDY]->(s:Study)-[:STUDY_DRUG]->(d:Drug)
WHERE lower(f.name) = 'rice' AND lower(d.name) = 'simvastatin'
  AND s.human = true AND s.quarantined = false
RETURN s.id, s.properties;

// Q07 | Conflicting evidence: grapefruit + atorvastatin records carry different DDID effect labels | at least 2 distinct labels
MATCH (f:Food)-[:FOOD_STUDY]->(s:Study)-[:STUDY_DRUG]->(d:Drug)
WHERE lower(f.name) = 'grapefruit' AND lower(d.name) = 'atorvastatin'
  AND s.human = true AND s.quarantined = false
RETURN s.id, s.properties
ORDER BY s.id;

// Q08 | Quarantined source rows: kept for inspection, excluded from normal results | 4 rows
MATCH (f:Food)-[:FOOD_STUDY]->(s:Study)-[:STUDY_DRUG]->(d:Drug)
WHERE s.quarantined = true
RETURN f.name, d.name, s.id, s.properties
ORDER BY s.id;

// Q09 | Product options: a generic name lists exact labelled products; none is chosen automatically | at least 1 row
MATCH (d:Drug)-[:HAS_PRODUCT]->(p:Product)
WHERE lower(d.name) = 'metformin'
RETURN p.set_id, p.title, p.formulation, p.effective_time
ORDER BY p.title, p.set_id;

// Q10 | Product-specific label evidence: exact metformin ER product -> timing rule -> source passage | at least 1 row
MATCH (p:Product)-[:HAS_RULE]->(r:TimingRule)-[:SUPPORTED_BY]->(s:Statement)
WHERE p.set_id = '014f2a32-8440-4d0c-8f5d-c4b3a49e0dec'
RETURN p.title, r.kind, r.review_status, s.section, s.text;

// Q11 | Timing rules: every normalised rule is still waiting for clinical review | 7 rows (one per rule kind)
MATCH (r:TimingRule)
RETURN r.kind, r.review_status, count(*) AS records
ORDER BY r.kind;

// Q12 | Provenance: how many imported nodes each source supplies | 3 rows
MATCH (n)-[:FOOD_SOURCE|STUDY_SOURCE|PRODUCT_SOURCE]->(src:Source)
RETURN src.id, count(*) AS nodes
ORDER BY src.id;
