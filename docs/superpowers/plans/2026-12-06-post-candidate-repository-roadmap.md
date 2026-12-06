# Post-Candidate Repository Completion Roadmap

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the repository from the completed candidate-only `609_882` pass to a complete, reviewed, hash-bound release for both `609_882` and `1_608`, while making downstream consumption depend only on the release manifest.

**Architecture:** First stabilize the active image-service enhancements. Then convert the 138-candidate QA packet into a human decision ledger, remediate only rejected identities, install approved heads, generate reviewed full-body figures, encode the three presentation-state aliases in the release contract, and finally complete the `1_608` library in downstream-driven waves. Every stage remains fail-closed and hash-bound.

**Tech Stack:** Python 3.14, `unittest`, Pillow, YuNet/SFace, OpenCV/ONNX, existing image generation providers, JSON/CSV manifests, Markdown reports, PowerShell.

**Spec:** `docs/RELEASE_CONTRACT.md`, `docs/PROJECT_RESPONSIBILITIES.md`, `docs/IDENTITY_STAGE_AND_DIFFERENTIATION_POLICY.md`, and `docs/superpowers/specs/2026-12-06-609-882-candidate-pass-design.md`.

## Global Constraints

- Canonical heads and figures live only under their declared formal asset roots.
- Downstream reads only assets present in `_release_manifest.json` with matching SHA-256.
- Expression, decline, fall, exile, and other presentation states reuse a material identity stage.
- `yan_shifan_fall` reuses `yan_shifan_prime`.
- `chou_luan_decline` reuses `chou_luan_prime`.
- `shen_lian_exile` reuses `shen_lian_prime`.
- Unrelated roles require SFace similarity `<= 0.55`.
- Adjacent stages require similarity `>= 0.60`; distant stages require `>= 0.50`.
- Full-body figures are generated only after their head is human-reviewed.
- Candidate or rejected files never enter canonical directories or the release manifest.
- HTTP 413, quota exhaustion, and authentication failures stop the active batch immediately.
- Credentials are never written to source, manifests, reports, logs, Git, or conversation output.
- Every code behavior is test-first, and every integration wave ends with the full suite.

## Current Baseline

| Area | Current state |
|---|---:|
| `609_882` stages | 149 |
| `1_608` stages | 143 |
| Release keys | 584 |
| Approved release keys | 16 |
| Missing release keys | 568 |
| `609_882` missing | 141 heads + 141 figures |
| `1_608` missing | 143 heads + 143 figures |
| Formal heads | 13 |
| Formal figures | 12 |
| Complete formal stages | 12 |
| Candidate-generated identity heads | 138 |
| Candidate QA accepted for review | 3 |
| Candidate QA rejected | 135 |
| Candidate face-detection failures | 0 |
| Candidate contact sheets | 6 |
| Figure/reuse records | 138 awaiting review + 3 reuse |

The highest-radius conflict is `lu_xiangsheng_prime` versus `tan_lun_prime`
at `0.841802`. The lowest same-role result is `xu_jie_elder` versus
`xu_jie_young` at `0.369007`.

The branch currently also has uncommitted image-service changes for the
`ainc-image` provider and parallel batch execution. Those changes pass their
focused tests but must be closed before another generation wave.

---

### Task 1: Stabilize the Active Image-Service Work

**Files:**
- Modify: `scripts/generate_images.py`
- Modify: `scripts/teleapi_credentials.py`
- Test: `tests/test_generate_images.py`

**Interfaces:**
- Consumes: existing provider abstraction and DPAPI credential loaders.
- Produces: `ainc-image`, `--max-concurrent`, and parallel quota-stop behavior.

- [ ] **Step 1: Re-run the focused tests on the current worktree**

```powershell
py -3 -m unittest tests.test_generate_images -q
```

Expected: all 69 generation tests pass.

- [ ] **Step 2: Verify no secret value is reachable from source or report paths**

```powershell
rg -n "AINC_IMAGE_KEY\s*=|ainc_image_key\s*=" scripts tests
```

Expected: only environment-variable and DPAPI-loader names appear.

- [ ] **Step 3: Verify the new provider contract**

```powershell
py -3 -m unittest `
  tests.test_generate_images.GenerateImageTests.test_ainc_provider_uses_dedicated_gpt_image_contract `
  tests.test_generate_images.GenerateImageTests.test_ainc_generate_image_prepares_reference_as_data_urls `
  tests.test_generate_images.GenerateImageTests.test_batch_generates_in_parallel_when_requested `
  tests.test_generate_images.GenerateImageTests.test_parallel_batch_stops_scheduling_after_quota_exhaustion `
  -v
```

Expected: provider URL/model/size, ordered data URLs, concurrency, and quota stop all pass.

- [ ] **Step 4: Run the full suite**

```powershell
py -3 -m unittest discover -s tests -q
```

Expected: zero failures.

- [ ] **Step 5: Commit only the image-service work**

```powershell
git add scripts/generate_images.py scripts/teleapi_credentials.py tests/test_generate_images.py
git commit -m "feat: add ainc image provider and parallel batches"
```

---

### Task 2: Build the Candidate Review Decision Ledger

**Files:**
- Create: `scripts/review_609_882_candidate_pass.py`
- Create: `tests/test_review_609_882_candidate_pass.py`
- Create: `productions/609_882_head_candidates_20261206/review/decisions.json`
- Create: `productions/609_882_head_candidates_20261206/review/queue.json`
- Create: `productions/609_882_head_candidates_20261206/review/queue.md`

**Interfaces:**
- Consumes: `reports/qa.json`, `reports/candidate_inventory.json`, `reports/figure_plan.json`, and `contacts/*.jpg`.
- Produces:
  - `build_review_queue(qa_report: Mapping[str, Any], inventory: Mapping[str, Any]) -> dict[str, Any]`
  - `write_review_packet(queue: Mapping[str, Any], output_dir: Path) -> dict[str, Any]`
  - CLI commands `build` and `status`.

The decision schema:

```json
{
  "schema_version": 1,
  "items": [
    {
      "base_name": "jingwen_prime",
      "role_id": "jingwen",
      "stage_id": "prime",
      "decision": "pending",
      "reason": "",
      "reviewer": "",
      "reviewed_at": null
    }
  ]
}
```

Allowed decisions: `approve`, `rebuild`, `reuse_existing`, `reject`.

- [ ] **Step 1: Write failing queue tests**

```python
def test_review_queue_covers_each_candidate_once(self) -> None:
    queue = module.build_review_queue(qa, inventory)
    names = [item["base_name"] for item in queue["items"]]
    self.assertEqual(len(names), 138)
    self.assertEqual(len(names), len(set(names)))

def test_review_queue_orders_highest_conflict_roles_first(self) -> None:
    queue = module.build_review_queue(qa, inventory)
    self.assertEqual(
        {item["role_id"] for item in queue["items"][:2]},
        {"lu_xiangsheng", "tan_lun"},
    )
```

- [ ] **Step 2: Run tests and verify RED**

```powershell
py -3 -m unittest tests.test_review_609_882_candidate_pass -v
```

Expected: FAIL because the review module does not exist.

- [ ] **Step 3: Implement deterministic review ordering**

Order candidates by:

1. maximum cross-role similarity descending;
2. number of rejected pairs descending;
3. first episode ascending;
4. base name ascending.

Each queue item includes:

- base name, role ID, display name, stage ID, first episode;
- current QA status and face count;
- maximum cross-role similarity and conflicting base names;
- direct candidate path;
- contact-sheet path and wave;
- decision template.

- [ ] **Step 4: Write review documents atomically**

Write `queue.json`, `queue.md`, and `decisions.json`; reject duplicate or missing candidates.

- [ ] **Step 5: Run the CLI and verify counts**

```powershell
py -3 scripts\review_609_882_candidate_pass.py build
py -3 scripts\review_609_882_candidate_pass.py status
```

Expected:

```json
{"items":138,"pending":138,"approved":0,"rebuild":0,"reuse":0,"reject":0}
```

- [ ] **Step 6: Commit Task 2**

```powershell
git add scripts/review_609_882_candidate_pass.py tests/test_review_609_882_candidate_pass.py productions/609_882_head_candidates_20261206/review
git commit -m "feat: create 609-882 candidate review ledger"
```

---

### Task 3: Remediate Rejected Candidate Identities

**Files:**
- Create: `scripts/plan_609_882_candidate_remediation.py`
- Create: `tests/test_plan_609_882_candidate_remediation.py`
- Consume: `productions/609_882_head_candidates_20261206/review/decisions.json`
- Create: `productions/609_882_head_candidates_20261206/remediation/plan.json`
- Create: `productions/609_882_head_candidates_20261206/remediation/manifests/*.csv`

**Interfaces:**
- Consumes: review `rebuild` decisions, QA conflict graph, identity cards, and character bible.
- Produces:
  - `build_remediation_plan(decisions: Mapping[str, Any], qa: Mapping[str, Any], bible: Mapping[str, Any]) -> dict[str, Any]`
  - `write_remediation_batches(plan: Mapping[str, Any], output_dir: Path) -> dict[str, Any]`

- [ ] **Step 1: Write failing selection tests**

```python
def test_rebuild_plan_only_contains_human_marked_items(self) -> None:
    plan = module.build_remediation_plan(decisions, qa, bible)
    self.assertEqual(
        {item["base_name"] for item in plan["items"]},
        {"lu_xiangsheng_prime", "tan_lun_prime"},
    )

def test_rebuild_prompt_reserves_nearest_conflict_traits(self) -> None:
    plan = module.build_remediation_plan(decisions, qa, bible)
    item = plan["items"][0]
    self.assertEqual(item["max_conflict"]["role_id"], "tan_lun")
    self.assertIn("strong square face", item["negative_prompt"])
```

- [ ] **Step 2: Run tests and verify RED**

```powershell
py -3 -m unittest tests.test_plan_609_882_candidate_remediation -v
```

Expected: FAIL because the remediation planner does not exist.

- [ ] **Step 3: Generate targeted replacements**

For each human-selected rebuild role:

- generate up to 3 targeted candidates;
- use the role's strongest accepted or historical reference;
- include all reserved traits of the highest-similarity conflict;
- preserve `16*9`, one person, dark neutral background and 609 ink-cel style;
- stop after 3 candidates per stage.

- [ ] **Step 4: Select replacements jointly**

Use the existing beam-selection logic to choose one candidate per rebuilt role.
Reject a combination when any unrelated pair exceeds `0.55` or a same-role
stage pair falls below its continuity floor.

- [ ] **Step 5: Produce a second human review contact sheet**

Write:

```text
remediation/review/batch_01_candidates.jpg
remediation/review/batch_01_reference_pairs.jpg
remediation/review/batch_01_report.json
```

The status remains `awaiting_human_review`; no canonical files are installed.

- [ ] **Step 6: Commit Task 3**

```powershell
git add scripts/plan_609_882_candidate_remediation.py tests/test_plan_609_882_candidate_remediation.py productions/609_882_head_candidates_20261206/remediation
git commit -m "feat: plan targeted identity remediation"
```

---

### Task 4: Encode Presentation-State Reuse in the Release Contract

**Files:**
- Modify: `character_refs/_release_libraries.json`
- Modify: `scripts/release_manifest.py`
- Modify: `tests/test_release_manifest.py`
- Modify: `docs/RELEASE_CONTRACT.md`

**Interfaces:**
- Consumes: canonical prime assets for presentation states.
- Produces alias-aware release keys that resolve to a source stage's hash without creating a new image.

Add a library-level alias list:

```json
{
  "library_id": "609_882",
  "stage_aliases": [
    {
      "role_id": "yan_shifan",
      "stage_id": "fall",
      "source_stage_id": "prime"
    },
    {
      "role_id": "chou_luan",
      "stage_id": "decline",
      "source_stage_id": "prime"
    },
    {
      "role_id": "shen_lian",
      "stage_id": "exile",
      "source_stage_id": "prime"
    }
  ]
}
```

- [ ] **Step 1: Write failing alias tests**

```python
def test_release_alias_resolves_to_prime_asset_hash(self) -> None:
    manifest, report = module.build_release_manifest(...)
    fall = next(
        item for item in manifest["assets"]
        if item["role_id"] == "yan_shifan" and item["stage_id"] == "fall"
    )
    prime = next(
        item for item in manifest["assets"]
        if item["role_id"] == "yan_shifan" and item["stage_id"] == "prime"
    )
    self.assertEqual(fall["sha256"], prime["sha256"])
    self.assertEqual(fall["alias_of"], "609_882:yan_shifan:prime")

def test_alias_requires_source_kind_to_exist(self) -> None:
    with self.assertRaisesRegex(module.ReleaseManifestError, "alias source"):
        module.build_release_manifest(...)
```

- [ ] **Step 2: Run tests and verify RED**

```powershell
py -3 -m unittest tests.test_release_manifest.ReleaseAliasTests -v
```

Expected: FAIL because `stage_aliases` is unsupported.

- [ ] **Step 3: Implement alias expansion**

For each alias and each `kind`:

- require source stage to exist in the same library and role;
- require the source canonical asset to be approved;
- emit an asset record with the requested stage key;
- copy path and SHA-256 from the source;
- include `alias_of`;
- reject duplicate alias targets and alias chains.

- [ ] **Step 4: Validate alias-aware scoped selection**

```powershell
py -3 scripts\release_manifest.py build `
  --libraries character_refs\_release_libraries.json `
  --approvals character_refs\_release_approvals.json
py -3 scripts\release_manifest.py validate `
  --libraries character_refs\_release_libraries.json `
  --manifest character_refs\_release_manifest.json
```

Expected: aliases are validated exactly like direct assets and no new image file is required.

- [ ] **Step 5: Commit Task 4**

```powershell
git add character_refs/_release_libraries.json scripts/release_manifest.py tests/test_release_manifest.py docs/RELEASE_CONTRACT.md
git commit -m "feat: support presentation-state release aliases"
```

---

### Task 5: Install Reviewed 609-882 Heads and Generate Figures

**Files:**
- Consume: `productions/609_882_head_candidates_20261206/review/decisions.json`
- Consume: `productions/609_882_head_candidates_20261206/remediation/review/*`
- Modify: `character_refs/_release_approvals.json`
- Modify: `assets/character_heads/*`
- Modify: `assets/character_figures_v1/*`
- Create: approval reports under `productions/609_882_formal_completion/`

**Interfaces:**
- Consumes: human-approved head decisions and alias definitions.
- Produces: approved formal head/figure pairs and updated release entries.

- [ ] **Step 1: Install only human-approved heads**

For each `approve` decision:

- copy the candidate to `assets/character_heads/<base>.png`;
- run one-face, face-area, cross-identity and stage-consistency audits;
- write a human approval report;
- append a hash-bound approval record.

For each `reuse_existing` decision, create an alias instead of copying a file.

- [ ] **Step 2: Refuse figure generation for unapproved heads**

```powershell
py -3 scripts\plan_missing_stage_assets.py --kind figures
```

Expected: only approved stage heads produce figure requests.

- [ ] **Step 3: Generate and review figures in six waves**

Use the same wave boundaries:

```text
609-620
621-630
631-700
701-750
751-810
811-882
```

Each figure wave must:

1. generate one strong candidate per approved stage;
2. verify head-to-figure identity;
3. verify full-body composition, feet visibility and neutral background;
4. run cross-role and same-role checks;
5. produce a human review contact sheet;
6. install only after approval;
7. rebuild the release manifest.

- [ ] **Step 4: Verify `609_882` completion**

```powershell
py -3 scripts\audit_cross_identity.py `
  --heads-dir assets\character_heads `
  --report character_refs\_cross_identity_609_heads.json
py -3 scripts\audit_cross_identity.py `
  --heads-dir assets\character_figures_v1 `
  --asset-type figures `
  --report character_refs\_cross_identity_609_figures.json
py -3 scripts\audit_stage_consistency.py
py -3 scripts\release_manifest.py build `
  --libraries character_refs\_release_libraries.json `
  --approvals character_refs\_release_approvals.json
```

Expected: all 149 `609_882` stage keys resolve, with six presentation keys
served through aliases.

- [ ] **Step 6: Commit each completed wave**

```powershell
git add assets character_refs/_release_approvals.json productions/609_882_formal_completion
git commit -m "feat: complete approved 609-882 character wave"
```

---

### Task 6: Make Downstream Consumption Manifest-Only

**Files:**
- Downstream modify: `D:\workspace\tools\ming\scripts\portrait_assets.py`
- Downstream test: `D:\workspace\tools\ming\tests\test_portrait_assets.py`
- Downstream modify: scripts that currently call `resolve_asset` directly.

**Interfaces:**
- Consumes: `validate-selection` and `_release_manifest.json`.
- Produces: `resolve_release_asset(library_id, role_id, stage_id, kind) -> Path`.

- [ ] **Step 1: Write a failing downstream resolver test**

```python
def test_resolver_rejects_unapproved_candidate_even_when_file_exists(self) -> None:
    with self.assertRaisesRegex(ReleaseAssetError, "not approved"):
        module.resolve_release_asset(
            "609_882", "lu_bing", "prime", "head"
        )
```

- [ ] **Step 2: Implement manifest lookup and hash verification**

The resolver must:

- load `_release_manifest.json` from `MING_DYNASTY_PORTRAIT_ROOT`;
- find the exact four-part key;
- verify the file remains under the allowed formal root;
- verify SHA-256 on every production invocation;
- resolve `alias_of` without copying the source file;
- fail when the key is absent, ambiguous or hash-mismatched.

- [ ] **Step 3: Remove silent direct-path fallbacks**

Scripts that currently load `assets/character_heads/...` or
`character_refs/...` directly must call the release resolver.

- [ ] **Step 4: Verify the downstream suite**

```powershell
py -3 -m unittest tests.test_portrait_assets tests.test_build_609_quality_v4 -v
```

Expected: candidate and quarantine paths are rejected; approved aliases resolve.

- [ ] **Step 5: Commit in the downstream repository**

```powershell
git add scripts/portrait_assets.py tests/test_portrait_assets.py scripts
git commit -m "feat: resolve characters through release manifest"
```

---

### Task 7: Build the `1_608` Library

**Files:**
- Create: `productions/1_608_completion/plan.json`
- Create: `productions/1_608_completion/manifests/*.csv`
- Modify: `assets/character_heads_1_608/*`
- Modify: `assets/character_figures_v1_1_608/*`
- Modify: `character_refs/_release_approvals.json`

**Interfaces:**
- Consumes: `_character_bible_1_608.json`, verified references and identity cards.
- Produces: 143 approved head/figure stage pairs.

- [ ] **Step 1: Create the complete episode-wave plan**

Partition all 143 `1_608` stages into downstream-consumption waves.
Record each wave's role IDs, stage IDs, first episodes, reference tier and
expected output pair.

- [ ] **Step 2: Generate heads before figures**

For each wave:

1. generate one strong head candidate per stage;
2. run one-face and identity-distinctness audits;
3. create a human review contact sheet;
4. install only approved heads;
5. run figure planning after approval.

- [ ] **Step 3: Generate figures after head approval**

Generate full-body candidates using the approved same-stage head as identity
anchor and the 609 style board as the style reference.

- [ ] **Step 4: Verify each wave**

```powershell
py -3 scripts\audit_cross_identity.py `
  --heads-dir assets\character_heads_1_608 `
  --report character_refs\_cross_identity_1_608_heads.json
py -3 scripts\audit_cross_identity.py `
  --heads-dir assets\character_figures_v1_1_608 `
  --asset-type figures `
  --report character_refs\_cross_identity_1_608_figures.json
py -3 scripts\release_manifest.py build `
  --libraries character_refs\_release_libraries.json `
  --approvals character_refs\_release_approvals.json
```

Expected: all 143 `1_608` stage keys resolve.

- [ ] **Step 5: Commit each wave**

```powershell
git add assets/character_heads_1_608 assets/character_figures_v1_1_608 character_refs/_release_approvals.json productions/1_608_completion
git commit -m "feat: complete approved 1-608 character wave"
```

---

### Task 8: Final Release Gate

**Files:**
- Modify: `README.md`
- Modify: `docs/RELEASE_CONTRACT.md`
- Modify: `character_refs/_project_state.json`
- Modify: `character_refs/_release_manifest.json`
- Modify: `character_refs/_release_manifest_report.json`

**Interfaces:**
- Consumes: both completed libraries and downstream manifest-only resolver.
- Produces: `ready_for_release=true` and the final auditable release package.

- [ ] **Step 1: Require global readiness**

```powershell
py -3 scripts\release_manifest.py validate `
  --libraries character_refs\_release_libraries.json `
  --manifest character_refs\_release_manifest.json `
  --require-ready
```

Expected: exit code zero and 584/584 resolved keys.

- [ ] **Step 2: Verify aliases and all hashes**

```powershell
py -3 scripts\release_manifest.py validate-selection `
  --libraries character_refs\_release_libraries.json `
  --manifest character_refs\_release_manifest.json `
  --requirements productions\final_release_requirements.json `
  --report productions\final_release_validation.json
```

Expected: every direct asset and every presentation alias validates.

- [ ] **Step 3: Run final audits**

```powershell
py -3 scripts\audit_identity_cards.py
py -3 scripts\audit_stage_consistency.py
py -3 scripts\audit_project_state.py --output character_refs\_project_state.json
py -3 -m unittest discover -s tests -q
```

Expected:

- identity cards accepted;
- stage consistency accepted;
- project state accepted with zero broken links;
- full suite passes.

- [ ] **Step 4: Verify downstream end-to-end**

Run the downstream 609 and 1-608 smoke tests from a clean environment with
`MING_DYNASTY_PORTRAIT_ROOT` pointing at this repository.

Expected: all character-backed scenes resolve without local fallback.

- [ ] **Step 5: Commit and push the release**

```powershell
git add README.md docs character_refs assets productions
git commit -m "release: publish complete character asset library"
git push origin codex/p0-p1-release-contract
```

## Priority Order

1. Task 1: land the active image-service work.
2. Task 2: create the human review ledger.
3. Task 3: remediate only rejected candidates.
4. Task 4: implement presentation aliases before formal installation.
5. Task 5: install safe heads and generate approved figures.
6. Task 6: remove downstream direct-path fallbacks.
7. Task 7: complete `1_608`.
8. Task 8: require `ready_for_release=true`.

## Definition of Done

- 584/584 release keys validate.
- `ready_for_release=true`.
- No duplicate, generic or unresolved identity pairs.
- All presentation states resolve through aliases.
- All canonical files have approval reports and matching SHA-256.
- Downstream tests prove candidates, quarantine files and local fallbacks cannot enter production.
- Full repository and downstream suites pass.
