# 1-608 Ten-Role Retry Summary

## Decision

`accepted_for_human_review`

The final ten-candidate set passes every deterministic technical gate:
single face, calibrated identity floor, calibrated style envelope, cross-role
similarity, and same-role stage continuity. This is not production approval.

## Final metrics

| Gate | Result |
| --- | ---: |
| Selected roles | 10/10 |
| Search combinations | 157464 |
| Search complete | true |
| Minimum identity | 0.202567 |
| Maximum cross-role similarity | 0.549094 |
| Median cross-role similarity | 0.374966 |
| Minimum same-role stage similarity | 0.580662 |
| Median same-role stage similarity | 0.625531 |

The closest remaining cross-role pair is the deterministic Zhang Fu local
geometry adjustment against the selected Zhu Di candidate. It passes at
`0.549094 < 0.55`.

## Selection

- `zhu_yuanzhang_monk`: second-round `stylized`
- `zhu_yuanzhang_emperor`: second-round `geometry`
- `zhu_di_emperor`: second-round `balanced`
- `zhu_zhanji_prince`: second-round `stylized`
- `yu_qian_prime`: third-round `balanced`
- `zhang_fu_prime`: third-round `geometry` with deterministic local warp
- `wang_shouren_general`: second-round `stylized`
- `wang_shouren_philosopher`: second-round `balanced`
- `zhang_jing_prime`: fourth-round `geometry`
- `tang_yin_prime`: second-round `balanced`

## Evidence

- `reports/gate_manifest_final.json`: 10 positives, 41 measured candidates
- `reports/gate_skill_final.json`: accepted joint search and copied hashes
- `reports/final_selection_pairs.json`: complete pairwise evidence
- `review/final_selected.jpg`: 10-role human review sheet

## Boundary

Do not promote the selected files to formal assets or a release manifest until
human visual approval is recorded through the repository approval contract.
