# 621-700 Character Head Candidates

Date: 2026-12-09

## Current strict delivery

The current delivery supersedes the earlier 46-stage pilot below.

- Episodes: `621-700`
- Unique person stages: `56`
- Roles: `52`
- Strict-qualified pool: `598`
- Selected candidates: `168` (`56 x 3`)
- Selected root:
  `productions/621_700_head_candidates_20261209/selected_621_700_strict/`
- Selection report:
  `productions/621_700_head_candidates_20261209/reports/high_quality_selection_621_700_strict.json`
- Joint report:
  `productions/621_700_head_candidates_20261209/reports/qualified_621_700_joint_gate_v1.json`
- Verification report:
  `productions/621_700_head_candidates_20261209/reports/selection_verification_621_700_strict.json`

Final gates:

- Status: `accepted`
- Verification issues: `0`
- Unique SHA-256: `168`
- Minimum score: `70.0`
- Median score: `87.5`
- Maximum score: `97.7`
- Cross-role violations: `0`
- Maximum unrelated-role cosine: `0.540322`
- Minimum same-role stage cosine: `0.512567`

The review page contains `61` head cards for this range because two character
libraries produce five duplicate cards. The unique delivery scope is `56`
stages. The single `待定稿 1` in the UI belongs to the whole-body tab; it is not
the head-candidate count. Head cards remain pending until a human explicitly
finalizes one candidate.

## Historical 46-stage pilot

### Scope

- Episodes: `621-700`
- Material identity stages: `46`
- Roles: `43`
- Candidate production:
  `productions/621_700_head_candidates_20261209/`
- Selected review assets:
  `productions/621_700_head_candidates_20261209/selected/`
- Contact sheet:
  `productions/621_700_head_candidates_20261209/review/final_selected.jpg`

The scope comes from the authoritative waves `621_630` and `631_700` in
`productions/609_882_head_candidates_20261206/plan.json`.

## Fixed Rules

- Canvas: PNG `1792x1024`
- Exactly one measurable face
- Face area: at least `4096` pixels
- Identity floor for measurable anchors: `0.191077`
- Unrelated-role cosine: at most `0.55`
- Same-role stage cosine: at least `0.50`
- Flat ratio: at least `0.6125`
- Edge density: at most `0.0833`
- 80% palette count: at most `20`
- Selection requires unique SHA-256 values and an exact 46/46 scope

Description-mode identities use only
`assets/style/609_final_style_board_no_face.png`. They are recorded as
identity-optional when no measurable face anchor exists; all remaining hard
gates still apply.

## Production Rounds

| Round | Candidates | Purpose |
|---|---:|---|
| Base variants | 138 | Geometry, balanced, and stylized treatment for every stage |
| Historical single-reference | 46 | Preserve historical facial geometry with one exact source reference |
| Targeted conflict rebuild | 48 | Four identity-separation variants for the first infeasible core |
| Face-scale variants | 192 | Narrow, broad, tall, and compact variants from qualified conflict sources |
| Total new candidates | 424 | |

Existing approved-style and prior candidate assets were also included without
being moved. The final candidate pool contained 704 unique PNG files:

| Pool result | Count |
|---|---:|
| Candidate files | 704 |
| Eligible after face, identity, and style gates | 602 |
| Selected stages | 46 |
| Selected from this production round | 14 |
| Selected from preserved existing candidates | 32 |

Every selected output is hash-unique. The final MILP model contained 24,946
pairwise constraints and returned a complete infeasible/feasible proof rather
than relying on a truncated search.

## Final Gates

- Status: `accepted`
- Selected: `46/46`
- Cross-role violations: `0`
- Stage-continuity violations: `0`
- Maximum unrelated-role cosine: `0.5481167435646057`
- Minimum same-role stage cosine: `0.5072797536849976`
- Measurable selected identities: `16`
- Minimum measurable identity: `0.401413`
- Median measurable identity: `0.660086`
- Identity-optional stages: `30`

The identity-optional list contains description-mode project designs and seven
historical crops whose source anchors were not measurable by YuNet. The exact
reasons are in `reports/identity_optional_report.json`.

## Provider Recovery

The primary `new-api-image` GPT Image channel produced valid candidates. A
Muse fallback was tested but returned `1659x948`, so those outputs were rejected
by the fixed canvas gate rather than accepted through upscaling. The AINC
single-reference experiment returned an expired-key `403` and contributed no
images. The final accepted pool therefore contains only files that passed the
actual `1792x1024` check.

All generation state files remain under `generation/` for audit. Failed
requests never entered the candidate pool.

## Artifacts

- `plan.json`: 46-stage scope and all planned prompts
- `manifests/round1.csv`: 138 base variant requests
- `manifests/round2_single_ref_history.csv`: 46 historical reference requests
- `manifests/round3_conflict.csv`: 48 targeted conflict requests
- `reports/candidate_pool.json`: 704-file source inventory and exclusions
- `reports/measurements.json`: face, embedding, and style evidence
- `reports/selection.json`: eligible counts and MILP result
- `reports/final_audit.json`: selected paths, hashes, and final metrics
- `reports/selection_pairs.json`: every selected identity pair
- `reports/warp_round.json`: source-to-warp provenance

## Reproduction

```powershell
py -3 scripts\build_621_700_head_candidates.py plan
py -3 scripts\build_621_700_head_candidates.py pool
py -3 scripts\build_621_700_head_candidates.py select
py -3 scripts\build_621_700_head_candidates.py finalize `
  --selection productions\621_700_head_candidates_20261209\reports\selection.json `
  --measurements productions\621_700_head_candidates_20261209\reports\measurements.json
```

Review is available through the existing head-review workspace. The source
label `621-700 本轮` points at the 424 new candidate files.

## Review Boundary

The automated gates prove technical and identity-distinctness properties. They
do not replace human approval of historical likeness, costume accuracy, or
project-specific visual intent. The selected directory is candidate-only and
does not modify canonical assets, release approvals, or the release manifest.
