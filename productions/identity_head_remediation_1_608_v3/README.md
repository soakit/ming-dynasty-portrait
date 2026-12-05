# Identity Head Remediation v3

Status: **rejected by hard gates; do not promote to canonical assets**

## Scope

- 91 identity/stage candidates across 75 roles
- 4 episode-sized generation batches
- model: `gpt-image-2.6-flare`
- provider: `new-api-image`
- 69 requests used history-plus-style references
- 22 description-mode requests used only the style reference

All 91 requests completed successfully. One candidate, `liu_daxia_prime`, was
regenerated because its first result contained a genuine second face.

## Style Reference

The approved style reference is:

`D:\workspace\tools\ming\assets\character_heads\_style_boards\609_style_reference_background_only.png`

It is a single background-only crop from the 609 style sample, contains zero
detectable faces, and prevents the model from copying the style sample's
identity. Portrait-bearing and collage style references were rejected after
controlled pilots produced stronger identity contamination or extra faces.

## Validation

- candidate files: 91
- metadata and SHA-256 records: 91
- manifest validation: 91/91 valid PNGs
- output dimensions: 1659x948 or 1660x948
- face gate: 82 one-face, 9 nested-duplicate warnings, 0 confirmed multi-face
- full-cast audit: 143/143 heads measured

## Blocking Result

The full-cast audit rejects this batch:

- 946 unrelated-head pairs exceed SFace similarity `0.55`
- 49 candidate reference rankings require human judgment across the
  photo-to-illustration domain gap
- 10 stage-continuity pairs require review

The image model reproduces the requested 609 surface style but collapses
unrelated identities into a shared face archetype. This is a generation
architecture limitation, not a crop, manifest, or transport failure.

No canonical assets, canonical manifests, or production figures were
overwritten.

## Review Artifacts

- `remediation_report.json`
- `audit_proposed_1_608.json`
- `selected_candidate_face_audit.json`
- `candidate_metadata.json`
- `review/batch_01_candidates.jpg` through `batch_04_candidates.jpg`
- `review/batch_01_reference_pairs.jpg` through
  `batch_04_reference_pairs.jpg`

The reference-pair sheets show the historical identity crop on the left and the
generated candidate on the right.

## Archived Intermediates

The 755 candidate, selected-copy, proposed-head, duplicate-reference and log
files from v1-v3 were moved out of Git on 2026-12-06 after SHA-256 verification:

`D:\workspace\ming-dynasty-portrait_quarantine\20261206_p0_p1`

The repository-level archive manifest is
`productions/identity_head_remediation_archive_20261206.json`. The reports,
manifests and review sheets remain here as evidence. Historical absolute paths
inside the generated plan and CSV files are provenance, not active runtime
configuration. The historical style reference file is not present in the
current library and must be reacquired and hash-verified before any attempt to
replay this exact run.

## Next Action

Change the generation architecture or provider before another full retry.
Repeating the same model with prompt-only diversity changes is not justified by
the three controlled reference tests and the 946-pair failure.
