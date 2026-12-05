# Unified Character Head Audit

Date: 2026-12-05

## Sub-Agent Error

The three child agents failed before doing project work. Their upstream model
`deepseek-flash` returned HTTP 400 with:

`reasoning_content in thinking mode must be passed back to the API`

The same channel also omitted the long task payload, so each child reported
that it had no task. This was a model-protocol failure, not an image-API or
project-script failure. A New API image pilot was run separately and succeeded.

## Unified Gates

- exactly one usable face
- unrelated roles: pairwise SFace similarity `<= 0.55`
- adjacent same-person stages: similarity `>= 0.60`
- distant same-person stages: similarity `>= 0.50`
- reliable A references: target reference must rank first
- B/C references: human review required
- D/E identities: structured identity card and no-reference distinctness gate
- existing images are retained unless a human approves replacement
- no face cutting, warping, feathering, patch compositing, or pasting

## 1-608 Result

The existing 143 heads were retained and audited. Nothing was overwritten.

- roles: 127
- expected and measured heads: 143
- missing heads: 0
- flagged heads: 91 across 75 roles
- cross-role pairs above `0.55`: 52
- stage-continuity failures: 21
- reference-ranking failures: 49
- multiple-detection warnings: 12
- maximum unrelated pair: `liang_fang_prime` <> `zhu_gaochi_prime`, `0.7068`
- maximum stage problem example: `zhu_di_elder` <> `zhu_di_emperor`, `0.2928`

The 12 multiple-detection warnings require visual triage. Several are nested
detections of the same face rather than an actual second person, but they cannot
be silently accepted under the unified one-face rule.

Reports:

- `character_refs/_unified_head_audit_1_608.json`
- `character_refs/_unified_head_audit_1_608_contact_01.jpg`
- `character_refs/_unified_head_audit_1_608_contact_02.jpg`
- `character_refs/_unified_head_audit_1_608_contact_03.jpg`
- `character_refs/_unified_head_audit_1_608_contact_04.jpg`

## Non-609 Result

The existing non-609 heads were audited with the same gates. Nothing was
overwritten and no full-body figures were created.

- expected heads from the current character bible: 149
- measured existing heads: 124
- missing heads: 25
- cross-role pairs above `0.55`: 1473
- stage-continuity failures: 2
- reference-ranking failures: 12
- multiple-detection warnings: 0
- maximum unrelated pair: `daishan_prime` <> `gao_gong_prime`, `0.7882`
- fully passing measured non-609 roles: 4

The four passing measured roles are Jingwen, Longqing, Wang An, and Wang Dachen.
The 1473 cross-role violations show systemic visual homogenization in the
existing non-609 batch. This is not a small missing-image problem; replacing
only the 25 missing files would preserve the same identity-collision problem.

Reports:

- `character_refs/_unified_head_audit_non609.json`
- `character_refs/_unified_head_audit_non609_contact_01.jpg`
- `character_refs/_unified_head_audit_non609_contact_02.jpg`
- `character_refs/_unified_head_audit_non609_contact_03.jpg`
- `character_refs/_unified_head_audit_non609_contact_04.jpg`
- `character_refs/_unified_head_audit_non609_contact_05.jpg`
- `character_refs/_unified_head_audit_non609_contact_06.jpg`

## API Pilot

The New API pilot generated one Xu Jie head with `gpt-image-2.6`:

`tmp/non609_api_pilot/xu_jie_prime_c01.png`

The request succeeded, but the result is not approved. The full-body source
portrait makes the face too small for reliable geometry preservation. Batch
generation must first create dedicated head crops from each source portrait and
use the crop as the identity reference. The generated pilot was not installed.

## Required Next Action

1. Build dedicated head-reference crops for A/B/C portraits.
2. Rebuild non-609 heads in episode-sized batches using one candidate per
   identity/stage, then generate targeted replacements for failures.
3. Rebuild only flagged 1-608 heads; do not replace passing heads.
4. For stage families, generate a master first and derive adjacent stages with
   geometry locks.
5. Re-run this audit until all hard gates pass or remaining cases are explicitly
   marked for human review.
