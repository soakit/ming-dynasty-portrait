# 1-608 global identity rebuild

- Status: accepted
- Selected: 143
- Unrelated-role gate: cosine <= 0.55
- Same-role stage gate: cosine >= 0.5
- Identity floor: 0.191077
- Flat ratio floor: 0.6125
- Edge density ceiling: 0.0833
- Palette ceiling: 20

## Artifacts

- `selected/`: one accepted PNG per base
- `review/final_selected.jpg`: all-selected review sheet
- `reports/final_audit.json`: file and hard-gate evidence
- `reports/selection_pairs.json`: every selected pair
- `manifests/combined_pool.csv`: the complete dated candidate pool
- `reports/combined_measurements.json`: face, identity, embedding and style evidence
- `reports/selection.json`: exact MILP selection report

## Selection evidence

- Exact MILP status: optimal, complete solve
- Candidate pool: 3,059 measured candidates over 143 bases
- Selected hashes: 143 unique SHA-256 values
- Maximum unrelated-role cosine: 0.549391
- Minimum same-role stage cosine: 0.500428
- Cross-role violations: 0
- Stage-continuity violations: 0

Offline production inventory contributed 1,180 previously unmeasured, unique
`1792x1024` candidates. Historical-reset and post-pass rounds contributed the
remaining targeted variants. The final Sun Sui candidate was generated with an
explicit Yang Bo separation lock after the soft MILP proved that this was the
last conflicting role pair.

## No-anchor identity exception

`liu_ji_prime` and `liu_jian_minister_prime` have no measurable identity
anchor: YuNet found no qualifying face in their canonical masters, historical
crops, web references, legacy figures, or generated fallback anchors. They are
recorded in `identity_optional_bases` and still must pass exactly one face,
the full style envelope, all unrelated-role gates, and all same-role stage
gates. Their identity remains a manual visual-review item.

## Provider and retries

The candidate pool combines preserved `ainc-image` and `new-api-image` rounds.
Transient provider TLS failures during later secondary generation were recorded
in `generation/*state.jsonl`; completed images were reused by content hash and
no failed response entered the measurement pool. The final accepted set depends
only on the measured files listed in `combined_pool.csv`.

## Manual review boundary

The automated gates prove face count, file geometry, identity threshold where
measurable, style envelope, unrelated-role cosine, same-role stage cosine, hash
uniqueness, and scope completeness. They do not replace human approval of
historical likeness, costume accuracy, or the two no-anchor exceptions. Review
`review/final_selected.jpg` before installing these files as canonical release
assets.

## Reproduction

```powershell
py -3 scripts/select_identity_rebuild_candidates.py `
  --manifest productions/609_identity_global_rebuild_20261208/manifests/combined_pool.csv `
  --output productions/609_identity_global_rebuild_20261208/reports/combined_measurements.json `
  --selection-report productions/609_identity_global_rebuild_20261208/reports/selection.json `
  --identity-optional-base liu_ji_prime `
  --identity-optional-base liu_jian_minister_prime

py -3 scripts/build_1_608_identity_rebuild.py --finalize --selection productions/609_identity_global_rebuild_20261208/reports/selection.json --measurements productions/609_identity_global_rebuild_20261208/reports/combined_measurements.json
```

The checked-in `selection.json` is the optimized MILP result. Its independent
finalization audit is `reports/final_audit.json`.
