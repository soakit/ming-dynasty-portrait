# Full-Body Production Contract

## Authoritative Inputs

- Formal approved heads: `character_refs/_release_manifest.json`
- Human-finalized workspace heads:
  `review/head_review/state/finalizations.json`
- Character stage data: the bible declared by each release library
- Existing bootstrap logic: `scripts/plan_identity_figure_bootstrap.py`
- Figure styling, normalization and identity audit:
  `scripts/produce_609_style_figures.py`
- Identity models: `tmp/identity_models/`

Use only a head whose file exists and whose current SHA-256 matches the
finalization record. Prefer a formal release approval over a workspace
finalization for the same library and stage.

## Required Chain

1. Select one finalized head.
2. Generate three upper-body identity anchors using that head as the only
   identity reference.
3. Require the anchor to identify as the target with similarity at least
   `0.60`, margin at least `0.05`, and one dominant face.
4. Generate three full-body candidates using ordered references:
   `[image1]` finalized head, `[image2]` verified same-person anchor.
5. Normalize to `736x1312` RGBA and require the face to identify as the target
   with similarity at least `0.50` and margin at least `0.05`.
6. Require exactly one detected face, complete head-to-feet composition, both
   feet visible, and the approved flat-gouache style envelope.
7. Deliver selected candidates for human review. Do not install or approve.

## Prohibited Operations

- Do not use an unapproved candidate head.
- Do not paste, warp, feather, cut out or composite a face patch.
- Do not use another person's anchor.
- Do not accept a wrong top-1 identity, even if its cosine score is high.
- Do not lower the `0.60`, `0.50` or `0.05` thresholds.
- Do not overwrite `assets/character_heads/`,
  `assets/character_figures_v1/`,
  `review/head_review/finalized_heads/`,
  `review/head_review/finalized_figures/`, or release approvals.

## Commands

Plan upper-body anchors from finalized heads:

```powershell
py -3 .codex\skills\generate-ming-character-figures\scripts\figure_skill.py `
  plan --base-name jiajing_prime `
  --output-dir productions\609_figure_rebuild_YYYYMMDD
```

The manifest is:

```text
productions/609_figure_rebuild_YYYYMMDD/manifests/bust_candidates.csv
```

Generate anchors:

```powershell
py -3 scripts\generate_images.py `
  --manifest productions\609_figure_rebuild_YYYYMMDD\manifests\bust_candidates.csv `
  --output-dir productions\609_figure_rebuild_YYYYMMDD\bust_candidates `
  --state-file productions\609_figure_rebuild_YYYYMMDD\generation\bust.jsonl `
  --max-concurrent 3 `
  --min-interval 5 `
  --timeout 300 `
  --retries 2
```

Select only anchors that pass the head-to-anchor gate:

```powershell
py -3 .codex\skills\generate-ming-character-figures\scripts\figure_skill.py `
  anchor-gate `
  --manifest productions\609_figure_rebuild_YYYYMMDD\manifests\bust_candidates.csv `
  --candidates-dir productions\609_figure_rebuild_YYYYMMDD\bust_candidates `
  --selection-dir productions\609_figure_rebuild_YYYYMMDD\selected_anchors `
  --report productions\609_figure_rebuild_YYYYMMDD\reports\anchor_gate.json
```

Plan full-body requests from verified anchors:

```powershell
py -3 .codex\skills\generate-ming-character-figures\scripts\figure_skill.py `
  figure-plan `
  --plan productions\609_figure_rebuild_YYYYMMDD\plan.json `
  --anchors-dir productions\609_figure_rebuild_YYYYMMDD\selected_anchors `
  --output-dir productions\609_figure_rebuild_YYYYMMDD
```

Generate full-body candidates:

```powershell
py -3 scripts\generate_images.py `
  --manifest productions\609_figure_rebuild_YYYYMMDD\manifests\figure_candidates.csv `
  --output-dir productions\609_figure_rebuild_YYYYMMDD\figure_candidates `
  --state-file productions\609_figure_rebuild_YYYYMMDD\generation\figures.jsonl `
  --max-concurrent 3 `
  --min-interval 5 `
  --timeout 300 `
  --retries 2
```

Verify, normalize and run identity/style gates:

```powershell
py -3 .codex\skills\generate-ming-character-figures\scripts\figure_skill.py `
  verify `
  --manifest productions\609_figure_rebuild_YYYYMMDD\manifests\figure_candidates.csv `
  --candidates-dir productions\609_figure_rebuild_YYYYMMDD\figure_candidates

py -3 .codex\skills\generate-ming-character-figures\scripts\figure_skill.py `
  final-gate `
  --manifest productions\609_figure_rebuild_YYYYMMDD\manifests\figure_candidates.csv `
  --candidates-dir productions\609_figure_rebuild_YYYYMMDD\figure_candidates `
  --selection-dir productions\609_figure_rebuild_YYYYMMDD\selected_figures `
  --report productions\609_figure_rebuild_YYYYMMDD\reports\final_gate.json
```
