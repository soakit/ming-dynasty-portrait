---
name: generate-ming-character-figures
description: Generate, regenerate, audit, and package full-body Ming-dynasty character figures in D:\workspace\ming-dynasty-portrait from finalized or approved identity heads. Use when Codex needs to create full-body figures corresponding to finalized heads; generate same-person upper-body identity anchors; enforce head-to-anchor similarity, head-to-figure similarity, single-face, costume, 736x1312 composition, style, or release boundaries; or prepare an auditable figure candidate set without face compositing or canonical overwrites.
---

# Generate Ming Character Figures

Treat the finalized head as the identity authority and generate the figure in
two stages: a verified upper-body anchor, then a complete full-body figure.

## Read First

- `references/production-contract.md` for finalized-head discovery, ordered
  references, commands and output layout.
- `references/gate-policy.md` for identity, composition and style thresholds.
- `docs/IDENTITY_STAGE_AND_DIFFERENTIATION_POLICY.md` for the project-wide
  identity rules.

## Workflow

1. Check the environment and available finalized heads:

```powershell
py -3 .codex\skills\generate-ming-character-figures\scripts\figure_skill.py doctor
```

2. Create a dated output and plan upper-body anchor candidates from finalized
   heads. Use `--base-name` for targeted work, `--episode N` for one episode,
   or `--all-finalized` for every unique finalized stage:

```powershell
py -3 .codex\skills\generate-ming-character-figures\scripts\figure_skill.py `
  plan --base-name jiajing_prime `
  --output-dir productions\609_figure_rebuild_YYYYMMDD
```

3. Inspect `plan.json` and the bust manifest. Confirm the selected finalization
   source, head SHA-256, ordered references, three candidates and successful
   network-free provider dry-run.

4. Generate the upper-body anchors with `scripts/generate_images.py` using a
   resumable state file.

5. Run `anchor-gate`. Require every target to have one selected anchor with
   identity similarity `>= 0.60`, margin `>= 0.05` and no competing face.

6. Run `figure-plan` using the verified anchor directory. This must refuse a
   missing, unverified or different-person anchor.

7. Generate full-body candidates with `scripts/generate_images.py`.

8. Run `verify` for `736x1312` PNG completeness and SHA-256 uniqueness, then
   run `final-gate` to normalize RGBA, enforce identity `>= 0.50`, margin
   `>= 0.05`, one face, complete feet-to-head composition and 609 style.

9. Deliver selected candidates under `selected_figures/` plus gate reports and
   reproduction notes. Keep them in the candidate set until human review.

## Non-Negotiable Rules

- Use only release-approved or human-finalized heads with matching SHA-256.
- Use `[image1]` as the finalized head and `[image2]` only as the verified
  same-person upper-body anchor.
- Never paste, cut, warp, feather or composite a face patch.
- Never use another person's head or anchor.
- Never weaken `0.60`, `0.50` or `0.05`.
- Never accept a wrong top-1 identity because style or composition looks good.
- Never overwrite canonical assets, finalized directories or release files.

## Troubleshooting

- No finalized head: run the head-generation and human-finalization workflow
  first.
- No accepted anchor: regenerate the bust with the exact final head only; do
  not proceed to full body.
- Full-body identity below floor: regenerate with the existing verified anchor
  and explicit costume/stage lock; do not lower the threshold.
- Feet cropped or face too small: reject the candidate and change framing only.
- Background/style failure: normalize or regenerate the style contract; do not
  sacrifice identity to pass style metrics.
