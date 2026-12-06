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

## Transport Incident

Symptom: repeated `unexpected status 413 Payload Too Large` while continuing
the remediation workflow.

Failed endpoint: `http://127.0.0.1:57321/v1/responses`.

Upstream: supplier `deepseek-flash`, `chatCompletions`.

Project image API involved: no. Generation logs contain no HTTP 413 from the
New API image endpoint.

Evidence: the local endpoint is served by `codex-plus-plus.exe --autostart`; the
failure is an nginx body-limit response before project tools run. A clean visual
review child also failed before project work with the separate upstream protocol
error `reasoning_content in thinking mode must be passed back to the API`.

Root cause: the local Codex++ model proxy replayed oversized conversation
history, including inline image payloads, to the upstream gateway. The visual
review child failure is a second, upstream protocol incompatibility and is not
an image-generation failure.

Containment: no image previews or data URLs were added to the main thread. All
image work used file paths, manifests, state logs, dimensions, hashes, SFace
embeddings, YuNet face counts, and local metadata-only checks.

Recovery: generation continued through the project image API while the main
thread avoided replaying image bytes. If the local proxy returns 413 again,
continue in a fresh thread from the plan, manifests, candidates, reports, and
state files in this repository rather than retrying the contaminated history.

## Remediation v3 Result

Production output:
`D:\workspace\ming-dynasty-portrait\productions\identity_head_remediation_1_608_v3`

The final run generated all 91 requested identity/stage candidates with
`gpt-image-2.6-flare`; one real second-face result was regenerated and replaced.
The approved style input is a single background-only crop with no detectable
face:

`assets/character_heads/_style_boards/609_style_reference_background_only.png`

Validation:

- 91/91 files valid PNGs with recorded dimensions and SHA-256 hashes
- face gate: 82 one-face, 9 nested-duplicate warnings, 0 confirmed multi-face
- full-cast audit: 143/143 heads measured, 0 missing
- 49 candidate reference-ranking items require human judgment because SFace is
  being applied across photo-to-illustration media
- 10 stage-continuity pairs require review
- 946 unrelated-head pairs exceed the `0.55` cross-role similarity gate

The candidate batch is therefore rejected by hard gates and was not promoted.
The provider reproduces the requested 609 surface style but collapses unrelated
identities toward a shared face archetype. Do not repeat this model with
prompt-only diversity changes; switch the generation architecture or provider
first.

Reports:

- `remediation_report.json` in the production output
- `audit_proposed_1_608.json` in the production output
- `selected_candidate_face_audit.json` in the production output
- `review/batch_01_candidates.jpg` through `batch_04_candidates.jpg`
- `review/batch_01_reference_pairs.jpg` through
  `batch_04_reference_pairs.jpg`
