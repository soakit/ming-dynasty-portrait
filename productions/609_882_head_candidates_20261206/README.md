# 609-882 Head Candidate Pass

This directory contains the candidate-only identity-head pass for the
`609_882` character library.

## Boundary

- The pass reconciles all 141 missing release head keys.
- 138 material identity stages receive candidate images.
- `chou_luan_decline`, `shen_lian_exile`, and `yan_shifan_fall` are
  presentation states. They reuse `chou_luan_prime`, `shen_lian_prime`,
  and `yan_shifan_prime`; they never receive separate images.
- No file in this directory is approved or consumable by downstream
  animation.
- No full-body figure was generated.
- `_release_approvals.json` and the canonical release manifest were not
  changed by this pass.

## Commands

Generate or resume a wave:

```powershell
py -3 scripts\generate_images.py `
  --manifest productions\609_882_head_candidates_20261206\manifests\wave_609_620.csv `
  --output-dir productions\609_882_head_candidates_20261206\candidates `
  --state-file productions\609_882_head_candidates_20261206\generation\wave_609_620.jsonl `
  --provider new-api-image `
  --model gpt-image-2.6-flare `
  --min-interval 15 `
  --timeout 300 `
  --max-consecutive-failures 3
```

Run candidate QA, write contacts, and produce deferred figure plans:

```powershell
py -3 scripts\audit_609_882_head_candidate_pass.py audit
```

Verify existing reports and candidate coverage without regenerating images:

```powershell
py -3 scripts\audit_609_882_head_candidate_pass.py verify
```

Replan from the authoritative release report:

```powershell
py -3 scripts\build_609_882_head_candidate_pass.py plan
```

## Review Handoff

Review `contacts/*.jpg` and `reports/qa.json`. After a human approves a
head, install it through the normal canonical asset and approval flow.
Only then may the corresponding figure request in
`reports/figure_plan.json` be executed.
