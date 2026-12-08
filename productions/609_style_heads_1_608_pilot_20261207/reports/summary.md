# 1-608 Style Pilot Summary

## Final decision

`blocked_no_feasible_combination`

The 10 user-approved images are preserved as the calibration-positive set. The
30 remote candidates are not a release set and must not be installed.

## Positive-sample calibration

| Metric | Min | Median | Max |
| --- | ---: | ---: | ---: |
| Identity similarity | 0.191077 | 0.412665 | 0.509145 |
| Flat ratio | 0.6125 | 0.71585 | 0.8095 |
| Edge density | 0.0349 | 0.0689 | 0.0833 |
| 80% palette count | 4 | 14.5 | 20 |

Derived pilot thresholds:

- Identity floor: `0.191077`
- Minimum flat ratio: `0.6125`
- Maximum edge density: `0.0833`
- Maximum 80% palette count: `20`

The immutable release gates remain:

- Unrelated roles: cosine similarity `<= 0.55`
- Same-role stages: cosine similarity `>= 0.50`

The approved sample itself contains 43 cross-role pairs, with a maximum
similarity of `0.742911`; 13 pairs exceed the `0.55` release gate. Approval for
this pilot therefore cannot be interpreted as release-contract approval.

## Hard-gate result

- Candidate files measured: 30/30
- Single measurable face: 30/30
- Candidates passing the calibrated style envelope: 25/30
- Candidates passing all pre-selection hard gates: 24/30
- Bases with at least one qualified candidate: 10/10
- Joint combinations evaluated: 3888
- Feasible joint combinations: 0
- Search complete: yes

The closest rejected combination still has:

- 12 cross-role violations
- 0 same-role stage violations
- Minimum identity: `0.191077`
- Highest remaining cross-role similarity: `0.742911`

This diagnostic combination is rejection evidence only. No file was copied to
`feasible_selected/`.

## Outputs

- Positive samples: `selected/`
- Calibration: `reports/calibration.json`
- Full hard-gate audit: `reports/pilot_audit.json`
- Portable Skill manifest: `reports/gate_manifest.json`
- Independent Skill audit: `reports/gate_skill_report.json`

## Next repair scope

Rebuild the identities participating in the remaining cross-role violations,
then rerun both the project audit and the Skill audit. Do not lower either
formal release threshold and do not promote `best_infeasible`.

## Follow-up

The targeted ten-role retry completed on 2026-12-07 and passed the fixed hard
gates. See:

`../609_style_heads_1_608_retry_20261207/reports/summary.md`

That result is accepted for human review only and is still not a production
approval.
