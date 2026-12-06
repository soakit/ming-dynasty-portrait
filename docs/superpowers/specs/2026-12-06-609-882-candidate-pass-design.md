# 609-882 Head Candidate Pass and Scoped Release Validation Design

Date: 2026-12-06

## Status

Approved scope, pending written-spec review.

## Goal

Complete an auditable candidate-only production pass for every missing
`609_882` identity head, produce the corresponding deferred full-body plans,
and add a release-manifest validator for exact downstream asset selections.

Candidates must not be installed as canonical assets. This pass does not write
release approvals and does not generate full-body figures.

## Current Baseline

- The `609_882` library contains 149 stages.
- Only 8 stages have approved head and figure pairs.
- 141 head slots are missing from the release manifest.
- The existing `productions/non_609_head_rebuild/planned` pass covers 138 of
  those missing stage heads.
- The uncovered stages are `chou_luan_decline`, `shen_lian_exile`, and
  `yan_shifan_fall`.
- `assets/character_heads/yan_shifan_fall.png` already exists but is not
  approved. It can enter the candidate inventory without being regenerated.
- `assets/character_heads/ma_lin_prime.png` and
  `assets/character_heads/shao_daxia_prime.png` exist but were derived from
  rejected references. They must not be used as canonical or identity anchors.
- The current full-library release is intentionally not ready:
  `ready_for_release=false`, with 568 missing head/figure items.

## Non-Goals

- Do not install or overwrite files under `assets/character_heads/`.
- Do not generate or install full-body figures.
- Do not write `character_refs/_release_approvals.json`.
- Do not rebuild the canonical `_release_manifest.json`.
- Do not mark any candidate as human-approved.
- Do not change the global meaning of `ready_for_release`.
- Do not relax identity, stage-continuity, or cross-character thresholds.
- Do not use candidate, quarantine, backup, or rejected-reference files as
  silent fallbacks for production assets.

## Workstream 1: Scoped Release Validation

### Interface

Extend `scripts/release_manifest.py` with:

```text
py -3 scripts/release_manifest.py validate-selection \
  --libraries character_refs/_release_libraries.json \
  --manifest character_refs/_release_manifest.json \
  --requirements <requirements.json> \
  [--report <selection-report.json>]
```

The requirements document uses schema version 1:

```json
{
  "schema_version": 1,
  "assets": [
    {
      "library_id": "609_882",
      "role_id": "jiajing",
      "stage_id": "prime",
      "kind": "head"
    }
  ]
}
```

### Behavior

1. Validate the complete manifest with the existing hash-bound validation
   logic, but do not require global readiness.
2. Validate that every requirement is a non-empty, known four-part asset key.
3. Reject duplicate requirements.
4. Require every requested key to exist in the validated manifest.
5. Report all missing requested keys in one failure, not only the first one.
6. Return exit code zero only when every requested asset is present.
7. Never fall back to another stage, asset kind, library, or path.

The command may validate a complete head/figure pair subset even while the
global manifest remains incomplete.

## Workstream 2: Candidate Plan Reconciliation

Create a focused orchestration module:

```text
scripts/build_609_882_head_candidate_pass.py
```

It consumes the character bible, identity cards, release report, existing
six-batch head plan, formal head inventory, and style references. It produces a
single reproducible candidate plan.

### Coverage Rules

The plan must exactly cover the 141 unapproved `609_882` head keys from the
release report.

- Reuse the 138 actionable rows from the existing six-batch plan.
- Add `chou_luan_decline` using the approved `chou_luan_prime` head as its
  identity anchor when that asset is valid.
- Add `shen_lian_exile` through the same reference-tier rules used by the
  existing rebuild planner.
- Add `yan_shifan_fall` to the candidate inventory from the existing formal
  file, with its SHA-256 and an `existing_unapproved_candidate` status.
- Reject any plan with missing, extra, or duplicate stage coverage.
- Generate one strong candidate request per missing stage other than
  `yan_shifan_fall`.

### Reference Selection

Reference selection follows this priority:

1. An approved same-role stage head from the formal directory.
2. A verified historical or trusted reference already assigned by the existing
   planning logic.
3. The face-free `609_style_board_no_face.png` plus the role's structured
   identity card.

`ma_lin` and `shao_daxia` must use description mode and the face-free style
board. Their rejected historical references and existing formal heads must not
be used as identity anchors.

Every planned request records:

- role ID, display name, stage ID, and first episode;
- reference tier and reference mode;
- ordered reference paths and SHA-256 values;
- prompt and negative prompt;
- provider and model;
- output candidate path;
- conflict roles used in the negative prompt.

## Workstream 3: Candidate Generation

### Provider and Volume

Use one candidate per stage with:

- provider: `new-api-image`
- model: `gpt-image-2.6-flare`
- requested size: `16*9`
- prompt and negative-prompt limits enforced by `generate_images.py`

The expected workload is:

- 140 newly generated stage-head candidates;
- 1 existing unapproved `yan_shifan_fall` candidate;
- 141 total candidate records across the missing stage set.

### Execution Safety

- Write a JSONL generation state file so interrupted batches can resume.
- Stop immediately on HTTP 413, authentication failure, exhausted quota, or a
  configured run of consecutive retryable failures.
- Retry transient failures independently.
- Never overwrite a completed candidate without a byte-verified backup.
- Keep credentials out of manifests, reports, logs, Git, and chat output.
- Do not invoke figure generation.

## Workstream 4: Candidate QA and Review Packaging

### Automated QA

For every candidate, record and validate:

- file decodability, dimensions, and SHA-256;
- exactly one usable face and sufficient face area;
- source-reference ranking for referenced candidates;
- same-role candidate continuity where multiple stages exist: adjacent stages
  target at least `0.60`, and distant stages target at least `0.50`;
- unrelated cross-role SFace similarity at or below `0.55`;
- duplicate or near-duplicate candidates;
- 609 style and background checks where deterministic checks are available.

Generated candidates are not approved assets. QA failures are carried into
review reports and are not repaired by changing thresholds.

### Review Packages

Create contact sheets grouped by production wave:

```text
609-620
621-630
631-700
701-750
751-810
811-882
```

Each sheet shows the role's Chinese name, stage, first episode, reference tier,
candidate image, and QA status. The output is explicitly labeled candidate
review material.

## Workstream 5: Deferred Full-Body Plans

Produce a figure-plan record for all 141 stages. Each record contains:

- role ID and stage ID;
- expected head candidate path;
- full-body prompt and negative prompt;
- expected figure output name;
- `status: awaiting_head_review`;
- a human-review requirement reference.

No full-body image request is submitted in this pass.

## Output Layout

Tracked orchestration artifacts:

```text
productions/609_882_head_candidates_20261206/
  README.md
  plan.json
  manifests/heads.csv
  reports/coverage.json
  reports/candidate_inventory.json
  reports/generation_failures.json
  reports/qa.json
  reports/figure_plan.json
  reports/summary.md
  contacts/
```

Candidate images remain under the ignored `candidates/` subtree:

```text
productions/609_882_head_candidates_20261206/candidates/
```

No output may be placed in the canonical head, figure, approval, or release
paths.

## Error Handling

- Missing requirement input: fail before generation.
- Coverage mismatch: write a rejected coverage report and stop.
- Invalid or missing reference: fail closed for that stage; do not substitute a
  rejected image.
- 413 or oversized request: stop the run and preserve the state file.
- Provider quota or authentication failure: stop and report `blocked_api`.
- Candidate QA failure: retain the image, record the failure, and mark it
  `review_required` or `rejected`.
- Any attempt to install, approve, or generate a figure is a programming error
  and must fail tests.

## Testing Strategy

Tests are written before implementation and include:

1. Scoped release validation succeeds for approved requested assets while the
   global release remains unready.
2. Scoped validation fails closed for missing, duplicate, unknown, or tampered
   requirements.
3. Candidate planning covers exactly 141 missing heads with no extras.
4. Existing `yan_shifan_fall` is inventoried rather than regenerated.
5. `ma_lin` and `shao_daxia` use the no-face style board and never their
   rejected references or existing formal heads.
6. The generation manifest contains one request per newly generated stage.
7. Figure planning yields 141 deferred records and no figure requests.
8. Candidate reporting does not mutate canonical assets, approvals, or the
   release manifest.
9. Contact-sheet grouping covers every wave and every candidate exactly once.
10. The complete repository test suite passes.

## Acceptance Criteria

- Scoped release validation can validate the existing 16 approved assets
  without requiring global readiness.
- The missing-head coverage report contains exactly 141 unique stage keys.
- The candidate directory contains 141 reviewable records: 140 generated
  candidates plus the inventoried `yan_shifan_fall`.
- The figure plan contains exactly 141 `awaiting_head_review` records and zero
  figure generation requests.
- All tracked manifests, hashes, QA reports, contact sheets, and summary
  documents are reproducible.
- No file under `assets/character_heads/` or `assets/character_figures_v1/`
  changes.
- `_release_approvals.json`, `_release_manifest.json`, and
  `_release_manifest_report.json` do not change because of candidate
  production.
- The full test suite passes.
