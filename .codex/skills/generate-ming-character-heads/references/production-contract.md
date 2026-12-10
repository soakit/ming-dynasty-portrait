# Head Production Contract

## Authoritative Inputs

- Character stages: `character_refs/_character_bible.json`
- Structured no-reference cards: `character_refs/_identity_cards.json`
- Verified reference audit: `character_refs/_reference_audit.json`
- Human-approved canonical heads: `character_refs/_release_manifest.json`
- Existing candidate metadata: `productions/609_882_head_candidates_20261206/plan.json`
- Final face-free style board: `assets/style/609_final_style_board_no_face.png`
- Identity models: `tmp/identity_models/`

Do not derive a face from a face-bearing style exemplar. Description-mode
generation uses the face-free final 609 board as its only image reference.

## Reference Order

Use the first available valid mode:

1. Explicit identity reference supplied for one target.
2. Existing candidate-plan identity reference.
3. Human-approved head for the same role and stage.
4. Human-approved head from another stage of the same role.
5. A reference marked `verified` and `identity_confirmed` in the audit.
6. Structured identity-card description mode with the face-free style board.

Never use a rejected, wrong-person, actor, film, map, plant or contextual
reference. Preserve all stages of a multi-stage role as one identity lineage.

## Generation Matrix

- Canvas: `1792x1024` PNG.
- Provider: `new-api-image`.
- Variants:
  - `geometry`: `gpt-image-2.6-sunburst`
  - `balanced`: `gpt-image-2.6-flare`
  - `stylized`: `gpt-image-2.6`
- Required manifest fields:
  `name,base_name,role_id,prompt,negative_prompt,size,ref_images_json,provider,model`
- Every stage receives exactly three distinct variants.
- Provider-visible prompt plus negative constraints must remain at or below
  1600 characters.
- Candidate output must remain under a dated `productions/` directory.
  Never write to `assets/character_heads/` or release approval files.

## Commands

Plan and run the real provider dry-run:

```powershell
py -3 .codex/skills/generate-ming-character-heads/scripts/head_skill.py `
  plan --base-name jiajing_prime `
  --output-dir productions/609_head_rebuild_YYYYMMDD
```

Plan every stage whose role first appears in episode 609:

```powershell
py -3 .codex/skills/generate-ming-character-heads/scripts/head_skill.py `
  plan --episode 609 `
  --output-dir productions/609_head_rebuild_YYYYMMDD
```

Generate with resumable state:

```powershell
py -3 scripts/generate_images.py `
  --manifest productions/609_head_rebuild_YYYYMMDD/manifests/round1.csv `
  --output-dir productions/609_head_rebuild_YYYYMMDD/candidates `
  --state-file productions/609_head_rebuild_YYYYMMDD/generation/round1.jsonl `
  --max-concurrent 3 `
  --min-interval 5 `
  --timeout 300 `
  --retries 2 `
  --max-consecutive-failures 3
```

Verify image geometry, uniqueness and build the selection manifest:

```powershell
py -3 .codex/skills/generate-ming-character-heads/scripts/head_skill.py `
  verify `
  --manifest productions/609_head_rebuild_YYYYMMDD/manifests/round1.csv `
  --candidates-dir productions/609_head_rebuild_YYYYMMDD/candidates
```

## Delivery Boundary

`verify` only proves file-level completeness. Run the fixed joint gate before
presenting candidates for human review. A technically accepted candidate set
is still not a canonical asset and must not update release approvals or
downstream figure generation automatically.
