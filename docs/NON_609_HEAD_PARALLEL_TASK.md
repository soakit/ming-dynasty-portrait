# Non-609 Identity Head Rebuild and Unified Verification

## Objective

Complete identity-head review packages for every character whose first episode
is later than 609, and verify the existing 1-608 heads under the same rules.
Do not overwrite canonical production assets and do not generate full-body
figures in this phase.

The 1-608 images are not automatically rejected or rebuilt. They must be
checked with the same identity, reference, stage-continuity, distinctness, and
face-compositing gates. Only failures are repaired.

## Repositories

- Source and policy: `D:\workspace\ming-dynasty-portrait`
- Production target: `D:\workspace\ming-dynasty-portrait`
- Downstream consumer: `D:\workspace\tools\ming` read-only through the release manifest
- Character bible: `character_refs/_character_bible.json`
- Structured no-reference cards:
  `character_refs/_identity_cards.json`
- Reliable-reference manifest:
  `character_refs/preferred_refs/_manifest.json`
- Existing 1-608 report:
  `character_refs/_character_heads_1_608_report.json`
- Identity models: `tmp/identity_models`
- Style exemplar: `assets/character_heads/hu_zongxian_prime.png`

Write only inside the assigned batch output directory. Never modify
`assets/character_heads`, the shared character bible, canonical manifests, or
another agent's output.

## Governing Rules

Read and follow:

- `docs/IDENTITY_STAGE_AND_DIFFERENTIATION_POLICY.md`
- `docs/CHARACTER_REFERENCE_SOURCE_POLICY.md`

Additional rules:

1. One stable identity head per person by default.
2. A separate stage head is allowed only for a material age change or a
   materially different social identity.
3. Expression, power, downfall, exile, illness, clothing, and scene mood are
   presentation states, not separate identity heads.
4. Multi-stage people require a lineage. Preserve face outline, eye spacing,
   eye shape, brow ridge, nose bridge and length, mouth width, chin, and ears.
   Age may change soft tissue, skin, hair, facial hair, body, and costume.
5. Adjacent stage target similarity is `>= 0.60`; distant stages target
   `>= 0.50`.
6. Unrelated people must be `<= 0.55` pairwise SFace similarity. Blood
   relationship does not automatically waive this gate; shared and
   differentiating traits must both be documented.
7. Face cutting, warping, feathering, cutout compositing, face patches, or
   pasting generated faces onto bodies is prohibited.
8. Heads must be reviewed by a human before corresponding full-body figures
   are generated.

## Reference Tiers

- A: a role present in `preferred_refs/_manifest.json`. This is the reliable
  identity anchor.
- B/C: a clearly titled portrait, seated portrait, statue, or bust from the
  source manifest. It may be used as provisional evidence only when the image
  contains one usable face. Mark the result for human reference review and
  show the source beside the generated head.
- D/E: no reliable portrait. Build a structured identity card from
  `identity_dna`, the stage prompt, costume, archetype, and
  `do_not_resemble`.

For A/B/C reference conversions, preserve the source portrait's facial
geometry and change only the rendering medium, palette, line treatment,
background, and approved costume normalization. Use only the source portrait
as the identity reference. Do not add an old generated head as a second
identity reference.

For D/E identities, use the style exemplar only for line weight, flat-gouache
texture, restrained palette, dark neutral background, and bust composition.
State in the prompt that its facial identity must not be copied.

The description-mode reference is the face-free board
`assets/style/609_style_board_no_face.png`. Do not use a generated character
head as a no-reference style image: SFace comparison showed that doing so
causes the model to average the exemplar's identity into unrelated characters.

## Distinctness Cards

For every D/E identity, record:

- a unique `identity_read` of at least 28 words that establishes the dominant
  visual hook before listing secondary facial structure, body, weathering, and
  costume
- face silhouette and jaw
- forehead and cheekbones
- eyebrow shape and spacing
- eye size, spacing, eyelids, and gaze
- nose bridge, length, tip, and wings
- mouth width, lip volume, and corners
- chin and facial-hair pattern
- skin tone, age, and weathering
- build, neck, shoulders, and posture
- costume silhouette and identity cues
- three nearest visual conflicts
- explicit features reserved by those conflicting characters
- an explicit project-inference basis and the rules used to derive the design

The pre-generation card audit also rejects normalized identity reads whose
token Jaccard similarity exceeds `0.42`, making near-template descriptions a
hard failure rather than a style preference.

The positive description and the negative conflict anchors must both enter the
generation prompt. Do not derive face shape, intelligence, morality, religion,
or ethnicity from group stereotypes. Use role function, climate, age, status,
costume, behavior, and conflict avoidance as the inference basis instead.

`scripts/audit_identity_cards.py` is a hard pre-generation gate. It verifies
that every description-mode task has a complete card, explicit project
inference basis, three distinct existing conflict roles, and a unique positive
description. The audit report is written to
`character_refs/_identity_cards_audit.json`.

After generation, audit every description-mode candidate with:

```powershell
py -3 scripts\audit_no_reference_heads.py `
  --manifest productions\non_609_identity_cards\generated\manifests\description_only.csv `
  --candidates-dir productions\non_609_identity_cards\generated\candidates `
  --output productions\non_609_identity_cards\generated\qa\no_reference_heads_audit.json
```

The post-generation gate requires one usable face per image and pairwise
non-relationship similarity `<= 0.55`. The report includes the complete
similarity matrix and the maximum conflicting pair.

## Generation

Use `scripts/generate_images.py`.

- Provider: `new-api-image`
- Base URL: `https://api.freeshengtu.com`
- Preferred model: `gpt-image-2.6`
- No-reference model: `gpt-image-2.6-flare`
- Fallback model: `gpt-image-2.6-sunburst`
- Size: `16*9`
- One identity or style reference per request
- Prompt maximum: 1600 characters
- Negative prompt maximum: 800 characters

Generate one strong candidate per final identity/stage first. Add at most two
targeted replacements when single-face quality, reference ranking, stage
continuity, or cross-character distinctness fails. Keep one final candidate per
identity/stage. Never replay an oversized request; avoid HTTP 413 by sending
only one reference and fitting prompts to the documented limits.

## Required QA

Use YuNet and SFace from `tmp/identity_models`.

- final head: exactly one usable face and sufficient face area
- referenced head: report target-reference similarity and top-1 ranking
- cross-medium reference ranking failure: flag for human judgment, never fake a
  pass
- within-batch unrelated pair maximum: `<= 0.55`
- stage continuity thresholds as specified above
- no duplicated faces, collage, text, watermark, or extra people
- record model, provider, prompt hash, source reference, candidate, and SHA-256

When two unrelated people exceed the threshold, rebuild the later one with more
distinct structural features. Do not raise the threshold.

## Required Outputs

Each batch directory must contain:

- `selected/` containing the final candidate per identity/stage
- `candidates/` containing generated and rejected candidates
- `review_contact.jpg` with Chinese display name and first episode; reference
  identities show source plus final head side by side
- `batch_report.json` with scope, stage merge decisions, sources, QA metrics,
  failures, manual-review items, and top pairwise similarities
- `README.md` with concise human review instructions

## Batch Scopes

### Batch A: first episode 611-665

Output:
`D:\workspace\ming-dynasty-portrait\productions\non_609_head_rebuild\batch_a_611_665`

Expected roles: 37. Follow the character bible as the source of truth.

### Batch B: first episode 667-786

Output:
`D:\workspace\ming-dynasty-portrait\productions\non_609_head_rebuild\batch_b_667_786`

Expected roles: 46. Follow the character bible as the source of truth.

### Batch C: first episode 792-882

Output:
`D:\workspace\ming-dynasty-portrait\productions\non_609_head_rebuild\batch_c_792_882`

Expected roles: 46. Follow the character bible as the source of truth.

## Handoff

Return:

- role count and final head count
- stage merge decisions
- A/B/C/D/E reference counts
- model distribution
- maximum cross-character similarity pair
- every item requiring human review
- absolute paths to the review contact sheet and report
