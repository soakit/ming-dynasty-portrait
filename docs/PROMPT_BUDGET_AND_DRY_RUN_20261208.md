# 2026-12-08 Prompt Budget And Dry-Run Guard

## Symptom

The `liang_fang_prime` sample reached the provider request builder and failed
before the network call:

```text
New API GPT Image prompt plus negative constraints exceeds 1600 characters
```

The manifest rows were individually valid, and `--dry-run` reported them as
`planned`.

## Root Cause

The provider receives one combined prompt:

```text
prompt + "\nNegative constraints (never render these): " + negative_prompt
```

The previous request validation checked the prompt and the negative prompt
against separate limits. It did not check their combined size. The planner
also had its own hard-coded budget calculation, allowing the request builder
and planning checks to drift apart.

## Contract

For `new-api-image`, `ainc-image`, `muse2api`, and `new-api-muse`:

```text
len(provider_prompt(prompt, negative_prompt)) <= 1600
```

The exact 1600-character boundary is accepted. 1601 characters is rejected.
`--dry-run` calls this same validation, including after provider or model
overrides, and therefore fails before any API key or network request is used.

TeleAPI keeps its separate `prompt` and `negative_prompt` request fields.

`ainc-image` also rewrites the `[image2]` style-reference sentence into
inline style instructions. The budget is therefore measured after that
rewrite, not on the raw manifest prompt. A raw prompt that fits
`new-api-image` can exceed the AINC limit because the rewrite expands the
text.

## Implementation

- `scripts/generate_images.py`
  - Adds `build_provider_prompt()` as the single source of truth for the
    provider-visible prompt.
  - Validates the complete provider prompt, including the negative-prompt
    prefix, at the manifest and dry-run boundaries.
  - Revalidates rows after provider or model overrides.
  - Uses the same constructor in both JSON and AINC multipart requests.
- `scripts/build_1_608_identity_rebuild.py`
  - Imports the shared provider prompt constructor and 1600-character limit.
  - Accepts `--provider new-api-image|ainc-image`.
  - Truncates each planner prompt against the complete provider-visible
    payload, including AINC's `[image2]` rewrite and negative constraints.
  - Uses one reference image for AINC and the multi-reference layout only for
    New API GPT Image.
  - Calls `validate_image_request()` before writing a rebuild row.
- `GenerationTask` validation now runs for every manifest row and again after
  provider/model overrides. Dry-run rejects AINC rows with more than one
  reference before any key or network access.
- `scripts/build_1_608_style_postpass.py` now obtains the face box from the
  identity extractor that already found the face. The separate YuNet threshold
  could return no box and flatten the face into an undetectable result.

## Verification

```powershell
py -3 -m unittest tests.test_generate_images
py -3 -m unittest tests.test_build_1_608_identity_rebuild
```

The rebuilt `identity_rebuild_round1.csv` contains 189 rows covering 63
character bases and three variants per base:

```text
minimum combined prompt: 1589
maximum combined prompt: 1599
rows over 1600:          0
```

The complete manifest passes the real dry-run validation:

```powershell
py -3 scripts/generate_images.py `
  --manifest productions/609_identity_global_rebuild_20261208/manifests/identity_rebuild_round1.csv `
  --output-dir productions/609_identity_global_rebuild_20261208/candidates `
  --dry-run
```

## Sample Rerun

```powershell
py -3 scripts/generate_images.py `
  --manifest productions/609_identity_global_rebuild_20261208/manifests/sample_liang_fang.csv `
  --output-dir productions/609_identity_global_rebuild_20261208/candidates `
  --state-file productions/609_identity_global_rebuild_20261208/generation/round1_state.jsonl `
  --overwrite `
  --max-concurrent 3
```

All three variants completed in one attempt:

| Variant | Model | SHA-256 |
| --- | --- | --- |
| geometry | `gpt-image-2.6-sunburst` | `5d2a595d9596601bfae5951f0c79e5cecd2c0ea473fc2e232aef6577719e74bf` |
| balanced | `gpt-image-2.6-flare` | `8032a3f2f91f58d539f09af0b1bdccede96b1a39e60a53d5b89e5c67def6552e` |
| stylized | `gpt-image-2.6` | `3ec093fd3f380c4dde6e6b0a3956fd7d4f87f011ac3d9fb4b97bcb69828ad0e7` |

Each output is `1792x1024`. Previous versions remain under
`candidates/_generation_backups/` and their paths are recorded in
`generation/round1_state.jsonl`.

## AINC Provider-Rerun

The AINC sample for `liang_fang_prime` measured 1652 provider-visible
characters before the provider-aware planner fix. After replacing the
multi-reference sentence block with AINC's single-reference style contract,
it is 1598 characters and uses one reference image.

```powershell
py -3 scripts\generate_images.py `
  --manifest productions\609_identity_global_rebuild_20261208\manifests\ainc_budget_sample_liang_fang.csv `
  --output-dir productions\609_identity_global_rebuild_20261208\ainc_budget_sample_candidates `
  --dry-run
```

The real AINC request then completed in one attempt:

| Field | Result |
| --- | --- |
| Output | `productions/609_identity_global_rebuild_20261208/ainc_budget_sample_candidates/liang_fang_prime__ainc_contract_fixed.png` |
| Dimensions | `1792x1024` |
| Face count | `1` |
| Identity similarity | `0.899855` |
| Style | `accepted_for_review` |
| SHA-256 | `30746cb5f232e16e9a0c970f626db677ddde4f1feb4ca10282d183bd3956f0a4` |

This sample passes the local single-face, identity-floor, and style gates.
It is not globally accepted: against the current best-infeasible global set,
its nearest unrelated role is `zhu_gaochi` at cosine `0.721347`, so the
global cross-role gate still blocks it.

The higher-conflict `tie_xuan_prime` rerun lands exactly at the 1600-character
boundary and also completes in one attempt. Its raw AINC result has one face,
identity `0.670095`, and no stale `[image2]`/`[image3]` tokens.
