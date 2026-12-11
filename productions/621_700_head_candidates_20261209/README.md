# 621-700 Character Head Candidates

- Status: accepted for human review
- Scope: 56 unique stages across 52 roles
- Strict-qualified candidates: 598
- Selected candidates: 168 (`56 x 3`)
- Selected root: `selected_621_700_strict/`
- Unrelated-role gate: cosine <= 0.55
- Same-role stage gate: cosine >= 0.50
- Identity floor: 0.191077
- Style envelope: flat_ratio >= 0.6125, edge_density <= 0.0833, palette_80 <= 20
- Selection: accepted, 168 unique SHA-256 values, minimum score 70.0
- Joint gate: accepted, 0 cross-role violations
- Cross-role maximum: 0.540322
- Same-role stage minimum: 0.512567

## Review

Open `review/selected_621_630.jpg` and
`review/selected_631_700.jpg` for contact review. The selected files are
candidate assets only and do not modify canonical heads, approvals, or release
manifests.

## Evidence

- `reports/qualified_621_700_joint_gate_v1.json`: current joint selection
- `reports/qualified_621_700_measurements_v1.jsonl`: current face and identity measurements
- `reports/high_quality_selection_621_700_strict.json`: selected hashes and scores
- `reports/selection_verification_621_700_strict.json`: independent verification

The earlier 46-stage pilot remains in `selected/` and the legacy `reports/`
files for provenance, but it is superseded by `selected_621_700_strict/`.
