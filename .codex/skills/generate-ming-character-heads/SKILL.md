---
name: generate-ming-character-heads
description: Generate, regenerate, audit, and package Ming-dynasty character head images in D:\workspace\ming-dynasty-portrait. Use when Codex needs to create or update one character head or a batch by episode, role, or stage; produce 609-style candidates; rebuild identity-consistent heads; run prompt-budget dry-runs; verify 1792x1024 PNG completeness; enforce single-face, identity, style, cross-role, and stage-continuity gates; or prepare an auditable head review package without writing canonical assets.
---

# Generate Ming Character Heads

Use the project pipeline as one fail-closed workflow. Candidate generation is
separate from human approval and canonical release.

## Read First

Load these only when needed:

- `references/production-contract.md` for paths, reference precedence,
  generation matrix and commands.
- `references/gate-policy.md` for hard thresholds and blocked-selection repair.
- `docs/IDENTITY_STAGE_AND_DIFFERENTIATION_POLICY.md` when stage lineage,
  reference reliability or identity semantics are unclear.

## Workflow

1. Run the environment check:

```powershell
py -3 .codex/skills/generate-ming-character-heads/scripts/head_skill.py doctor
```

2. Resolve the exact scope from the character bible. Prefer explicit
   `--base-name role_stage` entries for a targeted repair. Use `--episode N`
   only when every stage of every role first appearing in that episode is in
   scope.

3. Create a dated candidate output and run the planner. It selects references
   in the approved order, constructs three 609-style variants, enforces the
   provider prompt budget and performs a network-free dry-run:

```powershell
py -3 .codex/skills/generate-ming-character-heads/scripts/head_skill.py `
  plan --base-name jiajing_prime `
  --output-dir productions/609_head_rebuild_YYYYMMDD
```

4. Inspect `plan.json` before any network request. Confirm the reference mode,
   ordered references, conflict locks, identity-optional bases and three
   variants per stage.

5. Generate through the project provider with a resumable state file. Rerun
   the identical command after transient provider failure:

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

6. Verify file completeness and create `candidate_pool.csv`:

```powershell
py -3 .codex/skills/generate-ming-character-heads/scripts/head_skill.py `
  verify `
  --manifest productions/609_head_rebuild_YYYYMMDD/manifests/round1.csv `
  --candidates-dir productions/609_head_rebuild_YYYYMMDD/candidates
```

7. Run the fixed joint gate from `references/gate-policy.md`. If blocked,
   inspect the exact conflict pairs and regenerate only the implicated stages.

8. Deliver one selected candidate per stage plus a review contact sheet,
   selection report, conflict evidence and reproduction notes. Keep the set in
   a candidate directory until human approval.

## Non-Negotiable Rules

- Use `assets/style/609_final_style_board_no_face.png`.
- Use only the face-free board for description-mode identities.
- Preserve one identity lineage across age and social-role stages.
- Keep `1792x1024`, one detectable face and three variants per selected stage.
- Keep unrelated-role similarity `<= 0.55` and same-role stage continuity
  `>= 0.50`.
- Never weaken a gate, accept duplicate hashes, overwrite canonical heads or
  generate figures from an unapproved head.

## Troubleshooting

- Missing approved head: use a same-role approved stage, a verified reference,
  then the structured description card.
- Prompt too long: shorten synthetic explanations first; preserve reference
  ordering, facial invariants, stage and conflict locks.
- HTTP 413 or repeated transport failure: stop replaying the same contaminated
  session, preserve the state file and rerun the manifest from disk.
- Joint gate blocked: use `cross_pairs` and reserved traits to create targeted
  conflict-separated variants; do not lower thresholds.
