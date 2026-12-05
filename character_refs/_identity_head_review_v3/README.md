# 609 Identity Head Review V3

This package contains the human-approved identity head per character. It does
not contain expression stages or full-body figures. The selected files are now
installed as the canonical 609 identity heads.

## Review Sheet

- Contact sheet: `head_review_contact.jpg`
- Machine report: `head_review.json`
- Selected heads: `selected/`
- Policy: `../../docs/IDENTITY_STAGE_AND_DIFFERENTIATION_POLICY.md`

## Historical-Reference Identities

| Character | Candidate | Source ranking | Status |
| --- | --- | --- | --- |
| Yan Song | `yan_song_c05` | Yan Song is top-1; similarity `0.437`; margin `0.072` | reference check passed |
| Zhang Cong | `zhang_cong_c06` | Zhang Cong is top-1; similarity `0.365`; margin `0.065` | reference check passed |
| Jiajing | `jiajing_c03` | Jiajing similarity `0.318`; automated ranking prefers Yan Song | human review required |

The Jiajing source is a painting with a small face and different rendering
medium. SFace does not rank the stylized conversion first, although the
generated head preserves the long narrow face, high forehead, narrow eyes,
thin moustache, pointed goatee, black imperial cap, and yellow robe. This image
must be judged visually against the official portrait before approval.

## Description-Based Identities

| Character | Candidate | Required identity cues |
| --- | --- | --- |
| Yan Shifan | `yan_shifan_c01` | broad obese round face, short neck, one blind eye, one cunning eye |
| Lu Bing | `lu_bing_c02` | severe square jaw, straight brows, deep-set watchful eyes |
| Xia Yan | `xia_yan_c04` | long rectangular face, strong brow ridge, direct gaze, grey beard |
| Zeng Xian | `zeng_xian_c03` | lean rectangular face, wide-set eyes, frontier discipline |
| Qiu Luan | `chou_luan_c02` | soft heavy jowls, small smug half-lidded eyes, broad flat nose, both eyes sighted |

## Current Gate Result

- Eight unrelated identities are present.
- Maximum unrelated pairwise similarity: `0.5448`, below the `0.55` limit.
- No face-patch or cutout compositing was used.
- Automated status is `review_required` only because of the Jiajing
  cross-medium reference ranking.

## Approval

The eight heads were approved on 2026-12-05 and installed under
`assets/character_heads/`. Jiajing was approved through visual comparison
against the official portrait; the retained SFace warning remains documented
above.
