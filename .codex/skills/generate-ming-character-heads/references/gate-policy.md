# Head Gate Policy

Run gates in this order. Stop at the first hard failure and repair the cause.
Never relax a threshold to make a batch pass.

## 1. Identity-Card Gate

Run when any target uses description mode:

```powershell
py -3 scripts/audit_identity_cards.py
```

The card must have a unique identity read, complete face fields, at least three
distinct conflict roles and no forbidden shared visual template.

## 2. Request Gate

Use the generated manifest to run `generate_images.py --dry-run`. Require:

- one valid request per planned variant;
- combined provider prompt at or below 1600 characters;
- existing ordered references;
- exactly one reference for description mode;
- no stale or rejected image paths;
- `1792*1024` requested size.

## 3. Generation Gate

Run `.codex/skills/generate-ming-character-heads/scripts/head_skill.py verify`.
Require:

- every manifest row has a PNG;
- every PNG is `1792x1024`;
- every stage has exactly three variants;
- every SHA-256 is unique.

## 4. Joint Visual Gate

Use
`productions/<run>/reports/candidate_pool.csv` with
`scripts/select_identity_rebuild_candidates.py`.

Fixed thresholds:

- exactly one measurable face;
- face area at least `4096` pixels;
- identity floor `0.191077` where an identity anchor exists;
- unrelated-role cosine `<= 0.55`;
- same-role stage cosine `>= 0.50`;
- flat ratio `>= 0.6125`;
- edge density `<= 0.0833`;
- palette-80 `<= 20`.

For a description-mode base, pass its name with
`--identity-optional-base`; it still must pass face count, style, cross-role and
stage-continuity checks.

## 5. Blocked Selection Repair

Read `unmet_bases`, `cross_pairs`, `stage_violations` and `best_infeasible`.
Generate targeted variants only for implicated bases. Add explicit conflict
locks using the nearest unrelated role's reserved traits. Keep the complete
candidate pool and rerun the full joint selection.

Do not:

- lower the cross-role or stage threshold;
- accept duplicate hashes;
- use a style board face as identity;
- install a selected candidate automatically;
- generate figures from an unapproved head.

## 6. Human Review

Produce an all-selected contact sheet with role names, stage labels and base
names. Record the review boundary, exemptions, provider retries, prompt hashes
and exact reproduction commands. Installation requires the repository release
approval contract.
